from pathlib import Path
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits
from IPython.display import display

PROJECT = Path.cwd()
STAT = Path(os.getenv("RAILGUARD_STAT_DIR", str(PROJECT / "resultats_etape03")))
TRACE = Path(os.getenv("RAILGUARD_TRACE_DIR", str(PROJECT / "resultats_etape02")))
OUT = PROJECT / "resultats_etape04"
FEATURES_LOCAL = ["vitesse_kmh", "accel_gps_ms2", "sens", "capteur"]
FEATURES_TRANSFER = ["vitesse_kmh", "accel_gps_ms2", "sens"]
SPEED_BINS = [5, 25, 45, 65, 80, 100]
MIN_REFERENCE = 40
MIN_SOURCE_PASSES = 3
BLOCK_M, BUFFER_M = 400, 60
TEST_CYCLES = 3
BLOCK_PHASE = 1
BASELINE = "Médiane conditionnelle"
MODEL = "Arbres en gradient"
DEV = "Développement"
TEMPORAL = "Passages inédits"
SPATIAL = "Tronçons inédits"
DOUBLE = "Passages et tronçons inédits"
TRANSFER = "Transfert samedi vers vendredi"
OTHER = "Tampon ou tronçon sans référence"
TESTS = [TEMPORAL, SPATIAL, DOUBLE, TRANSFER]
KEY = ["lot", "passage", "troncon", "enregistrement"]
CRITICAL = [2020, 10200]

source_columns = [*KEY, "rame", "sens", "capteur", "vitesse_kmh", "accel_gps_ms2",
                  "regime", "vrms_g", "pic_g", "debut_utc_ms", "fin_utc_ms"]
observations = pd.read_parquet(STAT / "observations_capteur_troncon.parquet", columns=source_columns)
passes = pd.read_csv(TRACE / "passages_rame.csv", sep=";").sort_values(["lot", "debut_s"])
passes["cycle"] = passes.groupby("lot").cumcount().floordiv(2) + 1
assert passes.passage.is_unique and not observations.duplicated(KEY).any()
observations = observations.merge(passes[["lot", "passage", "cycle"]], on=["lot", "passage"],
                                  how="left", validate="many_to_one")
assert observations.cycle.notna().all()
assert observations.vitesse_kmh.between(5, 100).all()
assert np.isfinite(observations[["vrms_g", "pic_g"]]).all().all()
observations["distance_m"] = observations.troncon * 20 + 10
observations["bloc"] = (observations.distance_m // BLOCK_M).astype(int)
observations["classe_vitesse"] = pd.cut(observations.vitesse_kmh, SPEED_BINS, labels=False,
                                        include_lowest=True).astype(int)
observations["obs_id"] = np.arange(len(observations))

# %%

def inside_blocks(distance, blocks, margin=0):
    coord = np.asarray(distance)[:, None]
    starts = np.asarray(blocks)[None, :] * BLOCK_M
    return ((coord >= starts - margin) & (coord < starts + BLOCK_M + margin)).any(axis=1)


def partition_saturday(data):
    frame = data.copy()
    blocks = np.sort(frame.bloc.unique())
    reserved = blocks[blocks % 4 == BLOCK_PHASE]
    recent = np.sort(frame.cycle.unique())[-TEST_CYCLES:]
    held_pass = frame.cycle.isin(recent)
    held_location = frame.bloc.isin(reserved)
    exclusion = inside_blocks(frame.distance_m, reserved, BUFFER_M)
    development = ~held_pass & ~exclusion
    known = frame.troncon.isin(frame.loc[development, "troncon"])
    frame["jeu"] = np.select(
        [development, held_pass & ~exclusion & known, ~held_pass & held_location,
         held_pass & held_location],
        [DEV, TEMPORAL, SPATIAL, DOUBLE],
        default=OTHER,
    )
    train = frame.loc[frame.jeu.eq(DEV)]
    assert set(train.passage).isdisjoint(frame.loc[frame.jeu.isin([TEMPORAL, DOUBLE]), "passage"])
    assert set(train.troncon).isdisjoint(frame.loc[frame.jeu.isin([SPATIAL, DOUBLE]), "troncon"])
    assert set(frame.loc[frame.jeu.eq(TEMPORAL), "troncon"]).issubset(train.troncon)
    assert not inside_blocks(train.distance_m, reserved, BUFFER_M).any()
    assert set(TESTS[:3]).issubset(frame.jeu.unique())
    return frame, reserved, recent


def transfer_domain(training, target):
    conditions = ["troncon", "sens", "classe_vitesse"]
    counts = training.groupby(conditions, as_index=False).passage.nunique().rename(
        columns={"passage": "passages_samedi_conditions"},
    )
    frame = target.merge(counts, on=conditions, how="left", validate="many_to_one")
    frame["passages_samedi_conditions"] = frame.passages_samedi_conditions.fillna(0).astype(int)
    common = frame.troncon.isin(training.troncon)
    eligible = frame.passages_samedi_conditions.ge(MIN_SOURCE_PASSES)
    frame["jeu"] = np.select(
        [eligible, common],
        [TRANSFER, "Conditions peu représentées le samedi"],
        default="Tronçon sans mesure le samedi",
    )
    return frame


sat = observations.loc[observations.lot.eq("samedi")]
fri = observations.loc[observations.lot.eq("vendredi")]
sat_roles, reserved, recent = partition_saturday(sat)
fri_roles = transfer_domain(sat, fri)
development = sat_roles.loc[sat_roles.jeu.eq(DEV)]
internal = sat_roles.loc[sat_roles.jeu.isin(TESTS[:3])]
external = fri_roles.loc[fri_roles.jeu.eq(TRANSFER)]
assert not external.empty and set(external.passage).isdisjoint(sat.passage)
print("Plages du test spatial (m)", [(int(b*BLOCK_M), int((b+1)*BLOCK_M)) for b in reserved])
print("Cycles du test chronologique", recent.tolist())
display(pd.concat([sat_roles, fri_roles]).groupby(["lot", "jeu"]).agg(
    observations=("obs_id", "size"), passages=("passage", "nunique"), troncons=("troncon", "nunique"),
))

# %%

def calibration(frame, values, quantile, allow_sensor):
    work = frame.assign(valeur=np.asarray(values))
    levels = [["sens", "classe_vitesse"], ["classe_vitesse"]]
    if allow_sensor:
        levels = [["capteur", "sens", "classe_vitesse"], ["capteur", "classe_vitesse"], *levels]
    estimates = []
    for columns in levels:
        groups = work.groupby(columns).valeur
        supported = groups.quantile(quantile).loc[groups.size().ge(MIN_REFERENCE)]
        estimates.append((columns, supported))
    return estimates, float(work.valeur.quantile(quantile))


def apply_calibration(frame, fitted):
    estimates, default = fitted
    values = np.full(len(frame), default)
    for columns, lookup in reversed(estimates):
        labels = (pd.Index(frame[columns[0]]) if len(columns) == 1
                  else pd.MultiIndex.from_frame(frame[columns]))
        candidate = lookup.reindex(labels).to_numpy()
        values = np.where(np.isfinite(candidate), candidate, values)
    return values


def fit_models(train, features):
    with_sensor = "capteur" in features
    categories = ["sens", "capteur"] if with_sensor else ["sens"]
    transforms = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categories)],
        remainder="passthrough",
    )
    regress = HistGradientBoostingRegressor(
        loss="absolute_error", learning_rate=.06, max_iter=130, max_leaf_nodes=15,
        min_samples_leaf=65, l2_regularization=.6, early_stopping=False, random_state=42,
    )
    model = make_pipeline(transforms, regress)
    with threadpool_limits(limits=2):
        model.fit(train[features], train.vrms_g)
    return model, calibration(train, train.vrms_g, .5, with_sensor)


def predict(frame, fitted, features):
    model, base = fitted
    with threadpool_limits(limits=2):
        gradient = np.maximum(0, model.predict(frame[features]))
    return pd.DataFrame({BASELINE: apply_calibration(frame, base), MODEL: gradient}, index=frame.index)


def score(frame, predictions, phase, protocol):
    rows = []
    for name in [BASELINE, MODEL]:
        pred = predictions[name]
        abs_error = (frame.vrms_g - pred).abs()
        balanced = abs_error.groupby([frame.passage, frame.troncon]).mean().mean()
        rows.append(dict(
            phase=phase, protocole=protocol, modele=name, observations=len(frame),
            passages=frame.passage.nunique(), troncons=frame.troncon.nunique(),
            mae_g=mean_absolute_error(frame.vrms_g, pred),
            rmse_g=float(np.sqrt(mean_squared_error(frame.vrms_g, pred))),
            r2=r2_score(frame.vrms_g, pred), mae_par_passage_troncon_g=balanced,
        ))
    return rows


def grouped_validation(frame, features, group, title):
    prediction = pd.DataFrame(np.nan, index=frame.index, columns=[BASELINE, MODEL])
    audits = []
    validation = GroupKFold(n_splits=4)
    for fold, (i, j) in enumerate(validation.split(frame, groups=frame[group]), 1):
        train, held = frame.iloc[i], frame.iloc[j]
        if group == "bloc":
            train = train.loc[~inside_blocks(train.distance_m, held.bloc.unique(), BUFFER_M)]
            assert set(train.troncon).isdisjoint(held.troncon)
        else:
            assert set(train.passage).isdisjoint(held.passage)
        prediction.loc[held.index] = predict(held, fit_models(train, features), features)
        audits.append(dict(validation=title, pli=fold, train_n=len(train), validation_n=len(held),
                           groupes_reserves=" ".join(map(str, sorted(held[group].unique())))))
    assert prediction.notna().all().all()
    return prediction, score(frame, prediction, "Validation", title), audits

# %%

cv_time, scores_time, folds_time = grouped_validation(development, FEATURES_LOCAL, "cycle", "Samedi · cycles")
cv_space, scores_space, folds_space = grouped_validation(development, FEATURES_LOCAL, "bloc", "Samedi · blocs spatiaux")
cv_transfer, scores_transfer, folds_transfer = grouped_validation(
    sat, FEATURES_TRANSFER, "cycle", "Transfert · validation sur le samedi seul",
)
trained = fit_models(development, FEATURES_LOCAL)
trained_transfer = fit_models(sat, FEATURES_TRANSFER)
pred_internal = predict(internal, trained, FEATURES_LOCAL)
pred_external = predict(external, trained_transfer, FEATURES_TRANSFER)
test_rows = []
for test in TESTS[:3]:
    frame = internal.loc[internal.jeu.eq(test)]
    test_rows.extend(score(frame, pred_internal.loc[frame.index], "Test", test))
test_rows.extend(score(external, pred_external, "Test", TRANSFER))
metrics = pd.DataFrame([*scores_time, *scores_space, *scores_transfer, *test_rows])
folds = pd.DataFrame([*folds_time, *folds_space, *folds_transfer])
display(metrics.loc[metrics.phase.eq("Validation")].round(4))
display(metrics.loc[metrics.phase.eq("Test")].round(4))

# %%

def alert_rules(train, out_of_fold, with_sensor):
    return {
        "vrms": calibration(train, train.vrms_g, .90, with_sensor),
        "pic": calibration(train, train.pic_g, .95, with_sensor),
        "residu": calibration(train, train.vrms_g - out_of_fold[MODEL], .95, with_sensor),
    }


def detect(frame, predictions, rules):
    result = frame.copy()
    result["vrms_predit_g"] = predictions[MODEL]
    result["mediane_reference_g"] = predictions[BASELINE]
    result["residu_g"] = result.vrms_g - result.vrms_predit_g
    for name in rules:
        result[f"seuil_{name}_g"] = np.maximum(.001, apply_calibration(result, rules[name]))
    for key in ["vrms", "pic", "residu"]:
        result[f"ratio_{key}"] = result[f"{key}_g"] / result[f"seuil_{key}_g"]
    return result


local_rules = alert_rules(development, cv_time, True)
transfer_rules = alert_rules(sat, cv_transfer, False)
predictions = pd.concat([detect(internal, pred_internal, local_rules),
                         detect(external, pred_external, transfer_rules)], ignore_index=True)
assert predictions.obs_id.is_unique
visits = predictions.groupby(["jeu", "lot", "troncon", "passage", "sens"], as_index=False).agg(
    vrms_g=("vrms_g", "median"), vrms_predit_g=("vrms_predit_g", "median"),
    residu_g=("residu_g", "median"), pic_g=("pic_g", "max"), capteurs=("capteur", "nunique"),
    ratio_vrms=("ratio_vrms", "median"), ratio_pic=("ratio_pic", "median"),
    ratio_residu=("ratio_residu", "median"),
)
assert not visits.duplicated(["lot", "troncon", "passage"]).any()
stat = visits.ratio_vrms.gt(1) | visits.ratio_pic.gt(1)
ai = visits.ratio_residu.gt(1)
visits["statistique"] = stat
visits["ia"] = ai
visits["choc_statistique"] = visits.ratio_pic.gt(1)
visits["les_deux"] = stat & ai
visits["stat_seule"] = stat & ~ai
visits["ia_seule"] = ai & ~stat
visits["aucune"] = ~stat & ~ai
bools = ["les_deux", "stat_seule", "ia_seule", "aucune"]
agreements = visits.groupby("jeu")[bools + ["choc_statistique"]].sum().reset_index()
coords = pd.read_csv(TRACE / "couverture_troncons_20m.csv", sep=";")
comparison = visits.groupby(["jeu", "lot", "troncon"], as_index=False).agg(
    passages=("passage", "nunique"), vrms_observe_g=("vrms_g", "median"),
    vrms_predit_g=("vrms_predit_g", "median"), residu_median_g=("residu_g", "median"),
    pic_max_g=("pic_g", "max"), chocs_stats=("choc_statistique", "sum"),
    **{field: (field, "sum") for field in bools},
).merge(coords[["troncon", "debut_m", "fin_m", "latitude", "longitude"]],
        on="troncon", how="left", validate="many_to_one")
assert comparison[bools].sum(axis=1).eq(comparison.passages).all()
rules = [comparison.les_deux.gt(0), comparison.stat_seule.gt(0) & comparison.ia_seule.gt(0),
         comparison.stat_seule.gt(0), comparison.ia_seule.gt(0)]
comparison["categorie"] = np.select(
    rules, ["Concordance sur un passage", "Alertes sur des passages distincts",
            "Statistique seule", "IA seule"], default="Aucune alerte",
)
display(agreements)
focus = comparison.loc[comparison.debut_m.isin(CRITICAL)]
display(focus[["jeu", "debut_m", "fin_m", "passages", "vrms_observe_g", "vrms_predit_g",
               "residu_median_g", "pic_max_g", *bools]].round(4))

# %%

from html import escape
from importlib.metadata import version
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots

OUT.mkdir(exist_ok=True)
roles = pd.concat([sat_roles, fri_roles], ignore_index=True)
for name, data in {
    "jeu_entrainement_et_tests": roles,
    "predictions_test": predictions,
    "comparaison_passages_troncons": visits,
}.items():
    data.to_parquet(OUT / f"{name}.parquet", index=False, compression="zstd")
for name, data in {
    "metriques_validation_test": metrics, "plis_validation": folds,
    "accord_statistique_ia": agreements, "comparaison_troncons_20m": comparison,
}.items():
    data.to_csv(OUT / f"{name}.csv", index=False, sep=";", encoding="utf-8-sig", float_format="%.8f")
for name, fitted, features, thresholds in [
    ("jumeau_samedi", trained, FEATURES_LOCAL, local_rules),
    ("jumeau_transfert", trained_transfer, FEATURES_TRANSFER, transfer_rules),
]:
    joblib.dump({
        "modele": fitted[0], "mediane_conditionnelle": fitted[1], "variables": features,
        "seuils": thresholds, "classes_vitesse_kmh": SPEED_BINS, "unite": "g",
        "versions": {p: version(p) for p in ["scikit-learn", "pandas", "joblib", "numpy"]},
    }, OUT / f"{name}.joblib", compress=3)

fig_static, axes = plt.subplots(2, 4, figsize=(15, 7), layout="constrained")
for idx, protocol in enumerate(TESTS):
    part = predictions.loc[predictions.jeu.eq(protocol)]
    cap = float(part[["vrms_g", "vrms_predit_g"]].max().max()) * 1.03
    axes[0, idx].scatter(part.vrms_g, part.vrms_predit_g, s=6, alpha=.25, c="#176d76")
    axes[0, idx].plot([0, cap], [0, cap], "--", c="#a7483d", lw=1)
    axes[0, idx].set(title=protocol.replace(" et ", " et\n").replace("samedi vers", "samedi vers\n"),
                     xlabel="Vrms observé (g)", ylabel="Vrms prédit (g)", xlim=(0, cap), ylim=(0, cap))
    axes[0, idx].set_aspect("equal", adjustable="box")
    axes[1, idx].hist(part.residu_g, bins=32, color="#176d76")
    axes[1, idx].axvline(0, c="#a7483d", ls="--", lw=1)
    axes[1, idx].set(xlabel="Observé − prédit (g)", ylabel="Observations")
plt.show()

nodes = pd.read_csv(TRACE / "trace_reference.csv", sep=";")
palette = {"Aucune alerte": "#788997", "Statistique seule": "#a44915",
           "IA seule": "#264d9f", "Alertes sur des passages distincts": "#7a459d",
           "Concordance sur un passage": "#a92653"}
fig = make_subplots(rows=2, cols=1, row_heights=[.53, .47], vertical_spacing=.21,
                    subplot_titles=("Tronçons évalués", "Écart médian entre mesure et prédiction"))
fig.add_trace(go.Scatter(x=nodes.longitude, y=nodes.latitude, mode="lines",
                         line={"color": "#c7d4da", "width": 4}, showlegend=False, hoverinfo="skip"),
              row=1, col=1)
layers = []
for idx, protocol in enumerate(TESTS):
    start = len(fig.data)
    view = comparison.loc[comparison.jeu.eq(protocol)]
    for label, color in palette.items():
        points = view.loc[view.categorie.eq(label)]
        if points.empty:
            continue
        hint = [
            f"<b>{r.debut_m:.0f}–{r.fin_m:.0f} m · {r.lot}</b><br>"
            f"{r.passages} passages · deux méthodes {r.les_deux}<br>"
            f"Statistique seule {r.stat_seule} · IA seule {r.ia_seule}<br>"
            f"Vrms mesuré {r.vrms_observe_g:.3f} g · prédit {r.vrms_predit_g:.3f} g<br>"
            f"Résidu médian {r.residu_median_g:+.3f} g · pic maximal {r.pic_max_g:.3f} g"
            for r in points.itertuples()
        ]
        props = dict(visible=idx == 0, mode="markers", name=label, text=hint,
                     legendgroup=f"{idx}-{label}", hovertemplate="%{text}<extra></extra>",
                     marker={"size": 6, "color": color})
        fig.add_trace(go.Scatter(x=points.longitude, y=points.latitude, **props), row=1, col=1)
        fig.add_trace(go.Scatter(x=points.debut_m + 10, y=points.residu_median_g, showlegend=False, **props),
                      row=2, col=1)
    layers.append(range(start, len(fig.data)))
buttons = [
    dict(label=label, method="update", args=[
        {"visible": [i == 0 or i in traces for i in range(len(fig.data))]},
        {"yaxis2.autorange": True},
    ])
    for label, traces in zip(TESTS, layers)
]
fig.add_hline(y=0, line_dash="dot", line_color="#94a3b8", row=2, col=1)
fig.update_xaxes(title_text="Longitude (°)", row=1, col=1)
fig.update_yaxes(title_text="Latitude (°)", scaleanchor="x", scaleratio=1 / np.cos(np.deg2rad(43.30)),
                 row=1, col=1)
fig.update_xaxes(title_text="Distance depuis le repère est (m)", row=2, col=1)
fig.update_yaxes(title_text="Observé − prédit (g)", row=2, col=1)
fig.update_layout(template="plotly_white", height=720, margin={"l": 78, "r": 35, "t": 125, "b": 60},
                  font={"family": "Arial, sans-serif", "color": "#193141"},
                  updatemenus=[{"buttons": buttons, "x": 0, "y": 1.21, "xanchor": "left", "yanchor": "top"}],
                  legend={"orientation": "h", "x": 0, "y": 1.13, "yanchor": "top"},
                  hoverlabel={"bgcolor": "#14323d", "font_color": "white", "align": "left"})
chart = fig.to_html(full_html=False, include_plotlyjs=True, div_id="jumeau-railguard",
                    config={"displaylogo": False, "responsive": True})
rows = "".join(
    f"<tr><th scope='row'>{escape(str(r.protocole))}</th><td>{escape(str(r.modele))}</td>"
    f"<td>{r.observations}</td><td>{r.mae_g:.4f}</td><td>{r.rmse_g:.4f}</td><td>{r.r2:.3f}</td></tr>"
    for r in metrics.loc[metrics.phase.eq("Test")].itertuples()
)
html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RailGuard · Jumeau numérique et tests</title><style>
body{{margin:0;background:#f1f5f5;color:#193141;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(1220px,calc(100% - 32px));margin:32px auto 60px}}
header,section{{background:#fff;margin-bottom:16px;padding:24px}}
header{{border-top:5px solid #146963}} h1{{margin:0 0 7px;font-size:clamp(24px,4vw,40px);line-height:1.13}}
h2{{margin:0 0 10px;font-size:22px}} p{{margin:0}}
.table{{overflow-x:auto}} table{{border-collapse:collapse;min-width:660px}}
th,td{{text-align:left;padding:8px 12px;border-bottom:1px solid #dfe8e9}}
</style></head><body><main>
<header><h1>Jumeau numérique et alertes de vibration</h1>
<p>Tronçons de 20 m · tests internes sur la rame 1 · transfert vers la rame 2</p></header>
<section><p>Choisissez un jeu de test. Survolez un point pour lire les mesures et les comptages par passage. La ligne grise montre le tracé commun.</p>{chart}</section>
<section><h2>Erreurs de prédiction sur les tests</h2><div class="table"><table><thead><tr>
<th scope="col">Jeu de test</th><th scope="col">Modèle</th><th scope="col">Observations</th>
<th scope="col">MAE (g)</th><th scope="col">RMSE (g)</th><th scope="col">R²</th></tr></thead><tbody>
{rows}</tbody></table></div></section>
<section><h2>Lecture des alertes</h2><p>La statistique compare le Vrms et le pic mesurés à des seuils. L’IA compare le Vrms mesuré au niveau attendu. Les seuils de cette comparaison sont calculés sur l’apprentissage, puis appliqués aux tests. Les passages regroupent les capteurs de la même circulation.</p></section>
</main></body></html>"""
(OUT / "carte_jumeau_railguard.html").write_text(html, encoding="utf-8")
