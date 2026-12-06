from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
import hashlib
import os
import re

import numpy as np
import pandas as pd
import pyarrow as pa
from pyarrow import parquet
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from IPython.display import display

PROJECT = Path.cwd()
PARENT = next(
    (p for p in (PROJECT, *list(PROJECT.parents)[:3])
     if (p / "transfer-01a23fcf").is_dir() or (p / "Dataset Samedi").is_dir()),
    PROJECT.parent,
)
SOURCE_DIRS = {
    "vendredi": Path(os.getenv("RAILGUARD_DATA_DIR", str(PARENT / "transfer-01a23fcf"))),
    "samedi": Path(os.getenv("RAILGUARD_SATURDAY_DIR", str(PARENT / "Dataset Samedi"))),
}
OUT = PROJECT / "donnees_preparees_vendredi_samedi"
TIMEZONE = "Europe/Paris"
UTC_MIN = pd.Timestamp("2000-01-01", tz="UTC").value // 1_000_000
UTC_MAX = pd.Timestamp("2100-01-01", tz="UTC").value // 1_000_000
SAMPLE_MS, FRAME_MS = 5, 100
SAMPLES_PER_FRAME = FRAME_MS // SAMPLE_MS
CHUNK_ROWS = 240_000
SPEED_LIMIT = 100.0
POSITION_JUMP_LIMIT = 140.0

ACC1 = ["accx1", "accy1", "accz1"]
GYRO = ["gyrx1", "gyry1", "gyrz1"]
ACC2 = ["accx2", "accy2", "accz2"]
SIGNALS = ACC1 + GYRO + ACC2
THERMAL = ["T_thermo1", "T_thermo2", "T_thermo3"]
CONTEXT = ["latitude", "longitude", "altitude", "speed", "vcell", "temperature", *THERMAL, "error"]
VALUES = ["time", *SIGNALS, *CONTEXT]
SCHEMA = ["sync_point", *VALUES]
PATTERN = re.compile(r"Metro de Pau (?P<date_lot>\d{4}-\d{2}-\d{2}) (?P<rame>\d+) (?P<capteur>[\w-]+)")

# %%

@contextmanager
def open_source(path, member):
    if member:
        with ZipFile(path) as archive, archive.open(member) as stream:
            yield stream
    else:
        with path.open("rb") as stream:
            yield stream


def inventory(source_dirs):
    rows = []
    seen = {}
    for lot, root in source_dirs.items():
        files = sorted(root.rglob("Metro de Pau*.csv")) + sorted(root.rglob("Metro de Pau*.zip"))
        if not files:
            raise FileNotFoundError(f"Lot {lot} introuvable dans {root}. Vérifiez SOURCE_DIRS.")
        for path in files:
            members = [("", path.stem)]
            if path.suffix.casefold() == ".zip":
                with ZipFile(path) as archive:
                    members = [(m.filename, PurePosixPath(m.filename).stem) for m in archive.infolist()
                               if not m.is_dir() and m.filename.casefold().endswith(".csv")]
                if not members:
                    raise ValueError(f"Aucun CSV dans l’archive {path.name}.")
            for member, stem in members:
                match = PATTERN.fullmatch(stem)
                if not match:
                    raise ValueError(f"Nomenclature non reconnue : {stem}")
                with open_source(path, member) as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                duplicate = digest in seen
                if duplicate and seen[digest] != lot:
                    raise ValueError(f"Copie identique présente dans deux lots : {stem}")
                seen[digest] = lot
                rows.append(dict(lot=lot, fichier=path.relative_to(root).as_posix(), membre_zip=member,
                                 enregistrement=stem, sha256=digest, copie_identique=duplicate,
                                 **match.groupdict()))
    manifest = pd.DataFrame(rows)
    if manifest.loc[~manifest.copie_identique, ["lot", "enregistrement"]].duplicated().any():
        raise ValueError("Un même nom d’enregistrement correspond à plusieurs contenus dans un lot.")
    return manifest


def chunks(path, member, columns=None):
    """Lit des lots de lignes sans couper un bloc sync_point entre deux itérations."""
    end = 0
    carry = None
    with open_source(path, member) as stream:
        reader = pd.read_csv(stream, sep=";", chunksize=CHUNK_ROWS, usecols=columns,
                             float_precision="round_trip", dtype={"sync_point": "string", "error": "float64"})
        for part in reader:
            if columns is None and set(part.columns) != set(SCHEMA):
                raise ValueError(f"Schéma inattendu dans {path.name} : {part.columns.tolist()}")
            part = pd.concat([carry, part], ignore_index=True) if carry is not None else part
            start = ~part.sync_point.eq(part.sync_point.shift()).fillna(False)
            last_start = np.flatnonzero(start)[-1]
            carry = part.iloc[last_start:].copy()
            if len(carry) > CHUNK_ROWS:
                raise ValueError(f"Bloc sync_point de taille anormale dans {path.name}.")
            if last_start:
                complete = part.iloc[:last_start].copy()
                complete.index = pd.RangeIndex(end + 2, end + 2 + len(complete), name="ligne_source")
                end += len(complete)
                yield complete
    if carry is not None:
        carry.index = pd.RangeIndex(end + 2, end + 2 + len(carry), name="ligne_source")
        yield carry

# %%

def epoch_ms(seconds):
    milliseconds = seconds.to_numpy(dtype="float64") * 1000
    rounded = np.rint(milliseconds)
    valid = (np.isfinite(milliseconds) & (np.abs(milliseconds - rounded) <= .002)
             & (rounded >= UTC_MIN) & (rounded < UTC_MAX))
    return pd.Series(pd.array(np.where(valid, rounded, np.nan), dtype="Int64"), index=seconds.index)


def extract_frames(path, member):
    frames, profiles = [], []
    last_block = 0
    for part in chunks(path, member):
        parsed = part[VALUES].apply(pd.to_numeric, errors="coerce")
        finite = parsed.where(np.isfinite(parsed))
        profiles.append(pd.DataFrame({
            "manquantes": part[VALUES].isna().sum(),
            "invalides_lecture": (part[VALUES].notna() & finite.isna()).sum(),
            "minimum": finite.min(), "maximum": finite.max(),
        }))
        block = (~part.sync_point.eq(part.sync_point.shift()).fillna(False)).cumsum() + last_block
        last_block = int(block.iloc[-1])
        digitized = epoch_ms(parsed.time)
        ranks = block.groupby(block).cumcount()
        start = ranks.eq(0)
        info = pd.concat([part[["sync_point"]], parsed[["time", *CONTEXT]]], axis=1).loc[start].copy()
        info["ligne_source"] = info.index
        info.index = pd.Index(block[start], name="bloc")
        info["utc_brut_ms"] = digitized[start].array
        ends = np.r_[np.flatnonzero(start)[1:] - 1, len(part) - 1]
        info["utc_fin_brut_ms"] = digitized.iloc[ends].array
        info["n_echantillons"] = block.value_counts(sort=False)
        info["contexte_constant"] = parsed[CONTEXT].groupby(block, sort=False).nunique(dropna=False).le(1).all(axis=1)
        info["cadence_interne_ok"] = digitized.sub(block.map(info.utc_brut_ms)).eq(ranks * SAMPLE_MS).fillna(False).groupby(block).all()
        info["acc1_fini"] = finite[ACC1].notna().all(axis=1).groupby(block).all()
        frames.append(info)
    if not frames:
        raise ValueError(f"CSV vide : {path.name}")
    profile = pd.concat(profiles).groupby(level=0).agg({
        "manquantes": "sum", "invalides_lecture": "sum", "minimum": "min", "maximum": "max",
    })
    profile["constante_hors_manquantes"] = profile.minimum.eq(profile.maximum)
    return pd.concat(frames), profile.rename_axis("champ").reset_index()


def qualify_clock(first):
    first["bloc_regulier"] = first.n_echantillons.eq(SAMPLES_PER_FRAME) & first.cadence_interne_ok
    valid_hex = first.sync_point.str.fullmatch(r"0[xX][0-9A-Fa-f]{1,8}").fillna(False)
    first["compteur"] = first.sync_point.where(valid_hex).map(
        lambda value: int(value, 16) if pd.notna(value) else pd.NA,
    ).astype("Int64")
    first["variation_compteur"] = first.compteur.diff()
    first["delta_utc_brut_ms"] = first.utc_brut_ms.diff()
    first["intervalle_echantillons_ms"] = first.utc_brut_ms - first.utc_fin_brut_ms.shift()
    first["ecart_horloge_ms"] = first.delta_utc_brut_ms - FRAME_MS * first.variation_compteur
    starts = first.utc_brut_ms.dropna()
    duplicate = starts.duplicated(keep=False)
    inversion = starts.lt(starts.cummax()) | starts.gt(starts.iloc[::-1].cummin().iloc[::-1])
    separation = starts.diff()
    overlap = (separation.gt(0) & separation.lt(FRAME_MS)).fillna(False)
    first["heure_dupliquee"] = duplicate.reindex(first.index, fill_value=False)
    first["heure_inversee"] = inversion.reindex(first.index, fill_value=False)
    first["heure_chevauchee"] = (overlap | overlap.shift(-1, fill_value=False)).reindex(first.index, fill_value=False)
    first["utc_exploitable"] = (first.bloc_regulier & first.utc_brut_ms.notna()
                               & ~first.heure_dupliquee & ~first.heure_inversee & ~first.heure_chevauchee)
    first["utc_ms"] = first.utc_brut_ms.where(first.utc_exploitable)
    first["temps_utc"] = pd.to_datetime(first.utc_ms, unit="ms", utc=True)
    first["erreur_capteur"] = ~first.error.eq(0)
    inertial_ok = (first.bloc_regulier & first.compteur.notna() & first.contexte_constant
                   & ~first.erreur_capteur & first.acc1_fini)
    cut = (~first.variation_compteur.eq(1).fillna(False) | ~inertial_ok | ~inertial_ok.shift(fill_value=False))
    first["bloc_inertiel_ok"] = inertial_ok
    first["segment_compteur"] = cut.cumsum().where(inertial_ok).astype("Int64")
    first["offset_bloc_ms"] = first.groupby("segment_compteur").cumcount().mul(FRAME_MS).astype("Int64")
    utc = first.utc_ms.where(inertial_ok)
    utc_cut = cut | ~utc.diff().eq(FRAME_MS).fillna(False)
    first["segment_utc"] = utc_cut.cumsum().where(utc.notna()).astype("Int64")
    usable = first.utc_ms.dropna()
    assert usable.is_unique and usable.is_monotonic_increasing
    return first

# %%

def distance_wgs84_approx(lat1, lon1, lat2, lon2):
    phi1, phi2 = np.deg2rad(lat1), np.deg2rad(lat2)
    delta_lam = np.deg2rad(lon2 - lon1)
    score = np.sin((phi2 - phi1) / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(delta_lam / 2) ** 2
    return (2 * 6_371_008.8) * np.arcsin(np.sqrt(score.clip(0, 1)))


def prepare_gps(frames):
    gps = frames.copy()
    gps["coordonnee_valide"] = (
        gps.latitude.between(-90, 90) & gps.longitude.between(-180, 180)
        & ~(gps.latitude.eq(0) & gps.longitude.eq(0))
    )
    position = gps.coordonnee_valide & gps.utc_exploitable & gps.contexte_constant & ~gps.erreur_capteur
    adjacent = (
        position & position.shift(fill_value=False) & gps.variation_compteur.eq(1).fillna(False)
        & gps.utc_ms.diff().eq(FRAME_MS).fillna(False)
    )
    lat, lon = gps.latitude, gps.longitude
    gps["vitesse_geodesique_kmh"] = (
        distance_wgs84_approx(lat.shift(), lon.shift(), lat, lon) * (3600 / FRAME_MS)
    ).where(adjacent)
    jump = gps.vitesse_geodesique_kmh.gt(POSITION_JUMP_LIMIT)
    gps["saut_geodesique_100ms"] = jump
    continuous = (~adjacent).cumsum()
    full_window = continuous.shift(5).eq(continuous.shift(-5)) & position
    distance_1s = distance_wgs84_approx(lat.shift(5), lon.shift(5), lat.shift(-5), lon.shift(-5))
    gps["vitesse_geodesique_1s_kmh"] = (distance_1s * 3.6).where(full_window)
    direct_200ms = distance_wgs84_approx(lat.shift(), lon.shift(), lat.shift(-1), lon.shift(-1)) * 18
    excursion = jump & jump.shift(-1, fill_value=False) & direct_200ms.lt(SPEED_LIMIT)
    gps["position_suspecte"] = gps.vitesse_geodesique_1s_kmh.gt(POSITION_JUMP_LIMIT) | excursion
    gps["gps_exploitable"] = position & ~gps.position_suspecte
    speed_in_range = np.isfinite(gps.speed) & gps.speed.between(0, SPEED_LIMIT)
    gps["vitesse_suspecte"] = ~speed_in_range
    gps["vitesse_kmh"] = gps.speed.where(speed_in_range & gps.gps_exploitable)
    gps["altitude_manquante"] = ~np.isfinite(gps.altitude)
    gps["altitude_m"] = gps.altitude.where(~gps.altitude_manquante & gps.gps_exploitable)
    cut = (
        ~gps.gps_exploitable | ~gps.gps_exploitable.shift(fill_value=False)
        | ~gps.utc_ms.diff().eq(FRAME_MS).fillna(False)
        | ~gps.variation_compteur.eq(1).fillna(False)
    )
    gps["segment_gps"] = cut.cumsum().where(gps.gps_exploitable).astype("Int64")
    return gps

# %%

def write_inertial(path, member, gps, target):
    pending = target.with_suffix(".parquet.tmp")
    writer = None
    columns = ["sync_point", "time", *SIGNALS]
    deltas = {"horodatages_bruts_repetes": 0, "retours_temps_ligne": 0,
              "coupures_brutes_sup_1s": 0, "coupure_max_s": 0., "lignes_utc_ecartees": 0,
              "acc1_exploitable": 0}
    seen_times = None
    previous_ms = None
    fields = ["bloc", "ligne_source", "n_echantillons", "utc_exploitable", "bloc_inertiel_ok",
              "segment_compteur", "offset_bloc_ms", "segment_utc", "heure_dupliquee",
              "heure_inversee", "heure_chevauchee"]
    lookup = gps.reset_index()[fields].set_index("ligne_source")
    try:
        for raw in chunks(path, member, columns=columns):
            part = raw.copy()
            part[["time", *SIGNALS]] = part[["time", *SIGNALS]].apply(pd.to_numeric, errors="coerce").astype("float64")
            starts = ~part.sync_point.eq(part.sync_point.shift()).fillna(False)
            chunk_frames = lookup.loc[part.index[starts]]
            block_number = starts.cumsum()
            ranks = block_number.groupby(block_number).cumcount()
            repeated = chunk_frames.loc[chunk_frames.index.repeat(chunk_frames.n_echantillons)]
            assert len(repeated) == len(part)
            repeated.index = part.index
            part["bloc"] = repeated.bloc
            part["rang_dans_bloc"] = ranks.astype("int32")
            part["utc_brut_ms"] = epoch_ms(part.time)
            part["utc_ms"] = part.utc_brut_ms.where(repeated.utc_exploitable)
            part["temps_utc"] = pd.to_datetime(part.utc_ms, unit="ms", utc=True)
            part["acc1_fini"] = np.isfinite(part[ACC1]).all(axis=1)
            part["acc1_exploitable"] = repeated.bloc_inertiel_ok & part.acc1_fini
            part["segment_inertiel"] = repeated.segment_compteur
            part["temps_relatif_ms"] = repeated.offset_bloc_ms + ranks * SAMPLE_MS
            part["segment_utc"] = repeated.segment_utc
            dt = part.utc_brut_ms.diff()
            if previous_ms is not None:
                dt.iloc[0] = part.utc_brut_ms.iloc[0] - previous_ms
            previous_ms = part.utc_brut_ms.iloc[-1]
            # Les blocs non ambigus sont disjoints. Les doublons bruts se contrôlent sur leurs blocs.
            on_collision = repeated.heure_dupliquee | repeated.heure_inversee | repeated.heure_chevauchee
            collision_times = pd.Index(part.loc[on_collision, "utc_brut_ms"].dropna(), dtype="int64")
            deltas["horodatages_bruts_repetes"] += int(collision_times.duplicated().sum())
            unique_collision = collision_times.unique()
            if seen_times is not None:
                deltas["horodatages_bruts_repetes"] += len(seen_times.intersection(unique_collision))
                seen_times = seen_times.union(unique_collision)
            else:
                seen_times = unique_collision
            deltas["retours_temps_ligne"] += int(dt.lt(0).sum())
            deltas["coupures_brutes_sup_1s"] += int(dt.gt(1000).sum())
            if dt.notna().any():
                deltas["coupure_max_s"] = max(deltas["coupure_max_s"], float(dt.max()) / 1000)
            deltas["lignes_utc_ecartees"] += int(part.utc_ms.isna().sum())
            deltas["acc1_exploitable"] += int(part.acc1_exploitable.sum())
            export = pa.Table.from_pandas(part.reset_index(), preserve_index=False)
            if writer is None:
                writer = parquet.ParquetWriter(pending, export.schema, compression="zstd")
            writer.write_table(export)
    finally:
        if writer is not None:
            writer.close()
    assert parquet.read_metadata(pending).num_rows == gps.n_echantillons.sum()
    pending.replace(target)
    return deltas


manifest = inventory(SOURCE_DIRS)
display(manifest[["lot", "rame", "capteur", "fichier", "copie_identique"]])
OUT.mkdir(exist_ok=True)
summary_rows, quality_tables, event_tables, plot_sources = [], [], [], []
for meta in manifest.loc[~manifest.copie_identique].to_dict("records"):
    path = SOURCE_DIRS[meta["lot"]] / meta["fichier"]
    member = meta["membre_zip"]
    print(f"Préparation de {meta['lot']} · rame {meta['rame']} · {meta['capteur']}", flush=True)
    frames, profile = extract_frames(path, member)
    gps = prepare_gps(qualify_clock(frames))
    for column, step in [("segment_gps", FRAME_MS), ("segment_utc", FRAME_MS)]:
        assert gps.groupby(column).utc_ms.diff().dropna().eq(step).all()
    assert gps.loc[gps.vitesse_suspecte, "vitesse_kmh"].isna().all()
    assert gps.loc[gps.altitude_manquante, "altitude_m"].isna().all()
    session = OUT / meta["lot"] / meta["enregistrement"]
    session.mkdir(exist_ok=True, parents=True)
    per_sample = write_inertial(path, member, gps, session / "inertiel_200hz.parquet")
    contextual = session / "contexte_gps_10hz.parquet"
    pending = contextual.with_suffix(".parquet.tmp")
    gps.reset_index().to_parquet(pending, index=False, compression="zstd")
    assert parquet.read_metadata(pending).num_rows == len(gps)
    pending.replace(contextual)

    labels = {key: meta[key] for key in ["lot", "enregistrement", "rame", "capteur"]}
    paris = pd.to_datetime(gps.utc_brut_ms, unit="ms", utc=True).dt.tz_convert(TIMEZONE)
    ambiguous = gps.heure_dupliquee | gps.heure_inversee | gps.heure_chevauchee
    counts = {
        "blocs_utc_ambigus": int(ambiguous.sum()),
        "blocs_horloge_en_ecart": int(gps.ecart_horloge_ms.ne(0).fillna(False).sum()),
        "gps_exploitables": int(gps.gps_exploitable.sum()),
        "vitesse_hors_plage": int(gps.vitesse_suspecte.sum()),
        "positions_suspectes": int(gps.position_suspecte.sum()),
        "sauts_100ms": int(gps.saut_geodesique_100ms.sum()),
        "altitudes_manquantes_10hz": int(gps.altitude_manquante.sum()),
        "blocs_irreguliers": int((~gps.bloc_regulier).sum()),
        "blocs_code_erreur": int(gps.erreur_capteur.sum()),
        "blocs_contexte_variable": int((~gps.contexte_constant).sum()),
    }
    summary_rows.append(dict(
        **labels, date_du_nom=meta["date_lot"], debut_paris=paris.min(), fin_paris=paris.max(),
        lignes=int(gps.n_echantillons.sum()), blocs=len(gps), vitesse_max_brute_kmh=gps.speed.max(),
        **counts, **per_sample,
    ))
    quality_tables.append(profile.assign(**labels))
    fields = ["ligne_source", "sync_point", "utc_brut_ms", "delta_utc_brut_ms", "variation_compteur",
              "ecart_horloge_ms", "speed", "vitesse_geodesique_kmh", "vitesse_geodesique_1s_kmh"]
    flags = {
        "heure dupliquée": gps.heure_dupliquee, "heure inversée": gps.heure_inversee,
        "heure chevauchée": gps.heure_chevauchee, "bloc irrégulier": ~gps.bloc_regulier,
        "delta compteur et UTC divergent": gps.ecart_horloge_ms.ne(0).fillna(False),
        "intervalle GPS brut > 1 s": gps.delta_utc_brut_ms.gt(1000).fillna(False),
        "vitesse hors plage": gps.vitesse_suspecte, "position suspecte": gps.position_suspecte,
        "coordonnée hors domaine": ~gps.coordonnee_valide, "altitude manquante": gps.altitude_manquante,
        "contexte variable dans le bloc": ~gps.contexte_constant, "code erreur capteur": gps.erreur_capteur,
        "accélération principale incomplète": ~gps.acc1_fini,
    }
    for reason, selected in flags.items():
        event_tables.append(gps.loc[selected, fields].reset_index().assign(**labels, anomalie=reason))
    stride = max(1, len(gps) // 4500)
    points = gps.iloc[::stride].index.union(gps.index[~gps.gps_exploitable | gps.vitesse_suspecte])
    display_fields = ["utc_brut_ms", "speed", "vitesse_suspecte", "latitude", "longitude", "gps_exploitable"]
    gaps = gps.delta_utc_brut_ms.gt(1000).fillna(False)
    plot_sources.append((labels, gps.loc[points, display_fields].copy(),
                         paris.shift()[gaps].tolist(), paris[gaps].tolist()))
    del frames, gps, profile

summary = pd.DataFrame(summary_rows)
quality = pd.concat(quality_tables, ignore_index=True)
events = pd.concat(event_tables, ignore_index=True)
for name, table in {"inventaire_sources": manifest, "bilan_qualite": summary,
                    "profil_variables": quality, "journal_anomalies": events}.items():
    pending = OUT / (name + ".csv.tmp")
    table.to_csv(pending, index=False, sep=";", encoding="utf-8-sig")
    pending.replace(OUT / (name + ".csv"))

display(summary[["lot", "rame", "capteur", "lignes", "blocs", "debut_paris", "fin_paris"]])
metrics = ["lignes", "blocs", "gps_exploitables", "blocs_utc_ambigus", "lignes_utc_ecartees",
           "vitesse_hors_plage", "positions_suspectes", "altitudes_manquantes_10hz", "blocs_irreguliers",
           "blocs_code_erreur", "blocs_contexte_variable"]
display(summary.groupby("lot")[metrics].sum().join(
    summary.groupby("lot")[["vitesse_max_brute_kmh", "coupure_max_s"]].max(),
))
display(quality.loc[quality.manquantes.gt(0) | quality.invalides_lecture.gt(0)
                    | quality.constante_hors_manquantes].head(60))

# %%

fig, axs = plt.subplots(len(plot_sources), 2, figsize=(13, 2.45 * len(plot_sources)),
                        layout="constrained", squeeze=False)
for (meta, data, gap_starts, gap_ends), (timeline, geolocation) in zip(plot_sources, axs):
    time = pd.to_datetime(data.utc_brut_ms, unit="ms", utc=True).dt.tz_convert(TIMEZONE)
    title = f"{meta['lot']} · {meta['capteur']}"
    suspect = data.vitesse_suspecte
    for ax in (timeline, geolocation):
        ax.grid(alpha=.22)
    for a, b in zip(gap_starts, gap_ends):
        timeline.axvspan(a, b, color="#bbc5d0", alpha=.35)
    timeline.scatter(time[~suspect], data.speed[~suspect], s=3, c="#1f7882")
    timeline.scatter(time[suspect], data.speed[suspect], s=8, c="#b04332")
    timeline.axhline(SPEED_LIMIT, color="#b04332", lw=.8, ls="--")
    timeline.set(title=title, ylabel="Vitesse GPS (km/h)")
    timeline.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=time.dt.tz))
    usable = data.gps_exploitable
    geolocation.scatter(data.longitude[usable], data.latitude[usable], s=3, c="#1f7882")
    geolocation.scatter(data.longitude[~usable], data.latitude[~usable], s=5, c="#b04332", alpha=.55)
    geolocation.set(title=title, ylabel="Latitude (°)")
axs[-1, 0].set_xlabel("Heure de Paris")
axs[-1, 1].set_xlabel("Longitude (°)")
plt.show()

# %%

from importlib.metadata import version

for row in summary.groupby("lot").head(1).itertuples():
    folder = OUT / row.lot / row.enregistrement
    imu = parquet.ParquetFile(folder / "inertiel_200hz.parquet")
    first = next(imu.iter_batches(batch_size=80, columns=["bloc", "temps_utc", "segment_utc", *ACC1])).to_pandas()
    context = pd.read_parquet(folder / "contexte_gps_10hz.parquet",
                              columns=["bloc", "gps_exploitable", "latitude", "longitude", "vitesse_kmh"])
    print(row.lot, "·", row.capteur)
    display(first.merge(context, on="bloc", how="left", validate="many_to_one").head(5))
print("Versions testées", {p: version(p) for p in ["pandas", "numpy", "matplotlib", "pyarrow"]})
