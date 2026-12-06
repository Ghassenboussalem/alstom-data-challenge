"""
alstom_vib.py - Pipeline du Data Challenge IA PAU 2026, sujet ALSTOM
=====================================================================

Surveillance vibratoire des moteurs du metro de Pau a partir des DataLoggers embarques.

Etapes (dans l'ordre d'appel du notebook) :
  1. extract_archives / list_csv      : recuperation des CSV (zips imbriques acceptes)
  2. load_logger                      : lecture, reconstruction d'une base de temps propre a 200 Hz
  3. clean_speed                      : nettoyage de la vitesse GPS (filtre de Hampel) et acceleration
  4. build_reference_line / project   : ligne de reference et abscisse curviligne (PK, en metres)
  5. chainage_and_runs                : lissage du PK, sens de circulation, decoupage en passages
  6. filter_vibrations                : filtrage passe-haut (gravite + mouvements lents) et bandes
  7. build_windows                    : une fenetre = (capteur, passage, troncon de 20 m)
  8. segment_statistics / shocks      : Vrms, a_peak, Drel, repetabilite, chocs, criticite
  9. jumeau numerique                 : modele du Vrms nominal, validation spatiale, residus
 10. carte interactive                : Folium

Toutes les accelerations sont en g (1 g = 9,80665 m/s2).
"""
from __future__ import annotations

import glob
import os
import re
import zipfile

import numpy as np
import pandas as pd
from scipy import signal
from scipy.spatial import cKDTree

G = 9.80665          # m/s2
FS = 200.0           # Hz, accelerometres
R_EARTH = 6371008.8  # m

CFG = dict(
    # filtrage
    hp_cut_hz=2.0,          # passe-haut : supprime gravite, biais d'etalonnage, mouvements lents
    hp_order=4,
    bands_hz=((2, 10), (10, 30), (30, 60), (60, 95)),
    edge_s=0.5,             # on ignore 0,5 s au bord de chaque bloc continu (transitoire du filtre)
    # temps
    chunk_max_gap_s=1.0,    # au-dela : nouveau bloc continu
    chunk_max_missing=5,    # blocs GPS manquants tolores dans un bloc continu
    # geometrie
    seg_len_m=20.0,
    line_min_speed_kmh=20.0,   # points utilises pour construire la ligne de reference
    line_bin_m=5.0,
    line_max_mad_m=8.0,
    line_smooth_m=75.0,
    max_lateral_m=20.0,        # au-dela : hors ligne (depot, glitch GPS, transport du boitier)
    # passages
    moving_kmh=3.0,
    min_speed_kmh=5.0,         # fenetres retenues pour l'analyse vibratoire
    min_coverage=0.75,         # part du troncon parcourue dans la fenetre
    # vitesse et controles de coherence
    vmax_kmh=120.0,
    stop_vib_g=0.012,          # activite vibratoire < 0,012 g (3x le bruit capteur) => train a l'arret
    max_accel_ms2=1.5,         # acceleration longitudinale physiquement plausible pour un metro
    max_lateral_dev_m=15.0,    # ecart lateral au biais GPS propre a chaque boitier
    max_jump_m=10.0,           # saut de PK incompatible avec la vitesse entre deux points GPS
    interp_max_s=3.0,          # trous GPS combles par interpolation au plus 3 s
)

FNAME_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2})\s+(\d+)\s+([A-Za-z]+\d*)-(B\d+)-(TM\d+)", re.IGNORECASE)


# ----------------------------------------------------------------------------------------
# 1. Fichiers
# ----------------------------------------------------------------------------------------
def extract_archives(src_dir: str, dst_dir: str) -> list[str]:
    """Extrait recursivement tous les CSV contenus dans des zips (meme imbriques) de src_dir
    vers dst_dir. Les CSV deja presents dans src_dir sont aussi copies (lien) dans dst_dir."""
    os.makedirs(dst_dir, exist_ok=True)

    def _extract(zpath: str):
        with zipfile.ZipFile(zpath) as z:
            for info in z.infolist():
                name = os.path.basename(info.filename)
                if not name or info.is_dir():
                    continue
                if name.lower().endswith(".csv"):
                    out = os.path.join(dst_dir, name)
                    if not os.path.exists(out) or os.path.getsize(out) != info.file_size:
                        with z.open(info) as fsrc, open(out, "wb") as fdst:
                            while True:
                                buf = fsrc.read(1 << 22)
                                if not buf:
                                    break
                                fdst.write(buf)
                elif name.lower().endswith(".zip"):
                    tmp = os.path.join(dst_dir, "_tmp_" + name)
                    with z.open(info) as fsrc, open(tmp, "wb") as fdst:
                        fdst.write(fsrc.read())
                    _extract(tmp)
                    os.remove(tmp)

    for root, _, files in os.walk(src_dir):
        for f in files:
            p = os.path.join(root, f)
            if f.lower().endswith(".zip"):
                _extract(p)
            elif f.lower().endswith(".csv") and os.path.abspath(root) != os.path.abspath(dst_dir):
                out = os.path.join(dst_dir, f)
                if not os.path.exists(out):
                    try:
                        os.link(p, out)
                    except OSError:
                        import shutil
                        shutil.copy2(p, out)
    return list_csv(dst_dir)


def list_csv(data_dir: str) -> list[str]:
    return sorted(glob.glob(os.path.join(data_dir, "*.csv")))


def parse_name(path: str) -> dict:
    """'Metro de Pau 2026-08-25 2 M1-B2-TM1' -> date, rame, voiture, bogie, moteur."""
    base = os.path.splitext(os.path.basename(path))[0]
    m = FNAME_RE.search(base)
    if not m:
        return dict(file=base, date_name=None, train=None, car=None, bogie=None, motor=None,
                    position=base)
    d, train, car, bogie, motor = m.groups()
    car, bogie, motor = car.upper(), bogie.upper(), motor.upper()
    return dict(file=base, date_name=d, train=int(train), car=car, bogie=bogie, motor=motor,
                position=f"T{train}-{car}-{bogie}-{motor}")


# ----------------------------------------------------------------------------------------
# 2. Lecture et base de temps
# ----------------------------------------------------------------------------------------
ACC = ["accx1", "accy1", "accz1"]
_WANTED = ["sync_point", "time", "latitude", "longitude", "altitude", "speed", "temperature",
           "accx1", "accy1", "accz1", "gyrx1", "gyry1", "gyrz1",
           "T_thermo1", "T_thermo2", "T_thermo3"]


def _read_csv(path: str) -> pd.DataFrame:
    head = pd.read_csv(path, sep=";", nrows=0)
    sep = ";" if len(head.columns) > 3 else ","
    head = pd.read_csv(path, sep=sep, nrows=0)
    usecols = [c for c in _WANTED if c in head.columns]
    f32 = {c: "float32" for c in usecols if c not in ("sync_point", "time", "latitude", "longitude")}
    df = pd.read_csv(path, sep=sep, usecols=usecols, dtype=f32)
    df = df.dropna(subset=["time"] + ACC).reset_index(drop=True)
    return df


def load_logger(path: str, file_id: int, cfg: dict = CFG):
    """Lit un CSV et reconstruit une base de temps monotone a 200 Hz.

    Le DataLogger ecrit des blocs de 20 echantillons (100 ms) rattaches a un point GPS
    (colonne sync_point). L'horodatage d'un bloc est parfois duplique (le temps recule de
    0,095 s) ou saute un point GPS (+0,105 s). On reconstruit donc, par bloc continu :
        t = a + b * (k - k0) + i * b / 20
    avec k le numero de bloc (sync_point), i le rang dans le bloc, (a, b) ajustes de facon
    robuste sur les temps GPS.

    Retourne (samples, blocks, rapport)."""
    meta = parse_name(path)
    df = _read_csv(path)
    n = len(df)
    if "sync_point" in df.columns:
        sp = df["sync_point"].astype(str).to_numpy()
        new_block = np.r_[True, sp[1:] != sp[:-1]]
        blk_idx = np.cumsum(new_block) - 1
        k_blk = np.array([int(s, 16) for s in sp[new_block]], dtype=np.int64)
    else:  # repli : 20 echantillons par bloc
        blk_idx = np.arange(n) // 20
        new_block = np.r_[True, blk_idx[1:] != blk_idx[:-1]]
        k_blk = np.arange(blk_idx[-1] + 1, dtype=np.int64)
    i_in_blk = np.arange(n) - np.flatnonzero(new_block)[blk_idx]
    t_blk_raw = df["time"].to_numpy()[new_block]

    # decoupage en blocs continus
    dk = np.diff(k_blk)
    dtb = np.diff(t_blk_raw)
    brk = (dk <= 0) | (dk > cfg["chunk_max_missing"]) | (np.abs(dtb) > cfg["chunk_max_gap_s"] + 0.1 * dk)
    chunk_blk = np.r_[0, np.cumsum(brk)]

    t_blk = np.empty_like(t_blk_raw)
    b_blk = np.full(len(k_blk), 0.1)
    max_res = []
    for c in np.unique(chunk_blk):
        m = chunk_blk == c
        x = (k_blk[m] - k_blk[m][0]).astype(float)
        y = t_blk_raw[m]
        a0 = np.median(y - 0.1 * x)
        res = y - (a0 + 0.1 * x)
        inl = np.abs(res) < 0.2
        a, b = a0, 0.1
        if m.sum() >= 20 and np.ptp(x) >= 100 and inl.sum() >= 10:
            b1, a1 = np.polyfit(x[inl], y[inl], 1)
            if 0.095 < b1 < 0.105:
                a, b = a1, b1
        t_blk[m] = a + b * x
        b_blk[m] = b
        max_res.append(np.max(np.abs(y - t_blk[m])))

    t = t_blk[blk_idx] + i_in_blk * (b_blk[blk_idx] / 20.0)
    chunk = chunk_blk[blk_idx]

    # bords de blocs continus (transitoires du filtre)
    edge = np.zeros(n, dtype=bool)
    for c in np.unique(chunk):
        idx = np.flatnonzero(chunk == c)
        tc = t[idx]
        edge[idx] = (tc - tc[0] < cfg["edge_s"]) | (tc[-1] - tc < cfg["edge_s"])

    samples = pd.DataFrame({
        "file_id": np.int16(file_id),
        "t": t,
        "blk": blk_idx.astype(np.int32),
        "chunk": chunk.astype(np.int32),
        "edge": edge,
        "accx": df["accx1"].to_numpy(np.float32),
        "accy": df["accy1"].to_numpy(np.float32),
        "accz": df["accz1"].to_numpy(np.float32),
    })
    first = np.flatnonzero(new_block)
    blocks = pd.DataFrame({
        "file_id": np.int16(file_id),
        "blk": np.arange(len(k_blk), dtype=np.int32),
        "k": k_blk,
        "t": t_blk,
        "t_raw": t_blk_raw,
        "chunk": chunk_blk.astype(np.int32),
        "lat": df["latitude"].to_numpy()[first],
        "lon": df["longitude"].to_numpy()[first],
        "alt": df["altitude"].to_numpy()[first] if "altitude" in df else np.nan,
        "speed_raw": df["speed"].to_numpy()[first].astype(float),
        "temp": df["temperature"].to_numpy()[first] if "temperature" in df else np.nan,
    })
    report = dict(meta, file_id=file_id, n_samples=n, n_blocks=len(k_blk),
                  n_chunks=int(chunk_blk.max() + 1),
                  t_start_utc=pd.to_datetime(t.min(), unit="s"),
                  t_end_utc=pd.to_datetime(t.max(), unit="s"),
                  duration_min=(t.max() - t.min()) / 60,
                  recorded_min=n / FS / 60,
                  n_time_backsteps=int((np.diff(df["time"].to_numpy()) < 0).sum()),
                  n_missing_blocks=int(np.clip(dk - 1, 0, cfg["chunk_max_missing"])[dk <= cfg["chunk_max_missing"]].sum()),
                  max_time_residual_s=float(np.max(max_res)))
    if "T_thermo1" in df:
        report["thermocouples_ok"] = bool(df[["T_thermo1", "T_thermo2", "T_thermo3"]].std().max() > 0.01)
    return samples, blocks, report


# ----------------------------------------------------------------------------------------
# 3. Vitesse
# ----------------------------------------------------------------------------------------
def hampel(x: np.ndarray, win: int, nsig: float, floor: float):
    s = pd.Series(x, dtype=float)
    med = s.rolling(win, center=True, min_periods=1).median()
    mad = (s - med).abs().rolling(win, center=True, min_periods=1).median()
    thr = np.maximum(nsig * 1.4826 * mad, floor)
    out = ((s - med).abs() > thr) | s.isna()
    return np.array(s.where(~out, med), dtype=float), np.array(out, dtype=bool)


def block_activity(samples: pd.DataFrame, blocks: pd.DataFrame) -> pd.DataFrame:
    """Activite vibratoire par bloc GPS (RMS de la norme filtree sur 100 ms), lissee sur 1 s.
    Sert de detecteur de mouvement independant du GPS."""
    b = blocks.copy()
    n2 = (samples["ax"].astype(float) ** 2 + samples["ay"].astype(float) ** 2
          + samples["az"].astype(float) ** 2)
    act = np.sqrt(n2.groupby(samples["blk"].to_numpy()).mean())
    b["vib_rms"] = act.reindex(b["blk"].to_numpy()).to_numpy()
    b["vib_rms_s"] = (b.groupby("chunk")["vib_rms"]
                      .transform(lambda x: x.rolling(11, center=True, min_periods=1).median()))
    return b


def clean_speed(blocks: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Vitesse GPS nettoyee (km/h) et acceleration longitudinale (m/s2), par bloc continu.

    1. filtre de Hampel (pics isoles) ;
    2. si l'accelerometre indique l'arret (activite < stop_vib_g) alors que le GPS annonce un
       mouvement, on fait confiance a l'accelerometre (vitesse = 0, GPS marque douteux) ;
    3. acceleration par derivee de Savitzky-Golay (2,1 s) ; |a| > max_accel => GPS douteux."""
    b = blocks.copy()
    n = len(b)
    v_out = np.full(n, np.nan)
    a_out = np.full(n, np.nan)
    stop = np.zeros(n, bool)
    conflict = np.zeros(n, bool)
    kin_bad = np.zeros(n, bool)
    n_fix = 0
    has_vib = "vib_rms_s" in b.columns
    for _, idx in b.groupby("chunk").indices.items():
        v = b["speed_raw"].to_numpy()[idx].astype(float)
        v[(v < 0) | (v > cfg["vmax_kmh"])] = np.nan
        v, out = hampel(v, 21, 3.0, 4.0)
        n_fix += int(out.sum())
        if has_vib:
            act = b["vib_rms_s"].to_numpy()[idx]
            st = np.isfinite(act) & (act < cfg["stop_vib_g"])
            conflict[idx] = st & (v > 8.0)
            v = np.where(st, 0.0, v)
            stop[idx] = st
        v = pd.Series(v).interpolate(limit_direction="both").to_numpy()
        if len(idx) >= 21:
            v_s = signal.savgol_filter(v, 21, 2)
            a = signal.savgol_filter(v / 3.6, 21, 2, deriv=1, delta=0.1)
        else:
            v_s = v
            a = np.gradient(v / 3.6, b["t"].to_numpy()[idx]) if len(idx) >= 3 else np.zeros(len(idx))
        v_s = np.clip(v_s, 0, None)
        kb = np.abs(a) > cfg["max_accel_ms2"]
        kin_bad[idx] = kb
        v_out[idx] = v_s
        a_out[idx] = np.clip(a, -cfg["max_accel_ms2"], cfg["max_accel_ms2"])
    b["speed_kmh"] = v_out
    b["accel_ms2"] = a_out
    b["vib_stop"] = stop
    b["gps_conflict"] = conflict
    b["kin_bad"] = kin_bad
    b.attrs["n_speed_fixed"] = n_fix
    return b


# ----------------------------------------------------------------------------------------
# 4. Geometrie : ligne de reference et abscisse curviligne
# ----------------------------------------------------------------------------------------
LAT0, LON0 = 43.29, -0.33   # origine du repere local (proche du centre de la ligne)


def to_xy(lat, lon):
    lat = np.asarray(lat, float)
    lon = np.asarray(lon, float)
    x = R_EARTH * np.cos(np.radians(LAT0)) * np.radians(lon - LON0)
    y = R_EARTH * np.radians(lat - LAT0)
    return x, y


def to_latlon(x, y):
    lat = LAT0 + np.degrees(np.asarray(y) / R_EARTH)
    lon = LON0 + np.degrees(np.asarray(x) / (R_EARTH * np.cos(np.radians(LAT0))))
    return lat, lon


def build_reference_line(blocks_all: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Ligne de reference (polyligne echantillonnee a 1 m) construite a partir de tous les
    points GPS en mouvement : mediane robuste par tranche de 5 m le long de l'axe principal,
    lissage, puis abscisse curviligne s (PK, m) croissante d'ouest en est.

    Les zones ou la trajectoire n'est pas univoque (boucles et faisceau du depot) sont
    automatiquement ecartees (dispersion laterale trop forte)."""
    m = np.array(blocks_all["speed_kmh"] > cfg["line_min_speed_kmh"], dtype=bool)
    for c in ("gps_conflict", "kin_bad"):
        if c in blocks_all.columns:
            m = m & ~np.array(blocks_all[c], dtype=bool)
    x, y = to_xy(blocks_all["lat"].to_numpy()[m], blocks_all["lon"].to_numpy()[m])
    P = np.c_[x, y]
    c = np.median(P, axis=0)
    _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    ax = vt[0] if vt[0][0] > 0 else -vt[0]          # axe principal oriente vers l'est
    perp = np.array([-ax[1], ax[0]])
    U = (P - c) @ ax
    V = (P - c) @ perp
    bw = cfg["line_bin_m"]
    bins = np.floor(U / bw).astype(int)
    g = pd.DataFrame({"b": bins, "V": V}).groupby("b")["V"]
    stat = pd.DataFrame({"n": g.size(), "med": g.median(),
                         "mad": g.apply(lambda v: np.median(np.abs(v - np.median(v))))})
    ok = stat[(stat["n"] >= 10) & (stat["mad"] <= cfg["line_max_mad_m"])].copy()
    # mediane glissante (55 m) : elimine les tranches isolees faussees par des trainees GPS
    # (zones lentes ou d'arret ou il reste peu de points valides)
    ok["med"] = ok["med"].rolling(11, center=True, min_periods=3).median()
    # plus grande portion continue (trous <= 150 m toleres)
    bi = ok.index.to_numpy()
    cut = np.flatnonzero(np.diff(bi) > int(150 / bw))
    parts = np.split(np.arange(len(bi)), cut + 1)
    best = max(parts, key=len)
    ok = ok.iloc[best]
    grid = np.arange(ok.index.min(), ok.index.max() + 1)
    u = (grid + 0.5) * bw
    v = np.interp(grid, ok.index.to_numpy(), ok["med"].to_numpy())
    w = int(cfg["line_smooth_m"] / bw) | 1
    if len(v) > w:
        v = signal.savgol_filter(v, w, 2)
    XY = c + np.outer(u, ax) + np.outer(v, perp)
    # reechantillonnage a 1 m
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(XY, axis=0).T))]
    s = np.arange(0, d[-1], 1.0)
    xs = np.interp(s, d, XY[:, 0])
    ys = np.interp(s, d, XY[:, 1])
    tx, ty = np.gradient(xs), np.gradient(ys)
    nrm = np.hypot(tx, ty)
    tx, ty = tx / nrm, ty / nrm
    heading = np.unwrap(np.arctan2(ty, tx))
    curv = np.gradient(heading, s)                    # 1/m, signe : + = virage a gauche vers l'est
    curv = pd.Series(curv).rolling(41, center=True, min_periods=1).mean().to_numpy()
    lat, lon = to_latlon(xs, ys)
    return pd.DataFrame({"s": s, "x": xs, "y": ys, "tx": tx, "ty": ty, "lat": lat, "lon": lon,
                         "curvature": curv})


def project(blocks: pd.DataFrame, line: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Projection de chaque point GPS sur la ligne : PK brut et ecart lateral (m)."""
    b = blocks.copy()
    x, y = to_xy(b["lat"].to_numpy(), b["lon"].to_numpy())
    L = line[["x", "y"]].to_numpy()
    tree = cKDTree(L)
    d, i = tree.query(np.c_[x, y])
    dx, dy = x - L[i, 0], y - L[i, 1]
    tx, ty = line["tx"].to_numpy()[i], line["ty"].to_numpy()[i]
    along = dx * tx + dy * ty
    lateral = tx * dy - ty * dx
    end = ((i == 0) & (along < -5)) | ((i == len(L) - 1) & (along > 5))
    near = (np.abs(lateral) <= cfg["max_lateral_m"]) & ~end
    # biais GPS propre au boitier (ex. ~ -8 m pour B2-TM1) : mediane en marche franche
    run_ok = near & (b["speed_kmh"].to_numpy() > 20)
    bias = float(np.median(lateral[run_ok])) if run_ok.sum() > 50 else 0.0
    lat_dev = lateral - bias
    on = (np.abs(lat_dev) <= cfg["max_lateral_dev_m"]) & ~end
    b["s_proj"] = np.where(on, line["s"].to_numpy()[i] + np.clip(along, -0.5, 0.5), np.nan)
    b["lateral_m"] = lateral
    b["lateral_dev_m"] = lat_dev
    b["on_line"] = on
    b.attrs["gps_lateral_bias_m"] = bias
    return b


# ----------------------------------------------------------------------------------------
# 5. PK lisse, sens de circulation, passages
# ----------------------------------------------------------------------------------------
def compute_chainage(blocks: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """PK lisse par bloc continu, a partir des seuls points GPS juges valides
    (sur la ligne, sans conflit avec l'accelerometre, acceleration plausible, sans saut)."""
    b = blocks.copy()
    n = len(b)
    s_out = np.full(n, np.nan)
    gps_ok = np.array(b["on_line"], dtype=bool)
    for c in ("gps_conflict", "kin_bad"):
        if c in b.columns:
            gps_ok = gps_ok & ~np.array(b[c], dtype=bool)
    jump = np.zeros(n, bool)
    lim = int(round(cfg["interp_max_s"] / 0.1))
    for _, idx in b.groupby("chunk").indices.items():
        s = np.where(gps_ok[idx], b["s_proj"].to_numpy()[idx], np.nan)
        t = b["t"].to_numpy()[idx]
        v = b["speed_kmh"].to_numpy()[idx] / 3.6
        if np.isfinite(s).sum() < 5:
            continue
        # sauts de PK incompatibles avec la vitesse GPS -> points aberrants
        fin = np.flatnonzero(np.isfinite(s))
        if len(fin) > 2:
            ds = np.abs(np.diff(s[fin]))
            expect = v[fin][1:] * np.diff(t[fin])
            bad = ds - expect > cfg["max_jump_m"]
            jump[idx[fin[1:][bad]]] = True
            s[fin[1:][bad]] = np.nan
        s_h, _ = hampel(s, 11, 3.0, 15.0)
        s_h[~np.isfinite(s)] = np.nan
        s_i = pd.Series(s_h).interpolate(limit=lim, limit_area="inside").to_numpy()
        s_out[idx] = _smooth_parts(s_i)
    b["s"] = s_out
    b["gps_jump"] = jump
    b["gps_ok"] = gps_ok & ~jump
    return b


def _smooth_parts(s_i: np.ndarray, w: int = 11) -> np.ndarray:
    ok = np.isfinite(s_i)
    out = s_i.copy()
    if ok.sum() >= w:
        fin = np.flatnonzero(ok)
        for part in np.split(fin, np.flatnonzero(np.diff(fin) > 1) + 1):
            if len(part) >= w:
                out[part] = signal.savgol_filter(s_i[part], w, 2)
    return out


def fuse_chainage(blocks_list: list[pd.DataFrame], reports: list[dict], cfg: dict = CFG,
                  tol_m: float = 25.0) -> pd.DataFrame:
    """Consensus de PK entre les capteurs d'une meme rame (ils sont sur la meme voiture, a des
    ecarts fixes : ~0 m entre les deux moteurs d'un bogie, ~11 m entre bogies).

    1. ecart moyen entre capteurs (mediane de s_i - s_j en marche franche) ;
    2. pour chaque point d'un capteur, PK predit par les autres = s_j + ecart_ij ;
    3. si le capteur contredit le consensus de plus de tol_m (et que les autres sont d'accord
       entre eux, ou que son GPS est de moins bonne qualite), son PK est remplace ;
    4. les trous de PK d'un capteur sont combles par le consensus des autres.
    Retourne le tableau des ecarts entre capteurs. Modifie blocks_list en place."""
    trains = np.array([r.get("train") if r.get("train") is not None else -1 for r in reports])
    rows = []
    for tr in np.unique(trains):
        ids = np.flatnonzero(trains == tr)
        if len(ids) < 2:
            continue
        good = {}
        for i in ids:
            bi = blocks_list[i]
            m = np.array(bi["gps_ok"], bool) & np.isfinite(bi["s"].to_numpy()) & (bi["speed_kmh"].to_numpy() > 20)
            q = bi["lateral_dev_m"].abs().rolling(21, center=True, min_periods=1).median().to_numpy()
            good[i] = (bi["t"].to_numpy()[m], bi["s"].to_numpy()[m], q[m])
        # ecarts entre capteurs
        off = {}
        for i in ids:
            for j in ids:
                if i == j:
                    continue
                ti, si, _ = good[i]
                tj, sj, _ = good[j]
                if len(ti) < 50 or len(tj) < 50:
                    continue
                v, ok = _at_times(tj, sj, ti)
                if ok.sum() < 50:
                    continue
                off[(i, j)] = float(np.median(si[ok] - v[ok]))
                if i < j:
                    rows.append(dict(capteur_i=reports[i]["position"], capteur_j=reports[j]["position"],
                                     ecart_m=off[(i, j)], n=int(ok.sum()),
                                     iqr_m=float(np.subtract(*np.percentile(si[ok] - v[ok], [75, 25])))))
        for i in ids:
            bi = blocks_list[i]
            t = bi["t"].to_numpy()
            s = bi["s"].to_numpy().copy()
            qi = bi["lateral_dev_m"].abs().rolling(21, center=True, min_periods=1).median().to_numpy()
            preds, quals = [], []
            for j in ids:
                if j == i or (i, j) not in off:
                    continue
                tj, sj, qj = good[j]
                v, ok = _at_times(tj, sj, t)
                qv, _ = _at_times(tj, qj, t)
                preds.append(np.where(ok, v + off[(i, j)], np.nan))
                quals.append(np.where(ok, qv, np.nan))
            if not preds:
                continue
            P = np.column_stack(preds)
            Q = np.column_stack(quals)
            npred = np.isfinite(P).sum(1)
            with np.errstate(all="ignore"):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    cons = np.nanmedian(P, axis=1)
                    spread = np.nanmax(P, axis=1) - np.nanmin(P, axis=1)
                    qbest = np.nanmin(Q, axis=1)
            dev = s - cons
            majority = (npred >= 2) & (spread < tol_m)
            single_better = (npred == 1) & (qi > qbest + 5.0)
            bad = np.isfinite(dev) & (np.abs(dev) > tol_m) & (majority | single_better)
            fill = ~np.isfinite(s) & np.isfinite(cons) & (majority | (npred == 1))
            s[bad | fill] = cons[bad | fill]
            bi["s_fused_from_others"] = bad | fill
            bi["pos_ok"] = np.array(bi["gps_ok"], bool) | bad | fill
            bi["s"] = s
            reports[i]["n_pk_corriges_consensus"] = int(bad.sum())
            reports[i]["n_pk_combles_consensus"] = int(fill.sum())
    return pd.DataFrame(rows)


def _at_times(tj: np.ndarray, vj: np.ndarray, t: np.ndarray, max_dt: float = 0.15):
    """Valeur de la serie (tj, vj) aux instants t, seulement si un point existe a moins de max_dt."""
    if len(tj) < 2:
        return np.full(len(t), np.nan), np.zeros(len(t), bool)
    k = np.searchsorted(tj, t).clip(1, len(tj) - 1)
    near = np.minimum(np.abs(tj[k] - t), np.abs(tj[k - 1] - t)) < max_dt
    return np.interp(t, tj, vj), near


def runs_from_chainage(blocks: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Sens (+1 = vers l'est / PK croissant, -1 = vers l'ouest) et identifiant de passage
    (portion continue, en mouvement, dans un meme sens)."""
    b = blocks.copy()
    if "pos_ok" not in b.columns:
        b["pos_ok"] = np.array(b["gps_ok"], bool)
    dsdt = np.full(len(b), np.nan)
    for _, idx in b.groupby("chunk").indices.items():
        if len(idx) >= 3:
            g = np.gradient(b["s"].to_numpy()[idx], b["t"].to_numpy()[idx])
            dsdt[idx] = pd.Series(g).rolling(11, center=True, min_periods=3).mean().to_numpy()
    b["dsdt"] = dsdt
    moving = (b["speed_kmh"] >= cfg["moving_kmh"]) & np.isfinite(b["s"]) & (np.abs(b["dsdt"]) > 0.3)
    if "vib_stop" in b.columns:
        moving &= ~b["vib_stop"]
    direction = np.where(moving, np.sign(b["dsdt"]), 0).astype(int)
    b["direction"] = direction
    key = pd.Series(direction).astype(str) + "_" + b["chunk"].astype(str)
    newrun = (key != key.shift()).to_numpy()
    run = np.cumsum(newrun) - 1
    b["run"] = np.where(direction != 0, run, -1)
    return b


def chainage_and_runs(blocks: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Raccourci (capteur seul, sans consensus entre capteurs)."""
    return runs_from_chainage(compute_chainage(blocks, cfg), cfg)


# ----------------------------------------------------------------------------------------
# 6. Filtrage des vibrations
# ----------------------------------------------------------------------------------------
def filter_vibrations(samples: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Passe-haut de Butterworth (ordre 4, phase nulle) a hp_cut_hz, applique bloc continu par
    bloc continu : supprime la gravite, le biais d'etalonnage (~ -1 g sur Y et Z) et les
    mouvements lents du train (traction/freinage, devers, oscillations de caisse).
    Ajoute aussi l'energie par bande de frequence (signature frequentielle)."""
    sm = samples.copy()
    sos_hp = signal.butter(cfg["hp_order"], cfg["hp_cut_hz"], "highpass", fs=FS, output="sos")
    sos_b = [signal.butter(4, (lo, min(hi, 0.49 * FS)), "bandpass", fs=FS, output="sos")
             for lo, hi in cfg["bands_hz"]]
    n = len(sm)
    out = {c: np.full(n, np.nan, np.float32) for c in ("ax", "ay", "az")}
    bands = [np.zeros(n, np.float32) for _ in sos_b]
    edge = sm["edge"].to_numpy().copy()
    for _, idx in sm.groupby("chunk").indices.items():
        if len(idx) < 200:   # < 1 s : inexploitable
            edge[idx] = True
            continue
        for src, dst in (("accx", "ax"), ("accy", "ay"), ("accz", "az")):
            raw = sm[src].to_numpy(np.float64)[idx]
            out[dst][idx] = signal.sosfiltfilt(sos_hp, raw)
            for j, sb in enumerate(sos_b):
                bands[j][idx] += signal.sosfiltfilt(sb, raw) ** 2
    for c in out:
        sm[c] = out[c]
    for j, (lo, hi) in enumerate(cfg["bands_hz"]):
        sm[f"e_{lo}_{hi}"] = bands[j]
    sm["edge"] = edge
    return sm


# ----------------------------------------------------------------------------------------
# 7. Fenetres = (capteur, passage, troncon de 20 m)
# ----------------------------------------------------------------------------------------
def attach_kinematics(samples: pd.DataFrame, blocks: pd.DataFrame) -> pd.DataFrame:
    """Rattache a chaque echantillon le PK (interpole), la vitesse, l'acceleration, le sens et
    le passage de son bloc GPS."""
    sm = samples
    bt = blocks["t"].to_numpy()
    bs = blocks["s"].to_numpy()
    okb = np.isfinite(bs)
    s = np.interp(sm["t"].to_numpy(), bt[okb], bs[okb]) if okb.sum() > 2 else np.full(len(sm), np.nan)
    bi = sm["blk"].to_numpy()
    s[~okb[bi]] = np.nan
    sm["s"] = s
    for c in ("speed_kmh", "accel_ms2", "direction", "run", "temp", "lateral_m", "pos_ok"):
        sm[c] = blocks[c].to_numpy()[bi]
    return sm


def build_windows(samples: pd.DataFrame, meta: dict, line: pd.DataFrame, cfg: dict = CFG) -> pd.DataFrame:
    """Indicateurs par fenetre (capteur x passage x troncon de 20 m) :
    RMS par axe, Vrms, a_peak, facteur de crete, crete-a-crete, energies par bande,
    conditions de circulation (vitesse, acceleration, sens, courbure)."""
    sm = samples
    L = cfg["seg_len_m"]
    valid = (~sm["edge"]) & np.isfinite(sm["s"]) & (sm["run"] >= 0) & (sm["speed_kmh"] >= cfg["min_speed_kmh"])
    d = sm.loc[valid].copy()
    d["seg"] = np.floor(d["s"] / L).astype(int)
    d["ax2"] = d["ax"].astype(np.float64) ** 2
    d["ay2"] = d["ay"].astype(np.float64) ** 2
    d["az2"] = d["az"].astype(np.float64) ** 2
    d["n2"] = d["ax2"] + d["ay2"] + d["az2"]
    ecols = [c for c in d.columns if c.startswith("e_")]
    agg = dict(n=("t", "size"), t_start=("t", "min"), t_end=("t", "max"),
               s_min=("s", "min"), s_max=("s", "max"),
               sx2=("ax2", "sum"), sy2=("ay2", "sum"), sz2=("az2", "sum"), n2max=("n2", "max"),
               ax_max=("ax", "max"), ax_min=("ax", "min"), ay_max=("ay", "max"), ay_min=("ay", "min"),
               az_max=("az", "max"), az_min=("az", "min"),
               speed_kmh=("speed_kmh", "mean"), speed_min=("speed_kmh", "min"), speed_max=("speed_kmh", "max"),
               accel_ms2=("accel_ms2", "mean"), direction=("direction", "median"), temp=("temp", "mean"),
               lateral_m=("lateral_m", "median"), gps_ok_frac=("pos_ok", "mean"))
    for c in ecols:
        agg[c] = (c, "sum")
    w = d.groupby(["file_id", "run", "seg"], sort=True).agg(**agg).reset_index()
    w["coverage"] = (w["s_max"] - w["s_min"]) / L
    w = w[(w["coverage"] >= cfg["min_coverage"]) & (w["n"] >= 20)].copy()
    w["rms_x"] = np.sqrt(w["sx2"] / w["n"])
    w["rms_y"] = np.sqrt(w["sy2"] / w["n"])
    w["rms_z"] = np.sqrt(w["sz2"] / w["n"])
    w["vrms"] = np.sqrt(w["rms_x"] ** 2 + w["rms_y"] ** 2 + w["rms_z"] ** 2)
    w["apeak"] = np.sqrt(w["n2max"])
    w["crest"] = w["apeak"] / w["vrms"]
    w["p2p_x"] = w["ax_max"] - w["ax_min"]
    w["p2p_y"] = w["ay_max"] - w["ay_min"]
    w["p2p_z"] = w["az_max"] - w["az_min"]
    tot = w[ecols].sum(axis=1).replace(0, np.nan)
    for c in ecols:
        w["rms_" + c[2:]] = np.sqrt(w[c] / w["n"])
        w["frac_" + c[2:]] = w[c] / tot
    w["dt_s"] = w["n"] / FS
    w["direction"] = np.sign(w["direction"]).astype(int)
    # controle qualite : la duree de traversee doit etre coherente avec la vitesse GPS,
    # le capteur doit vibrer (sinon le train etait en fait a l'arret), et le PK doit
    # reposer majoritairement sur des points GPS valides (pas seulement de l'interpolation).
    w["v_ratio"] = (L * w["coverage"] / w["dt_s"] * 3.6) / w["speed_kmh"]
    w["qa_ok"] = (w["v_ratio"].between(0.6, 1.6) & (w["vrms"] >= cfg["stop_vib_g"])
                  & (w["gps_ok_frac"] >= 0.5))
    seg_center = (w["seg"] + 0.5) * L
    j = np.clip(np.round(seg_center).astype(int), 0, len(line) - 1)
    w["lat"] = line["lat"].to_numpy()[j]
    w["lon"] = line["lon"].to_numpy()[j]
    w["curvature"] = line["curvature"].to_numpy()[j]
    w["abs_curv"] = np.abs(w["curvature"])
    for k in ("position", "train", "car", "bogie", "motor", "file"):
        w[k] = meta.get(k)
    w["datetime_utc"] = pd.to_datetime(w["t_start"], unit="s")
    drop = ["sx2", "sy2", "sz2", "n2max", "ax_max", "ax_min", "ay_max", "ay_min", "az_max", "az_min"] + ecols
    return w.drop(columns=drop).reset_index(drop=True)


# ----------------------------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------------------------
def process_all(csv_files: list[str], cfg: dict = CFG, verbose: bool = True) -> dict:
    """Execute les etapes 2 a 7 sur tous les fichiers. Retourne un dict avec :
    samples (liste), blocks (liste), reports (DataFrame), line (DataFrame), windows (DataFrame)."""
    import time
    t0 = time.time()
    S, B, R = [], [], []
    for i, f in enumerate(csv_files):
        s, b, r = load_logger(f, i, cfg)
        s = filter_vibrations(s, cfg)
        b = block_activity(s, b)
        b = clean_speed(b, cfg)
        r["n_speed_fixed"] = b.attrs["n_speed_fixed"]
        r["n_gps_conflict"] = int(b["gps_conflict"].sum())
        r["n_kin_bad"] = int(b["kin_bad"].sum())
        S.append(s); B.append(b); R.append(r)
        if verbose:
            print(f"[{time.time() - t0:5.1f}s] lu {r['position']:16s} {r['n_samples']:>9,d} echantillons, "
                  f"{r['n_chunks']} blocs continus")
    line = build_reference_line(pd.concat(B, ignore_index=True), cfg)
    if verbose:
        print(f"[{time.time() - t0:5.1f}s] ligne de reference : {line['s'].max():.0f} m")
    for i in range(len(S)):
        b = project(B[i], line, cfg)
        R[i]["gps_lateral_bias_m"] = b.attrs["gps_lateral_bias_m"]
        B[i] = compute_chainage(b, cfg)
    offsets = fuse_chainage(B, R, cfg)
    if verbose and len(offsets):
        print(f"[{time.time() - t0:5.1f}s] consensus de PK entre capteurs : "
              + ", ".join(f"{r.capteur_i[-6:]}-{r.capteur_j[-6:]} = {r.ecart_m:+.1f} m" for r in offsets.itertuples()))
    W = []
    for i in range(len(S)):
        b = runs_from_chainage(B[i], cfg)
        R[i]["frac_on_line"] = float(b["on_line"].mean())
        R[i]["n_gps_jumps"] = int(b["gps_jump"].sum())
        R[i]["n_runs"] = int(b.loc[b["run"] >= 0, "run"].nunique())
        S[i] = attach_kinematics(S[i], b)
        w = build_windows(S[i], R[i], line, cfg)
        w["file_id"] = i
        R[i]["n_windows"] = len(w)
        R[i]["n_windows_qa_ok"] = int(w["qa_ok"].sum())
        B[i] = b
        W.append(w)
    windows = pd.concat(W, ignore_index=True)
    if verbose:
        print(f"[{time.time() - t0:5.1f}s] {len(windows):,d} fenetres de 20 m "
              f"({windows['qa_ok'].mean():.1%} valides)")
    return dict(samples=S, blocks=B, reports=pd.DataFrame(R), line=line, windows=windows,
                offsets=offsets)


# ----------------------------------------------------------------------------------------
# 8. Etude statistique (unite : troncon de 20 m x sens de circulation)
# ----------------------------------------------------------------------------------------
REGIMES = ["Fonctionnement courant", "Demarrage / acceleration", "Freinage", "Fortes vibrations",
           "Choc habituel", "Choc ponctuel", "Comportement rare"]


def robust_sigma(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return 1.4826 * float(np.median(np.abs(x - np.median(x))))


def label_trips(W: pd.DataFrame, gap_s: float = 20.0) -> pd.Series:
    """Numero de TRAJET du train (entre deux arrets) : les fenetres des differents capteurs d'une
    meme rame, dans le meme sens et au meme moment, appartiennent au meme trajet. Un arret de
    plus de `gap_s` secondes (station) ou un changement de sens commence un nouveau trajet.
    Sur un troncon donne, chaque trajet qui le traverse est un « passage » sur ce troncon.
    Pour compter les allers et retours, voir `complete_passes`."""
    order = np.argsort(W["t_start"].to_numpy(), kind="stable")
    t = W["t_start"].to_numpy()[order]
    d = W["direction"].to_numpy()[order]
    tr = W["train"].fillna(-1).to_numpy()[order]
    new = np.r_[True, (np.diff(t) > gap_s) | (d[1:] != d[:-1]) | (tr[1:] != tr[:-1])]
    trip = np.empty(len(W), int)
    trip[order] = np.cumsum(new) - 1
    return pd.Series(trip, index=W.index)


def complete_passes(W: pd.DataFrame, min_windows: int = 5) -> pd.Series:
    """Numero de passage complet (un aller ou un retour) : les trajets successifs de meme sens,
    separes seulement par des arrets en station, forment un meme passage ; le numero change quand
    la rame repart dans l'autre sens. Un « trajet » de moins de `min_windows` fenetres ne peut pas
    inverser le sens : c'est un artefact (ex. une fenetre isolee dont le sens est mal estime au
    depart d'une station), rattache au passage en cours. Sert au test « passages jamais vus » et
    au test de fidelite (passages pairs / impairs)."""
    tr = W.groupby("trip").agg(t=("t_start", "min"), d=("direction", "first"),
                               n=("t_start", "size")).sort_values("t")
    d = tr["d"].where(tr["n"] >= min_windows).ffill().bfill()
    tr["pass_id"] = (d != d.shift()).cumsum() - 1
    return W["trip"].map(tr["pass_id"]).astype(int)


def shock_thresholds(W: pd.DataFrame, k: float = 4.0, crest_thr: float = 4.0) -> dict:
    """Seuils de choc. Un choc doit etre a la fois FORT et IMPULSIF :
    - fort : a_peak >= mediane + k ecarts-types robustes (MAD) de a_peak sur toute la ligne
      (k = 4 : valeur atteinte par moins de 1 % des fenetres) ;
    - impulsif : facteur de crete a_peak / Vrms >= 4. Pour une vibration stationnaire, la
      crete reste vers 2,5-3 fois le RMS (mediane observee ~2,4) ; au-dela de 4, le pic n'est
      plus explique par le niveau vibratoire de la fenetre : c'est un impact (joint, appareil
      de voie, defaut de rail), et non une vibration forte mais reguliere.
    La distinction choc habituel / ponctuel se fait ensuite par la recurrence entre passages."""
    a = W["apeak"].to_numpy()
    thr = float(np.median(a) + k * robust_sigma(a))
    return dict(apeak_thr=thr, crest_thr=float(crest_thr), k=k,
                apeak_median=float(np.median(a)), apeak_quantile_of_thr=float((a < thr).mean()),
                crest_median=float(np.median(W["crest"])))


def add_window_flags(W: pd.DataFrame, thr: dict, rare_frac: float = 0.01, seed: int = 0) -> pd.DataFrame:
    """Ajoute aux fenetres : trajet et passage complet du train, chocs, impulsivite,
    comportements rares."""
    from sklearn.ensemble import IsolationForest
    W = W.copy()
    W["trip"] = label_trips(W)
    W["pass_id"] = complete_passes(W)
    W["impulsive"] = W["crest"] >= thr["crest_thr"]
    W["shock"] = (W["apeak"] >= thr["apeak_thr"]) & W["impulsive"]
    f = np.c_[np.log(W["vrms"]), np.log(W["crest"]), W[[c for c in W.columns if c.startswith("frac_")]].fillna(0),
              W["speed_kmh"], W["accel_ms2"]]
    iso = IsolationForest(contamination=rare_frac, random_state=seed, n_estimators=300).fit(f)
    W["rare"] = iso.predict(f) == -1
    W["rare_score"] = -iso.score_samples(f)
    return W


# Signaux ajoutes au niveau vibratoire du score (section 14) : Vrms du 2e accelerometre et RMS du
# gyrometre. Les trois capteurs classent mieux les troncons avec eux qu'avec le seul Vrms acc1.
SCORE_LEVEL_EXTRA = ("vrms_acc2", "gyro_rms")


def criticality_score(t: pd.DataFrame, extra: bool = True) -> pd.Series:
    """Score de criticite statistique (0 = calme, 1 = le pire), moyenne de trois rangs centiles :
      - niveau vibratoire : rang du Vrms acc1 median, moyenne avec les rangs du Vrms acc2 et du RMS
        gyrometre medians quand ils sont disponibles (extra=True) ;
      - chocs : rang du P90 de a_peak ;
      - dommage : rang de Drel par passage.
    Avec extra=False, c'est le score d'origine (v1)."""
    r = lambda c: t[c].rank(pct=True)
    cols = ["vrms_med"] + ([f"{c}_med" for c in SCORE_LEVEL_EXTRA if f"{c}_med" in t] if extra else [])
    level = pd.concat([r(c) for c in cols], axis=1).mean(axis=1)
    return (level.rank(pct=True) + r("apeak_p90") + r("drel_pass")) / 3


def _criticite(score: pd.Series, habit: pd.Series) -> np.ndarray:
    q = score.rank(pct=True)
    return np.select([habit | (q >= 0.95), q >= 0.85, q >= 0.60], ["Critique", "Elevee", "Moderee"], "Faible")


def segment_statistics(W: pd.DataFrame, thr: dict, cfg: dict = CFG) -> pd.DataFrame:
    """Indicateurs par troncon de 20 m et par sens :
    Vrms (mediane, P90), a_peak (mediane, P90, max), facteur de crete, taux de chocs,
    repetabilite R entre passages, indice relatif de dommage Drel, score de criticite."""
    L = cfg["seg_len_m"]
    W = W.copy()
    # Vrms du passage = mediane sur les capteurs presents (un passage = une traversee du train)
    per_trip = W.groupby(["seg", "direction", "trip"]).agg(
        vrms=("vrms", "median"), shock=("shock", "max"), n_sensors_shock=("shock", "sum"),
        speed=("speed_kmh", "median"))
    g_trip = per_trip.groupby(level=["seg", "direction"])
    rep = pd.DataFrame({
        "n_trips": g_trip.size(),
        "vrms_trip_mean": g_trip["vrms"].mean(),
        "vrms_trip_std": g_trip["vrms"].std(ddof=1),
        "shock_trip_rate": g_trip["shock"].mean(),
        "shock_confirmed_trips": g_trip["n_sensors_shock"].apply(lambda x: int((x >= 2).sum())),
    })
    rep["cv"] = rep["vrms_trip_std"] / rep["vrms_trip_mean"]
    # Repetabilite : 1 si la sollicitation est identique a chaque passage, -> 0 si elle varie
    rep["R"] = 1.0 / (1.0 + rep["cv"])
    rep.loc[rep["n_trips"] < 3, "R"] = np.nan
    R_fill = float(rep["R"].median())
    rep["R_low_conf"] = rep["R"].isna()
    rep["R"] = rep["R"].fillna(R_fill)

    W = W.join(rep["R"], on=["seg", "direction"])
    # Drel_j = R_j * (a_RMS,j / g)^2 * dt_j ; les a_RMS sont deja en g
    W["drel"] = W["R"] * W["vrms"] ** 2 * W["dt_s"]

    g = W.groupby(["seg", "direction"])
    st = pd.DataFrame({
        "n_windows": g.size(),
        "n_sensors": g["position"].nunique(),
        "speed_med": g["speed_kmh"].median(),
        "accel_med": g["accel_ms2"].median(),
        "vrms_med": g["vrms"].median(),
        "vrms_p90": g["vrms"].quantile(0.9),
        "apeak_med": g["apeak"].median(),
        "apeak_p90": g["apeak"].quantile(0.9),
        "apeak_max": g["apeak"].max(),
        "crest_med": g["crest"].median(),
        "crest_max": g["crest"].max(),
        "shock_rate": g["shock"].mean(),
        "n_shocks": g["shock"].sum(),
        "impulsive_rate": g["impulsive"].mean(),
        "rare_rate": g["rare"].mean(),
        "drel_cum": g["drel"].sum() / g["position"].nunique(),   # cumul de la campagne, par moteur
        "drel_pass": g["drel"].mean(),                            # par passage et par moteur
        "rms_x_med": g["rms_x"].median(), "rms_y_med": g["rms_y"].median(), "rms_z_med": g["rms_z"].median(),
        "lat": g["lat"].first(), "lon": g["lon"].first(), "abs_curv": g["abs_curv"].first(),
    }).join(rep)
    for c in [c for c in W.columns if c.startswith("rms_") and c[4:5].isdigit()]:
        st[c + "_med"] = g[c].median()
    for c in SCORE_LEVEL_EXTRA:
        if c in W.columns:
            st[c + "_med"] = g[c].median()
    st = st.reset_index()
    st["pk_start"] = st["seg"] * L
    st["pk_end"] = (st["seg"] + 1) * L

    # zones de choc (troncons voisins regroupes : le bruit GPS de +-5 m peut repartir un meme
    # defaut sur deux troncons) et recurrence par zone
    zones = shock_zones(W)
    st["zone_choc"] = -1
    st["zone_type"] = ""
    for _, z in zones.iterrows():
        m = st["seg"].between(z["seg_min"], z["seg_max"])
        st.loc[m, "zone_choc"] = int(z["zone"])
        st.loc[m, "zone_type"] = z["type"]

    # classes de sollicitation
    p90 = st["vrms_med"].quantile(0.9)
    habit = st["zone_type"].eq("Choc habituel")
    ponct = st["zone_type"].eq("Choc ponctuel") & (st["n_shocks"] > 0)
    st["classe"] = np.select(
        [habit, ponct, (st["vrms_med"] >= p90) & (st["R"] >= R_fill), st["vrms_med"] >= p90],
        ["Choc habituel", "Choc ponctuel", "Vibration forte recurrente", "Vibration forte"],
        "Normal")
    # score de criticite statistique : moyenne des rangs centiles (0 = calme, 1 = le pire).
    # v2 (par defaut) : niveau vibratoire = acc1 + acc2 + gyrometre si disponibles ; v1 conserve.
    st["score_stat_v1"] = criticality_score(st, extra=False)
    st["score_stat"] = criticality_score(st)
    st["criticite_v1"] = _criticite(st["score_stat_v1"], habit)
    st["criticite"] = _criticite(st["score_stat"], habit)
    st.attrs["vrms_p90"] = float(p90)
    st.attrs["R_median"] = R_fill
    st.attrs["zones"] = zones
    return st, W


def shock_zones(W: pd.DataFrame, max_gap_seg: int = 2) -> pd.DataFrame:
    """Regroupe les troncons ou au moins un choc a ete detecte en zones (ecart <= 2 troncons)
    et mesure la recurrence : part des passages du train traversant la zone qui y subissent
    un choc. >= 50 % (et >= 2 passages) -> choc habituel ; sinon -> choc ponctuel.
    Les passages sont des passages complets (`pass_id`) quand ils sont connus : une rame qui
    s'arrete dans la zone puis repart dans le meme sens ne compte qu'une fois.
    Un choc vu par >= 2 capteurs lors du meme passage est 'confirme' (les deux bogies
    frappent le meme defaut : origine voie quasi certaine)."""
    segs = np.sort(W.loc[W["shock"], "seg"].unique())
    if len(segs) == 0:
        return pd.DataFrame(columns=["zone", "seg_min", "seg_max", "pk_min", "pk_max", "n_trips",
                                     "n_trips_shock", "recurrence", "n_trips_confirmed", "sensors",
                                     "apeak_max", "crest_max", "speed_med", "type"])
    zid = np.r_[0, np.cumsum(np.diff(segs) > max_gap_seg)]
    rows = []
    L = CFG["seg_len_m"]
    for z in np.unique(zid):
        s0, s1 = segs[zid == z].min(), segs[zid == z].max()
        wz = W[W["seg"].between(s0, s1)]
        key = "pass_id" if "pass_id" in wz else "trip"
        trips = wz[key].nunique()
        sh = wz[wz["shock"]]
        per_trip = sh.groupby(key)["position"].nunique()
        rec = per_trip.size / trips if trips else np.nan
        rows.append(dict(zone=int(z), seg_min=int(s0), seg_max=int(s1), pk_min=s0 * L, pk_max=(s1 + 1) * L,
                         n_trips=int(trips), n_trips_shock=int(per_trip.size), recurrence=rec,
                         n_trips_confirmed=int((per_trip >= 2).sum()),
                         sensors=", ".join(sorted(sh["position"].unique())),
                         directions=", ".join(str(d) for d in sorted(sh["direction"].unique())),
                         apeak_max=float(sh["apeak"].max()), crest_max=float(sh["crest"].max()),
                         speed_med=float(sh["speed_kmh"].median()),
                         lat=float(sh["lat"].median()), lon=float(sh["lon"].median())))
    zones = pd.DataFrame(rows)
    zones["type"] = np.where((zones["recurrence"] >= 0.5) & (zones["n_trips"] >= 2),
                             "Choc habituel", "Choc ponctuel")
    return zones


def label_regimes(W: pd.DataFrame, st: pd.DataFrame, accel_thr: float = 0.25) -> pd.Series:
    """Regime de fonctionnement de chaque fenetre (par ordre de priorite) : choc habituel
    (choc dans une zone recurrente), choc ponctuel, comportement rare (foret d'isolement),
    fortes vibrations (Vrms > P90), demarrage / acceleration, freinage, fonctionnement courant."""
    rec = st.set_index(["seg", "direction"])["classe"].eq("Choc habituel")
    is_rec = rec.reindex(pd.MultiIndex.from_arrays([W["seg"], W["direction"]])).fillna(False).to_numpy(bool)
    p90 = W["vrms"].quantile(0.9)
    reg = np.select(
        [W["shock"] & is_rec, W["shock"], W["rare"], W["vrms"] >= p90,
         W["accel_ms2"] > accel_thr, W["accel_ms2"] < -accel_thr],
        ["Choc habituel", "Choc ponctuel", "Comportement rare", "Fortes vibrations",
         "Demarrage / acceleration", "Freinage"], "Fonctionnement courant")
    return pd.Series(reg, index=W.index)


def same_place_speed_effect(W: pd.DataFrame, lo=(55, 70), hi=(74, 90), min_n: int = 2) -> pd.DataFrame:
    """Effet de la vitesse a lieu egal : sur les troncons parcourus tantot lentement, tantot
    vite (zones d'acceleration / de freinage), rapport des Vrms medians (hors chocs)."""
    W = W[~W["shock"]]
    rows = []
    for (sg, dr), g in W.groupby(["seg", "direction"]):
        a = g[g["speed_kmh"].between(*lo)]
        b = g[g["speed_kmh"].between(*hi)]
        if len(a) >= min_n and len(b) >= min_n:
            r = dict(seg=sg, direction=dr, n_lent=len(a), n_rapide=len(b), v_lent=a["speed_kmh"].median(),
                     v_rapide=b["speed_kmh"].median(), rapport_vrms=b["vrms"].median() / a["vrms"].median())
            for c in [c for c in W.columns if c.startswith("rms_") and c[4:5].isdigit()]:
                r["rapport_" + c[4:]] = b[c].median() / a[c].median()
            rows.append(r)
    return pd.DataFrame(rows)


def detect_stops(blocks_list: list[pd.DataFrame], min_s: float = 15.0, look_s: float = 15.0) -> pd.DataFrame:
    """Arrets du train sur la ligne (stations, terminus), detectes par l'accelerometre
    (activite < seuil pendant >= 15 s). Le GPS derive souvent a l'arret : le PK retenu est le
    dernier PK valide connu, tous capteurs de la rame confondus, dans les 15 s qui precedent
    l'arret (a defaut, le premier PK valide dans les 15 s qui suivent le depart)."""
    pts = [(b["t"].to_numpy()[np.isfinite(b["s"].to_numpy())], b["s"].to_numpy()[np.isfinite(b["s"].to_numpy())])
           for b in blocks_list]
    T = np.concatenate([p[0] for p in pts]) if pts else np.array([])
    Sv = np.concatenate([p[1] for p in pts]) if pts else np.array([])
    o = np.argsort(T)
    T, Sv = T[o], Sv[o]
    events = []
    for b in blocks_list:
        st = np.array(b["vib_stop"], bool)
        t = b["t"].to_numpy()
        if st.sum() == 0:
            continue
        e = np.flatnonzero(np.diff(np.r_[0, st.astype(int), 0]))
        for i0, i1 in zip(e[::2], e[1::2]):
            if t[i1 - 1] - t[i0] >= min_s:
                events.append((t[i0], t[i1 - 1]))
    rows = []
    events.sort()
    last_end = -np.inf
    for t0, t1 in events:
        if t0 < last_end:          # meme arret vu par un autre capteur
            continue
        last_end = t1
        m = (T >= t0 - look_s) & (T <= t0)
        if m.any():
            pk = Sv[m][-1]
        else:
            m = (T >= t1) & (T <= t1 + look_s)
            if not m.any():
                continue
            pk = Sv[m][0]
        rows.append((float(pk), float(t1 - t0)))
    if not rows:
        return pd.DataFrame(columns=["pk", "n_stops", "dwell_med_s"])
    d = pd.DataFrame(rows, columns=["pk", "dur"]).sort_values("pk")
    cl = np.cumsum(np.r_[True, np.diff(d["pk"].to_numpy()) > 100])
    out = d.groupby(cl).agg(pk=("pk", "median"), n_stops=("pk", "size"), dwell_med_s=("dur", "median"))
    return out.reset_index(drop=True)


# ----------------------------------------------------------------------------------------
# 9. Jumeau numerique : Vrms nominal attendu selon les conditions de circulation
# ----------------------------------------------------------------------------------------
def make_features(W: pd.DataFrame, cat_levels: dict | None = None, with_curvature: bool = False):
    """Variables explicatives = conditions de circulation + position du capteur.
    Volontairement, AUCUN identifiant de troncon ni coordonnee : le modele doit decrire le
    fonctionnement normal du metro, pas memoriser les defauts de la voie (sinon l'ecart
    mesure / predit ne revelerait plus les anomalies d'infrastructure).
    La courbure estimee par GPS est exclue par defaut : sur cette ligne presque droite (rayon
    median de plusieurs km) elle mesure surtout le bruit GPS, propre a chaque endroit, et sert
    d'empreinte de position (fuite verifiee dans le notebook). `with_curvature=True` la remet
    pour cette verification."""
    X = pd.DataFrame(index=W.index)
    X["vitesse_kmh"] = W["speed_kmh"].astype(float)
    X["acceleration_ms2"] = W["accel_ms2"].astype(float)
    X["abs_acceleration"] = W["accel_ms2"].abs().astype(float)
    if with_curvature:
        X["courbure_1_km"] = (W["abs_curv"] * 1000).astype(float)
    X["sens_est"] = (W["direction"] > 0).astype(int)
    if cat_levels is None:
        cat_levels = {c: sorted(W[c].dropna().astype(str).unique()) for c in ("train", "car", "bogie", "motor")}
    for c, lv in cat_levels.items():
        for v in lv[1:]:
            X[f"{c}_{v}"] = (W[c].astype(str) == v).astype(int)
    return X, cat_levels


def _logspeed(X):
    """log de la vitesse (1re colonne) pour le modele de reference en loi puissance."""
    X = np.asarray(X, float).copy()
    X[:, 0] = np.log(np.clip(X[:, 0], 1, None))
    return X


def model_zoo(seed: int = 0) -> dict:
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, SplineTransformer, StandardScaler
    from sklearn.compose import ColumnTransformer

    return {
        "Reference : loi puissance de la vitesse": make_pipeline(FunctionTransformer(_logspeed), LinearRegression()),
        "Regression lineaire (splines)": make_pipeline(
            ColumnTransformer([("spl", SplineTransformer(n_knots=8, degree=3), [0, 1])], remainder="passthrough"),
            StandardScaler(), Ridge(alpha=1.0)),
        "Random Forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=10, max_features=0.7,
                                               n_jobs=-1, random_state=seed),
        "Gradient Boosting (HGB)": HistGradientBoostingRegressor(
            max_iter=500, learning_rate=0.04, max_leaf_nodes=15, min_samples_leaf=40,
            l2_regularization=1.0, random_state=seed),
        # perte absolue sur log(Vrms) : predit la MEDIANE du niveau nominal. Les chocs et les
        # defauts presents dans les donnees d'apprentissage tirent beaucoup moins la prediction
        # qu'avec les moindres carres, et la mediane est le predicteur qui minimise la MAE.
        "Gradient Boosting robuste (mediane)": HistGradientBoostingRegressor(
            loss="absolute_error", max_iter=400, learning_rate=0.04, max_leaf_nodes=8,
            min_samples_leaf=60, random_state=seed),
    }


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    err = y_pred - y_true
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    return dict(MAE=float(np.mean(np.abs(err))), RMSE=float(np.sqrt(np.mean(err ** 2))),
                R2=1 - ss_res / ss_tot if ss_tot > 0 else np.nan, n=len(y_true))


class LogTargetModel:
    """Apprend log(Vrms) puis repasse en g.
    - modeles des moindres carres (moyenne du log) : correction de biais de Duan (smearing),
      pour predire la moyenne de Vrms ;
    - modele robuste (perte absolue, mediane du log) : pas de correction, car exp(mediane du log)
      est deja la mediane de Vrms (le passage au log conserve les quantiles)."""

    def __init__(self, est, smear: bool | None = None):
        from sklearn.base import clone
        self.est = clone(est)
        self.smear_on = (getattr(est, "loss", None) != "absolute_error") if smear is None else bool(smear)

    def fit(self, X, y):
        ly = np.log(np.asarray(y, float))
        self.est.fit(np.asarray(X, float), ly)
        res = ly - self.est.predict(np.asarray(X, float))
        self.smear = float(np.mean(np.exp(res))) if self.smear_on else 1.0
        return self

    def predict_log(self, X):
        return self.est.predict(np.asarray(X, float))

    def predict(self, X):
        return np.exp(self.predict_log(X)) * self.smear


def save_models(out_dir: str, zoo: dict, X: pd.DataFrame, y, cat_levels: dict, best: str, twin: dict) -> list:
    """Livrable « modeles entraines » : le jumeau retenu (twin, deja entraine) et chaque modele compare,
    reentraine sur toutes les fenetres, dans out_dir/comparaison/. Retourne [(fichier, taille en Mo)]."""
    import re
    import unicodedata
    import joblib
    os.makedirs(os.path.join(out_dir, "comparaison"), exist_ok=True)
    path = os.path.join(out_dir, "jumeau_numerique.joblib")
    joblib.dump(twin, path, compress=3)
    saved = [path]
    Xn = X.to_numpy(float)
    for name, est in zoo.items():
        if name == best:
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("_")
        path = os.path.join(out_dir, "comparaison", slug + ".joblib")
        joblib.dump(dict(model=LogTargetModel(est).fit(Xn, y), features=list(X.columns), cat_levels=cat_levels, modele=name,
                         entraine_sur="toutes les fenetres de 20 m de la campagne"), path, compress=9)
        saved.append(path)
    return [(os.path.relpath(f, out_dir), round(os.path.getsize(f) / 1e6, 1)) for f in saved]


def spatial_blocks(W: pd.DataFrame, n_blocks: int, s_min: float | None = None, s_max: float | None = None) -> np.ndarray:
    """Decoupe la ligne en n_blocks portions contigues de meme longueur (groupes de validation)."""
    s = (W["seg"].to_numpy() + 0.5) * CFG["seg_len_m"]
    lo = s.min() if s_min is None else s_min
    hi = s.max() + 1 if s_max is None else s_max
    return np.clip(((s - lo) / (hi - lo) * n_blocks).astype(int), 0, n_blocks - 1)


def cross_validate(est, X, y, groups) -> tuple[pd.DataFrame, np.ndarray]:
    """Validation croisee par groupes (portions de ligne) ; retourne metriques par pli et
    predictions hors echantillon."""
    oof = np.full(len(y), np.nan)
    rows = []
    for gval in np.unique(groups):
        te = groups == gval
        m = LogTargetModel(est).fit(X[~te], y[~te])
        oof[te] = m.predict(X[te])
        rows.append(dict(pli=int(gval), **metrics(y[te], oof[te])))
    return pd.DataFrame(rows), oof


def anomaly_scores(W: pd.DataFrame, pred: np.ndarray) -> pd.DataFrame:
    """Ecart mesure / attendu : r = log(Vrms mesure / Vrms attendu), standardise de facon
    robuste (z). z = 3 signifie un niveau vibratoire anormalement eleve compte tenu de la
    vitesse, de l'acceleration, du sens et du capteur."""
    W = W.copy()
    W["vrms_pred"] = pred
    W["resid_log"] = np.log(W["vrms"] / W["vrms_pred"])
    med = np.median(W["resid_log"])
    sig = robust_sigma(W["resid_log"])
    W["z"] = (W["resid_log"] - med) / sig
    W.attrs["resid_sigma"] = sig
    return W


def segment_anomalies(W: pd.DataFrame) -> pd.DataFrame:
    g = W.groupby(["seg", "direction"])
    a = pd.DataFrame({
        "vrms_pred_med": g["vrms_pred"].median(),
        "z_med": g["z"].median(),
        "z_max": g["z"].max(),
        "z_frac_gt2": g["z"].apply(lambda x: float((x > 2).mean())),
        "n_ai": g.size(),
    }).reset_index()
    a["classe_ia"] = np.select([a["z_med"] >= 3, a["z_med"] >= 2, a["z_med"] >= 1, a["z_med"] <= -2],
                               ["Anomalie forte", "Anomalie", "A surveiller", "Sous le nominal"], "Nominal")
    return a


def test_retest(W: pd.DataFrame, indicators: dict, k: int = 20) -> pd.DataFrame:
    """Fidelite test-retest des indicateurs par troncon : la nuit est coupee en deux moities
    (passages complets de rang pair / impair, dans chaque sens), chaque moitie donne son propre
    classement des troncons x sens (mediane de l'indicateur), et on regarde si les deux moities
    racontent la meme chose. rho = correlation de rang de Spearman entre les deux classements ;
    topk_commun = nombre de troncons presents dans les k plus critiques des deux moities.
    Seuls les troncons vus dans les deux moities sont compares."""
    from scipy.stats import spearmanr
    pdir = W.groupby("pass_id")["direction"].agg(lambda s: s.mode().iloc[0]).sort_index()
    half = pdir.groupby(pdir).cumcount() % 2          # rang du passage dans son sens : pair / impair
    W = W[W["direction"].to_numpy() == W["pass_id"].map(pdir).to_numpy()].copy()   # ecarte les artefacts de sens
    W["moitie"] = W["pass_id"].map(half)
    rows = []
    for name, col in indicators.items():
        m = W.groupby(["seg", "direction", "moitie"])[col].median().unstack("moitie").dropna()
        rows.append({"indicateur": name, "troncons_x_sens": len(m),
                     "rho_test_retest": float(spearmanr(m[0], m[1]).statistic),
                     f"top{k}_commun": len(set(m[0].nlargest(k).index) & set(m[1].nlargest(k).index))})
    out = pd.DataFrame(rows).set_index("indicateur")
    v = W.groupby(["seg", "direction", "moitie"])["speed_kmh"].median().unstack("moitie").dropna()
    out.attrs["ecart_vitesse_med_kmh"] = float((v[0] - v[1]).abs().median())   # meme endroit, deux moities
    return out


def alarm_rates(z: np.ndarray, normal: np.ndarray, shock: np.ndarray, groups: pd.Series | None = None,
                thresholds=(2.0, 2.5, 3.0)) -> pd.DataFrame:
    """Calibration du score z : part des fenetres NORMALES (hors zones de choc et hors chocs)
    qui depassent chaque seuil = taux de fausse alerte par fenetre ; part des fenetres de choc
    qui le depassent = taux de detection des chocs. `groups` (ex. classes de vitesse) detaille
    le taux de fausse alerte par groupe."""
    z = np.asarray(z, float)
    rows = []
    for t in thresholds:
        r = {"seuil": f"z >= {t:g}", "fausses alertes (fenêtres normales)": float((z[normal] >= t).mean()),
             "chocs détectés": float((z[shock] >= t).mean()) if shock.any() else np.nan}
        if groups is not None:
            g = np.asarray(groups)
            for gv in pd.unique(g[normal]):
                m = normal & (g == gv)
                r[f"fausses alertes {gv}"] = float((z[m] >= t).mean())
        rows.append(r)
    return pd.DataFrame(rows).set_index("seuil")


def compare_methods(st: pd.DataFrame, stat_q: float = 0.85, z_hi: float = 2.0, z_lo: float = 1.0) -> pd.DataFrame:
    """Croise criticite statistique et anomalie IA au niveau du troncon de 20 m."""
    st = st.copy()
    hi_stat = st["score_stat"].rank(pct=True) >= stat_q
    st["comparaison"] = np.select(
        [hi_stat & (st["z_med"] >= z_hi), hi_stat & (st["z_med"] < z_lo), ~hi_stat & (st["z_med"] >= z_hi)],
        ["Point chaud confirme (stat + IA)", "Explique par l'exploitation (stat seule)",
         "Anomalie masquee (IA seule)"], "Accord : normal")
    return st


# ----------------------------------------------------------------------------------------
# 10. Carte interactive (Folium)
# ----------------------------------------------------------------------------------------
_CAT_COLORS = {
    "criticite": {"Faible": "#2e7d32", "Moderee": "#f9a825", "Elevee": "#ef6c00", "Critique": "#c62828"},
    "comparaison": {"Accord : normal": "#9e9e9e", "Point chaud confirme (stat + IA)": "#c62828",
                    "Explique par l'exploitation (stat seule)": "#1e88e5",
                    "Anomalie masquee (IA seule)": "#8e24aa"},
}
_LABELS_FR = {"Faible": "Faible", "Moderee": "Modérée", "Elevee": "Élevée", "Critique": "Critique",
              "Choc habituel": "Choc habituel", "Choc ponctuel": "Choc ponctuel", "Normal": "Normal",
              "Vibration forte": "Vibration forte", "Vibration forte recurrente": "Vibration forte récurrente",
              "Accord : normal": "Accord : normal", "Point chaud confirme (stat + IA)": "Point chaud confirmé (stat + IA)",
              "Explique par l'exploitation (stat seule)": "Expliqué par l'exploitation (stat seule)",
              "Anomalie masquee (IA seule)": "Anomalie masquée (IA seule)", "Nominal": "Nominal",
              "A surveiller": "À surveiller", "Anomalie": "Anomalie", "Anomalie forte": "Anomalie forte",
              "Sous le nominal": "Sous le nominal"}


def _fr(x):
    return _LABELS_FR.get(x, x)


def segment_geometry(line: pd.DataFrame, seg: int, direction: int, offset_m: float = 4.0, step: int = 4):
    L = CFG["seg_len_m"]
    i0 = int(seg * L)
    i1 = min(int((seg + 1) * L), len(line) - 1)
    if i0 >= len(line) - 1:
        return None
    idx = np.r_[np.arange(i0, i1, step), i1]
    x = line["x"].to_numpy()[idx]
    y = line["y"].to_numpy()[idx]
    nx, ny = -line["ty"].to_numpy()[idx], line["tx"].to_numpy()[idx]   # normale a gauche (vers le nord)
    off = -offset_m if direction > 0 else offset_m   # sens est trace au sud, sens ouest au nord
    lat, lon = to_latlon(x + off * nx, y + off * ny)
    return list(zip(lat.tolist(), lon.tolist()))


def _props(r) -> dict:
    """Proprietes affichees au survol (chaines deja formatees, en francais)."""
    f = lambda v, fmt: (fmt.format(v) if (v is not None and np.isfinite(v)) else "–")
    return {
        "Tronçon": f"PK {r['pk_start']:.0f} – {r['pk_end']:.0f} m",
        "Sens": "vers l'est" if r["direction"] > 0 else "vers l'ouest",
        "Passages / capteurs": f"{int(r['n_trips'])} / {int(r['n_sensors'])}",
        "Vitesse médiane": f"{r['speed_med']:.0f} km/h",
        "Vrms médian (P90)": f"{r['vrms_med']:.3f} g ({r['vrms_p90']:.3f})",
        "Vrms attendu (jumeau)": f(r.get("vrms_pred_med", np.nan), "{:.3f} g"),
        "Écart au nominal z": f(r.get("z_med", np.nan), "{:+.1f} σ"),
        "a_peak P90 / max": f"{r['apeak_p90']:.2f} / {r['apeak_max']:.2f} g",
        "Facteur de crête max": f"{r['crest_max']:.1f}",
        "Répétabilité R": f"{r['R']:.2f}" + (" (peu de passages)" if r.get("R_low_conf", False) else ""),
        "Drel par passage": f"{r['drel_pass']:.3f}",
        "Classe statistique": _fr(r["classe"]),
        "Criticité": _fr(r["criticite"]),
        "Avis du jumeau": _fr(r.get("classe_ia", "–")),
        "Statistique vs IA": _fr(r.get("comparaison", "–")),
    }


def build_map(st: pd.DataFrame, line: pd.DataFrame, zones: pd.DataFrame, stops: pd.DataFrame,
              thr: dict, out_html: str, title: str = "Métro de Pau – sollicitations vibratoires des moteurs",
              agents: dict | None = None, frames: pd.DataFrame | None = None):
    """Carte interactive : 5 couches de troncons (Vrms, anomalie IA, criticite, Drel,
    comparaison), zones de choc, arrets detectes, reperes PK. Infobulle detaillee au survol."""
    import folium
    from branca.colormap import LinearColormap
    from folium.plugins import Fullscreen

    center = [float(line["lat"].median()), float(line["lon"].median())]
    m = folium.Map(location=center, zoom_start=14, tiles=None, control_scale=True)
    # bibliotheques servies par jsDelivr (meme CDN que Leaflet)
    m.default_js = [(k, u.replace("https://code.jquery.com/jquery-3.7.1.min.js",
                                  "https://cdn.jsdelivr.net/npm/jquery@3.7.1/dist/jquery.min.js"))
                    for k, u in m.default_js]
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Esri, HERE, Garmin, OpenStreetMap contributors", name="Fond clair (Esri)", max_zoom=19,
        show=True).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri, Maxar, Earthstar Geographics", name="Satellite (Esri)", max_zoom=19, show=False).add_to(m)

    folium.PolyLine([[round(a, 6), round(b, 6)] for a, b in zip(line["lat"][::10], line["lon"][::10])],
                    color="#333", weight=1, opacity=0.6,
                    tooltip="Ligne de référence (PK 0 à l'ouest)").add_to(m)

    v_lo, v_hi = float(st["vrms_med"].quantile(0.02)), float(st["vrms_med"].quantile(0.99))
    cm_v = LinearColormap(["#ffffcc", "#fed976", "#fd8d3c", "#e31a1c", "#800026"], vmin=v_lo, vmax=v_hi,
                          caption="① Vrms médian par tronçon de 20 m (g)")
    cm_z = LinearColormap(["#2166ac", "#92c5de", "#f7f7f7", "#f4a582", "#d6604d", "#67001f"],
                          index=[-3, -1.5, 0, 1.5, 3, 6], vmin=-3, vmax=6,
                          caption="② Écart au nominal z (σ robustes) – jumeau numérique")
    d_hi = float(st["drel_pass"].quantile(0.99))
    cm_d = LinearColormap(["#f2f0f7", "#9e9ac8", "#54278f"], vmin=0, vmax=d_hi,
                          caption="④ Indice relatif de dommage Drel par passage")

    feats = []
    for _, r in st.iterrows():
        geo = segment_geometry(line, int(r["seg"]), int(r["direction"]))
        if geo is None:
            continue
        z = r.get("z_med", np.nan)
        colors = {
            "vrms": cm_v(float(np.clip(r["vrms_med"], v_lo, v_hi))),
            "z": cm_z(float(np.clip(z, -3, 6))) if np.isfinite(z) else "#cccccc",
            "crit": _CAT_COLORS["criticite"].get(r["criticite"], "#999999"),
            "drel": cm_d(float(np.clip(r["drel_pass"], 0, d_hi))),
            "cmp": _CAT_COLORS["comparaison"].get(r.get("comparaison", ""), "#999999"),
        }
        feats.append((geo, _props(r), colors))
    fields = list(feats[0][1].keys()) if feats else []

    names = {"vrms": "① Vrms médian (statistique)", "z": "② Anomalie jumeau numérique (z)",
             "crit": "③ Criticité statistique", "drel": "④ Indice Drel", "cmp": "⑤ Comparaison statistique / IA"}
    for key, name in names.items():
        fc = {"type": "FeatureCollection", "features": [
            {"type": "Feature",
             "geometry": {"type": "LineString", "coordinates": [[round(lo, 6), round(la, 6)] for la, lo in geo]},
             "properties": dict(props, _c=colors[key])} for geo, props, colors in feats]}
        folium.GeoJson(
            fc, name=name, show=(key == "vrms"),
            style_function=lambda ft: {"color": ft["properties"]["_c"], "weight": 6, "opacity": 0.95},
            highlight_function=lambda ft: {"weight": 11, "opacity": 1},
            tooltip=folium.GeoJsonTooltip(fields=fields, sticky=True,
                                          style="font-size:12px;background:#fff;"),
        ).add_to(m)

    fz = folium.FeatureGroup(name="⑥ Zones de choc", show=True)
    for _, z in zones.iterrows():
        col = "#b71c1c" if z["type"] == "Choc habituel" else "#ff8f00"
        html = (f"<b>{z['type']}</b><br>PK {z['pk_min']:.0f} – {z['pk_max']:.0f} m<br>"
                f"Passages avec choc : {int(z['n_trips_shock'])} / {int(z['n_trips'])} "
                f"({z['recurrence']:.0%})<br>Confirmés par ≥ 2 capteurs : {int(z['n_trips_confirmed'])}<br>"
                f"a_peak max : {z['apeak_max']:.2f} g – facteur de crête max : {z['crest_max']:.1f}<br>"
                f"Vitesse typique : {z['speed_med']:.0f} km/h<br>Capteurs : {z['sensors']}")
        folium.CircleMarker([z["lat"], z["lon"]], radius=6 + 4 * min(z["apeak_max"], 3), color=col, weight=2,
                            fill=True, fill_color=col, fill_opacity=0.35,
                            tooltip=folium.Tooltip(html, sticky=True)).add_to(fz)
    fz.add_to(m)

    fs = folium.FeatureGroup(name="Arrêts détectés (accéléromètre)", show=True)
    for _, s in stops.iterrows():
        j = int(np.clip(round(s["pk"]), 0, len(line) - 1))
        folium.CircleMarker([line["lat"].iloc[j], line["lon"].iloc[j]], radius=5, color="#000", weight=2,
                            fill=True, fill_color="#fff", fill_opacity=1,
                            tooltip=f"Arrêt détecté – PK {s['pk']:.0f} m ({int(s['n_stops'])} arrêts, "
                                    f"durée médiane {s['dwell_med_s']:.0f} s)").add_to(fs)
    fs.add_to(m)

    fpk = folium.FeatureGroup(name="Repères PK (tous les 500 m)", show=False)
    for pk in range(0, int(line["s"].max()) + 1, 500):
        j = min(pk, len(line) - 1)
        folium.Marker([line["lat"].iloc[j], line["lon"].iloc[j]],
                      icon=folium.DivIcon(html=f"<div style='font-size:10px;color:#333;background:#fff;"
                                               f"border:1px solid #999;padding:0 2px;white-space:nowrap'>PK {pk}</div>")
                      ).add_to(fpk)
    fpk.add_to(m)

    agent_legend = ""
    if agents is not None:
        agent_legend = ("<div style='margin-top:4px'><b>⑦ Verdicts des agents</b>"
                        + _add_agent_layers(m, agents, frames) + "</div>")

    def _gradient(cm, lo, hi, fmt, title):
        stops = ", ".join(cm(lo + (hi - lo) * k / 10) for k in range(11))
        return (f"<div style='margin-top:4px'><b>{title}</b><div style='height:9px;width:240px;"
                f"background:linear-gradient(to right, {stops});border:1px solid #aaa'></div>"
                f"<div style='width:240px;display:flex;justify-content:space-between;font-size:11px'>"
                f"<span>{fmt.format(lo)}</span><span>{fmt.format((lo + hi) / 2)}</span><span>{fmt.format(hi)}</span></div></div>")

    scales = (_gradient(cm_v, v_lo, v_hi, "{:.2f} g", "① Vrms médian (g)")
              + _gradient(cm_z, -3, 6, "{:+.1f} σ", "② Écart au nominal z")
              + _gradient(cm_d, 0, d_hi, "{:.3f}", "④ Drel par passage"))

    def _legend_rows(d):
        return "".join(f"<div><span style='display:inline-block;width:14px;height:8px;background:{c};"
                       f"margin-right:6px'></span>{_fr(k)}</div>" for k, c in d.items())

    legend = f"""
    <div style="position:fixed;bottom:30px;left:12px;z-index:9999;background:rgba(255,255,255,.93);
         padding:8px 10px;border:1px solid #bbb;border-radius:6px;font-size:12px;max-width:330px;
         max-height:72vh;overflow-y:auto">
      <b>Lecture</b><br>
      Chaque tronçon de 20 m est tracé deux fois : au sud = sens vers l'est, au nord = sens vers l'ouest
      (décalage visuel de 4 m). Une seule couche de tronçons à la fois est conseillée.<br>
      <b>Choc</b> : a_peak ≥ {thr['apeak_thr']:.2f} g (médiane + 4σ robustes) <i>et</i> facteur de crête ≥ {thr['crest_thr']:.0f}.
      <span style="color:#b71c1c">●</span> habituel (≥ 50 % des passages) &nbsp;
      <span style="color:#ff8f00">●</span> ponctuel.<br>
      <b>z</b> : écart entre le Vrms mesuré et le Vrms attendu par le jumeau numérique
      (en écarts-types robustes) ; z ≥ 2 = anormal compte tenu de la vitesse et du capteur.
      {scales}
      <div style="margin-top:4px"><b>③ Criticité</b>{_legend_rows(_CAT_COLORS['criticite'])}</div>
      <div style="margin-top:4px"><b>⑤ Statistique / IA</b>{_legend_rows(_CAT_COLORS['comparaison'])}</div>
      {agent_legend}
    </div>"""
    head = f"""
    <div style="position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:9999;
         background:rgba(255,255,255,.93);padding:6px 14px;border:1px solid #bbb;border-radius:6px;
         font-size:15px;font-weight:600">{title}</div>"""
    m.get_root().html.add_child(folium.Element(legend + head))
    Fullscreen().add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[float(line["lat"].min()), float(line["lon"].min())],
                  [float(line["lat"].max()), float(line["lon"].max())]])
    m.save(out_html)
    return m


# ----------------------------------------------------------------------------------------
# Analyses complementaires (« Surprenez-nous »)
# ----------------------------------------------------------------------------------------
def bogie_lag_xcorr(sa: pd.DataFrame, sb: pd.DataFrame, win_s: float = 20.0, max_lag_s: float = 2.0,
                    min_speed: float = 30.0) -> pd.DataFrame:
    """Retard entre les vibrations de deux capteurs d'une meme rame, par intercorrelation de
    l'enveloppe vibratoire sur des fenetres de 20 s. Si les vibrations viennent de la voie,
    le bogie arriere 'rejoue' les vibrations du bogie avant avec un retard = distance / vitesse,
    de signe oppose selon le sens de marche."""
    def prep(s):
        ok = (~s["edge"]) & (s["run"] >= 0) & (s["speed_kmh"] > min_speed) & s["ax"].notna()
        e = np.sqrt(s["ax"].astype(float) ** 2 + s["ay"].astype(float) ** 2 + s["az"].astype(float) ** 2)
        return (s["t"].to_numpy()[ok], e.to_numpy()[ok], s["direction"].to_numpy()[ok], s["speed_kmh"].to_numpy()[ok])
    ta, ea, da, va = prep(sa)
    tb, eb, _, _ = prep(sb)
    if len(ta) == 0 or len(tb) == 0:
        return pd.DataFrame(columns=["t0", "direction", "lag_s", "speed_ms", "distance_m", "corr"])
    nl = int(max_lag_s * FS)
    rows = []
    for t0 in np.arange(max(ta.min(), tb.min()), min(ta.max(), tb.max()) - win_s, win_s):
        g = np.arange(t0, t0 + win_s, 1 / FS)
        ma = (ta >= t0 - 0.01) & (ta < t0 + win_s + 0.01)
        mb = (tb >= t0 - 0.01) & (tb < t0 + win_s + 0.01)
        if ma.sum() < 0.95 * win_s * FS or mb.sum() < 0.95 * win_s * FS:
            continue
        a = pd.Series(np.interp(g, ta[ma], ea[ma])).rolling(10, center=True, min_periods=1).mean().to_numpy()
        b = pd.Series(np.interp(g, tb[mb], eb[mb])).rolling(10, center=True, min_periods=1).mean().to_numpy()
        a = (a - a.mean()) / a.std()
        b = (b - b.mean()) / b.std()
        cc = signal.correlate(b, a, mode="full")[len(a) - 1 - nl: len(a) + nl] / len(a)
        k = int(np.argmax(cc))
        lag = (k - nl) / FS
        v = float(np.median(va[ma])) / 3.6
        d = float(np.median(da[ma]))
        if cc[k] > 0.15 and abs(d) == 1:
            rows.append(dict(t0=t0, direction=int(d), lag_s=lag, speed_ms=v, distance_m=lag * v, corr=float(cc[k])))
    return pd.DataFrame(rows)


def sensor_ratios(W: pd.DataFrame, ref: str) -> pd.DataFrame:
    """Comparabilite des installations : rapport Vrms(capteur) / Vrms(capteur de reference)
    pour un meme passage du train sur un meme troncon."""
    p = W.pivot_table(index=["seg", "direction", "trip"], columns="position", values="vrms", aggfunc="median")
    rows = []
    for c in p.columns:
        if c == ref:
            continue
        r = (p[c] / p[ref]).dropna()
        if len(r):
            rows.append(dict(capteur=c, reference=ref, n=len(r), rapport_median=float(r.median()),
                             p25=float(r.quantile(.25)), p75=float(r.quantile(.75)),
                             correlation_spearman=float(p[[c, ref]].dropna().corr(method="spearman").iloc[0, 1])))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------
# 11. Robustesse et physique (sensibilite aux parametres, effet vitesse, diagramme de Campbell)
# ----------------------------------------------------------------------------------------
def rebuild_windows(samples_list: list[pd.DataFrame], reports: pd.DataFrame, line: pd.DataFrame,
                    cfg: dict) -> pd.DataFrame:
    """Refait le filtrage et les fenetres de 20 m avec une autre configuration (ex. autre
    frequence de coupure), sans relire les fichiers : les echantillons gardent leur PK,
    leur vitesse et leur passage."""
    out = []
    for i, sm in enumerate(samples_list):
        w = build_windows(filter_vibrations(sm, cfg), reports.iloc[i].to_dict(), line, cfg)
        w["file_id"] = i
        out.append(w)
    return pd.concat(out, ignore_index=True)


def _stat_pipeline(W_all: pd.DataFrame, k: float = 4.0, crest: float = 4.0, seed: int = 0):
    W = W_all[W_all["qa_ok"]].copy()
    thr = shock_thresholds(W, k=k, crest_thr=crest)
    W = add_window_flags(W, thr, seed=seed)
    st, W = segment_statistics(W, thr)
    zones = st.attrs["zones"]
    st.attrs = {}
    return st, zones, thr


def sensitivity_analysis(W_by_cut: dict, base_cut: float = 2.0, k_values=(3.0, 3.5, 4.0, 4.5, 5.0),
                         crest_values=(3.0, 3.5, 4.0, 4.5, 5.0), rec_values=(0.3, 0.4, 0.5, 0.6, 0.7),
                         top_n: int = 20, seed: int = 0) -> pd.DataFrame:
    """Fait varier un parametre a la fois (coupure du passe-haut, seuil d'amplitude k, seuil de
    crete, recurrence minimale) et mesure ce qui change : zones de choc habituel, recouvrement
    des top_n troncons les plus sollicites, correlation de rang du Vrms et du score."""
    from scipy.stats import spearmanr
    base_st, _, _ = _stat_pipeline(W_by_cut[base_cut], seed=seed)
    key = ["seg", "direction"]
    top_b = set(map(tuple, base_st.sort_values("score_stat", ascending=False).head(top_n)[key].values))

    def _row(param, val, st, zones, thr, rec=0.5):
        hab = zones[(zones["recurrence"] >= rec) & (zones["n_trips"] >= 2)] if len(zones) else zones
        top = set(map(tuple, st.sort_values("score_stat", ascending=False).head(top_n)[key].values))
        m = base_st.merge(st, on=key, suffixes=("", "_b"))
        return {"paramètre": param, "valeur": val, "seuil a_peak (g)": thr["apeak_thr"],
                "zones de choc": len(zones),
                "zones de choc habituel (PK)": "; ".join(f"{a:.0f}–{b:.0f}" for a, b in hab[["pk_min", "pk_max"]].values),
                f"top {top_n} en commun": len(top & top_b),
                "ρ Vrms médian": spearmanr(m["vrms_med"], m["vrms_med_b"]).statistic,
                "ρ score stat": spearmanr(m["score_stat"], m["score_stat_b"]).statistic}

    rows = []
    for cut in sorted(W_by_cut):
        rows.append(_row("coupure passe-haut (Hz)", cut, *_stat_pipeline(W_by_cut[cut], seed=seed)))
    for k in k_values:
        rows.append(_row("seuil d'amplitude k (σ robustes)", k, *_stat_pipeline(W_by_cut[base_cut], k=k, seed=seed)))
    for c in crest_values:
        rows.append(_row("facteur de crête minimal", c, *_stat_pipeline(W_by_cut[base_cut], crest=c, seed=seed)))
    st0, z0, t0 = _stat_pipeline(W_by_cut[base_cut], seed=seed)
    for r in rec_values:
        rows.append(_row("récurrence minimale (choc habituel)", r, st0, z0, t0, rec=r))
    return pd.DataFrame(rows)


def paired_speed_effect(W: pd.DataFrame, lo, hi, col: str = "vrms", n_boot: int = 500, seed: int = 0) -> dict:
    """Effet de la vitesse a lieu egal, sans modele : pour chaque (troncon, sens, capteur)
    traverse tantot dans la plage de vitesse lo, tantot dans la plage hi, rapport des medianes.
    Resume : rapport median, intervalle de confiance a 95 % (bootstrap par troncon), nombre de
    troncons. Les chocs sont exclus."""
    W = W[~W["shock"]]
    rows = []
    for (sg_, dr, ps), g in W.groupby(["seg", "direction", "position"]):
        a = g.loc[g["speed_kmh"].between(*lo), col]
        b = g.loc[g["speed_kmh"].between(*hi), col]
        if len(a) and len(b):
            rows.append((sg_, dr, np.log(b.median() / a.median())))
    out = {"vitesses comparées": f"{lo[0]}–{lo[1]} → {hi[0]}–{hi[1]} km/h", "bande": col}
    if len(rows) < 3:
        return {**out, "tronçons": len(rows), "rapport": np.nan, "IC95 bas": np.nan, "IC95 haut": np.nan,
                "sens est (part)": np.nan, "hausse (part)": np.nan}
    p = pd.DataFrame(rows, columns=["seg", "direction", "r"])
    segs = p["seg"].unique()
    rng = np.random.default_rng(seed)
    pi = p.set_index("seg")["r"]
    bs = [np.median(pi.loc[rng.choice(segs, len(segs))]) for _ in range(n_boot)]
    return {**out, "tronçons": len(segs), "rapport": float(np.exp(p["r"].median())),
            "IC95 bas": float(np.exp(np.quantile(bs, .025))), "IC95 haut": float(np.exp(np.quantile(bs, .975))),
            "sens est (part)": float((p["direction"] > 0).mean()), "hausse (part)": float((p["r"] > 0).mean())}


def campbell_frames(samples_list: list[pd.DataFrame], frame_s: float = 2.0, nperseg: int = 200):
    """Spectres sur des trames de frame_s secondes en marche (signal filtre, somme des 3 axes),
    avec la vitesse moyenne de chaque trame : materiau du diagramme de Campbell."""
    n = int(frame_s * FS)
    f, P, meta = None, [], []
    for i, sm in enumerate(samples_list):
        ok = (~sm["edge"].to_numpy()) & np.isfinite(sm["speed_kmh"].to_numpy()) & (sm["run"].to_numpy() >= 0)
        ch = sm["chunk"].to_numpy()
        a = sm[["ax", "ay", "az"]].to_numpy(np.float64)
        v = sm["speed_kmh"].to_numpy()
        idx = np.flatnonzero(ok)
        if len(idx) < n:
            continue
        br = np.r_[0, np.flatnonzero((np.diff(idx) != 1) | (np.diff(ch[idx]) != 0)) + 1, len(idx)]
        for b0, b1 in zip(br[:-1], br[1:]):
            seg = idx[b0:b1]
            for k in range(0, len(seg) - n + 1, n):
                j = seg[k:k + n]
                f, p = signal.welch(a[j], fs=FS, nperseg=nperseg, axis=0)
                P.append(p.sum(axis=1).astype(np.float32))
                meta.append((i, float(np.nanmean(v[j]))))
    return f, np.vstack(P), pd.DataFrame(meta, columns=["file_id", "speed_kmh"])


def campbell_map(f, P, speed, v_edges, min_frames: int = 3) -> np.ndarray:
    """Matrice log10(DSP mediane) [frequence x classe de vitesse]."""
    img = np.full((len(f), len(v_edges) - 1), np.nan)
    for j in range(len(v_edges) - 1):
        m = (speed >= v_edges[j]) & (speed < v_edges[j + 1])
        if m.sum() >= min_frames:
            img[:, j] = np.log10(np.median(P[m], axis=0))
    return img


def speed_order(f, P, speed, v_min: float = 40.0, ratio_range=(0.55, 1.0)) -> dict:
    """Raie proportionnelle a la vitesse (ordre de rotation) : pour chaque trame au-dessus de
    v_min, frequence du maximum spectral dans [ratio_range] x vitesse ; pente par regression
    a l'origine (Hz par km/h) et periode spatiale correspondante."""
    m = speed >= v_min
    fr = []
    for p_, v_ in zip(P[m], speed[m]):
        band = (f >= ratio_range[0] * v_) & (f <= ratio_range[1] * v_) & (f < 0.49 * FS)
        if band.sum() >= 3:
            fr.append((v_, f[band][np.argmax(p_[band])]))
    fr = np.array(fr)
    slope = float(np.median(fr[:, 1] / fr[:, 0]))
    resid = fr[:, 1] - slope * fr[:, 0]
    return dict(hz_per_kmh=slope, spatial_period_m=float(1 / (slope * 3.6)),
                frac_within_2hz=float((np.abs(resid) <= 2).mean()), n_frames=len(fr))


def zones_by_session(W: pd.DataFrame, session: pd.Series) -> pd.DataFrame:
    """Zones de choc recalculees separement pour chaque journee (ou session) : un defaut de voie
    reel doit reapparaitre d'un jour a l'autre."""
    rows = []
    for s, g in W.groupby(session.to_numpy()):
        z = shock_zones(g)
        for r in z.itertuples():
            rows.append(dict(session=str(s), pk_min=r.pk_min, pk_max=r.pk_max, type=r.type,
                             passages=f"{r.n_trips_shock}/{r.n_trips}", apeak_max=r.apeak_max))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------
# 12. Systeme multi-agent embarque : un agent par capteur + un agent coordinateur
# ----------------------------------------------------------------------------------------
# Chaque boitier embarque un « agent capteur » : il compare chaque fenetre de 20 m a son
# jumeau numerique (z) et a ses seuils de choc, et emet une alerte locale. L'agent
# coordinateur ne recoit que ces alertes (et la trace des passages) et raisonne sur leur
# coherence : la geometrie de la voiture est connue (11 m entre bogies, 0,5 m entre les
# deux moteurs du bogie B2). Un defaut de voie est vu par les DEUX bogies, au meme PK, avec
# un decalage temporel de 11 m / vitesse ; un probleme de capteur ou de moteur ne l'est pas.
BOGIE_SPACING_M = 11.0

AGENT_VERDICTS = {   # verdict -> (priorite, couleur, destinataire)
    "Défaut de voie habituel": (1, "#b71c1c", "Maintenance voie"),
    "Défaut de voie ponctuel": (2, "#ef6c00", "Maintenance voie"),
    "Récurrent, vu par un seul bogie": (2, "#f9a825", "Maintenance voie (à confirmer)"),
    "Récurrent, un seul capteur": (3, "#6a1b9a", "Matériel roulant (capteur / moteur)"),
    "Alertes répétées, jamais simultanées": (3, "#8d6e63", "Surveillance renforcée"),
    "Isolé, non confirmé": (4, "#78909c", "Surveillance"),
}
EVENT_CLASSES = {   # classe d'un evenement (un passage) -> couleur
    "2 bogies (voie)": "#b71c1c",
    "2 moteurs du même bogie": "#ef6c00",
    "Capteur isolé": "#78909c",
    "Non vérifiable": "#bdbdbd",
}


def sensor_agents(W: pd.DataFrame, thr: dict, z_thr: float = 2.5) -> pd.DataFrame:
    """Agents capteurs : une alerte par fenetre de 20 m si choc (a_peak et facteur de crete
    au-dessus des seuils) ou si le Vrms depasse nettement le nominal du jumeau (z >= z_thr)."""
    d = W.copy()
    d["sensor"] = d["bogie"].astype(str) + "-" + d["motor"].astype(str)
    shock = (d["apeak"] >= thr["apeak_thr"]) & (d["crest"] >= thr["crest_thr"])
    anom = d["z"].fillna(-np.inf) >= z_thr
    a = d[shock | anom].copy()
    a["kind"] = np.where(shock[a.index], "choc", "anomalie")
    a["severity"] = np.where(a["kind"] == "choc", a["apeak"] / thr["apeak_thr"], a["z"] / z_thr)
    cols = ["trip", "sensor", "bogie", "motor", "seg", "t_start", "direction", "speed_kmh", "lat", "lon",
            "s_min", "apeak", "crest", "z", "kind", "severity"]
    return a[cols].sort_values("t_start").reset_index(drop=True)


def _hhmm(t):
    return (pd.to_datetime(t, unit="s", utc=True).tz_convert("Europe/Paris")).strftime("%H:%M:%S")


def _event_class(alerting: set, present: set) -> str:
    bogies = {s.split("-")[0] for s in alerting}
    if len(bogies) >= 2:
        return "2 bogies (voie)"
    if len(alerting) >= 2:
        return "2 moteurs du même bogie"
    return "Capteur isolé" if len(present) >= 2 else "Non vérifiable"


def _zone_verdict(z: dict, n_pass: int, recur: float) -> str:
    """Verdict d'une zone. Les comptes se font en passages complets distincts : deux alertes du
    meme passage (rame arretee dans la zone puis repartie) ne font pas une recurrence."""
    evs = z["events"]
    n_conf = len({e["pass_id"] for e in evs if e["classe"] == "2 bogies (voie)"})
    n_al = len({e["pass_id"] for e in evs})
    rec = n_al / max(n_pass, 1)
    sensors = set().union(*[set(e["alerting"]) for e in evs])
    if n_conf >= 2 and rec >= recur:
        return "Défaut de voie habituel"
    if n_conf >= 1:
        return "Défaut de voie ponctuel"
    if n_al >= 2 and len(sensors) == 1:
        return "Récurrent, un seul capteur"
    if n_al >= 2 and any(e["classe"] == "2 moteurs du même bogie" for e in evs):
        return "Récurrent, vu par un seul bogie"
    if n_al >= 2:
        return "Alertes répétées, jamais simultanées"
    return "Isolé, non confirmé"


def coordinator_agent(W: pd.DataFrame, alerts: pd.DataFrame, recur: float = 0.5, seg_tol: int = 1,
                      spacing_m: float = BOGIE_SPACING_M, drift_sigma: float = 1.0, min_win: int = 30) -> dict:
    """Agent coordinateur, rejoue la nuit dans l'ordre chronologique (il ne voit jamais le futur).

    1. Par passage : regroupe les alertes voisines (+/- seg_tol troncons) en evenements et
       verifie quels capteurs etaient presents ; pour les evenements « 2 bogies », controle que
       le bogie de tete (selon le sens de marche) alerte le premier, a moins de 2 s d'intervalle
       (11 m a 30 km/h = 1,3 s). La resolution temporelle des fenetres de 20 m (~0,5 s) ne permet
       pas de verifier les 11 m au dixieme de seconde : c'est fait par correlation des signaux.
    0. Coherence entre capteurs (avant tout) : les 3 capteurs voient la meme voie au meme moment,
       leur ecart median au jumeau sur un passage doit etre proche. Un capteur qui s'ecarte des
       autres de plus de `drift_sigma` est mis en quarantaine pour ce passage : ses alertes ne
       comptent plus (ni pour confirmer, ni pour accuser la voie).
    2. Memoire : rattache chaque evenement a une zone (tous sens confondus), compte les
       passages du train sur la zone (avec ou sans alerte) et met a jour le verdict.
    3. Sante des capteurs : taux d'alertes isolees par capteur.
    Retourne events, zones, log (journal horodate) et health."""
    d = W.copy()
    d["sensor"] = d["bogie"].astype(str) + "-" + d["motor"].astype(str)
    trips = d.groupby("trip")["t_start"].min().sort_values().index.tolist()
    cover = {t: set(d.loc[d["trip"] == t, "seg"].astype(int)) for t in trips}
    pass_of = (d.groupby("trip")["pass_id"].first().astype(int).to_dict() if "pass_id" in d
               else {t: int(t) for t in trips})
    zones, events, log, quarantine = [], [], [], []
    suspect_prev = set()
    for k, trip in enumerate(trips):
        dt_ = d[d["trip"] == trip]
        zm = dt_.groupby("sensor")["z"].agg(["median", "size"])
        zm = zm[zm["size"] >= min_win]
        suspect = set()
        if len(zm) >= 3:
            dev = zm["median"] - zm["median"].median()
            suspect = set(dev[dev.abs() >= drift_sigma].index)
            for sname in suspect:
                quarantine.append(dict(trip=int(trip), sensor=sname, ecart=float(dev[sname])))
        t_beg = float(dt_["t_start"].min())
        for sname in sorted(suspect - suspect_prev):
            log.append(dict(t=t_beg, trip=int(trip), zone=-1, level=3,
                            msg=f"Capteur {sname} : écart au jumeau {dev[sname]:+.1f} σ par rapport aux autres "
                                f"capteurs sur ce passage → quarantaine, ses alertes ne comptent plus"))
        for sname in sorted(suspect_prev - suspect):
            log.append(dict(t=t_beg, trip=int(trip), zone=-1, level=5,
                            msg=f"Capteur {sname} : de nouveau cohérent avec les autres → fin de quarantaine"))
        suspect_prev = suspect
        dt_ = dt_[~dt_["sensor"].isin(suspect)]
        at = alerts[(alerts["trip"] == trip) & ~alerts["sensor"].isin(suspect)].sort_values("seg")
        if len(at):
            segs = sorted(at["seg"].astype(int).unique())
            groups, cur = [], [segs[0]]
            for s in segs[1:]:
                if s - cur[-1] <= seg_tol:
                    cur.append(s)
                else:
                    groups.append(cur)
                    cur = [s]
            groups.append(cur)
        else:
            groups = []
        for g in groups:
            s0, s1 = min(g), max(g)
            ga = at[at["seg"].between(s0, s1)]
            near = dt_[dt_["seg"].between(s0 - seg_tol, s1 + seg_tol)]
            alerting, present = set(ga["sensor"]), set(near["sensor"])
            cls = _event_class(alerting, present)
            v = float(ga["speed_kmh"].median())
            direction = int(ga["direction"].iloc[0])
            lag_txt, lag_ok = "", None
            if cls == "2 bogies (voie)":
                b1 = near[near["bogie"] == "B1"].groupby("seg")["t_start"].min()
                b2 = near[near["bogie"] == "B2"].groupby("seg")["t_start"].min()
                lag = (b2 - b1).dropna()
                if len(lag):
                    meas = float(lag.median())
                    exp = direction * spacing_m / max(v / 3.6, 1.0)
                    lag_ok = bool(np.sign(meas) == np.sign(exp) and abs(meas) <= 2.0)
                    first, other = ("B1", "B2") if meas > 0 else ("B2", "B1")
                    lag_txt = (f"{first} puis {other} {abs(meas):.1f} s après "
                               + (f"(bogie de tête d'abord, {spacing_m:.0f} m plus loin) → même point de la voie"
                                  if lag_ok else "→ ordre incohérent avec le sens de marche"))
            top = ga.sort_values("severity", ascending=False).iloc[0]
            ev = dict(trip=int(trip), pass_id=pass_of[trip], pass_idx=k + 1, t=float(ga["t_start"].min()), seg0=s0, seg1=s1,
                      pk=float((s0 + s1 + 1) / 2 * CFG["seg_len_m"]), direction=direction, speed=v,
                      alerting=sorted(alerting), present=sorted(present), classe=cls,
                      kinds=sorted(set(ga["kind"])), apeak_max=float(ga["apeak"].max()),
                      z_max=float(ga["z"].max()) if ga["z"].notna().any() else np.nan,
                      lat=float(top["lat"]), lon=float(top["lon"]), lag_ok=lag_ok, lag_txt=lag_txt)
            # rattachement a une zone memorisee
            zid = next((i for i, z in enumerate(zones)
                        if s0 <= z["seg1"] + seg_tol and s1 >= z["seg0"] - seg_tol), None)
            if zid is None:
                zones.append(dict(seg0=s0, seg1=s1, events=[], verdict=None, history=[]))
                zid = len(zones) - 1
            z = zones[zid]
            z["seg0"], z["seg1"] = min(z["seg0"], s0), max(z["seg1"], s1)
            z["events"].append(ev)
            ev["zone"] = zid
            events.append(ev)
        # mise a jour des verdicts apres le passage (passages comptes depuis le debut de la nuit)
        t_end = float(dt_["t_start"].max())
        for zid, z in enumerate(zones):
            zr = set(range(z["seg0"], z["seg1"] + 1))
            n_pass = len({pass_of[t] for t in trips[:k + 1] if cover[t] & zr})
            new = _zone_verdict(z, n_pass, recur)
            if new != z["verdict"]:
                z["history"].append(dict(pass_idx=k + 1, trip=int(trip), t=t_end, verdict=new,
                                         n_pass=n_pass, n_ev=len(z["events"])))
                if z["verdict"] is not None or AGENT_VERDICTS[new][0] <= 2:
                    log.append(dict(t=t_end, trip=int(trip), zone=zid, level=AGENT_VERDICTS[new][0],
                                    msg=f"Zone PK {z['seg0'] * 20:.0f}–{(z['seg1'] + 1) * 20:.0f} : "
                                        f"{new} (alerte sur {len({e['pass_id'] for e in z['events']})} "
                                        f"passage(s) sur {n_pass})"))
                z["verdict"] = new
            z["n_pass"] = n_pass
    for ev in events:   # message d'evenement pour le journal
        who = " + ".join(ev["alerting"])
        log.append(dict(t=ev["t"], trip=ev["trip"], zone=ev["zone"], level=9,
                        msg=f"PK {ev['pk']:.0f}, {ev['speed']:.0f} km/h : {who} ({'/'.join(ev['kinds'])}) "
                            f"→ {ev['classe']}" + (f" ; {ev['lag_txt']}" if ev["lag_txt"] else "")))
    E = pd.DataFrame(events)
    Z = pd.DataFrame([dict(zone=i, pk_min=z["seg0"] * CFG["seg_len_m"], pk_max=(z["seg1"] + 1) * CFG["seg_len_m"],
                           verdict=z["verdict"], priorite=AGENT_VERDICTS[z["verdict"]][0],
                           destinataire=AGENT_VERDICTS[z["verdict"]][2],
                           n_passages=z["n_pass"], n_alertes=len(z["events"]),
                           n_passages_alerte=len({e["pass_id"] for e in z["events"]}),
                           n_2bogies=len({e["pass_id"] for e in z["events"] if e["classe"] == "2 bogies (voie)"}),
                           chrono_ok=sum(bool(e["lag_ok"]) for e in z["events"]),
                           capteurs=" ".join(sorted(set().union(*[set(e["alerting"]) for e in z["events"]]))),
                           types="/".join(sorted(set().union(*[set(e["kinds"]) for e in z["events"]]))),
                           vitesse=float(np.median([e["speed"] for e in z["events"]])),
                           decide_au_passage=next((h["n_pass"] for h in z["history"]
                                                   if h["verdict"] == z["verdict"]), np.nan),
                           decide_a=_hhmm(next(h["t"] for h in z["history"] if h["verdict"] == z["verdict"])),
                           lat=float(np.mean([e["lat"] for e in z["events"]])),
                           lon=float(np.mean([e["lon"] for e in z["events"]])))
                      for i, z in enumerate(zones)]).sort_values(["priorite", "pk_min"]).reset_index(drop=True)
    L = pd.DataFrame(log).sort_values(["t", "level"], ascending=[True, False]).reset_index(drop=True)
    L["heure"] = L["t"].map(_hhmm)
    # sante des capteurs : alertes non confirmees alors que les autres capteurs etaient presents
    n_win = d.groupby("sensor").size()
    iso = pd.Series(0, index=n_win.index, dtype=float)
    for ev in events:
        if ev["classe"] == "Capteur isolé":
            iso[ev["alerting"][0]] += 1
    H = pd.DataFrame({"fenetres": n_win, "alertes_isolees": iso.astype(int)})
    H["taux_pour_1000"] = 1000 * H["alertes_isolees"] / H["fenetres"]
    H["z_median"] = d.groupby("sensor")["z"].median()
    others = lambda s: H["taux_pour_1000"].drop(s).mean()
    H["rapport_aux_autres"] = [H.loc[s, "taux_pour_1000"] / max(others(s), 1e-9) for s in H.index]
    Q = pd.DataFrame(quarantine, columns=["trip", "sensor", "ecart"])
    H["trajets_en_quarantaine"] = Q.groupby("sensor").size().reindex(H.index).fillna(0).astype(int)
    H["quarantaine_depuis"] = Q.groupby("sensor")["trip"].min().reindex(H.index)
    H["etat"] = np.where((H["trajets_en_quarantaine"] >= 2) | (H["rapport_aux_autres"] >= 2.5),
                         "Suspect : vérifier le capteur", "OK")
    return {"events": E, "zones": Z, "log": L, "health": H, "quarantine": Q}


def evaluate_agents(Z: pd.DataFrame, stat_zones: pd.DataFrame) -> pd.DataFrame:
    """Confronte les zones des agents aux zones de choc de l'etude statistique (chevauchement de PK)."""
    rows = []
    for r in stat_zones.itertuples():
        hit = Z[(Z["pk_min"] <= r.pk_max + 20) & (Z["pk_max"] >= r.pk_min - 20)]
        best = hit.sort_values("priorite").iloc[0] if len(hit) else None
        rows.append(dict(zone_stat=f"PK {r.pk_min:.0f}–{r.pk_max:.0f}", type_stat=r.type,
                         verdict_agents=best["verdict"] if best is not None else "non détectée",
                         priorite_agents=best["priorite"] if best is not None else np.nan,
                         alertes=f"{best['n_passages_alerte']} / {best['n_passages']} passages" if best is not None else "",
                         confirme_2_bogies=int(best["n_2bogies"]) if best is not None else 0,
                         decide_au_passage=best["decide_au_passage"] if best is not None else np.nan))
    return pd.DataFrame(rows)


def inject_sensor_fault(W: pd.DataFrame, thr: dict, sensor: str, gain: float, from_trip: int,
                        z_per_log: float) -> pd.DataFrame:
    """Test : simule la derive d'un capteur (gain x `gain` a partir d'un trajet donne) en
    modifiant Vrms, a_peak et z. Sert a verifier que le coordinateur accuse le capteur et
    n'envoie pas la maintenance voie."""
    F = W.copy()
    m = ((F["bogie"].astype(str) + "-" + F["motor"].astype(str)) == sensor) & (F["trip"] >= from_trip)
    F.loc[m, ["vrms", "apeak"]] *= gain
    F.loc[m, "z"] += np.log(gain) * z_per_log
    F["shock"] = (F["apeak"] >= thr["apeak_thr"]) & (F["crest"] >= thr["crest_thr"])
    return F


def replay_frames(W: pd.DataFrame, every_s: float = 4.0) -> pd.DataFrame:
    """Positions du train pour l'animation : capteur de reference B1, une position toutes les
    `every_s` secondes."""
    b = W[W["bogie"] == "B1"].sort_values("t_start")
    b = b[b["lat"].notna()]
    keep = (b["t_start"] // every_s).duplicated() == False  # noqa: E712
    cols = ["t_start", "lat", "lon", "speed_kmh", "trip", "direction", "s_min"] + (["pass_id"] if "pass_id" in b else [])
    return b.loc[keep, cols].reset_index(drop=True)


def _add_agent_layers(m, agents: dict, frames: pd.DataFrame):
    """Ajoute a la carte : couche des zones diagnostiquees par les agents (avec journal),
    couche des evenements par passage, et panneau de rejeu anime de la nuit."""
    import json
    import folium

    E, Z, L = agents["events"], agents["zones"], agents["log"]
    fz = folium.FeatureGroup(name="⑦ Agents : diagnostic des zones", show=False)
    for r in Z.itertuples():
        col = AGENT_VERDICTS[r.verdict][1]
        lines = L[(L["zone"] == r.zone)].sort_values("t")
        jl = "".join(f"<div style='margin-left:6px'>{h} · trajet {t} · {msg}</div>"
                     for h, t, msg in zip(lines["heure"], lines["trip"], lines["msg"]))
        html = (f"<div style='max-width:460px;font-size:12px'><b style='color:{col}'>{r.verdict}</b> "
                f"(priorité {r.priorite} → {r.destinataire})<br>PK {r.pk_min:.0f} – {r.pk_max:.0f} m · "
                f"alertes sur {r.n_passages_alerte} passage(s) sur {r.n_passages} · vues par les 2 bogies : {r.n_2bogies} passage(s) "
                f"(bogie de tête en premier : {r.chrono_ok})<br>Capteurs : {r.capteurs} · types : {r.types} · "
                f"≈ {r.vitesse:.0f} km/h<br>Verdict atteint au passage n° {r.decide_au_passage:.0f} de la zone "
                f"({r.decide_a})<hr style='margin:3px 0'><b>Journal du coordinateur</b>"
                f"<div style='max-height:180px;overflow-y:auto'>{jl}</div></div>")
        folium.CircleMarker([r.lat, r.lon], radius=14 - 2 * r.priorite, color=col, weight=3, fill=True,
                            fill_color=col, fill_opacity=0.45,
                            tooltip=f"{r.verdict} – PK {r.pk_min:.0f}–{r.pk_max:.0f}",
                            popup=folium.Popup(html, max_width=480)).add_to(fz)
    fz.add_to(m)

    fe = folium.FeatureGroup(name="⑧ Agents : alertes par passage", show=False)
    for e in E.itertuples():
        col = EVENT_CLASSES[e.classe]
        folium.CircleMarker([e.lat, e.lon], radius=4, color=col, weight=1, fill=True, fill_color=col,
                            fill_opacity=0.8,
                            tooltip=(f"{_hhmm(e.t)} · trajet {e.trip} · PK {e.pk:.0f} · {e.speed:.0f} km/h<br>"
                                     f"{' + '.join(e.alerting)} ({'/'.join(e.kinds)}) → <b>{e.classe}</b>"
                                     + (f"<br>{e.lag_txt}" if e.lag_txt else ""))).add_to(fe)
    fe.add_to(m)

    fr = [[round(float(r.t_start), 1), round(float(r.lat), 6), round(float(r.lon), 6), round(float(r.speed_kmh)),
           int(r.trip), int(r.direction)] for r in frames.itertuples()]
    ev = [[round(e.t, 1), round(e.lat, 6), round(e.lon, 6), EVENT_CLASSES[e.classe], e.classe] for e in E.itertuples()]
    lg = [[round(float(r.t), 1), int(r.level), r.heure, r.msg] for r in L.itertuples()]
    vc = {k: v[1] for k, v in AGENT_VERDICTS.items()}
    mp = m.get_name()
    html = """
    <div id="agReplay" style="position:fixed;bottom:28px;right:12px;z-index:9999;width:380px;
         background:rgba(255,255,255,.95);border:1px solid #bbb;border-radius:6px;padding:8px 10px;
         font-size:12px;display:none">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <b>Rejeu de la nuit : agents embarqués</b>
        <span id="agClose" style="cursor:pointer;font-size:15px">✕</span></div>
      <div style="margin:5px 0;display:flex;gap:6px;align-items:center">
        <button id="agPlay" style="width:34px">▶</button>
        <select id="agSpeed"><option value="30">×30</option><option value="60" selected>×60</option>
          <option value="120">×120</option><option value="300">×300</option></select>
        <span id="agClock" style="font-weight:600"></span></div>
      <input id="agSlider" type="range" min="0" max="1000" value="0" style="width:100%">
      <div id="agInfo" style="color:#555;margin:2px 0"></div>
      <div style="font-size:11px">Évènements :
        <span style="color:#b71c1c">●</span> 2 bogies (voie) <span style="color:#ef6c00">●</span> même bogie
        <span style="color:#78909c">●</span> capteur isolé</div>
      <div id="agLog" style="margin-top:4px;height:190px;overflow-y:auto;border-top:1px solid #ddd;
           font-family:Consolas,monospace;font-size:11px"></div>
    </div>
    <div id="agOpen" style="position:fixed;top:52px;left:50%;transform:translateX(-50%);z-index:9998;background:#1a237e;color:#fff;
         padding:6px 10px;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">▶ Rejouer la nuit (agents)</div>"""
    js = """
    document.addEventListener('DOMContentLoaded', function(){
      var FR = __FR__, EV = __EV__, LG = __LG__, map = __MAP__;
      var t0 = FR[0][0], t1 = FR[FR.length-1][0], t = t0, playing = false, last = null;
      var lay = L.layerGroup().addTo(map);
      var train = L.circleMarker([FR[0][1], FR[0][2]], {radius:8, color:'#000', weight:2,
                  fillColor:'#ffeb3b', fillOpacity:1}).addTo(lay);
      var evLay = L.layerGroup().addTo(lay);
      var $ = function(id){return document.getElementById(id);};
      function fmt(s){var d = new Date(s*1000);
        return d.toLocaleTimeString('fr-FR', {timeZone:'Europe/Paris'});}
      function idx(arr, tt){var lo=0, hi=arr.length-1; if (tt < arr[0][0]) return -1;
        while(lo<hi){var mid=(lo+hi+1)>>1; if(arr[mid][0]<=tt) lo=mid; else hi=mid-1;} return lo;}
      function draw(){
        var i = Math.max(0, idx(FR, t)), f = FR[i];
        train.setLatLng([f[1], f[2]]);
        $('agClock').textContent = fmt(t);
        $('agInfo').textContent = 'Passage ' + f[4] + ' · ' + (f[5] > 0 ? 'vers l\\'est' : 'vers l\\'ouest')
                                  + ' · ' + f[3] + ' km/h';
        $('agSlider').value = Math.round(1000*(t-t0)/(t1-t0));
        evLay.clearLayers();
        var ne = idx(EV, t);
        for (var k=0; k<=ne; k++){ var e = EV[k], age = t - e[0];
          L.circleMarker([e[1], e[2]], {radius: age < 20 ? 11 : 5, color:e[3], weight: age < 20 ? 3 : 1,
             fillColor:e[3], fillOpacity: age < 20 ? 0.5 : 0.85}).bindTooltip(e[4]).addTo(evLay); }
        var nl = idx(LG, t);
        if (nl !== last){ var h = '';
          for (var k=nl; k>=Math.max(0, nl-60); k--){ var g = LG[k];
            var st = g[1] <= 2 ? 'color:#b71c1c;font-weight:700' : (g[1] <= 4 ? 'color:#6a1b9a;font-weight:600' : 'color:#333');
            h += '<div style="' + st + '">' + g[2] + ' ' + g[3] + '</div>'; }
          $('agLog').innerHTML = h; last = nl; }
      }
      var prev = null;
      function step(ts){ if (!playing) return; if (prev !== null){
          t += (ts - prev)/1000 * parseFloat($('agSpeed').value);
          if (t >= t1){ t = t1; playing = false; $('agPlay').textContent = '▶'; } draw(); }
        prev = ts; requestAnimationFrame(step); }
      $('agPlay').onclick = function(){ playing = !playing; this.textContent = playing ? '⏸' : '▶';
        if (playing){ if (t >= t1) t = t0; prev = null; requestAnimationFrame(step);} };
      $('agSlider').oninput = function(){ t = t0 + (t1-t0)*this.value/1000; draw(); };
      $('agOpen').onclick = function(){ $('agReplay').style.display='block'; this.style.display='none';
        lay.addTo(map); draw(); };
      $('agClose').onclick = function(){ $('agReplay').style.display='none'; $('agOpen').style.display='block';
        playing = false; $('agPlay').textContent='▶'; map.removeLayer(lay); };
      map.removeLayer(lay);
    });"""
    js = (js.replace("__FR__", json.dumps(fr)).replace("__EV__", json.dumps(ev, ensure_ascii=False))
            .replace("__LG__", json.dumps(lg, ensure_ascii=False)).replace("__MAP__", mp))
    m.get_root().html.add_child(folium.Element(html))
    m.get_root().script.add_child(folium.Element(js))
    legend = "".join(f"<div><span style='color:{v[1]}'>●</span> P{v[0]} {k} → {v[2]}</div>"
                     for k, v in AGENT_VERDICTS.items())
    return legend


# ----------------------------------------------------------------------------------------
# 13. Carte de presentation (une vue a la fois, rame animee, alertes illustrees)
# ----------------------------------------------------------------------------------------
_PRES_VERDICT = {   # verdict -> (priorite, couleur pour fond sombre, destinataire, icone)
    "Défaut de voie habituel": (1, "#ff4d4f", "Maintenance voie", "voie"),
    "Défaut de voie ponctuel": (2, "#ff8c42", "Maintenance voie", "voie"),
    "Récurrent, vu par un seul bogie": (2, "#ffc145", "Maintenance voie (à confirmer)", "voie"),
    "Récurrent, un seul capteur": (3, "#b388ff", "Matériel roulant (capteur / moteur)", "materiel"),
    "Alertes répétées, jamais simultanées": (3, "#a1887f", "Surveillance renforcée", "surv"),
    "Isolé, non confirmé": (4, "#8a94a6", "Surveillance", "surv"),
}
_PRES_EVENT = {   # classe d'evenement -> (couleur, titre court)
    "2 bogies (voie)": ("#ff4d4f", "Vu par les 2 bogies"),
    "2 moteurs du même bogie": ("#ff8c42", "Vu par 2 moteurs du même bogie"),
    "Capteur isolé": ("#8a94a6", "Un seul capteur"),
    "Non vérifiable": ("#5c6773", "Non vérifiable"),
}


def _jv(v, nd=None):
    """Valeur JSON propre : NaN -> None, types numpy -> types Python, arrondi optionnel."""
    if v is None:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer, int)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        if not np.isfinite(v):
            return None
        return round(float(v), nd) if nd is not None else float(v)
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_jv(x, nd) for x in v]
    return v if not (isinstance(v, float) and np.isnan(v)) else None


def replay_gaps(times, max_gap: float = 1800.0, keep: float = 60.0):
    """Temps morts du rejeu : chaque trou de plus de max_gap s entre deux mesures est ramene a keep s.
    Renvoie [[t_rejeu, secondes_retirees], ...], t_rejeu etant exprime en temps deja compresse."""
    t = np.sort(np.asarray([x for x in times if x is not None and np.isfinite(x)], dtype=float))
    gaps, removed = [], 0.0
    for a, b in zip(t[:-1], t[1:]):
        if b - a > max_gap:   # retrait multiple de 10 min : les graduations de l'horloge restent rondes
            d = float(np.floor((b - a - keep) / 600.0) * 600.0)
            gaps.append([round(float(a) + keep / 2 - removed, 1), d])
            removed += d
    return gaps


def replay_time(t, gaps):
    """Temps absolu -> temps du rejeu (les trous de replay_gaps retires)."""
    if t is None:
        return None
    s = 0.0
    for r, d in gaps:
        if t - s >= r + d:
            s += d
        elif t - s >= r:
            return round(r, 1)
        else:
            break
    return round(float(t) - s, 1)


def build_presentation_map(st: pd.DataFrame, line: pd.DataFrame, zones: pd.DataFrame, stops: pd.DataFrame,
                           agents: dict, frames: pd.DataFrame, out_html: str, n_alerts: int | None = None,
                           title: str = "Métro de Pau · Surveillance vibratoire des moteurs",
                           template: str | None = None, sites: pd.DataFrame | None = None):
    """Carte de presentation, autonome (Leaflet) : 4 vues (synthese, statistique, jumeau
    numerique, agents en direct), une seule a la fois, avec sa propre legende ; fiche detaillee
    au clic ; rejeu de la nuit avec la rame animee et les alertes illustrees par type."""
    import json

    template = template or os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "carte_template.html")
    L = CFG["seg_len_m"]
    lat, lon = line["lat"].to_numpy(), line["lon"].to_numpy()
    n = len(line)

    step = 5
    line_pts = [[round(float(lat[i]), 6), round(float(lon[i]), 6)] for i in range(0, n, step)]

    keys = ["n_trips", "speed_med", "vrms_med", "vrms_pred_med", "z_med", "apeak_max", "crest_max",
            "drel_pass", "R", "classe", "criticite", "classe_ia", "comparaison", "shock_trip_rate"]
    segs = []
    for seg, g in st.groupby("seg"):
        i0, i1 = int(seg * L), min(int((seg + 1) * L), n - 1)
        if i0 >= n - 1:
            continue
        idx = np.r_[np.arange(i0, i1, 4), i1]
        d = {}
        for r in g.to_dict("records"):
            d[str(int(r["direction"]))] = {k: (_fr(r[k]) if isinstance(r.get(k), str) else _jv(r.get(k), 4))
                                           for k in keys}
        segs.append(dict(seg=int(seg), pk0=float(seg * L), pk1=float((seg + 1) * L),
                         pts=[[round(float(lat[i]), 6), round(float(lon[i]), 6)] for i in idx], d=d))

    shock = [dict(pk0=_jv(z["pk_min"]), pk1=_jv(z["pk_max"]), type=z["type"], rec=_jv(z["recurrence"], 3),
                  n_shock=_jv(z["n_trips_shock"]), n_trips=_jv(z["n_trips"]), n_conf=_jv(z["n_trips_confirmed"]),
                  apeak=_jv(z["apeak_max"], 2), crest=_jv(z["crest_max"], 1), speed=_jv(z["speed_med"], 0),
                  sensors=str(z["sensors"]), lat=_jv(z["lat"], 6), lon=_jv(z["lon"], 6))
             for z in zones.to_dict("records")]

    stp = []
    for s in stops.to_dict("records"):
        j = int(np.clip(round(s["pk"]), 0, n - 1))
        stp.append(dict(pk=_jv(s["pk"], 0), lat=round(float(lat[j]), 6), lon=round(float(lon[j]), 6),
                        n=_jv(s["n_stops"]), dwell=_jv(s["dwell_med_s"], 0)))

    E, Z, LG, H = agents["events"], agents["zones"], agents["log"], agents["health"]
    # numero de passage complet (aller ou retour, 1..N) de chaque trajet, pour l'affichage
    if "pass_id" in frames.columns and len(frames):
        tp = frames.groupby("trip")["pass_id"].first()
        trips = pd.concat([pd.Series(tp.index), E["trip"], LG["trip"]]).dropna().astype(int)
        tp = tp.reindex(range(int(trips.min()), int(trips.max()) + 1)).ffill().bfill()

        def _pass_of(tr):
            return None if tr is None or pd.isna(tr) else int(tp.get(int(tr), np.nan) + 1)
        n_pass = int(frames["pass_id"].nunique())
    else:
        def _pass_of(tr):
            return None if tr is None or pd.isna(tr) else int(tr) + 1
        n_pass = int(frames["trip"].nunique()) if len(frames) else 0

    def _verdict_of(msg):
        return next((k for k in _PRES_VERDICT if k in msg), None)

    first_t = E.groupby("zone")["t"].min().to_dict()
    azones = []
    for r in Z.to_dict("records"):
        zl = LG[LG["zone"] == r["zone"]].sort_values("t")
        states = [[_jv(first_t.get(r["zone"]), 1), "Isolé, non confirmé"]]
        for t, lv, msg in zip(zl["t"], zl["level"], zl["msg"]):
            v = _verdict_of(msg) if lv < 9 else None
            if v:
                states.append([_jv(t, 1), v])
        azones.append(dict(zone=_jv(r["zone"]), pk0=_jv(r["pk_min"]), pk1=_jv(r["pk_max"]), verdict=r["verdict"],
                           prio=_jv(r["priorite"]), dest=r["destinataire"], n_pass=_jv(r["n_passages"]),
                           n_al=_jv(r["n_passages_alerte"]), n_2b=_jv(r["n_2bogies"]), chrono=str(r["chrono_ok"]),
                           sensors=str(r["capteurs"]), types=str(r["types"]), speed=_jv(r["vitesse"], 0),
                           dec_pass=_jv(r["decide_au_passage"]), dec_at=str(r["decide_a"]),
                           lat=_jv(r["lat"], 6), lon=_jv(r["lon"], 6), states=states,
                           journal=[[h, _pass_of(t), m] for h, t, m in zip(zl["heure"], zl["trip"], zl["msg"])]))

    events = [dict(t=_jv(e["t"], 1), lat=_jv(e["lat"], 6), lon=_jv(e["lon"], 6), cls=e["classe"],
                   kinds=list(e["kinds"]), pk=_jv(e["pk"], 0), v=_jv(e["speed"], 0), sensors=list(e["alerting"]),
                   lag=e["lag_txt"] or "", lag_ok=_jv(e["lag_ok"]), trip=_jv(e["trip"]), ps=_pass_of(e["trip"]),
                   dir=_jv(e["direction"]),
                   zone=_jv(e["zone"]), heure=_hhmm(e["t"]))
              for e in E.to_dict("records")]
    decisions = [dict(t=_jv(t, 1), level=_jv(lv), heure=h, msg=m, zone=_jv(z), verdict=_verdict_of(m))
                 for t, lv, h, m, z in zip(LG["t"], LG["level"], LG["heure"], LG["msg"], LG["zone"]) if lv < 9]
    fr = [[round(float(r.t_start), 1), round(float(r.s_min), 1), round(float(r.speed_kmh)), int(r.trip),
           int(r.direction), _pass_of(r.trip)] for r in frames.itertuples()]
    health = [dict(sensor=str(s), etat=str(h["etat"]), ratio=_jv(h["rapport_aux_autres"], 2),
                   isolated=_jv(h["alertes_isolees"]), q=_jv(h["trajets_en_quarantaine"]))
              for s, h in H.iterrows()]

    gaps = replay_gaps([f[0] for f in fr])
    if gaps:   # plusieurs journees : le rejeu saute les temps morts, l'horloge reste vraie (gaps dans les donnees)
        fr = [[replay_time(f[0], gaps)] + f[1:] for f in fr]
        for e in events + decisions:
            e["t"] = replay_time(e["t"], gaps)
        for z in azones:
            z["states"] = [[replay_time(t_, gaps), v] for t_, v in z["states"]]
    data = dict(
        title=title, line=line_pts, line_step=step, segs=segs, shock=shock, stops=stp, zones=azones, gaps=gaps,
        sites=[dict(rank=int(rk), pk0=_jv(r["pk_min"]), pk1=_jv(r["pk_max"]), lat=_jv(r["lat"], 6), lon=_jv(r["lon"], 6),
                    decision=str(r["decision"]), prob=str(r["probleme"]), conf=str(r["confiance"]), preuves=str(r["preuves"]),
                    action=str(r["action"]), n_al=_jv(r["passages_alerte"]), n_pass=_jv(r["passages"]))
               for rk, r in (sites.iterrows() if sites is not None else [])],
        events=events, decisions=decisions, frames=fr, health=health,
        verdicts={k: list(v) for k, v in _PRES_VERDICT.items()},
        event_classes={k: list(v) for k, v in _PRES_EVENT.items()},
        kpi=dict(length_km=round(float(line["s"].max()) / 1000, 1), n_trips=int(frames["trip"].nunique()),
                 n_pass=n_pass,
                 n_alerts=_jv(n_alerts), n_events=len(E), n_p1=int((Z["priorite"] == 1).sum()),
                 n_p2=int((Z["priorite"] == 2).sum()), n_mat=int((Z["verdict"] == "Récurrent, un seul capteur").sum()),
                 n_crit=int((st.groupby("seg")["criticite"].apply(lambda s: (s == "Critique").any())).sum()),
                 n_seg=int(st["seg"].nunique()),
                 n_inspect=int((sites["decision"] == "Inspecter").sum()) if sites is not None else None),
        bounds=[[float(line["lat"].min()), float(line["lon"].min())],
                [float(line["lat"].max()), float(line["lon"].max())]],
    )
    html = open(template, encoding="utf-8").read()
    html = html.replace("__TITLE__", title).replace("/*__DATA__*/null",
                                                     json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    return out_html


# ----------------------------------------------------------------------------------------
# 14. Indicateurs complementaires : 2e accelerometre, gyrometre, kurtosis (ajout du 05/12)
# ----------------------------------------------------------------------------------------
# Le pipeline principal n'utilise que l'accelerometre 1 (accx1..accz1). Chaque boitier porte
# pourtant un 2e accelerometre (accx2..accz2, resolution 0,049 = 5 mg x g, donc en m/s2) et un
# gyrometre (gyrx1..gyrz1, en deg/s). Ces fonctions calculent des indicateurs sur les MEMES
# fenetres de 20 m, dans une table separee : les resultats existants ne changent pas.
ACC2 = ["accx2", "accy2", "accz2"]
GYR = ["gyrx1", "gyry1", "gyrz1"]
SIGNAL_COLS = ACC + GYR + ACC2


def sensor_audit(csv_files: list[str]) -> pd.DataFrame:
    """Par fichier et par voie : resolution (pas de quantification), unite probable, valeur
    absolue max, nombre d'echantillons a ce max (plateau = saturation) et voies constantes."""
    rows = []
    for i, f in enumerate(csv_files):
        meta = parse_name(f)
        head = pd.read_csv(f, sep=";", nrows=0)
        cols = [c for c in SIGNAL_COLS + ["T_thermo1", "T_thermo2", "T_thermo3"] if c in head.columns]
        df = pd.read_csv(f, sep=";", usecols=cols, dtype="float32")
        for c in cols:
            v = df[c].to_numpy(np.float64)
            u = np.unique(np.round(v[:300000], 6))
            step = float(np.diff(u).min()) if len(u) > 1 else np.nan
            amax = float(np.nanmax(np.abs(v)))
            unit = ("g (16 bits, 1/2048)" if abs(step - 1 / 2048) < 1e-5 else
                    "m/s2 (5 mg)" if abs(step - 0.049) < 1e-4 else
                    "deg/s (1/131)" if abs(step - 1 / 131) < 1e-4 else
                    "constante" if len(u) == 1 else "deg C")
            rows.append(dict(capteur=meta["position"], voie=c, resolution=step, unite_probable=unit,
                             moyenne=float(np.nanmean(v)), ecart_type=float(np.nanstd(v)), abs_max=amax,
                             n_au_max=int((np.abs(v) >= amax - 1e-6).sum()),
                             n_au_dela_98pct_max=int((np.abs(v) >= 0.98 * amax).sum()),
                             constante=len(u) == 1))
    return pd.DataFrame(rows)


def _kurt_from_sums(n, s1, s2, s3, s4):
    m1 = s1 / n
    m2 = s2 / n - m1 ** 2
    m4 = s4 / n - 4 * m1 * s3 / n + 6 * m1 ** 2 * s2 / n - 3 * m1 ** 4
    return m4 / np.maximum(m2, 1e-30) ** 2 - 3.0


def complementary_window_features(csv_files: list[str], S: list[pd.DataFrame], W: pd.DataFrame,
                                  cfg: dict = CFG, psd_speed_kmh: float = 60.0):
    """Indicateurs complementaires par fenetre de 20 m (memes cles file_id, run, seg que W) :
      - vrms_acc2, apeak_acc2, crest_acc2 : 2e accelerometre, converti en g, meme passe-haut ;
      - kurt_acc1, kurt_acc2 : kurtosis (en exces, max des 3 axes) = impulsivite ;
      - gyro_rms : norme RMS du gyrometre filtre (deg/s).
    Retourne (table indexee comme W, dict des spectres moyens au-dessus de psd_speed_kmh)."""
    sos = signal.butter(cfg["hp_order"], cfg["hp_cut_hz"], "highpass", fs=FS, output="sos")
    feats, psd = [], {}
    for i, f in enumerate(csv_files):
        sm = S[i]
        head = pd.read_csv(f, sep=";", nrows=0)
        extra = [c for c in ACC2 + GYR if c in head.columns]
        if not extra:
            continue
        df = pd.read_csv(f, sep=";", usecols=["time"] + ACC + extra, dtype={c: "float32" for c in ACC + extra})
        df = df.dropna(subset=["time"] + ACC).reset_index(drop=True)      # meme filtrage que _read_csv
        if len(df) != len(sm):
            raise ValueError(f"{f}: {len(df)} lignes lues, {len(sm)} attendues")
        filt = {c: np.full(len(sm), np.nan) for c in extra}
        for _, idx in sm.groupby("chunk").indices.items():
            if len(idx) < 200:
                continue
            for c in extra:
                x = df[c].to_numpy(np.float64)[idx]
                if c in ACC2:
                    x = x / G                                              # m/s2 -> g
                filt[c][idx] = signal.sosfiltfilt(sos, x)
        valid = ((~sm["edge"]) & np.isfinite(sm["s"]) & (sm["run"] >= 0)
                 & (sm["speed_kmh"] >= cfg["min_speed_kmh"])).to_numpy()
        d = pd.DataFrame({"file_id": i, "run": sm["run"].to_numpy(),
                          "seg": np.floor(sm["s"].to_numpy() / cfg["seg_len_m"])})
        sig = {"a1x": sm["ax"].to_numpy(np.float64), "a1y": sm["ay"].to_numpy(np.float64),
               "a1z": sm["az"].to_numpy(np.float64)}
        if all(c in filt for c in ACC2):
            sig.update({"a2x": filt["accx2"], "a2y": filt["accy2"], "a2z": filt["accz2"]})
        for k, x in sig.items():
            for p in (1, 2, 3, 4):
                d[f"{k}_s{p}"] = x ** p
        if "a2x" in sig:
            d["n2_acc2"] = sig["a2x"] ** 2 + sig["a2y"] ** 2 + sig["a2z"] ** 2
        if all(c in filt for c in GYR):
            d["g2"] = filt["gyrx1"] ** 2 + filt["gyry1"] ** 2 + filt["gyrz1"] ** 2
        d = d[valid & np.isfinite(d["seg"].to_numpy())]
        d["seg"] = d["seg"].astype(int)
        agg = d.groupby(["file_id", "run", "seg"]).agg(["sum"]).droplevel(1, axis=1)
        agg["n"] = d.groupby(["file_id", "run", "seg"]).size()
        out = pd.DataFrame(index=agg.index)
        for acc, keys in (("acc1", ("a1x", "a1y", "a1z")), ("acc2", ("a2x", "a2y", "a2z"))):
            if f"{keys[0]}_s2" not in agg:
                continue
            k_ax = [_kurt_from_sums(agg["n"], agg[f"{k}_s1"], agg[f"{k}_s2"], agg[f"{k}_s3"], agg[f"{k}_s4"]) for k in keys]
            out[f"kurt_{acc}"] = np.nanmax(np.vstack(k_ax), axis=0)
            if acc == "acc2":
                out["vrms_acc2"] = np.sqrt(sum(agg[f"{k}_s2"] for k in keys) / agg["n"])
        if "n2_acc2" in d:
            out["apeak_acc2"] = np.sqrt(d.groupby(["file_id", "run", "seg"])["n2_acc2"].max())
            out["crest_acc2"] = out["apeak_acc2"] / out["vrms_acc2"]
        if "g2" in agg:
            out["gyro_rms"] = np.sqrt(agg["g2"] / agg["n"])
        feats.append(out.reset_index())
        # spectre moyen (somme des 3 axes) en marche franche, pour comparer les deux accelerometres
        fast = valid & (sm["speed_kmh"].to_numpy() >= psd_speed_kmh)
        spec = {}
        for acc, keys in (("acc1", ("a1x", "a1y", "a1z")), ("acc2", ("a2x", "a2y", "a2z"))):
            if keys[0] not in sig:
                continue
            xs = [sig[k][fast] for k in keys]
            if len(xs[0]) > 4096:
                fr, p = signal.welch(xs[0], fs=FS, nperseg=1024)
                for x in xs[1:]:
                    p = p + signal.welch(x, fs=FS, nperseg=1024)[1]
                spec[acc] = p
                spec["f"] = fr
        psd[i] = spec
    F = pd.concat(feats, ignore_index=True)
    WX = W[["file_id", "run", "seg"]].reset_index().merge(F, on=["file_id", "run", "seg"], how="left").set_index("index")
    WX.index.name = None
    return WX.drop(columns=["file_id", "run", "seg"]), psd


def score_reliability(W: pd.DataFrame, k: int = 20) -> pd.DataFrame:
    """Fidelite test-retest du score de criticite, v1 (acc1 seul) et v2 (acc1 + acc2 + gyrometre) :
    meme decoupage de la nuit que test_retest (passages pairs / impairs dans chaque sens). Chaque
    moitie calcule ses propres indicateurs par troncon x sens, puis son propre score."""
    from scipy.stats import spearmanr
    pdir = W.groupby("pass_id")["direction"].agg(lambda s: s.mode().iloc[0]).sort_index()
    half = pdir.groupby(pdir).cumcount() % 2
    W = W[W["direction"].to_numpy() == W["pass_id"].map(pdir).to_numpy()].copy()
    W["moitie"] = W["pass_id"].map(half)
    rows = []
    for name, extra in (("score v1 (Vrms acc1)", False), ("score v2 (Vrms acc1 + acc2 + gyrometre)", True)):
        sc = {}
        for h, gh in W.groupby("moitie"):
            gg = gh.groupby(["seg", "direction"])
            t = pd.DataFrame({"vrms_med": gg["vrms"].median(), "apeak_p90": gg["apeak"].quantile(0.9),
                              "drel_pass": gg["drel"].mean()})
            for c in SCORE_LEVEL_EXTRA:
                if c in gh.columns:
                    t[c + "_med"] = gg[c].median()
            sc[h] = criticality_score(t, extra)
        m = pd.concat(sc, axis=1).dropna()
        rows.append({"score": name, "troncons_x_sens": len(m), "rho_test_retest": float(spearmanr(m[0], m[1]).statistic),
                     f"top{k}_commun": len(set(m[0].nlargest(k).index) & set(m[1].nlargest(k).index))})
    return pd.DataFrame(rows).set_index("score")


# ----------------------------------------------------------------------------------------
# 15. Experiences sur le jumeau : apprentissage sans chocs, portions difficiles, variables
# ----------------------------------------------------------------------------------------
TWIN_PROTOCOLS = ("portions de 1,2 km", "10 blocs spatiaux", "passages jamais vus")


def twin_groups(W: pd.DataFrame, portion_m: float = 1200.0) -> dict:
    """Les trois decoupages de validation du jumeau (jamais de decoupage aleatoire)."""
    s = (W["seg"].to_numpy() + 0.5) * CFG["seg_len_m"]
    return {"portions de 1,2 km": (s // portion_m).astype(int),
            "10 blocs spatiaux": spatial_blocks(W, 10),
            "passages jamais vus": W["pass_id"].to_numpy()}


def normal_windows(W: pd.DataFrame, zones: pd.DataFrame, margin_m: float = 20.0) -> np.ndarray:
    """Fenetre « normale » : sans choc et hors des zones de choc (+- margin_m), comme pour la
    calibration des alertes."""
    s = (W["seg"].to_numpy() + 0.5) * CFG["seg_len_m"]
    inz = np.zeros(len(W), bool)
    for z in zones.itertuples():
        inz |= (s >= z.pk_min - margin_m) & (s <= z.pk_max + margin_m)
    return ~inz & ~W["shock"].to_numpy()


def twin_oof(est, X, y, groups: dict, train_mask=None) -> dict:
    """Predictions hors echantillon pour chaque protocole. train_mask restreint les fenetres
    d'apprentissage (ex. sans chocs) ; l'evaluation porte toujours sur toutes les fenetres."""
    X = np.asarray(X, float); y = np.asarray(y, float)
    tm = np.ones(len(y), bool) if train_mask is None else np.asarray(train_mask, bool)
    out = {}
    for name, g in groups.items():
        oof = np.full(len(y), np.nan)
        for gv in np.unique(g):
            te = g == gv
            oof[te] = LogTargetModel(est).fit(X[~te & tm], y[~te & tm]).predict(X[te])
        out[name] = oof
    return out


def twin_summary(y, oof: dict, groups: dict, mask=None) -> dict:
    """R2 / MAE par protocole sur les fenetres `mask`. Pour les portions : R2 moyen par portion
    (le resultat de reference du notebook) et pire portion ; ailleurs : R2 global hors echantillon."""
    y = np.asarray(y, float)
    m = np.ones(len(y), bool) if mask is None else np.asarray(mask, bool)
    out = {}
    for name, p in oof.items():
        if name.startswith("portions"):
            r = [metrics(y[m & (groups[name] == g)], p[m & (groups[name] == g)]) for g in np.unique(groups[name][m])]
            r = [x for x in r if x["n"] >= 50]
            out[f"{name} : R² moyen"] = float(np.mean([x["R2"] for x in r]))
            out[f"{name} : R² pire"] = float(np.min([x["R2"] for x in r]))
            out[f"{name} : MAE"] = float(np.mean([x["MAE"] for x in r]))
        else:
            mm = metrics(y[m], p[m])
            out[f"{name} : R²"] = mm["R2"]
            out[f"{name} : MAE"] = mm["MAE"]
    return out


def shock_separation(y, pred, shock, normal, z_thr: float = 2.5) -> dict:
    """Ecart des fenetres de choc au niveau nominal predit. Residu r = log(mesure / predit),
    standardise sur les fenetres normales (mediane, MAD)."""
    from sklearn.metrics import roc_auc_score
    r = np.log(np.asarray(y, float) / np.asarray(pred, float))
    med = np.median(r[normal]); sig = robust_sigma(r[normal])
    z = (r - med) / sig
    sh = np.asarray(shock, bool)
    return {"chocs : mesuré / prédit (médiane)": float(np.exp(np.median(r[sh]))),
            "chocs : z médian": float(np.median(z[sh])),
            "AUC chocs vs normales": float(roc_auc_score(np.r_[np.ones(sh.sum()), np.zeros(normal.sum())],
                                                          np.r_[z[sh], z[normal]])),
            f"chocs détectés (z ≥ {z_thr})": float((z[sh] >= z_thr).mean()),
            f"fausses alertes (z ≥ {z_thr})": float((z[normal] >= z_thr).mean())}


def feature_variants(X: pd.DataFrame, W: pd.DataFrame) -> dict:
    """Variantes de variables, chacune ajoutee SEULE a la base (sauf la derniere). Aucune variable
    de position. La derniere est une fuite volontaire (demonstration) : le regime du notebook est
    en partie calcule a partir des vibrations (chocs, foret d'isolement, Vrms > P90)."""
    v = X["vitesse_kmh"]; a = X["acceleration_ms2"]
    base = X.copy()
    out = {"base (6 variables du notebook)": base}
    out["+ vitesse² et vitesse³"] = base.assign(vitesse2=v ** 2, vitesse3=v ** 3)
    out["accélération et décélération séparées"] = base.drop(columns=["acceleration_ms2", "abs_acceleration"]).assign(
        acceleration_pos=a.clip(lower=0), deceleration_pos=(-a).clip(lower=0))
    inter = {f"vitesse_x_{c}": v * base[c] for c in base.columns if c.startswith(("bogie_", "motor_", "car_", "train_"))}
    out["+ interactions vitesse × capteur"] = base.assign(**inter)
    out["sans le sens de marche (ablation)"] = base.drop(columns=["sens_est"])
    out["+ régime de conduite (conditions seules)"] = base.assign(
        regime_traction=(a > 0.25).astype(int), regime_freinage=(a < -0.25).astype(int),
        regime_basse_vitesse=(v < 30).astype(int))
    out["toutes les additions sans fuite"] = out["+ vitesse² et vitesse³"].assign(
        **{c: out["+ interactions vitesse × capteur"][c] for c in inter},
        regime_traction=out["+ régime de conduite (conditions seules)"]["regime_traction"],
        regime_freinage=out["+ régime de conduite (conditions seules)"]["regime_freinage"],
        regime_basse_vitesse=out["+ régime de conduite (conditions seules)"]["regime_basse_vitesse"])
    reg = pd.get_dummies(W["regime"], prefix="regime").astype(int)
    out["+ régime complet du notebook (FUITE, démonstration)"] = base.join(reg.iloc[:, 1:])
    return out


def portion_profile(W: pd.DataFrame, pred, portion, normal) -> pd.DataFrame:
    """Profil de chaque portion tenue a l'ecart : conditions d'exploitation, chocs, contenu
    spectral et erreur du jumeau (toutes fenetres / fenetres normales)."""
    y = W["vrms"].to_numpy(); pred = np.asarray(pred, float); r = np.log(y / pred)
    portion = np.asarray(portion); normal = np.asarray(normal, bool); shock = W["shock"].to_numpy()
    rows = []
    for k in np.unique(portion):
        m = portion == k; mm = m & normal
        v = W.loc[m, "speed_kmh"]; a = W.loc[m, "accel_ms2"]; vtr = W.loc[~m, "speed_kmh"]
        rows.append({"portion (PK)": f"{int(k) * 1200}–{int(k) * 1200 + 1200}", "fenêtres": int(m.sum()),
                     "chocs": int(shock[m].sum()), "part hors normales": float((~normal[m]).mean()),
                     "vitesse médiane": float(v.median()), "écart-type vitesse": float(W.loc[mm, "speed_kmh"].std()),
                     "part < 40 km/h": float((v < 40).mean()),
                     "vitesse hors plage d'apprentissage": float(((v > vtr.quantile(.99)) | (v < vtr.quantile(.01))).mean()),
                     "part |accél.| > 0,25": float((a.abs() > .25).mean()),
                     "Vrms médian (g)": float(np.median(y[m])), "part 60–95 Hz": float(W.loc[m, "frac_60_95"].median()),
                     "dispersion log Vrms (normales)": float(np.log(y[mm]).std()),
                     "R² toutes": metrics(y[m], pred[m])["R2"], "R² normales": metrics(y[mm], pred[mm])["R2"],
                     "MAE normales": metrics(y[mm], pred[mm])["MAE"],
                     "biais normales (mesuré/prédit)": float(np.exp(np.median(r[mm]))),
                     "dispersion résidu (normales)": robust_sigma(r[mm])})
    return pd.DataFrame(rows).set_index("portion (PK)")


def residual_breakdown(W: pd.DataFrame, pred, normal, focus, by: str) -> pd.DataFrame:
    """Biais et dispersion du residu sur les fenetres normales, par modalite de `by`,
    dans la zone `focus` et ailleurs."""
    r = np.log(W["vrms"].to_numpy() / np.asarray(pred, float))
    D = W.assign(_r=r, _zone=np.where(np.asarray(focus, bool), "zone étudiée", "reste de la ligne"))[np.asarray(normal, bool)]
    out = D.groupby([by, "_zone"], observed=True)["_r"].agg(
        n="size", biais=lambda x: float(np.exp(np.median(x))), dispersion=lambda x: robust_sigma(x.to_numpy()))
    return out.unstack("_zone")


# ----------------------------------------------------------------------------------------
# 16. Reglage des hyperparametres (validation spatiale) et cout de calcul
# ----------------------------------------------------------------------------------------
def tune_twin(est, X, y, groups, grid: dict) -> pd.DataFrame:
    """Recherche sur grille des hyperparametres, chaque configuration evaluee par validation
    croisee sur des blocs spatiaux (jamais de decoupage aleatoire). Retourne MAE / RMSE / R2
    moyens par configuration, du meilleur au moins bon (MAE)."""
    import itertools
    from sklearn.base import clone
    rows = []
    for vals in itertools.product(*grid.values()):
        p = dict(zip(grid, vals))
        cv, _ = cross_validate(clone(est).set_params(**p), np.asarray(X, float), np.asarray(y, float), groups)
        rows.append({**p, "MAE": cv["MAE"].mean(), "RMSE": cv["RMSE"].mean(), "R2": cv["R2"].mean()})
    return pd.DataFrame(rows).sort_values("MAE").reset_index(drop=True)


# ----------------------------------------------------------------------------------------
# 17. Top 10 des sites a inspecter (reponse au client : ou intervenir, et pourquoi)
# ----------------------------------------------------------------------------------------
SITE_CRITERIA = {
    "sévérité (score statistique)": "score_stat_max",
    "anomalie pour la vitesse (jumeau)": "z_pct",
    "répétition (part des passages en alerte)": "part_passages_alerte",
    "confirmation (part des passages vus par les 2 bogies)": "part_2_bogies",
}


def site_candidates(st: pd.DataFrame, agents_zones: pd.DataFrame | None = None, z_min: float = 2.0) -> np.ndarray:
    """Troncons signales par au moins une methode, dans un sens au moins : classe statistique
    « Critique », ecart au jumeau median >= z_min, zone de choc, ou zone de priorite 1-2 des agents."""
    m = (st["criticite"] == "Critique") | (st["z_med"] >= z_min) | st["zone_type"].fillna("").astype(str).str.len().gt(0)
    segs = set(st.loc[m, "seg"].astype(int))
    if agents_zones is not None and len(agents_zones):
        L = CFG["seg_len_m"]
        for z in agents_zones[agents_zones["priorite"] <= 2].itertuples():
            segs |= set(range(int(z.pk_min // L), int(np.ceil(z.pk_max / L))))
    return np.array(sorted(segs), int)


def group_sites(segs: np.ndarray, max_gap: int = 1) -> list:
    """Regroupe des troncons voisins (au plus max_gap troncons d'ecart) en sites."""
    sites, cur = [], []
    for s in segs:
        if cur and s - cur[-1] > max_gap + 1:
            sites.append(cur); cur = []
        cur.append(int(s))
    if cur:
        sites.append(cur)
    return sites


def _site_evidence(W: pd.DataFrame, st: pd.DataFrame, segs: list, z_alert: float = 2.5) -> dict:
    L = CFG["seg_len_m"]
    s0, s1 = min(segs), max(segs)
    w = W[(W["seg"] >= s0) & (W["seg"] <= s1)]
    t = st[(st["seg"] >= s0) & (st["seg"] <= s1)]
    passes = w["pass_id"].nunique()
    # par passage : le troncon le plus anormal (mediane des capteurs), chocs, bogies en alerte
    zp = w.groupby(["pass_id", "seg"])["z"].median().groupby("pass_id").max()
    shock_p = w.groupby("pass_id")["shock"].any()
    al = w[w["shock"] | (w["z"] >= z_alert)]
    bog = al.groupby("pass_id")["bogie"].nunique()
    alert_p = (zp >= 2.0) | shock_p
    both = bog.reindex(zp.index).fillna(0) >= 2
    seg_z = w.groupby("seg")["z"].median()
    worst = int(seg_z.idxmax()) if len(seg_z) else s0
    ratio = float(np.exp(w.loc[w["seg"] == worst, "resid_log"].median())) if len(w) else np.nan
    lat = t["lat"].mean() if "lat" in t else np.nan
    lon = t["lon"].mean() if "lon" in t else np.nan
    return {"pk_min": s0 * L, "pk_max": (s1 + 1) * L, "longueur_m": (s1 - s0 + 1) * L, "lat": lat, "lon": lon,
            "passages": int(passes), "passages_alerte": int(alert_p.sum()), "passages_choc": int(shock_p.sum()),
            "passages_2_bogies": int(both.sum()), "fenetres_choc": int(w["shock"].sum()),
            "part_passages_alerte": float(alert_p.mean()) if passes else 0.0,
            "part_2_bogies": float(both.mean()) if passes else 0.0,
            "score_stat_max": float(t["score_stat"].max()), "criticite_max": t["criticite"].map(
                {"Faible": 0, "Moderee": 1, "Elevee": 2, "Critique": 3}).max(),
            "z_max": float(seg_z.max()) if len(seg_z) else np.nan, "mesure_sur_attendu": ratio,
            "apeak_max_g": float(w["apeak"].max()), "vitesse_med": float(w["speed_kmh"].median()),
            "capteurs": int(w["position"].nunique())}


def _site_reading(r: pd.Series) -> tuple:
    if r["passages_choc"] >= 2:
        prob = "Chocs répétés"
    elif r["passages_choc"] == 1:
        prob = "Choc isolé" + (" + vibration anormale" if r["z_max"] >= 2 else "")
    elif r["z_max"] >= 2:
        prob = "Vibration anormale pour la vitesse"
    elif r["z_max"] >= 1:
        prob = "Vibration élevée, un peu au-dessus de l'attendu"
    else:
        prob = "Vibration forte, expliquée par la vitesse"
    if r["part_passages_alerte"] >= .5 and r["passages"] >= 3 and r["passages_2_bogies"] >= 2:
        conf = "Élevée"
    elif r["part_passages_alerte"] >= .5 or r["passages_2_bogies"] >= 1:
        conf = "Moyenne"
    else:
        conf = "Faible"
    if prob.startswith("Chocs") and r["passages_2_bogies"] >= 1:
        act = "Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail)"
    elif prob.startswith("Choc"):
        act = "Inspection voie : point singulier probable ; confirmer au prochain passage"
    elif prob.startswith("Vibration anormale") and r["passages_2_bogies"] >= 1:
        act = "Inspection voie : état de surface et géométrie de la voie sur la zone"
    elif prob.startswith("Vibration anormale"):
        act = "Vérifier d'abord le capteur et le matériel roulant (un seul bogie en alerte), puis la voie"
    elif prob.startswith("Vibration élevée"):
        act = "Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate"
    else:
        act = "Pas d'intervention voie : surveiller (niveau dû à la vitesse pratiquée)"
    if r["passages"] <= 2:
        conf += f" (seulement {int(r['passages'])} passages)"
    return prob, conf, act


def rank_sites(W: pd.DataFrame, st: pd.DataFrame, agents_zones: pd.DataFrame | None = None, k: int = 10,
               criteria: dict = SITE_CRITERIA) -> pd.DataFrame:
    """Sites a inspecter. Chaque critere est une valeur entre 0 et 1, comparable sur toute la ligne :
    score statistique (deja un rang centile sur la ligne), rang centile de l'ecart au jumeau parmi tous
    les troncons, part des passages en alerte, part des passages vus par les 2 bogies. Score du site =
    moyenne des criteres (poids egaux, aucun reglage a la main). W doit porter les ecarts au jumeau
    (colonnes z, resid_log)."""
    sites = group_sites(site_candidates(st, agents_zones))
    S = pd.DataFrame([_site_evidence(W, st, s) for s in sites])
    if not len(S):
        return S
    zl = np.sort(st["z_med"].dropna().to_numpy())
    S["z_pct"] = np.searchsorted(zl, S["z_max"].to_numpy(), side="right") / max(len(zl), 1)
    S["score_site"] = S[list(criteria.values())].mean(axis=1)
    S = S.sort_values(["score_site", "passages", "z_max"], ascending=False).reset_index(drop=True)
    S.index = S.index + 1; S.index.name = "rang"
    S[["probleme", "confiance", "action"]] = S.apply(lambda r: pd.Series(_site_reading(r)), axis=1)
    # Decision : on envoie une equipe quand la preuve porte sur la voie (choc mesure ou niveau anormal
    # pour la vitesse, z >= 2) ; sinon le site reste dans la liste mais a surveiller.
    S["decision"] = np.where(S["probleme"].str.startswith(("Choc", "Vibration anormale")), "Inspecter", "Surveiller")
    S["preuves"] = S.apply(lambda r: (
        f"{r.passages_alerte}/{r.passages} passages en alerte ; chocs sur {r.passages_choc}/{r.passages} ; "
        f"2 bogies sur {r.passages_2_bogies}/{r.passages} ; niveau ×{r.mesure_sur_attendu:.1f} l'attendu (z = {r.z_max:.1f}) ; "
        f"a_peak max {r.apeak_max_g:.2f} g à {r.vitesse_med:.0f} km/h"), axis=1)
    if agents_zones is not None and len(agents_zones):
        def _ag(r):
            m = agents_zones[(agents_zones["pk_min"] <= r.pk_max + 20) & (agents_zones["pk_max"] >= r.pk_min - 20)]
            if not len(m):
                return "–"
            b = m.sort_values("priorite").iloc[0]
            return f"P{int(b.priorite)} · {b.verdict}"
        S["verdict_agents"] = S.apply(_ag, axis=1)
    S.attrs["n_candidats"] = len(S)
    return S if k is None else S.head(k).assign(n_sites_candidats=len(S))


def site_ranking_stability(W, st, agents_zones=None, k: int = 10) -> pd.DataFrame:
    """Le top k change-t-il si l'on retire un des criteres ? (recouvrement avec le top k complet)"""
    full = rank_sites(W, st, agents_zones, k=None)
    key = lambda d: set(zip(d["pk_min"], d["pk_max"]))
    ref = key(full.head(k))
    rows = []
    for name in SITE_CRITERIA:
        crit = {n: c for n, c in SITE_CRITERIA.items() if n != name}
        d = full.copy()
        d["s"] = d[list(crit.values())].mean(axis=1)
        rows.append({"critère retiré": name, f"sites communs au top {k}": len(ref & key(d.nlargest(k, "s")))})
    return pd.DataFrame(rows).set_index("critère retiré")


def plot_site_heatmap(W: pd.DataFrame, sites: pd.DataFrame, thr: dict | None = None, stops: pd.DataFrame | None = None,
                      path: str | None = None, z_hi: float = 2.0):
    """Carte de chaleur lisible PK x passage, avec les sites du top 10.
    Chaque case (passage, troncon de 20 m) prend un seul etat : choc, vibration plus forte que prevu (z >= z_hi),
    normal ou non mesure. Les passages sont groupes par journee. En bas : part des passages avec un choc,
    troncon par troncon. Un defaut de voie apparait comme une bande verticale rouge qui revient a chaque passage."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap, BoundaryNorm
    from matplotlib.patches import Patch
    L = CFG["seg_len_m"]
    segs = np.arange(int(W["seg"].min()), int(W["seg"].max()) + 1)
    P = W.groupby("pass_id").agg(t=("t_start", "min")).sort_values("t")
    day = pd.to_datetime(P["t"], unit="s", utc=True).dt.tz_convert("Europe/Paris")
    P["day"] = day.dt.strftime("%Y-%m-%d").to_numpy()
    zmed = W.groupby(["pass_id", "seg"])["z"].median().unstack().reindex(index=P.index, columns=segs)
    shk = W.groupby(["pass_id", "seg"])["shock"].any().unstack().reindex(index=P.index, columns=segs)
    meas = zmed.notna() | shk.notna()
    code = np.where(~meas, 1, 2).astype(float)                       # 1 non mesure, 2 normal
    code[(zmed >= z_hi).to_numpy()] = 3                                # plus fort que prevu
    code[(shk.astype(float) > 0).to_numpy()] = 4                # choc
    # journees separees par une ligne vide
    rows, ylab, groups, r0 = [], [], [], 0
    for d, g in P.groupby("day", sort=False):
        if rows:
            rows.append(np.zeros(len(segs))); ylab.append(""); r0 += 1
        idx = [P.index.get_loc(i) for i in g.index]
        rows += [code[i] for i in idx]
        ylab += [str(i + 1) for i in idx]
        dd = pd.Timestamp(d)
        groups.append((r0, r0 + len(idx) - 1, f"{dd.day} {['janv.', 'févr.', 'mars', 'avril', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'][dd.month - 1]}", len(idx)))
        r0 += len(idx)
    M = np.vstack(rows)
    cmap = ListedColormap(["#ffffff", "#d6d8de", "#f4f5f7", "#f5a623", "#d0021b"])
    norm = BoundaryNorm([-.5, .5, 1.5, 2.5, 3.5, 4.5], cmap.N)
    km = lambda m: m / 1000.0
    ext = [km(segs[0] * L), km((segs[-1] + 1) * L), len(M) - .5, -.5]

    fig, (ax, axb) = plt.subplots(2, 1, figsize=(16, 9), sharex=True, gridspec_kw=dict(height_ratios=[4.2, 1], hspace=.08))
    ax.imshow(M, aspect="auto", cmap=cmap, norm=norm, extent=ext, interpolation="nearest")
    # sites : bande de fond legere + pastille numerotee (rouge = inspecter, gris = surveiller)
    span = ext[1] - ext[0]
    prev_c, prev_lvl = -np.inf, 1
    for r, s in sites.assign(c=(sites.pk_min + sites.pk_max) / 2).sort_values("c").iterrows():
        insp = s.get("decision", "Inspecter") == "Inspecter"
        col = "#d0021b" if insp else "#7a7f8a"
        for a_ in (ax, axb):
            a_.axvspan(km(s.pk_min), km(s.pk_max), color=col, alpha=.07, lw=0, zorder=0)
            a_.axvline(km(s.pk_min), color=col, lw=.6, alpha=.5); a_.axvline(km(s.pk_max), color=col, lw=.6, alpha=.5)
        c = km(s.c)
        lvl = 1 - prev_lvl if c - prev_c < 0.03 * span else 0
        prev_c, prev_lvl = c, lvl
        rk = s.get("rang", r)
        ax.annotate(f"{int(rk)}", (c, -.5), xytext=(0, 4 + 17 * lvl), textcoords="offset points", ha="center", va="bottom",
                    fontsize=11, fontweight="bold", color="white",
                    bbox=dict(boxstyle="circle,pad=0.3", fc=col, ec="white", lw=1), annotation_clip=False)
    ax.set_yticks(range(len(M)), [l if l and (int(l) % 5 == 0 or int(l) == 1) else "" for l in ylab], fontsize=9)
    ax.tick_params(axis="y", length=0)
    for a0, a1, name, n in groups:
        ax.annotate(f"{name}\n{n} passages", xy=(0, (a0 + a1) / 2), xycoords=("axes fraction", "data"), xytext=(-34, 0),
                    textcoords="offset points", ha="right", va="center", fontsize=10.5, fontweight="bold", color="#333")
    ax.set_ylabel("passage", fontsize=10, labelpad=2)
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.legend(handles=[Patch(fc="#d0021b", label="choc"), Patch(fc="#f5a623", label=f"plus fort que prévu pour la vitesse (z ≥ {z_hi:g})"),
                       Patch(fc="#f4f5f7", ec="#ccc", label="normal"), Patch(fc="#d6d8de", label="non mesuré")],
              loc="lower center", bbox_to_anchor=(.5, .005), ncol=4, fontsize=10.5, frameon=False)
    # en bas : repetition des chocs
    share = ((shk.astype(float) > 0).astype(float).sum() / meas.sum().replace(0, np.nan)).to_numpy()
    axb.bar(km((segs + .5) * L), np.nan_to_num(share) * 100, width=km(L), color="#d0021b", lw=0)
    axb.set_ylim(0, 100); axb.set_yticks([0, 50, 100], ["0", "50", "100 %"], fontsize=9)
    axb.set_ylabel("passages\navec choc", fontsize=10)
    axb.grid(axis="y", color="#e5e5e5", lw=.8); axb.set_axisbelow(True)
    for k in ("top", "right"):
        axb.spines[k].set_visible(False)
    axb.set_xlabel("position sur la ligne (km)", fontsize=10.5)
    axb.set_xlim(ext[0], ext[1])
    fig.suptitle("Une bande rouge verticale = un choc au même endroit à chaque passage : c’est la voie, pas le train",
                 x=.5, y=.985, fontsize=14, fontweight="bold")
    fig.text(.5, .945, "Une ligne par passage, groupés par journée · pastilles = sites du top 10 (rouge : inspecter, gris : surveiller)",
             ha="center", fontsize=10.5, color="#555")
    fig.subplots_adjust(left=.11, right=.985, top=.88, bottom=.12)
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


def site_profile(W: pd.DataFrame, z_hi: float = 2.0, bin_m: float = 100.0) -> pd.DataFrame:
    """Profil de la ligne par tranche de bin_m metres : part des passages mesures avec un choc (sh) et avec
    une vibration plus forte que prevu par le jumeau (hi, z median >= z_hi). Chaque tranche prend la valeur
    de son pire troncon de 20 m, pour que les defauts courts restent visibles."""
    g = W.groupby(["pass_id", "seg"]).agg(sh=("shock", "any"), z=("z", "median"))
    per = g.groupby("seg").agg(sh=("sh", "mean"), hi=("z", lambda v: float((v >= z_hi).mean())))
    k = max(1, int(round(bin_m / CFG["seg_len_m"])))
    per = per.groupby(per.index // k).max()
    per.index = per.index * bin_m
    per.index.name = "pk"
    return per


def plot_site_profile(W: pd.DataFrame, sites: pd.DataFrame, z_hi: float = 2.0, bin_m: float = 100.0, path: str | None = None):
    """Profil de la ligne avec les sites du top 10. Au-dessus de l'axe : part des passages avec un choc ;
    au-dessous : part des passages plus forts que prevu pour la vitesse (jumeau). Un defaut de voie sur se lit
    par une barre haute des deux cotes, au meme endroit."""
    import matplotlib.pyplot as plt
    per = site_profile(W, z_hi, bin_m)
    km = per.index.to_numpy() / 1000.0
    w = bin_m / 1000.0 * .9
    fig, ax = plt.subplots(figsize=(16, 6.2))
    for r, s in sites.iterrows():
        col = "#d0021b" if s.get("decision", "Inspecter") == "Inspecter" else "#7a7f8a"
        ax.axvspan(s.pk_min / 1000, s.pk_max / 1000, color=col, alpha=.08, lw=0)
    ax.bar(km + w / 2, per["sh"] * 100, width=w, color="#d0021b", label="passages avec un choc")
    ax.bar(km + w / 2, -per["hi"] * 100, width=w, color="#f5a623", label=f"passages plus forts que prévu pour la vitesse (jumeau, z ≥ {z_hi:g})")
    ax.axhline(0, color="#333", lw=1)
    ax.set_ylim(-105, 135); ax.set_yticks([-100, -50, 0, 50, 100], ["100 %", "50 %", "0", "50 %", "100 %"])
    ax.set_xlim(0, km.max() + bin_m / 1000)
    ax.text(.005, .97, "▲ passages avec un choc", transform=ax.transAxes, fontsize=11, fontweight="bold", va="top")
    ax.text(.205, .02, f"▼ passages plus forts que prévu pour la vitesse (jumeau, z ≥ {z_hi:g})", transform=ax.transAxes, fontsize=11, fontweight="bold")
    span, placed = km.max(), []
    for r, s in sites.assign(c=(sites.pk_min + sites.pk_max) / 2000).sort_values("c").iterrows():
        col = "#d0021b" if s.get("decision", "Inspecter") == "Inspecter" else "#7a7f8a"
        lvl = 0
        while any(abs(s.c - px) < .025 * span and pl == lvl for px, pl in placed):
            lvl += 1
        placed.append((s.c, lvl))
        ax.annotate(f"{int(s.get('rang', r))}", (s.c + lvl * .025 * span, 112), ha="center", va="center", fontsize=11, fontweight="bold",
                    color="white", bbox=dict(boxstyle="circle,pad=0.3", fc=col, ec="white", lw=1))
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5", lw=.8); ax.set_axisbelow(True)
    ax.set_xlabel("position sur la ligne (km)", fontsize=11)
    ax.set_title("Où les chocs reviennent : une barre haute des deux côtés, au même endroit, c’est la voie\n"
                 f"barres de {bin_m:g} m · pastilles = sites du top 10 (rouge : inspecter, gris : surveiller)", fontsize=13, loc="left")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


# ================================================================================================
# 18. Explicabilite SHAP du jumeau numerique
# ================================================================================================
SHAP_LABELS = {"vitesse_kmh": "vitesse", "acceleration_ms2": "accélération (signée)", "abs_acceleration": "|accélération|",
               "sens_est": "sens de circulation", "bogie_B2": "capteur sur le bogie B2", "motor_TM2": "capteur sur le moteur TM2"}
SHAP_GROUPS = {"vitesse": ["vitesse_kmh"], "traction / freinage": ["acceleration_ms2", "abs_acceleration"],
               "sens de circulation": ["sens_est"], "position du capteur": ["bogie_B2", "motor_TM2"]}


def twin_shap(model, X: pd.DataFrame):
    """Valeurs SHAP exactes (TreeSHAP) du jumeau, en unites de log Vrms : pour chaque fenetre,
    log(Vrms attendu) = valeur de base + somme des contributions des variables.
    Une contribution phi vaut un facteur multiplicatif exp(phi) sur le niveau attendu."""
    import shap
    est = model.est if hasattr(model, "est") else model
    ex = shap.TreeExplainer(est)
    sv = ex(np.asarray(X, float))
    sv.feature_names = list(X.columns)
    base = float(np.ravel(ex.expected_value)[0])
    err = float(np.abs(sv.values.sum(1) + base - est.predict(np.asarray(X, float))).max())
    return sv, base, err


def plot_shap_global(sv, X: pd.DataFrame, path: str | None = None, max_points: int = 4000, seed: int = 0):
    """Gauche : effet moyen de chaque variable (|SHAP| moyen, en % du niveau attendu).
    Droite : nuage SHAP (beeswarm), une fenetre = un point, couleur = valeur de la variable."""
    import matplotlib.pyplot as plt
    V = sv.values
    cols = list(X.columns)
    order = np.argsort(np.abs(V).mean(0))
    eff = (np.exp(np.abs(V).mean(0)) - 1) * 100
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(V), min(max_points, len(V)), replace=False)
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.6), gridspec_kw=dict(width_ratios=[1, 1.6]))
    ax = axes[0]
    ax.barh([SHAP_LABELS.get(cols[j], cols[j]) for j in order], eff[order], color="#1565c0")
    for k, j in enumerate(order):
        ax.text(eff[j], k, f"  {eff[j]:.0f} %", va="center", fontsize=9)
    ax.set_xlabel("effet moyen sur le niveau attendu (± %)"); ax.set_title("Ce qui fait varier le niveau nominal (|SHAP| moyen)")
    ax.set_xlim(0, eff.max() * 1.25)
    ax = axes[1]
    for k, j in enumerate(order):
        x = X.iloc[idx, j].to_numpy(float)
        lo, hi = np.nanpercentile(x, [2, 98])
        c = np.clip((x - lo) / (hi - lo if hi > lo else 1), 0, 1)
        ax.scatter((np.exp(V[idx, j]) - 1) * 100, k + rng.uniform(-.28, .28, len(idx)), c=c, cmap="coolwarm", s=5, alpha=.6, lw=0)
    ax.axvline(0, color="#555", lw=.8)
    ax.set_yticks(range(len(order)), [SHAP_LABELS.get(cols[j], cols[j]) for j in order])
    ax.set_xlabel("contribution au niveau attendu de la fenêtre (%)")
    ax.set_title("Une fenêtre = un point · bleu = valeur basse, rouge = valeur haute")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


def shap_site_breakdown(W: pd.DataFrame, sv, base: float, sites: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque site, sur son troncon de 20 m le plus anormal (z median le plus fort, celui qui
    sert de preuve) : niveau de reference du jumeau, facteur apporte par chaque groupe de variables
    (moyenne des SHAP sur les fenetres du troncon), niveau attendu, niveau mesure, et l'ecart que
    les conditions de circulation n'expliquent pas (moyennes geometriques)."""
    L = CFG["seg_len_m"]
    cols = list(sv.feature_names)
    V = pd.DataFrame(sv.values, columns=cols, index=W.index)
    rows = []
    for rk, s in sites.iterrows():
        ms = (W["seg"] >= int(s.pk_min // L)) & (W["seg"] < int(np.ceil(s.pk_max / L)) + (s.pk_max == s.pk_min))
        if not ms.any():
            continue
        worst = int(W[ms].groupby("seg")["z"].median().idxmax())
        m = W["seg"] == worst
        phi = V[m].mean()
        r = {"rang": rk, "site": f"PK {s.pk_min:.0f}–{s.pk_max:.0f}", "troncon": f"PK {worst * L:.0f}–{(worst + 1) * L:.0f}",
             "decision": s.get("decision", ""), "passages_choc": int(s.get("passages_choc", 0)),
             "fenetres": int(m.sum()), "reference_g": float(np.exp(base))}
        for g, cs in SHAP_GROUPS.items():
            r[f"facteur {g}"] = float(np.exp(phi[[c for c in cs if c in cols]].sum()))
        r["attendu_g"] = float(np.exp(base + phi.sum()))
        r["mesure_g"] = float(np.exp(np.log(W.loc[m, "vrms"]).mean()))
        r["ecart_non_explique"] = r["mesure_g"] / r["attendu_g"]
        r["vitesse_moy_kmh"] = float(W.loc[m, "speed_kmh"].mean())
        rows.append(r)
    return pd.DataFrame(rows).set_index("rang")


def shap_site_sentence(r) -> str:
    fac = {g: r[f"facteur {g}"] for g in SHAP_GROUPS}
    main = max(fac, key=lambda g: abs(np.log(fac[g])))
    pct = lambda f: f"{(f - 1) * 100:+.0f} %"
    verdict = ("les conditions de circulation n'expliquent pas cet excès : la cause est à chercher sur la voie"
               if r["ecart_non_explique"] >= 1.5 else
               "l'excès reste modéré : à confirmer sur d'autres passages" if r["ecart_non_explique"] >= 1.15 else
               "le niveau s'explique par les conditions de circulation")
    if r.get("passages_choc", 0) and r["ecart_non_explique"] < 1.5:
        verdict += (f" ; la preuve d'inspection est ici le choc (vu sur {r['passages_choc']} passage(s)), "
                    "une impulsion brève que le niveau moyen sur 20 m dilue")
    return (f"**{r['site']}** (tronçon {r['troncon'][3:]}) : le jumeau attend {r['attendu_g']:.3f} g (référence {r['reference_g']:.3f} g ; {main} {pct(fac[main])}, "
            + ", ".join(f"{g} {pct(f)}" for g, f in fac.items() if g != main)
            + f") ; mesuré {r['mesure_g']:.3f} g, soit **×{r['ecart_non_explique']:.1f}** : {verdict}.")


def plot_shap_sites(B: pd.DataFrame, path: str | None = None):
    """Cascade par site : reference -> facteurs des conditions de circulation -> attendu -> mesure.
    Echelle logarithmique : chaque barre est un facteur multiplicatif."""
    import matplotlib.pyplot as plt
    n = len(B)
    fig, axes = plt.subplots(1, n, figsize=(4.2 * n, 4.6), sharey=True, squeeze=False)
    groups = list(SHAP_GROUPS)
    for ax, (rk, r) in zip(axes[0], B.iterrows()):
        lv = r["reference_g"]
        labels, xs = ["référence"], 0
        ax.bar(0, lv, color="#9e9e9e", width=.6)
        for k, g in enumerate(groups, start=1):
            f = r[f"facteur {g}"]
            new = lv * f
            ax.bar(k, new - lv, bottom=lv, color="#e53935" if f > 1 else "#1e88e5", width=.6)
            ax.text(k, max(lv, new), f"{(f - 1) * 100:+.0f}%", ha="center", va="bottom", fontsize=8)
            labels.append({"traction / freinage": "traction\nfreinage", "sens de circulation": "sens",
                           "position du capteur": "capteur"}.get(g, g))
            lv = new
        k = len(groups) + 1
        ax.bar(k, r["attendu_g"], color="#43a047", width=.6); labels.append("attendu\n(jumeau)")
        ax.bar(k + 1, r["mesure_g"], color="#212121", width=.6); labels.append("mesuré")
        ax.annotate("", xy=(k + 1, r["mesure_g"]), xytext=(k + 1, r["attendu_g"]),
                    arrowprops=dict(arrowstyle="->", color="#ff6f00", lw=2))
        ax.text(k + 1, r["mesure_g"] * 1.06, f"×{r['ecart_non_explique']:.1f}\nnon expliqué", ha="center", va="bottom",
                fontsize=9, color="#e65100", fontweight="bold")
        ax.set_yscale("log"); ax.set_xticks(range(len(labels)), labels, fontsize=7.5)
        ax.set_title(f"{rk}. {r['troncon']} ({r['vitesse_moy_kmh']:.0f} km/h)", fontsize=10)
        ax.grid(axis="y", alpha=.3)
    axes[0][0].set_ylabel("Vrms (g, échelle log)")
    ymax = max(B["mesure_g"].max(), B["attendu_g"].max()) * 1.8
    axes[0][0].set_ylim(B[["reference_g", "attendu_g", "mesure_g"]].min().min() * 0.5, ymax)
    fig.suptitle("Pourquoi inspecter ces sites ? Le jumeau explique le niveau attendu (SHAP) ; l'écart restant pointe vers la voie", fontsize=11)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


# ================================================================================================
# 19. Generalisation a une nouvelle rame (dataset du samedi) et comparaison des rames
# ================================================================================================
def _sensor_id(W: pd.DataFrame) -> pd.Series:
    return "T" + W["train"].astype(str) + "-" + W["bogie"].astype(str) + "-" + W["motor"].astype(str)


def new_train_test(W: pd.DataFrame, est, train_ref, cal_s: float = 3600.0, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Le jumeau appris sur une rame (train_ref) predit-il une autre rame ?
    1. transfert direct : modele appris sur la rame de reference seule, applique tel quel ;
    2. + calibration : un seul facteur par capteur, estime sur la 1re heure de la nouvelle rame
       (mediane du rapport mesure / predit), puis evaluation sur le reste de la journee ;
    3. plafond : jumeau appris sur la nouvelle rame elle-meme (validation sur 5 blocs spatiaux).
    Retourne (tableau global, R2 par capteur)."""
    ref = (W["train"] == train_ref).to_numpy(); new = ~ref
    sid = _sensor_id(W)
    X_ref, lv = make_features(W[ref])
    X = make_features(W, lv)[0].to_numpy(float)
    y = W["vrms"].to_numpy()
    m = LogTargetModel(est).fit(X[ref], y[ref])
    p = m.predict(X)
    t = W["t_start"].to_numpy(); t0 = t[new].min()
    cal = new & (t < t0 + cal_s); ev = new & (t >= t0 + cal_s)
    r = pd.Series(np.log(y / p), index=W.index)
    off = r[cal].groupby(sid[cal]).median()
    pc = p * np.exp(sid.map(off).fillna(0).to_numpy())
    Xn_, _ = make_features(W[new])
    g = spatial_blocks(W[new], 5)
    _, oof = cross_validate(est, Xn_.to_numpy(float), y[new], g)
    p_ceil = np.full(len(W), np.nan); p_ceil[new] = oof
    rows, per = [], {}
    for lab, pp in [("transfert direct (rame de référence seule)", p),
                    ("+ calibration : 1 facteur par capteur, estimé sur la 1re heure", pc),
                    ("plafond : jumeau appris sur la nouvelle rame (5 blocs spatiaux)", p_ceil)]:
        rows.append(dict(methode=lab, **metrics(y[ev], pp[ev])))
        per[lab] = {s: metrics(y[ev & (sid == s).to_numpy()], pp[ev & (sid == s).to_numpy()])["R2"] for s in sorted(sid[new].unique())}
    T = pd.DataFrame(rows).set_index("methode")
    T.attrs.update(facteurs=np.exp(off).to_dict(), n_cal=int(cal.sum()), n_eval=int(ev.sum()))
    return T, pd.DataFrame(per).T


def train_comparison(W: pd.DataFrame, v_lo: float = 60.0, v_hi: float = 85.0) -> pd.DataFrame:
    """Meme troncon, meme plage de vitesse : rapport des Vrms medians entre les rames, capteur par
    capteur (meme bogie et meme moteur ; B1-TM1, absent de la rame de reference, compare a B1-TM2).
    La voie etant la meme, un rapport eloigne de 1 vient du materiel roulant (ou du montage du capteur)."""
    sid = _sensor_id(W)
    f = W.assign(sid=sid)[W["speed_kmh"].between(v_lo, v_hi)]
    trains = sorted(f["train"].unique())
    pv = f.pivot_table(index="seg", columns="sid", values="vrms", aggfunc="median")
    rows = []
    if len(trains) < 2:
        return pd.DataFrame()
    ref_t = trains[-1] if (W["train"] == trains[-1]).sum() < (W["train"] == trains[0]).sum() else trains[0]
    for s in [c for c in pv.columns if not c.startswith(f"T{ref_t}-")]:
        pos = s.split("-", 1)[1]
        ref = f"T{ref_t}-{pos}" if f"T{ref_t}-{pos}" in pv.columns else f"T{ref_t}-{pos.split('-')[0]}-TM2"
        if ref not in pv.columns:
            ref = next(c for c in pv.columns if c.startswith(f"T{ref_t}-"))
        q = (pv[s] / pv[ref]).dropna()
        if len(q) < 10:
            continue
        rows.append({"capteur": s, "comparé à": ref, "rapport médian": q.median(), "IQR bas": q.quantile(.25),
                     "IQR haut": q.quantile(.75), "tronçons communs": len(q)})
    return pd.DataFrame(rows).set_index("capteur")


def plot_train_speed_curves(W: pd.DataFrame, path: str | None = None):
    """Vrms median par plage de vitesse, un trait par capteur, les deux rames superposees."""
    import matplotlib.pyplot as plt
    sid = _sensor_id(W)
    edges = np.arange(10, 100, 5)
    mid = (edges[:-1] + edges[1:]) / 2
    fig, ax = plt.subplots(figsize=(10, 4.8))
    cols = {"B1-TM1": "#1b9e77", "B1-TM2": "#7570b3", "B2-TM1": "#d95f02", "B2-TM2": "#e7298a"}
    for s in sorted(sid.unique()):
        g = W[sid == s]
        b = pd.cut(g["speed_kmh"], edges)
        med = g.groupby(b, observed=False)["vrms"].median().to_numpy()
        n = g.groupby(b, observed=False).size().to_numpy()
        med[n < 30] = np.nan
        pos = s.split("-", 1)[1]
        ax.plot(mid, med, "-" if s.startswith("T1") else "--", color=cols.get(pos, "#555"), lw=2 if s.startswith("T1") else 1.4,
                marker="o" if s.startswith("T1") else None, ms=3, label=s)
    ax.set_xlabel("vitesse (km/h)"); ax.set_ylabel("Vrms médian (g)")
    ax.set_title("Même ligne, deux rames : niveau vibratoire selon la vitesse, capteur par capteur (trait plein = rame 1, pointillé = rame 2)")
    ax.legend(ncol=2, fontsize=8); ax.grid(alpha=.3)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


# ----------------------------------------------------------------------------- figures lisibles (notebook v2)
def split_sessions(times, gap_h: float = 6.0):
    """Coupe une serie d'instants en journees de mesure (trou de plus de gap_h heures = nouvelle journee)."""
    t = pd.Series(pd.to_datetime(pd.Series(times).dropna().to_numpy())).sort_values().reset_index(drop=True)
    cut = t.diff() > pd.Timedelta(hours=gap_h)
    return list(zip([t.iloc[0]] + list(t[cut]), list(t.shift(1)[cut]) + [t.iloc[-1]]))


def session_axes(sessions, nrows: int = 1, figsize=(15, 5), min_width_s: float = 9000):
    """Un panneau par journee, largeur proportionnelle a sa duree : l'axe du temps saute le mois sans mesure."""
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    w = [max((e - s).total_seconds(), min_width_s) for s, e in sessions]
    fig, axes = plt.subplots(nrows, len(sessions), figsize=figsize, sharey="row", squeeze=False,
                             gridspec_kw={"width_ratios": w, "wspace": 0.06})
    for j, (s, e) in enumerate(sessions):
        pad = max((e - s) * 0.02, pd.Timedelta(minutes=5))
        for i in range(nrows):
            ax = axes[i, j]
            ax.set_xlim(s - pad, e + pad)
            short = (e - s) < pd.Timedelta(hours=3)
            ax.xaxis.set_major_locator(mdates.MinuteLocator(byminute=[0, 30]) if short else mdates.AutoDateLocator(minticks=3, maxticks=7))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            if j:
                ax.tick_params(labelleft=False)
                ax.spines["left"].set_linestyle((0, (2, 2)))
        axes[0, j].set_title(f"{s:%d/%m/%Y}  {s:%H:%M} → {e:%H:%M}" if s.date() == e.date() else f"{s:%d/%m %H:%M} → {e:%d/%m %H:%M}",
                             fontsize=10, color="#444")
    return fig, axes


def plot_top10_criteria(sites: pd.DataFrame, criteria: dict = SITE_CRITERIA, path: str | None = None):
    """Top 10 lisible : une barre par site, decoupee selon la part de chacun des 4 criteres dans le score."""
    import matplotlib.pyplot as plt
    S = sites.sort_values("rang").reset_index(drop=True)
    cols = ["#b71c1c", "#ef6c00", "#1565c0", "#2e7d32"]
    fig, ax = plt.subplots(figsize=(13, 0.55 * len(S) + 1.8))
    y = np.arange(len(S))[::-1]
    left = np.zeros(len(S))
    for (name, c), col in zip(criteria.items(), cols):
        v = S[c].clip(0, 1).to_numpy() / len(criteria)
        ax.barh(y, v, left=left, color=col, height=0.62, label=name, edgecolor="white", lw=.6)
        left += v
    for k, r in S.iterrows():
        ins = r["decision"] == "Inspecter"
        ax.text(-0.01, y[k], f"{int(r['rang'])}.  PK {r['pk_min']:.0f}–{r['pk_max']:.0f}", ha="right", va="center", fontsize=10,
                fontweight="bold" if ins else "normal")
        ax.text(left[k] + 0.01, y[k], f"{r['score_site']:.2f}  ·  {r['decision'].lower()}  ·  {r['probleme']}", va="center", fontsize=9,
                color="#b71c1c" if ins else "#555")
    ax.set_yticks([]); ax.set_xlim(0, 1.45); ax.set_xticks([0, .25, .5, .75, 1])
    ax.set_xlabel("score du site = moyenne des 4 critères (chacun entre 0 et 1, poids égaux)")
    ax.spines["left"].set_visible(False); ax.grid(axis="y", visible=False)
    ax.set_title("Top 10 des sites à inspecter : ce qui fait monter chaque site", loc="left", fontsize=12, pad=34)
    ax.legend(ncol=4, loc="lower left", fontsize=8.5, frameon=False, bbox_to_anchor=(0.0, 1.0), handlelength=1.2, columnspacing=1.2)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig


def plot_consequence_tree(levels: list, path: str | None = None, title: str = ""):
    """Arbre de consequences : colonnes = ordre des effets ; chaque noeud (texte, signe, parent) ; signe '+', '-' ou '?'."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    col = {"+": ("#e8f5e9", "#2e7d32"), "-": ("#ffebee", "#c62828"), "?": ("#f5f5f5", "#616161"), "0": ("#e3f2fd", "#1565c0")}
    nmax = max(len(l) for l in levels)
    fig, ax = plt.subplots(figsize=(4.4 * len(levels), 1.15 * nmax + 1.2))
    ax.set_xlim(0, len(levels)); ax.set_ylim(0, nmax); ax.axis("off")
    pos = {}
    bw, bh = 0.86, 0.78
    for i, lvl in enumerate(levels):
        off = (nmax - len(lvl)) / 2
        for j, (txt, sign, parent) in enumerate(lvl):
            x, y = i + 0.07, nmax - off - j - 0.89
            fc, ec = col.get(sign, col["?"])
            ax.add_patch(FancyBboxPatch((x, y), bw, bh, boxstyle="round,pad=0.01,rounding_size=0.06", fc=fc, ec=ec, lw=1.3))
            import textwrap
            ax.text(x + bw / 2, y + bh / 2, textwrap.fill(txt, 38), ha="center", va="center", fontsize=8.6, color="#222", linespacing=1.15)
            pos[(i, j)] = (x, y)
            if parent is not None:
                px, py = pos[(i - 1, parent)]
                ax.annotate("", xy=(x, y + bh / 2), xytext=(px + bw, py + bh / 2),
                            arrowprops=dict(arrowstyle="-|>", color="#888", lw=1, shrinkA=1, shrinkB=1, connectionstyle="arc3,rad=0"))
    for i, lab in enumerate(["Le projet", "Effets directs", "Effets indirects", "Effets systémiques"][:len(levels)]):
        ax.text(i + 0.5, nmax + 0.05, lab, ha="center", va="bottom", fontsize=10, fontweight="bold", color="#444")
    if title:
        ax.set_title(title, loc="left", fontsize=12, pad=26)
    hand = [plt.Rectangle((0, 0), 1, 1, fc=col[k][0], ec=col[k][1]) for k in ["+", "-", "?"]]
    ax.legend(hand, ["effet favorable", "effet défavorable (dont effets rebonds)", "incertain, à mesurer"], loc="lower center",
              bbox_to_anchor=(0.5, -0.08), ncol=3, frameon=False, fontsize=9)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=130, bbox_inches="tight")
    return fig
