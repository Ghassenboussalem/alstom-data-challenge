"""Donnees de la presentation, recalculees a partir de outputs/ (aucun chiffre recopie a la main).

    python presentation/deck_data.py [outputs]  ->  presentation/deck_data.json
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "outputs")
CRIT = {"Faible": 0, "Moderee": 1, "Elevee": 2, "Critique": 3}

K = json.load(open(os.path.join(OUT, "resultats_cles.json"), encoding="utf-8"))
st = pd.read_csv(os.path.join(OUT, "troncons_20m.csv"))
T10 = pd.read_csv(os.path.join(OUT, "top10_sites.csv"))
W = pd.read_csv(os.path.join(OUT, "fenetres_20m.csv.gz"),
                usecols=["train", "bogie", "motor", "speed_kmh", "vrms", "shock", "seg", "pass_id", "z"])

# bande de chaleur de la ligne : pire ecart au jumeau (z median) par tranche de 100 m, deux sens confondus
g = st.groupby("seg").agg(z=("z_med", "max"), pk=("pk_start", "first"))
g["bin"] = (g["pk"] // 100).astype(int)
strip = g.groupby("bin")["z"].max()
n_bins = int(np.ceil(K["longueur_km"] * 10))
strip = [None if pd.isna(strip.get(i)) else round(float(strip.get(i)), 2) for i in range(n_bins)]

# profil de la ligne par tranche de 100 m (pire troncon de 20 m) : part des passages avec un choc, et plus forts que prevu (z >= 2)
gp = W.assign(shock=W["shock"].astype(bool)).groupby(["pass_id", "seg"]).agg(sh=("shock", "any"), z=("z", "median"))
per = gp.groupby("seg").agg(sh=("sh", "mean"), hi=("z", lambda v: float((v >= 2).mean())))
per = per.groupby(per.index // 5).max()
profile = [[round(float(per["sh"].get(i, 0) or 0), 3), round(float(per["hi"].get(i, 0) or 0), 3)] for i in range(n_bins)]

# courbes vitesse -> Vrms, par rame et capteur, sur les troncons parcourus par les deux rames (hors chocs)
w = W[~W["shock"].astype(bool) & (W["vrms"] > 0)]
common = set(w.loc[w["train"] == 1, "seg"]) & set(w.loc[w["train"] == 2, "seg"])
w = w[w["seg"].isin(common)].copy()
w["vb"] = w["speed_kmh"] // 5 * 5 + 2.5
curves = {}
for (t, bo, mo), h in w.groupby(["train", "bogie", "motor"]):
    m, n = h.groupby("vb")["vrms"].median(), h.groupby("vb").size()
    m = m[(n >= 30)]
    curves[f"T{t}-{bo}-{mo}"] = {f"{k:g}": round(float(v), 3) for k, v in m.items()}

# passages par rame, top 10 vu par les deux rames
passes = W.groupby("train")["pass_id"].nunique().to_dict()


def per_train(pk0, pk1):
    sub = W[(W["seg"] * 20 >= pk0 - 20) & (W["seg"] * 20 <= pk1)]
    return sorted(int(t) for t in sub["train"].unique())


sites = []
for r in T10.itertuples():
    sites.append(dict(rang=int(r.rang), pk0=float(r.pk_min), pk1=float(r.pk_max), decision=r.decision, probleme=r.probleme,
                      confiance=r.confiance, n_al=int(r.passages_alerte), n_pass=int(r.passages), n_choc=int(r.passages_choc),
                      apeak=round(float(r.apeak_max_g), 2), v=round(float(r.vitesse_med)), deux_bogies=round(float(r.part_2_bogies), 2),
                      rames=per_train(r.pk_min, r.pk_max)))

V = K["validation"]
NR = K["nouvelle_rame"]
data = dict(
    longueur_km=K["longueur_km"], n_passages=K["n_passages"], n_echantillons=K["n_echantillons"], n_fenetres=K["n_fenetres"],
    n_capteurs=int(W.assign(p=W["train"].astype(str) + W["bogie"] + W["motor"])["p"].nunique()),
    n_troncons=int(st["seg"].nunique()), passes_par_rame={str(k): int(v) for k, v in passes.items()},
    modeles={k: round(v["R2"], 2) for k, v in V.items()}, modele_retenu=K["modele"],
    portions=dict(r2=round(K["portions"]["R2_moy"], 2), r2_min=round(K["portions"]["R2_min"], 2),
                  ref=round(K["portions"]["R2_ref"], 2), gagne=K["portions"]["n_gagne"], n=K["portions"]["n"]),
    passages_r2=round(K["passages_jamais_vus"][K["modele"]]["R2"], 2),
    fidelite=dict(ia=int(K["fidelite"]["écart au jumeau z (IA)"]["top20_commun"]),
                  vrms=int(K["fidelite"]["Vrms brut (statistique)"]["top20_commun"])),
    fausses_alertes=round(K["calibration"]["z >= 2.5"]["fausses alertes (fenêtres normales)"], 3),
    chocs_detectes=round(K["calibration"]["z >= 2.5"]["chocs détectés"], 3),
    raie=dict(v=K["raie"]["v_saut"], f=round(K["raie"]["f_saut"]), saut=round(K["raie"]["saut"])),
    rame_b2={k.split("-", 1)[1]: round(v["rapport médian"], 1) for k, v in NR["comparaison"].items()},
    transfert={k.split(" ")[0]: round(v["R2"], 2) for k, v in NR["tableau"].items()},
    strip=strip, profile=profile, curves=curves, sites=sites,
    comparaison={k: int(v) for k, v in K["comparaison"].items()},
    fidelite_apeak=int(K["fidelite"]["a_peak (statistique)"]["top20_commun"]),
    top20_stat_ia=int(K["top20_stat_ia"]),
    site1=dict(K["top10"][0], **{"shap_" + k: v for k, v in K["shap"]["sites"][0].items()}),
)
json.dump(data, open(os.path.join(HERE, "deck_data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("deck_data.json :", len(strip), "tranches,", len(sites), "sites,", data["n_capteurs"], "capteurs")
