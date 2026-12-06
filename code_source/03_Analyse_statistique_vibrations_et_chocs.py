from pathlib import Path
import os

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt
from IPython.display import display

PROJECT = Path.cwd()
PREP = Path(os.getenv("RAILGUARD_PREP_DIR", str(PROJECT / "donnees_preparees_vendredi_samedi")))
TRACE = Path(os.getenv("RAILGUARD_TRACE_DIR", str(PROJECT / "resultats_etape02")))
OUT = PROJECT / "resultats_etape03"
AXES = ["accx1", "accy1", "accz1"]
LOTS = ["vendredi", "samedi"]
FS = 200
SAMPLE_MS, GPS_MS = 5, 100
CUTOFFS = [1., 2.]
EDGE_SAMPLES = FS
SEGMENT_M, MIN_SPAN_M, MIN_SAMPLES = 20, 12, 80
MAX_GPS_STEP_M = 8
SPEED_BINS = [5, 25, 45, 65, 80, 100]
MIN_REFERENCE = 40
MIN_PASSES, MIN_ALERTS, MIN_RATE = 5, 3, .50
KEYS = ["lot", "rame", "passage", "sens", "troncon", "enregistrement", "segment_gps"]
FIELDS = ["vrms_g", "pic_g", "vrms_2hz_g", "pic_2hz_g"]

grid = pd.read_csv(TRACE / "couverture_troncons_20m.csv", sep=";")
manifest = pd.read_csv(PREP / "bilan_qualite.csv", sep=";")
gps_assignment = pd.read_parquet(TRACE / "affectations_gps.parquet")
qualified = pd.read_parquet(TRACE / "couverture_par_capteur.parquet", columns=KEYS)
assert not qualified.duplicated(KEYS).any()

# %%

def filter_energy(inertial):
    axes = inertial[AXES].to_numpy(dtype="float64")
    segments = inertial.segment_inertiel.to_numpy(dtype="int64", na_value=-1)
    sample_ms = inertial.temps_relatif_ms.to_numpy(dtype="int64", na_value=-1)
    utc_eligible = inertial.utc_ms.notna().to_numpy()
    cuts = np.r_[0, np.flatnonzero(np.diff(segments)) + 1, len(segments)]
    energy = np.full((len(inertial), len(CUTOFFS)), np.nan, dtype="float32")
    filters = [butter(4, f, btype="highpass", fs=FS, output="sos") for f in CUTOFFS]
    for lo, hi in zip(cuts[:-1], cuts[1:]):
        if segments[lo] < 0 or hi - lo < 3 * EDGE_SAMPLES or not utc_eligible[lo:hi].any():
            continue
        assert np.all(np.diff(sample_ms[lo:hi]) == SAMPLE_MS)
        destination = slice(lo + EDGE_SAMPLES, hi - EDGE_SAMPLES)
        for i, sos in enumerate(filters):
            filtered = sosfiltfilt(sos, axes[lo:hi], axis=0)[EDGE_SAMPLES:-EDGE_SAMPLES]
            energy[destination, i] = np.einsum("ij,ij->i", filtered, filtered)
    return energy


def interpolate_positions(utc, gps):
    t = gps.utc_ms.to_numpy(dtype="int64", na_value=-1)
    p = gps.s_m.to_numpy()
    speed = gps.vitesse_kmh.to_numpy()
    gps_seg = gps.segment_gps.to_numpy(dtype="int64", na_value=-1)
    pass_codes, pass_ids = pd.factorize(gps.passage_utilisable)
    direction = gps.sens.to_numpy(dtype="int8", na_value=0)
    grouped = gps.groupby("segment_gps", sort=False)
    delta_v = grouped.vitesse_kmh.shift(-5) - grouped.vitesse_kmh.shift(5)
    delta_t = (grouped.utc_ms.shift(-5) - grouped.utc_ms.shift(5)) / 1000
    gps_a = (delta_v / (3.6 * delta_t)).where(delta_t.between(.9, 1.2)).to_numpy(
        dtype="float64", na_value=np.nan,
    )

    left = np.clip(np.searchsorted(t, utc, side="right") - 1, 0, len(t) - 2)
    right = left + 1
    span = t[right] - t[left]
    weight = (utc - t[left]) / span
    usable = ((utc >= 0) & (span == GPS_MS) & (weight >= 0) & (weight <= 1)
              & (gps_seg[left] == gps_seg[right]) & (pass_codes[left] == pass_codes[right])
              & (np.abs(p[right] - p[left]) <= MAX_GPS_STEP_M))
    idx = np.flatnonzero(usable)
    left, right, weight = left[idx], right[idx], weight[idx]
    s = p[left] + weight * (p[right] - p[left])
    return (
        idx, s, speed[left] + weight * (speed[right] - speed[left]),
        gps_a[left] + weight * (gps_a[right] - gps_a[left]),
        pass_codes[left], pass_ids, direction[left], gps_seg[left],
    )


def measure(meta, assignments, allowed):
    folder = PREP / meta.lot / meta.enregistrement
    inertial = pd.read_parquet(folder / "inertiel_200hz.parquet",
                              columns=["utc_ms", "segment_inertiel", "temps_relatif_ms", *AXES])
    gps_context = pd.read_parquet(folder / "contexte_gps_10hz.parquet", columns=["bloc", "vitesse_kmh"])
    gps = assignments.loc[assignments.gps_dans_passage].merge(gps_context, on="bloc", validate="one_to_one")
    gps = gps.sort_values("utc_ms").reset_index(drop=True)
    assert gps.utc_ms.is_unique and gps.utc_ms.is_monotonic_increasing
    assert gps[["s_m", "vitesse_kmh", "passage_utilisable", "segment_gps", "sens"]].notna().all().all()
    if len(gps) < 2:
        raise ValueError(f"Trop peu de points GPS rattachés pour {meta.enregistrement}.")
    energy = filter_energy(inertial)
    ticks = inertial.utc_ms.to_numpy(dtype="int64", na_value=-1)
    idx, s, speed, a, codes, ids, direction, gps_seg = interpolate_positions(ticks, gps)
    tranche = np.floor(s / SEGMENT_M).astype("int32")
    valid = np.isfinite(energy[idx]).all(axis=1) & (tranche >= 0) & (tranche < (~grid.partiel).sum())
    idx, s, speed, a, codes, direction, gps_seg, tranche = (
        arr[valid] for arr in [idx, s, speed, a, codes, direction, gps_seg, tranche]
    )
    breaks = np.r_[True, (np.diff(idx) != 1) | (np.diff(ticks[idx]) != SAMPLE_MS)
                  | (np.diff(tranche) != 0) | (np.diff(codes) != 0) | (np.diff(gps_seg) != 0)]
    samples = pd.DataFrame({
        "fenetre": breaks.cumsum(), "serie": codes, "sens": direction, "troncon": tranche,
        "segment_gps": gps_seg, "s_m": s, "vitesse_kmh": speed, "accel_gps_ms2": a,
        "bande": np.floor(np.mod(s, SEGMENT_M) / 5).astype("int8"),
        "energie": energy[idx, 0], "energie_2hz": energy[idx, 1], "utc_ms": ticks[idx],
    })
    windows = samples.groupby("fenetre", sort=False).agg(
        serie=("serie", "first"), sens=("sens", "first"), troncon=("troncon", "first"),
        segment_gps=("segment_gps", "first"), n=("s_m", "size"), bandes=("bande", "nunique"),
        s_debut=("s_m", "first"), s_fin=("s_m", "last"), s_min=("s_m", "min"), s_max=("s_m", "max"),
        vitesse_kmh=("vitesse_kmh", "median"), accel_gps_ms2=("accel_gps_ms2", "median"),
        vrms_g=("energie", "mean"), pic_g=("energie", "max"),
        vrms_2hz_g=("energie_2hz", "mean"), pic_2hz_g=("energie_2hz", "max"),
        debut_utc_ms=("utc_ms", "first"), fin_utc_ms=("utc_ms", "last"),
    ).reset_index(drop=True)
    windows["couverture_m"] = windows.s_max - windows.s_min
    nett = (windows.s_fin - windows.s_debut) * windows.sens
    windows = windows.loc[windows.n.ge(MIN_SAMPLES) & windows.bandes.ge(3)
                          & windows.couverture_m.ge(MIN_SPAN_M) & nett.ge(.55 * windows.couverture_m)].copy()
    windows[FIELDS] = np.sqrt(windows[FIELDS])
    windows["passage"] = ids.take(windows.pop("serie").to_numpy())
    windows = windows.assign(lot=meta.lot, enregistrement=meta.enregistrement,
                             rame=str(meta.rame), capteur=meta.capteur)
    support = allowed.loc[allowed.enregistrement.eq(meta.enregistrement), KEYS]
    windows = windows.merge(support, on=KEYS, how="inner", validate="many_to_one")
    # Une seule fenêtre par capteur, tronçon et passage. Le choix dépend de la couverture, jamais de l’amplitude.
    subset = [key for key in KEYS if key != "segment_gps"]
    windows = windows.sort_values(["couverture_m", "n", "debut_utc_ms"], ascending=[False, False, True])
    windows = windows.drop_duplicates(subset)
    windows["regime"] = np.select(
        [windows.accel_gps_ms2.ge(.25), windows.accel_gps_ms2.le(-.25), windows.accel_gps_ms2.notna()],
        ["Accélération", "Décélération", "Vitesse stable"], default="Indéterminé",
    )
    return windows, dict(lot=meta.lot, capteur=meta.capteur, lignes=len(inertial),
                         points_associables=len(idx), observations=len(windows))

# %%

def reference_thresholds(observations):
    df = observations.copy()
    labels = [f"{lower}–{upper} km/h" for lower, upper in zip(SPEED_BINS[:-1], SPEED_BINS[1:])]
    df["classe_vitesse"] = pd.cut(df.vitesse_kmh, SPEED_BINS, labels=labels, include_lowest=True)
    levels = ["lot", "capteur", "classe_vitesse"]
    full = df.groupby([*levels, "sens"], observed=True)
    pooled = df.groupby(levels, observed=True)
    enough = full.vrms_g.transform("size").ge(MIN_REFERENCE)
    fallback = pooled.vrms_g.transform("size").ge(MIN_REFERENCE)
    df["reference"] = np.select([enough, fallback], ["Capteur + vitesse + sens", "Capteur + vitesse"],
                                default="Effectif insuffisant")
    for field in FIELDS:
        q = .90 if field.startswith("vrms") else .95
        threshold = full[field].transform("quantile", q=q).where(
            enough, pooled[field].transform("quantile", q=q).where(fallback),
        )
        df["seuil_" + field] = threshold
        df["ratio_" + field] = df[field] / threshold.where(threshold.gt(0))
    return df


def aggregate(observations):
    aliases = {"vrms_g": "vibration", "pic_g": "choc", "vrms_2hz_g": "vibration_2hz", "pic_2hz_g": "choc_2hz"}
    by_pass = observations.groupby(KEYS[:5], as_index=False).agg(
        vrms_g=("vrms_g", "median"), pic_g=("pic_g", "max"), capteurs=("capteur", "nunique"),
        vitesse_kmh=("vitesse_kmh", "median"), pic_ratio_max=("ratio_pic_g", "max"),
        **{"ratio_" + suffix: ("ratio_" + field, "median") for field, suffix in aliases.items()},
    )
    for suffix in aliases.values():
        ratio = by_pass["ratio_" + suffix]
        by_pass["alerte_" + suffix] = ratio.gt(1).astype("float64").where(ratio.notna())
    by_pass["choc_un_capteur"] = by_pass.pic_ratio_max.gt(1).astype("float64").where(by_pass.pic_ratio_max.notna())
    by_segment = by_pass.groupby(["lot", "troncon"], as_index=False).agg(
        passages=("passage", "size"), passages_multicapteurs=("capteurs", lambda values: values.ge(2).sum()),
        vrms_median_g=("vrms_g", "median"), pic_max_g=("pic_g", "max"),
        vitesse_mediane_kmh=("vitesse_kmh", "median"),
        chocs_un_capteur=("choc_un_capteur", "sum"),
        **{suffix + "_nb": ("alerte_" + suffix, "sum") for suffix in aliases.values()},
        **{suffix + "_evalues": ("alerte_" + suffix, "count") for suffix in aliases.values()},
    )
    for suffix in aliases.values():
        by_segment[suffix + "_taux"] = by_segment[suffix + "_nb"] / by_segment[suffix + "_evalues"].replace(0, np.nan)
        by_segment[suffix + "_recurrent"] = (
            by_segment[suffix + "_evalues"].ge(MIN_PASSES) & by_segment[suffix + "_nb"].ge(MIN_ALERTS)
            & by_segment[suffix + "_taux"].ge(MIN_RATE)
        )
    return by_pass, by_segment


def build_comparison(grid, results):
    coverage = grid.loc[~grid.partiel, ["troncon", "debut_m", "fin_m", "latitude", "longitude", *LOTS]].copy()
    coverage = coverage.rename(columns={lot: f"gps_{lot}" for lot in LOTS})
    for lot in LOTS:
        subset = results.loc[results.lot.eq(lot)].drop(columns="lot")
        subset = subset.rename(columns={col: f"{col}_{lot}" for col in subset if col != "troncon"})
        coverage = coverage.merge(subset, how="left", on="troncon", validate="one_to_one")
    for kind in ["vibration", "choc"]:
        fri_ok = coverage[f"{kind}_evalues_vendredi"].ge(MIN_PASSES)
        sat_ok = coverage[f"{kind}_evalues_samedi"].ge(MIN_PASSES)
        fri_hot = coverage[f"{kind}_recurrent_vendredi"].eq(True)
        sat_hot = coverage[f"{kind}_recurrent_samedi"].eq(True)
        both = fri_ok & sat_ok
        one = fri_ok ^ sat_ok
        coverage[f"comparaison_{kind}"] = np.select(
            [both & fri_hot & sat_hot, both & fri_hot, both & sat_hot, both,
             one & (fri_hot | sat_hot), one],
            ["Récurrence dans les deux lots", "Récurrence le vendredi", "Récurrence le samedi",
             "Deux lots évalués · sans récurrence", "Un lot évaluable · récurrence",
             "Un lot évaluable · sans récurrence"],
            default="Effectif insuffisant",
        )
    return coverage

# %%

parts, control_rows = [], []
for meta in manifest.itertuples():
    print(f"Mesure · {meta.lot} · {meta.capteur}", flush=True)
    sample, control = measure(meta, gps_assignment.loc[gps_assignment.enregistrement.eq(meta.enregistrement)], qualified)
    parts.append(sample)
    control_rows.append(control)
observations = reference_thresholds(pd.concat(parts, ignore_index=True))
controls = pd.DataFrame(control_rows)
subset = [key for key in KEYS if key != "segment_gps"]
assert not observations.duplicated(subset).any()
assert observations.n.ge(MIN_SAMPLES).all() and observations.couverture_m.ge(MIN_SPAN_M).all()
assert ((observations.fin_utc_ms - observations.debut_utc_ms) == ((observations.n - 1) * SAMPLE_MS)).all()
assert observations.pic_g.ge(observations.vrms_g).all()
assert observations.pic_2hz_g.ge(observations.vrms_2hz_g).all()
visits, results = aggregate(observations)
comparison = build_comparison(grid, results)
assert not visits.duplicated(["lot", "passage", "troncon"]).any()
assert results.passages.sum() == len(visits)
for lot in LOTS:
    assert comparison[f"passages_{lot}"].fillna(0).le(comparison[f"gps_{lot}"]).all()
for kind in ["vibration", "choc"]:
    assert results[f"{kind}_nb"].le(results[f"{kind}_evalues"]).all()

results = results.merge(grid[["troncon", "debut_m", "fin_m", "latitude", "longitude"]],
                        on="troncon", how="left", validate="many_to_one")
stats_rows = []
for lot, frame in results.groupby("lot"):
    stats_rows.append(dict(
        lot=lot, troncons=len(frame), avec_cinq_passages=int(frame.passages.ge(5).sum()),
        vibrations_recurrentes=int(frame.vibration_recurrent.sum()), chocs_recurrents=int(frame.choc_recurrent.sum()),
        vibrations_stables_1_2hz=int((frame.vibration_recurrent & frame.vibration_2hz_recurrent).sum()),
        chocs_stables_1_2hz=int((frame.choc_recurrent & frame.choc_2hz_recurrent).sum()),
    ))
regimes = observations.groupby(["lot", "regime"]).agg(
    observations=("vrms_g", "size"), vrms_median_g=("vrms_g", "median"), vitesse_mediane_kmh=("vitesse_kmh", "median"),
).reset_index()
display(controls)
display(pd.DataFrame(stats_rows))
display(comparison.groupby(["comparaison_vibration"]).size().rename("Vrms"))
display(comparison.groupby(["comparaison_choc"]).size().rename("Chocs"))
display(regimes.round(3))

for metric in ["vibration", "choc"]:
    common = comparison.loc[comparison[f"comparaison_{metric}"].eq("Récurrence dans les deux lots")]
    cols = ["debut_m", "fin_m", "latitude", "longitude",
            *[f"{metric}_{field}_{lot}" for lot in LOTS for field in ["nb", "evalues", "taux"]],
            *[f"{field}_{lot}" for lot in LOTS for field in ["vrms_median_g", "pic_max_g"]]]
    comparable = comparison[f"{metric}_evalues_vendredi"].ge(MIN_PASSES) & comparison[
        f"{metric}_evalues_samedi"
    ].ge(MIN_PASSES)
    print(f"{metric.capitalize()} · {comparable.sum()} tronçons évaluables dans les deux lots, "
          f"{len(common)} avec récurrence dans les deux.")
    if not common.empty:
        display(common[cols].sort_values(f"{metric}_taux_vendredi", ascending=False).head(15).round(5))

priority = results.loc[results.choc_recurrent & results.vibration_recurrent].sort_values(
    ["choc_taux", "vrms_median_g"], ascending=False,
)
display(priority.groupby("lot").head(3)[["lot", "debut_m", "fin_m", "passages", "choc_nb",
                                        "vibration_nb", "vrms_median_g", "pic_max_g"]].round(4))

# %%

from html import escape
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots

OUT.mkdir(exist_ok=True)
for name, data in {
    "observations_capteur_troncon": observations,
    "observations_passage_troncon": visits,
}.items():
    data.to_parquet(OUT / f"{name}.parquet", index=False, compression="zstd")
for name, data in {
    "indicateurs_statistiques_20m": results,
    "comparaison_statistique_lots": comparison,
    "bilan_statistique": pd.DataFrame(stats_rows),
    "controle_rattachement": controls,
    "regimes_circulation": regimes,
}.items():
    data.to_csv(OUT / f"{name}.csv", index=False, sep=";", encoding="utf-8-sig", float_format="%.8f")

nodes = pd.read_csv(TRACE / "trace_reference.csv", sep=";")
palette = {
    "Récurrence dans les deux lots": "#852352",
    "Récurrence le vendredi": "#a44915",
    "Récurrence le samedi": "#294f9c",
    "Deux lots évalués · sans récurrence": "#3e786d",
    "Un lot évaluable · récurrence": "#91801b",
    "Un lot évaluable · sans récurrence": "#6a7590",
    "Effectif insuffisant": "#acb4bf",
}
views = [
    ("Vrms · vendredi", "vrms_median_g", "vendredi", "Vrms médian (g)"),
    ("Vrms · samedi", "vrms_median_g", "samedi", "Vrms médian (g)"),
    ("Pics · vendredi", "pic_max_g", "vendredi", "Pic maximal (g)"),
    ("Pics · samedi", "pic_max_g", "samedi", "Pic maximal (g)"),
    ("Récurrence · vibrations", "vibration", None, "Part des passages avec Vrms élevé"),
    ("Récurrence · chocs", "choc", None, "Part des passages avec pic élevé"),
]
def hover_text(r):
    head = (f"<b>{r['debut_m']:.0f}–{r['fin_m']:.0f} m</b><br>"
            f"GPS {r['latitude']:.5f}, {r['longitude']:.5f}")
    parts = []
    for lot in LOTS:
        n = r[f"passages_{lot}"]
        if pd.isna(n):
            parts.append(f"{lot.capitalize()} · aucune mesure admissible")
            continue
        parts.append(
            f"{lot.capitalize()} · {n:.0f} passages · Vrms {r[f'vrms_median_g_{lot}']:.3f} g"
            f" · pic {r[f'pic_max_g_{lot}']:.3f} g<br>"
            f"Vrms élevé {r[f'vibration_nb_{lot}']:.0f}/{r[f'vibration_evalues_{lot}']:.0f}"
            f" · pic élevé {r[f'choc_nb_{lot}']:.0f}/{r[f'choc_evalues_{lot}']:.0f}"
        )
    return "<br>".join([head, *parts])


map_data = comparison.assign(texte=comparison.apply(hover_text, axis=1))
fig = make_subplots(rows=2, cols=1, row_heights=[.54, .46], vertical_spacing=.21,
                    subplot_titles=("Tracé commun", "Profil le long de la voie"))
fig.add_trace(go.Scatter(x=nodes.longitude, y=nodes.latitude, mode="lines",
                         line={"color": "#c7d4da", "width": 4}, showlegend=False, hoverinfo="skip"),
              row=1, col=1)
trace_groups = []
buttons = []
for idx, (name, field, lot, label) in enumerate(views):
    first_trace = len(fig.data)
    if lot is not None:
        column = f"{field}_{lot}"
        shown = map_data.loc[map_data[column].notna()]
        top = float(pd.concat([map_data[f"{field}_{each}"] for each in LOTS]).quantile(.99))
        properties = dict(visible=idx == 0, mode="markers", showlegend=False, name=name,
                          text=shown.texte, hovertemplate="%{text}<extra></extra>")
        fig.add_trace(go.Scatter(x=shown.longitude, y=shown.latitude, **properties,
                                 marker={"size": 6, "color": shown[column], "cmin": 0, "cmax": top,
                                         "colorscale": "Viridis", "showscale": True,
                                         "colorbar": {"title": {"text": label}, "len": .5, "y": .75, "x": 1.01}}),
                      row=1, col=1)
        fig.add_trace(go.Scatter(x=shown.debut_m + 10, y=shown[column], **properties,
                                 marker={"size": 5, "color": shown[column], "cmin": 0, "cmax": top,
                                         "colorscale": "Viridis"}), row=2, col=1)
    else:
        category = f"comparaison_{field}"
        for value, color in palette.items():
            subset = map_data.loc[map_data[category].eq(value)]
            if subset.empty:
                continue
            fig.add_trace(go.Scatter(x=subset.longitude, y=subset.latitude, visible=False, mode="markers",
                                     name=value, marker={"size": 6, "color": color}, text=subset.texte,
                                     hovertemplate="%{text}<extra></extra>"), row=1, col=1)
        for each, color in [("vendredi", "#a44915"), ("samedi", "#294f9c")]:
            rates = map_data[f"{field}_taux_{each}"].where(map_data[f"{field}_evalues_{each}"].ge(MIN_PASSES))
            fig.add_trace(go.Scatter(x=map_data.debut_m + 10, y=rates, visible=False, mode="lines",
                                     name=each.capitalize(), line={"color": color, "width": 1.35},
                                     text=map_data.texte, hovertemplate="%{text}<extra></extra>"), row=2, col=1)
    trace_groups.append(range(first_trace, len(fig.data)))
for (name, _, lot, label), traces in zip(views, trace_groups):
    tickformat = "" if lot else ".0%"
    visible = [i == 0 or i in traces for i in range(len(fig.data))]
    axis = {"yaxis2.title.text": label, "yaxis2.tickformat": tickformat, "yaxis2.autorange": True}
    buttons.append(dict(label=name, method="update", args=[{"visible": visible}, axis]))

fig.update_xaxes(title_text="Longitude (°)", row=1, col=1)
fig.update_yaxes(title_text="Latitude (°)", scaleanchor="x", scaleratio=1 / np.cos(np.deg2rad(43.30)),
                 row=1, col=1)
fig.update_xaxes(title_text="Distance depuis le repère est (m)", row=2, col=1)
fig.update_yaxes(title_text="Vrms médian (g)", rangemode="tozero", row=2, col=1)
fig.update_layout(template="plotly_white", height=720, margin={"l": 78, "r": 130, "t": 125, "b": 60},
                  font={"family": "Arial, sans-serif", "color": "#193141"},
                  updatemenus=[{"buttons": buttons, "x": 0, "y": 1.21, "xanchor": "left", "yanchor": "top"}],
                  legend={"orientation": "h", "x": 0, "y": 1.13, "yanchor": "top"},
                  hoverlabel={"bgcolor": "#14323d", "font_color": "white", "align": "left"})
chart = fig.to_html(full_html=False, include_plotlyjs=True, div_id="vibrations-railguard",
                    config={"displaylogo": False, "responsive": True})

rows = "".join(
    f"<tr><th scope='row'>{escape(str(r['lot']))}</th><td>{r['troncons']}</td>"
    f"<td>{r['avec_cinq_passages']}</td><td>{r['vibrations_recurrentes']}</td><td>{r['chocs_recurrents']}</td></tr>"
    for r in stats_rows
)
html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RailGuard · Vibrations et chocs</title><style>
body{{margin:0;background:#f1f5f5;color:#193141;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(1220px,calc(100% - 32px));margin:32px auto 60px}}
header,section{{background:#fff;margin-bottom:16px;padding:24px}}
header{{border-top:5px solid #146963}} h1{{margin:0 0 7px;font-size:clamp(24px,4vw,40px);line-height:1.13}}
h2{{margin:0 0 10px;font-size:22px}} p{{margin:0}}
.table{{overflow-x:auto}} table{{border-collapse:collapse;min-width:560px}}
th,td{{text-align:left;padding:8px 12px;border-bottom:1px solid #dfe8e9}}
</style></head><body><main>
<header><h1>Vibrations et chocs par tronçon de 20 m</h1>
<p>Corridor principal observé · rame 2 le vendredi · rame 1 le samedi</p></header>
<section><p>Choisissez une mesure ou une vue de récurrence. Survolez un point pour lire ses valeurs et ses effectifs. Les couleurs des mesures brutes utilisent la même échelle entre lots, saturée au 99e percentile pour rester lisible.</p>
{chart}</section>
<section><h2>Couverture de l’analyse statistique</h2><div class="table"><table><thead><tr>
<th scope="col">Lot</th><th scope="col">Tronçons mesurés</th><th scope="col">Au moins 5 passages</th>
<th scope="col">Vibrations récurrentes</th><th scope="col">Chocs récurrents</th></tr></thead><tbody>
{rows}</tbody></table></div></section>
<section><h2>Lecture de la récurrence</h2><p>Un signal revient sur au moins la moitié des passages, avec trois alertes au minimum sur au moins cinq passages évalués. Les seuils de vitesse, de sens et de montage sont estimés pour chaque lot. Un tronçon sans récurrence est évalué dans le contexte de cette campagne.</p></section>
</main></body></html>"""
(OUT / "carte_vibrations_chocs_railguard.html").write_text(html, encoding="utf-8")

fig_static, axes_plot = plt.subplots(2, 1, figsize=(12, 6), layout="constrained", sharex=True)
for lot, color in [("vendredi", "#a44915"), ("samedi", "#294f9c")]:
    for ax, field, title in zip(axes_plot, ["vrms_median_g", "pic_max_g"],
                                ["Vrms médian par tronçon", "Pic maximal par tronçon"]):
        ax.plot(comparison.debut_m + 10, comparison[f"{field}_{lot}"], c=color, lw=1, label=lot.capitalize())
        ax.set(title=title, ylabel="Accélération (g)")
        ax.grid(alpha=.22)
        ax.legend()
axes_plot[-1].set_xlabel("Distance depuis le repère est (m)")
plt.show()
