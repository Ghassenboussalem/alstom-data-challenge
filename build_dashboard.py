# -*- coding: utf-8 -*-
"""Tableau de bord en direct de la nuit d'essais : carte 2D et voie 3D, KPI en temps reel,
« pouls » vibratoire des 3 capteurs moteur.

Rejeu accelere des mesures : la rame avance sur la carte (2D) ou sur la voie (3D), les alertes des
agents arrivent a l'heure ou ils les ont emises, les compteurs se mettent a jour en continu et le
niveau vibratoire defile comme un electrocardiogramme (un battement par troncon de 20 m).

Aucun chiffre recopie a la main :
* les donnees du rejeu (ligne, troncons, arrets, zones, evenements, decisions, positions de la rame)
  sont celles qu'embarque la carte de presentation, donc les memes chiffres ;
* les mesures par fenetre de 20 m viennent de outputs/fenetres_20m.csv.gz ;
* les seuils et les chiffres de fiabilite viennent de parametres.json et resultats_cles.json.

Usage : python build_dashboard.py [dossier_outputs] [fichier_html]
(appele aussi par la section 7 du notebook)
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "dashboard_template.html")
MAP_HTML = "carte_vibrations_metro_pau.html"
Z_ALERT = 2.5   # seuil des agents capteurs (z >= 2,5), comme dans le notebook
TITLE = "Métro de Pau · Tableau de bord vibratoire en direct"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def _map_data(out_dir: str) -> dict:
    """Donnees du rejeu telles que la carte de presentation les embarque (meme source, memes chiffres)."""
    path = os.path.join(out_dir, MAP_HTML)
    html = open(path, encoding="utf-8").read()
    key = "const D = "
    i = html.find(key)
    if i < 0:
        raise RuntimeError(f"{path} : donnees du rejeu introuvables ; relancer la section 7 du notebook.")
    data, _ = json.JSONDecoder().raw_decode(html, i + len(key))
    return data


def _r(x, nd: int):
    """Arrondi pour le JSON : NaN ou infini -> None."""
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def _get(d: dict, *keys):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def build(out_dir: str | None = None, out_html: str | None = None) -> str:
    out_dir = out_dir or os.path.join(HERE, "outputs")
    out_html = out_html or os.path.join(out_dir, "tableau_de_bord.html")
    M = _map_data(out_dir)
    P = json.load(open(os.path.join(out_dir, "parametres.json"), encoding="utf-8"))
    K = json.load(open(os.path.join(out_dir, "resultats_cles.json"), encoding="utf-8"))
    thr = P["seuils_chocs"]

    # --- mesures par fenetre de 20 m, un tableau par capteur, triees dans le temps -------------
    W = pd.read_csv(os.path.join(out_dir, "fenetres_20m.csv.gz"))
    W = W[W["vrms"] > 0].copy()
    W["sensor"] = W["bogie"].astype(str) + "-" + W["motor"].astype(str)
    shock_rule = (W["apeak"] >= thr["apeak_thr"]) & (W["crest"] >= thr["crest_thr"])
    alert = shock_rule | (W["z"].fillna(-np.inf) >= Z_ALERT)     # regle des agents capteurs
    n_alerts = int(alert.sum())
    if M["kpi"].get("n_alerts") not in (None, n_alerts):
        print(f"attention : {n_alerts} alertes recalculees, {M['kpi']['n_alerts']} dans la carte")

    t0 = float(min(M["frames"][0][0], W["t_start"].min())) - 2.0
    t_end = round(float(max(M["frames"][-1][0], W["t_end"].max())) + 4.0 - t0, 1)

    def rel(t):
        return None if t is None else round(float(t) - t0, 2)

    win = {}
    for s, g in W.sort_values("t_start").groupby("sensor", sort=True):
        win[s] = dict(
            t=[rel(x) for x in g["t_start"]],
            d=[round(float(x), 2) for x in (g["t_end"] - g["t_start"])],
            seg=g["seg"].astype(int).tolist(),
            dir=g["direction"].astype(int).tolist(),
            v=[int(round(x)) for x in g["speed_kmh"].fillna(0)],
            r=[round(float(x), 3) for x in g["vrms"]],
            p=[_r(x, 3) for x in g["vrms_pred"]],
            a=[round(float(x), 3) for x in g["apeak"]],
            z=[_r(x, 2) for x in g["z"]],
            al=np.where(shock_rule[g.index], 2, np.where(alert[g.index], 1, 0)).astype(int).tolist(),
            sh=g["shock"].astype(bool).astype(int).tolist(),
        )

    # --- rejeu : memes objets que la carte, temps ramenes au debut de la nuit ----------------
    frames = [[rel(f[0])] + list(f[1:]) for f in M["frames"]]
    passes = []
    for f in frames:
        n = f[5]
        if not passes or passes[-1]["n"] != n:
            passes.append(dict(n=n, dir=0, t0=f[0], t1=f[0], pk0=f[1], pk1=f[1]))
        passes[-1].update(t1=f[0], pk1=f[1], dir=passes[-1]["dir"] + (f[4] or 0))
    for p in passes:   # sens majoritaire du passage (une position isolee peut porter le mauvais sens)
        p["dir"] = 1 if p["dir"] >= 0 else -1

    keep_z = ("zone", "pk0", "pk1", "verdict", "prio", "dest", "n_pass", "n_al", "n_2b", "sensors",
              "types", "speed", "dec_pass", "dec_at", "lat", "lon", "journal")
    zones = [dict({k: z.get(k) for k in keep_z}, states=[[rel(t), v] for t, v in z["states"]])
             for z in M["zones"]]
    events = [dict(e, t=rel(e["t"])) for e in M["events"]]
    decisions = [dict(d, t=rel(d["t"])) for d in M["decisions"]]

    # arret du demi-tour : celui qui termine les passages courts (comme dans la note de synthese)
    stops = [dict(s) for s in M["stops"]]
    psg_path = os.path.join(out_dir, "passages_de_la_nuit.csv")
    if os.path.exists(psg_path) and stops:
        psg = pd.read_csv(psg_path)
        L = float(psg["PK_max"].max())
        short = psg[psg["PK_max"] < 0.9 * L]
        if len(short):
            turn = float(short["PK_max"].median())
            j = int(np.argmin([abs(s["pk"] - turn) for s in stops]))
            stops[j]["turn"] = True

    cal = _get(K, "calibration", "z >= 2.5") or {}
    fid = K.get("fidelite") or {}
    reliability = dict(
        fa=_get(cal, "fausses alertes (fenêtres normales)"),
        det=_get(cal, "chocs détectés"),
        top20_ia=_get(fid, "écart au jumeau z (IA)", "top20_commun"),
        top20_vrms=_get(fid, "Vrms brut (statistique)", "top20_commun"),
    )

    ts = pd.Timestamp(t0 + 2.0, unit="s", tz="UTC").tz_convert("Europe/Paris")
    date = f"{int(ts.day)} {MOIS[int(ts.month) - 1]} {int(ts.year)}"
    data = dict(
        title=TITLE, date=date, t0=round(t0, 2), t_end=t_end,
        sensors=sorted(win), win=win,
        thr=dict(apeak=round(float(thr["apeak_thr"]), 3), crest=float(thr["crest_thr"]), z=Z_ALERT),
        n_alerts=n_alerts, n_shocks=int(W["shock"].astype(bool).sum()), passes=passes,
        reliability=reliability, model=K.get("modele"),
        sites=M.get("sites", []),   # top 10 des sites a inspecter (section 11 du notebook)
        map=dict(line=M["line"], line_step=M["line_step"], segs=M["segs"], shock=M["shock"], stops=stops,
                 zones=zones, events=events, decisions=decisions, frames=frames, verdicts=M["verdicts"],
                 event_classes=M["event_classes"], kpi=M["kpi"], bounds=M["bounds"], health=M["health"]),
    )
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = open(TEMPLATE, encoding="utf-8").read()
    html = html.replace("__TITLE__", TITLE).replace("/*__DATA__*/null", blob)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    return out_html


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(*(sys.argv[1:3])))
