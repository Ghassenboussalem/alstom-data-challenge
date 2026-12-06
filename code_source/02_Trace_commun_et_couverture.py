from pathlib import Path
import os

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial import cKDTree
from IPython.display import display

PROJECT = Path.cwd()
PREP = Path(os.getenv("RAILGUARD_PREP_DIR", str(PROJECT / "donnees_preparees_vendredi_samedi")))
OUT = PROJECT / "resultats_etape02"
LON_EST, LON_OUEST = -.292, -.432
LAT_ORIGIN, LON_ORIGIN = 43.30, -.36
# Facteurs locaux WGS84 à la latitude de référence.
PHI = np.deg2rad(LAT_ORIGIN)
A, E2 = 6378137., 0.00669437999014
N = A / np.sqrt(1 - E2 * np.sin(PHI)**2)
M = N * (1 - E2) / (1 - E2 * np.sin(PHI)**2)
KX, KY = np.deg2rad(1) * N * np.cos(PHI), np.deg2rad(1) * M
SEGMENT_M, FIT_GRID_M, CORRIDOR_M = 20, 10, 25
MAX_DISAGREEMENT_M = 100
MAX_PASS_GAP_S = 120
MAX_STOP_S = 360
MIN_PASS_SPAN_M = 250
GPS_COLS = ["bloc", "utc_ms", "latitude", "longitude", "vitesse_kmh", "gps_exploitable", "segment_gps"]
LOTS = ["vendredi", "samedi"]


def xy(lat, lon):
    return np.column_stack([(np.asarray(lon) - LON_ORIGIN) * KX, (np.asarray(lat) - LAT_ORIGIN) * KY])


def read_gps():
    manifest = pd.read_csv(PREP / "bilan_qualite.csv", sep=";")
    tables = []
    for row in manifest.itertuples():
        path = PREP / row.lot / row.enregistrement / "contexte_gps_10hz.parquet"
        data = pd.read_parquet(path, columns=GPS_COLS)
        assert data.bloc.is_unique and len(data) == row.blocs
        tables.append(data.assign(lot=row.lot, enregistrement=row.enregistrement,
                                  rame=str(row.rame), capteur=row.capteur))
    return pd.concat(tables, ignore_index=True)

# %%

def construct_route(gps):
    moving = gps.loc[gps.gps_exploitable & gps.vitesse_kmh.between(20, 100)
                     & gps.longitude.between(LON_OUEST, LON_EST)
                     & (gps.longitude.le(-.296) | gps.latitude.ge(43.2878))].copy()
    moving[["x", "y"]] = xy(moving.latitude, moving.longitude)
    moving["bande"] = np.rint(moving.x / FIT_GRID_M).astype(int)
    by_sensor = moving.groupby(["lot", "enregistrement", "bande"]).y.agg(["median", "size"])
    by_lot = by_sensor.loc[by_sensor["size"].ge(3), "median"].groupby(["bande", "lot"]).median()
    reference = by_lot.groupby(level="bande").median()
    grid = np.arange(reference.index.min(), reference.index.max() + 1)
    missing = ~np.isin(grid, reference.index)
    gap = int(np.diff(np.flatnonzero(~missing)).max() - 1)
    if gap > 15:
        raise ValueError(f"Trou supérieur à 150 m dans l’estimation du tracé ({gap} bandes).")
    y = np.interp(grid, reference.index, reference)
    y = gaussian_filter1d(median_filter(y, size=5, mode="nearest"), sigma=1.2, mode="nearest")
    points = np.column_stack([grid * FIT_GRID_M, y])[::-1]
    vectors = np.diff(points, axis=0)
    lengths = np.linalg.norm(vectors, axis=1)
    if lengths.max() > 3.5 * FIT_GRID_M:
        raise ValueError("Saut local du tracé de référence. Examinez les trajectoires voisines.")
    s = np.r_[0, lengths.cumsum()]
    support = by_lot.reset_index().pivot(index="bande", columns="lot", values="median").reindex(grid)
    support["interpole"] = missing
    return points, vectors, lengths, s, support.iloc[::-1]


def nearest_projection(position, route):
    points, vectors, lengths, s, _ = route
    tree = cKDTree(points[:-1] + vectors / 2)
    distances = np.full(len(position), np.nan)
    along = np.full(len(position), np.nan)
    for start in range(0, len(position), 50_000):
        sl = slice(start, start + 50_000)
        p = position[sl]
        _, candidates = tree.query(p, k=8)
        delta = p[:, None, :] - points[candidates]
        fractions = np.clip(np.einsum("ijk,ijk->ij", delta, vectors[candidates])
                            / lengths[candidates]**2, 0, 1)
        errors = np.linalg.norm(delta - fractions[:, :, None] * vectors[candidates], axis=2)
        best = (np.arange(len(p)), errors.argmin(axis=1))
        idx = candidates[best]
        along[sl] = s[idx] + fractions[best] * lengths[idx]
        distances[sl] = errors[best]
    return along, distances


def project(gps, route):
    gps = gps.copy()
    ok = gps.gps_exploitable & gps.latitude.notna() & gps.longitude.notna()
    gps[["s_m", "ecart_m"]] = np.nan
    gps.loc[ok, ["s_m", "ecart_m"]] = np.transpose(
        nearest_projection(xy(gps.latitude.loc[ok], gps.longitude.loc[ok]), route),
    )
    gps["interieur_trace"] = gps.s_m.gt(.001) & gps.s_m.lt(route[3][-1] - .001)
    gps["seconde"] = gps.utc_ms // 1000
    gps["troncon"] = np.floor(gps.s_m / SEGMENT_M).where(gps.interieur_trace).astype("Int64")
    return gps


def at_s(s, route):
    points, _, _, distance, _ = route
    lon = np.interp(s, distance, points[:, 0]) / KX + LON_ORIGIN
    lat = np.interp(s, distance, points[:, 1]) / KY + LAT_ORIGIN
    return lat, lon

# %%

def make_consensus(data):
    eligible = data.loc[data.interieur_trace & data.ecart_m.le(CORRIDOR_M)
                        & data.vitesse_kmh.between(5, 100)]
    sensors = eligible.groupby(["seconde", "enregistrement"]).s_m.median().rename("s").reset_index()
    by_second = sensors.groupby("seconde").s.agg(position_m="median", bas="min", haut="max", capteurs="size")
    by_second["dispersion_m"] = by_second.haut - by_second.bas
    usable = by_second.loc[by_second.dispersion_m.le(MAX_DISAGREEMENT_M)].copy()
    usable["second"] = usable.index.astype("int64")
    # Estimer le sens sans traverser une coupure ni une fenêtre trop courte.
    each = usable.groupby(usable.second.diff().gt(15).cumsum())
    elapsed = each.second.shift(-4) - each.second.shift(4)
    progress = each.position_m.shift(-4) - each.position_m.shift(4)
    rate = (progress / elapsed).where(elapsed.le(16))
    smooth_rate = rate.groupby(each.ngroup()).transform(
        lambda values: values.rolling(9, center=True, min_periods=5).median(),
    )
    usable["sens"] = np.select([smooth_rate.gt(1.0), smooth_rate.lt(-1.0)], [1, -1], default=0)
    return by_second, usable


def directional_passes(usable, lot, rame):
    active = usable.loc[usable.sens.ne(0)].copy()
    new = active.sens.ne(active.sens.shift()) | active.second.diff().gt(MAX_PASS_GAP_S)
    runs = active.groupby(new.cumsum()).agg(
        debut_s=("second", "first"), fin_s=("second", "last"),
        s_debut_m=("position_m", "first"), s_fin_m=("position_m", "last"),
        s_min_m=("position_m", "min"), s_max_m=("position_m", "max"),
        sens=("sens", "first"), secondes_observees=("second", "size"),
    )
    runs = runs.loc[runs.secondes_observees.ge(15) & (runs.s_max_m - runs.s_min_m).ge(MIN_PASS_SPAN_M)
                    & ((runs.s_fin_m - runs.s_debut_m) * runs.sens).ge(MIN_PASS_SPAN_M * .7)].copy()
    result = []
    for current in runs.to_dict("records"):
        if result:
            previous = result[-1]
            gap = current["debut_s"] - previous["fin_s"]
            movement = (current["s_debut_m"] - previous["s_fin_m"]) * current["sens"]
            continuation = (-250 <= movement <= 300 and gap <= MAX_STOP_S)
            continuation |= (-80 <= movement <= 40 * gap + 100 and gap <= MAX_PASS_GAP_S)
            if previous["sens"] == current["sens"] and continuation:
                previous["fin_s"] = current["fin_s"]
                previous["s_fin_m"] = current["s_fin_m"]
                previous["s_min_m"] = min(previous["s_min_m"], current["s_min_m"])
                previous["s_max_m"] = max(previous["s_max_m"], current["s_max_m"])
                previous["secondes_observees"] += current["secondes_observees"]
                continue
        result.append(current)
    passages = pd.DataFrame(result)
    if passages.empty:
        raise ValueError(f"Aucune circulation exploitable pour {lot}, rame {rame}.")
    passages.insert(0, "passage", [f"{lot}-r{rame}-{n:03d}" for n in range(1, len(passages) + 1)])
    return passages.assign(lot=lot, rame=rame)


def attach_passes(projected):
    parts, windows, audits = [], [], []
    for (lot, rame), data in projected.groupby(["lot", "rame"], sort=False):
        all_seconds, usable = make_consensus(data)
        passes = directional_passes(usable, lot, rame)
        windows.append(passes)
        active = usable.loc[usable.sens.ne(0), ["second", "position_m", "sens"]].reset_index(drop=True)
        matched = pd.merge_asof(active, passes[["passage", "sens", "debut_s", "fin_s"]],
                                left_on="second", right_on="debut_s", direction="backward",
                                suffixes=("", "_passage"))
        matched = matched.loc[matched.second.le(matched.fin_s) & matched.sens.eq(matched.sens_passage)]
        pass_by_s = matched.set_index("second")
        data = data.copy()
        data["position_consensus_m"] = data.seconde.map(pass_by_s.position_m)
        data["passage"] = data.seconde.map(pass_by_s.passage).astype("string")
        data["sens"] = data.seconde.map(pass_by_s.sens).astype("Int8")
        data["compatible_passage"] = (
            data.passage.notna() & data.interieur_trace & data.vitesse_kmh.between(5, 100)
            & data.s_m.sub(data.position_consensus_m).abs().le(MAX_DISAGREEMENT_M)
        )
        parts.append(data)
        audits.append(dict(lot=lot, rame=rame, secondes_avec_mesure=len(all_seconds),
                           secondes_multicapteurs=int(all_seconds.capteurs.gt(1).sum()),
                           dispersion_p95_m=all_seconds.loc[all_seconds.capteurs.gt(1), "dispersion_m"].quantile(.95),
                           secondes_divergentes=int(all_seconds.dispersion_m.gt(MAX_DISAGREEMENT_M).sum()),
                           sequences=len(passes)))
    passes = pd.concat(windows, ignore_index=True)
    assert passes.passage.is_unique
    return pd.concat(parts, ignore_index=True), passes, pd.DataFrame(audits)

# %%

def grid_segments(route):
    total = route[3][-1]
    start = np.arange(0, total, SEGMENT_M)
    end = np.minimum(start + SEGMENT_M, total)
    lat, lon = at_s((start + end)/2, route)
    return pd.DataFrame({"troncon": np.arange(len(start)), "debut_m": start, "fin_m": end,
                         "longueur_m": end - start, "partiel": end - start < SEGMENT_M,
                         "latitude": lat, "longitude": lon})


def count_visits(data, grid, corridor):
    chosen = data.loc[data.compatible_passage & data.ecart_m.le(corridor)].copy()
    chosen["sous_troncon"] = (np.floor((chosen.s_m % SEGMENT_M)/5)).astype("int8")
    context = ["lot", "rame", "passage", "sens", "troncon", "enregistrement", "segment_gps"]
    pieces = chosen.groupby(context, observed=True).agg(
        points=("s_m", "size"), s_min_m=("s_m", "min"), s_max_m=("s_m", "max"),
        sous_troncons=("sous_troncon", "nunique"), ecart_median_m=("ecart_m", "median"),
    ).reset_index()
    length = pieces.troncon.map(grid.set_index("troncon").longueur_m)
    pieces["couverture_m"] = pieces.s_max_m - pieces.s_min_m
    good = pieces.loc[pieces.points.ge(3) & pieces.couverture_m.ge(length * .6)
                      & pieces.sous_troncons.ge(np.minimum(3, np.ceil(length / 5)))].copy()
    visits = good.groupby(context[:5], as_index=False, observed=True).agg(
        capteurs=("enregistrement", "nunique"), couverture_m=("couverture_m", "max"),
        ecart_median_m=("ecart_median_m", "median"),
    )
    assert not visits.duplicated(["lot", "passage", "troncon"]).any()
    return visits, good


def coverage_panel(grid, visits):
    result = grid.copy()
    for lot in LOTS:
        selected = visits.loc[visits.lot.eq(lot)]
        result[lot] = result.troncon.map(selected.groupby("troncon").size()).fillna(0).astype(int)
        for value, name in [(1, "vers_ouest"), (-1, "vers_est")]:
            counts = selected.loc[selected.sens.eq(value)].groupby("troncon").size()
            result[f"{lot}_{name}"] = result.troncon.map(counts).fillna(0).astype(int)
    both = result.vendredi.gt(0) & result.samedi.gt(0)
    result["couverture"] = np.select(
        [both, result.vendredi.gt(0), result.samedi.gt(0)],
        ["Deux lots", "Vendredi seulement", "Samedi seulement"],
        default="Sans passage validé",
    )
    assert result[LOTS].sum().sum() == len(visits)
    return result

# %%

raw_gps = read_gps()
route = construct_route(raw_gps)
projected = project(raw_gps, route)
assigned, passes, chrono = attach_passes(projected)
grid = grid_segments(route)
visits, windows = count_visits(assigned, grid, CORRIDOR_M)
coverage = coverage_panel(grid, visits)
assert len(assigned) == len(raw_gps)
assert not assigned.duplicated(["lot", "enregistrement", "bloc"]).any()
assert visits.passage.isin(passes.passage).all()
assert grid.fin_m.iat[-1] == route[3][-1]
np.testing.assert_allclose(grid.debut_m.iloc[1:].to_numpy(), grid.fin_m.iloc[:-1].to_numpy())
assert grid.loc[~grid.partiel, "longueur_m"].eq(SEGMENT_M).all()
for _, periods in passes.groupby(["lot", "rame"]):
    assert periods.debut_s.gt(periods.fin_s.shift()).iloc[1:].all()

accepted = assigned.compatible_passage & assigned.ecart_m.le(CORRIDOR_M)
assigned["gps_dans_passage"] = accepted
assigned["passage_utilisable"] = assigned.passage.where(accepted)
assigned["troncon_utilisable"] = assigned.troncon.where(accepted)
assert assigned.loc[accepted, "troncon"].notna().all()
assert assigned.loc[accepted, "s_m"].between(0, route[3][-1]).all()
laterals = (assigned.loc[assigned.interieur_trace & assigned.vitesse_kmh.between(20, 100)]
            .groupby(["lot", "capteur"]).ecart_m.quantile([.50, .90, .95]).unstack())
laterals.columns = ["médiane (m)", "P90 (m)", "P95 (m)"]
full = coverage.loc[~coverage.partiel]

sensitivity = []
for corridor in [15, CORRIDOR_M, 35]:
    alternative = visits if corridor == CORRIDOR_M else count_visits(assigned, grid, corridor)[0]
    audit = coverage_panel(grid, alternative)
    sensitivity.append({"couloir_m": corridor, "couples_passage_troncon": len(alternative),
                        "troncons_pleins_meme_classe": int(audit.loc[~grid.partiel, "couverture"].eq(full.couverture).sum()),
                        "troncons_communs_20m": int(audit.loc[~grid.partiel, "couverture"].eq("Deux lots").sum())})
sensitivity = pd.DataFrame(sensitivity)

print(f"Tracé principal : {route[3][-1]:.2f} m. Bandes interpolées : {route[4].interpole.sum()}.")
print(f"{len(full)} tronçons complets de 20 m et {int(coverage.partiel.sum())} tronçon terminal partiel.")
display(chrono.round(2))
display(passes.groupby(["lot", "sens"]).size().unstack(fill_value=0).rename(
    columns={-1: "vers l’est", 1: "vers l’ouest"},
))
display(laterals.round(2))
display(full.couverture.value_counts().rename("tronçons complets"))
display(sensitivity)

# %%

import json
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import matplotlib.pyplot as plt

OUT.mkdir(exist_ok=True)
points_s = route[3]
node_lat, node_lon = at_s(points_s, route)
nodes = pd.DataFrame({"s_m": points_s, "latitude": node_lat, "longitude": node_lon,
                      "interpole": route[4].interpole.to_numpy(),
                      "support_vendredi": route[4].vendredi.notna().to_numpy(),
                      "support_samedi": route[4].samedi.notna().to_numpy()})
passes["debut_paris"] = pd.to_datetime(passes.debut_s, unit="s", utc=True).dt.tz_convert("Europe/Paris")
passes["fin_paris"] = pd.to_datetime(passes.fin_s, unit="s", utc=True).dt.tz_convert("Europe/Paris")
for name, table in {
    "trace_reference": nodes, "couverture_troncons_20m": coverage,
    "passages_rame": passes, "qualite_chronologie": chrono,
    "sensibilite_couloir": sensitivity,
}.items():
    table.to_csv(OUT / f"{name}.csv", index=False, sep=";", encoding="utf-8-sig", float_format="%.8f")
visits.to_parquet(OUT / "couverture_par_passage.parquet", index=False, compression="zstd")
windows.to_parquet(OUT / "couverture_par_capteur.parquet", index=False, compression="zstd")
columns = ["lot", "rame", "enregistrement", "capteur", "bloc", "utc_ms", "segment_gps", "s_m", "ecart_m",
           "gps_dans_passage", "passage_utilisable", "troncon_utilisable", "sens"]
mapping = assigned[columns].copy()
mapping["sens"] = mapping.sens.where(mapping.gps_dans_passage)
mapping.to_parquet(OUT / "affectations_gps.parquet", index=False, compression="zstd")

palette = {"Deux lots": "#146963", "Vendredi seulement": "#964b19",
           "Samedi seulement": "#3157a4", "Sans passage validé": "#697587"}
fig = make_subplots(rows=2, cols=1, row_heights=[.55, .45], vertical_spacing=.21,
                    subplot_titles=("Tracé reconstruit et couverture GPS", "Passages validés par tronçon"))
fig.add_trace(go.Scatter(x=route[0][:, 0], y=route[0][:, 1], mode="lines",
                         line={"color": "#c7d4da", "width": 4}, showlegend=False,
                         hoverinfo="skip"), row=1, col=1)
for label, color in palette.items():
    subset = full.loc[full.couverture.eq(label)]
    if subset.empty:
        continue
    points = xy(subset.latitude, subset.longitude)
    hint = [
        f"<b>{r.debut_m:.0f}–{r.fin_m:.0f} m</b><br>GPS {r.latitude:.5f}, {r.longitude:.5f}<br>"
        f"Vendredi {r.vendredi} · samedi {r.samedi}<br>"
        f"Vers l’ouest {r.vendredi_vers_ouest + r.samedi_vers_ouest} · "
        f"vers l’est {r.vendredi_vers_est + r.samedi_vers_est}"
        for r in subset.itertuples()
    ]
    fig.add_trace(go.Scatter(x=points[:, 0], y=points[:, 1], mode="markers", name=label,
                             marker={"color": color, "size": 6}, text=hint,
                             hovertemplate="%{text}<extra></extra>"), row=1, col=1)
for lot, color in [("vendredi", "#a14b1a"), ("samedi", "#3157a4")]:
    fig.add_trace(go.Scatter(x=full.debut_m + 10, y=full[lot], mode="lines", name=lot.capitalize(),
                             line={"color": color, "width": 1.7}, customdata=full.debut_m,
                             hovertemplate="%{customdata:.0f} m · %{y} passages<extra>" + lot.capitalize() + "</extra>"),
                  row=2, col=1)
fig.update_xaxes(title_text="Position est–ouest locale (m)", row=1, col=1)
fig.update_yaxes(title_text="Position nord–sud (m)", scaleanchor="x", scaleratio=1, row=1, col=1)
fig.update_xaxes(title_text="Distance depuis le repère est (m)", row=2, col=1)
fig.update_yaxes(title_text="Passages", rangemode="tozero", row=2, col=1)
fig.update_layout(template="plotly_white", height=720, margin={"l": 75, "r": 30, "t": 105, "b": 50},
                  font={"family": "Arial, sans-serif", "color": "#163141"},
                  legend={"orientation": "h", "x": 0, "y": 1.15},
                  hoverlabel={"bgcolor": "#173544", "font_color": "white", "align": "left"})
chart = fig.to_html(full_html=False, include_plotlyjs=True, div_id="traces-railguard",
                    config={"displaylogo": False, "responsive": True})
counts = full.couverture.value_counts()
length = f"{route[3][-1] / 1000:.2f}".replace(".", ",")
rows = "".join(f"<tr><th scope='row'>{label}</th><td>{int(counts.get(label, 0))}</td></tr>" for label in palette)
html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RailGuard · Tracé et couverture des passages</title><style>
body{{margin:0;background:#f0f4f4;color:#163141;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(1200px,calc(100% - 32px));margin:32px auto 60px}}
header,section{{background:#fff;margin-bottom:16px;padding:24px}}
header{{border-top:5px solid #146963}} h1{{margin:0 0 7px;font-size:clamp(24px,4vw,40px);line-height:1.13}}
h2{{margin:0 0 10px;font-size:22px}} p{{margin:0}} table{{border-collapse:collapse;min-width:50%}}
th,td{{text-align:left;padding:8px 12px;border-bottom:1px solid #dfe8e9}}
</style></head><body><main>
<header><h1>Tracé commun et couverture des passages</h1>
<p>{length} km reconstruits · {len(full)} tronçons complets de 20 m · lots du vendredi et du samedi</p></header>
<section><p>Survolez un point pour afficher le tronçon et ses comptages. Utilisez la légende pour masquer une catégorie ou un lot.</p>
{chart}</section>
<section><h2>Couverture des tronçons de 20 m</h2><table><thead><tr><th scope="col">Lot observé</th><th scope="col">Tronçons</th></tr></thead><tbody>{rows}</tbody></table></section>
<section><h2>Comment les passages sont comptés</h2>
<p>Les capteurs d’une même rame partagent un passage lorsqu’ils observent la même circulation. Un tronçon compte au plus une fois par passage. Le repère 0 m se trouve à l’est. Le tracé restitue le corridor principal observé à partir du GPS.</p></section>
</main></body></html>"""
(OUT / "carte_couverture_railguard.html").write_text(html, encoding="utf-8")
geojson = {"type": "Feature", "properties": {"longueur_m": float(route[3][-1]), "origine": "est"},
           "geometry": {"type": "LineString", "coordinates": np.column_stack([node_lon, node_lat]).tolist()}}
(OUT / "trace_reference.geojson").write_text(json.dumps(geojson), encoding="utf-8")

figure, (ax, profile) = plt.subplots(2, 1, figsize=(12, 6), layout="constrained")
ax.plot(node_lon, node_lat, c="#c7d4da", lw=1.5)
for label, color in palette.items():
    sub = full.loc[full.couverture.eq(label)]
    if not sub.empty:
        ax.scatter(sub.longitude, sub.latitude, s=12, c=color, label=label)
ax.set(xlabel="Longitude (°)", ylabel="Latitude (°)", title="Tracé commun et couverture par lot")
ax.legend(loc="best", ncols=3, fontsize=8)
for lot, color in [("vendredi", "#a14b1a"), ("samedi", "#3157a4")]:
    profile.plot(full.debut_m + 10, full[lot], label=lot.capitalize(), color=color, lw=1)
profile.set(xlabel="Distance depuis l’est (m)", ylabel="Passages validés")
profile.legend(loc="best")
plt.show()
