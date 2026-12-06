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
TEMPLATE = os.path.join(HERE, "templates", "dashboard_template.html")
MAP_HTML = "carte_vibrations_metro_pau.html"      # ecrite par le notebook (section 10), fusionnee ici puis retiree
MAP_JSON = "carte_donnees.json"                   # donnees de la carte, gardees pour relancer ce script seul
MAP_TEMPLATE = os.path.join(HERE, "templates", "carte_template.html")
Z_ALERT = 2.5   # seuil des agents capteurs (z >= 2,5), comme dans le notebook
TITLE = "Métro de Pau · Tableau de bord vibratoire en direct"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def _map_data(out_dir: str) -> dict:
    """Donnees du rejeu telles que la carte de presentation les embarque (meme source, memes chiffres)."""
    path, jpath = os.path.join(out_dir, MAP_HTML), os.path.join(out_dir, MAP_JSON)
    if not os.path.exists(path):
        if os.path.exists(jpath):
            return json.load(open(jpath, encoding="utf-8"))
        raise RuntimeError(f"{path} introuvable ; relancer la section 10 du notebook.")
    html = open(path, encoding="utf-8").read()
    key = "const D = "
    i = html.find(key)
    if i < 0:
        raise RuntimeError(f"{path} : donnees du rejeu introuvables ; relancer la section 10 du notebook.")
    data, _ = json.JSONDecoder().raw_decode(html, i + len(key))
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    return data


def _site_evidence(M: dict, out_dir: str, T: pd.DataFrame) -> None:
    """Ajoute a chaque site du top 10 ses propres preuves : les 4 notes du classement, les comptes de passages
    et ce que chaque methode a signale sur son etendue (pour une fiche propre a chaque site)."""
    st = pd.read_csv(os.path.join(out_dir, "troncons_20m.csv"))
    AZ = pd.read_csv(os.path.join(out_dir, "agents_zones.csv"))
    zc = pd.read_csv(os.path.join(out_dir, "zones_de_choc.csv")) if os.path.exists(os.path.join(out_dir, "zones_de_choc.csv")) else None
    num = lambda v, nd=3: None if pd.isna(v) else round(float(v), nd)
    by_rank = {int(r.rang): r for r in T.itertuples()}
    for site in M.get("sites", []):
        r = by_rank.get(int(site["rank"]))
        if r is None:
            continue
        s0, s1 = int(r.pk_min // 20), int(r.pk_max // 20) - 1
        t = st[(st["seg"] >= s0) & (st["seg"] <= s1)]
        az = AZ[(AZ["pk_min"] < r.pk_max) & (AZ["pk_max"] > r.pk_min)].sort_values("priorite")
        zs = zc[(zc["pk_min"] < r.pk_max) & (zc["pk_max"] > r.pk_min)] if zc is not None else None
        site["ev"] = dict(
            n_seg=int(s1 - s0 + 1), sev=num(r.score_stat_max), anom=num(r.z_pct), rep=num(r.part_passages_alerte),
            bog=num(r.part_2_bogies), score=num(r.score_site), n_choc=int(r.passages_choc), n_2b=int(r.passages_2_bogies),
            ratio=num(r.mesure_sur_attendu, 2), z=num(r.z_max, 1), v=num(r.vitesse_med, 0), apeak=num(r.apeak_max_g, 2),
            n_capt=int(r.capteurs),
            m_stat=int(t.loc[t["criticite"] == "Critique", "seg"].nunique()),
            m_twin=int(t.loc[t["z_med"] >= 2, "seg"].nunique()),
            m_choc=(str(zs.sort_values("recurrence", ascending=False).iloc[0]["type"]) if zs is not None and len(zs) else ""),
            m_ag=[f"P{int(z.priorite)} · {z.verdict}" for z in az.itertuples()], m_ag_n=int(len(az)))


def _zone_evidence(M: dict, out_dir: str) -> None:
    """Ajoute a chaque zone des agents ses propres preuves, tirees des evenements du coordinateur :
    alertes par capteur, capteurs presents mais muets, chocs, ordre des bogies, lien avec le top 10."""
    ep = os.path.join(out_dir, "agents_evenements.csv")
    if not os.path.exists(ep) or not M.get("zones"):
        return
    E = pd.read_csv(ep)
    order = sorted(M["zones"], key=lambda z: (z.get("prio") or 9, -(z.get("n_2b") or 0), -(z.get("n_al") or 0)))
    rank = {z["zone"]: i + 1 for i, z in enumerate(order)}
    for z in M["zones"]:
        e = E[E["zone"] == z["zone"]]
        al, pres = {}, set()
        for a, pr in zip(e["alerting"].fillna(""), e["present"].fillna("")):
            for c in [x.strip() for x in a.split("+") if x.strip()]:
                al[c] = al.get(c, 0) + 1
            pres |= {x.strip() for x in pr.split("+") if x.strip()}
        lag = e["lag_txt"].dropna().astype(str)
        site = next((st["rank"] for st in M.get("sites", []) if st["pk0"] <= z["pk1"] + 20 and st["pk1"] >= z["pk0"] - 20), None)
        z["ev"] = dict(
            n_ev=int(len(e)), by_sensor=dict(sorted(al.items())), silent=sorted(pres - set(al)),
            c_2b=int((e["classe"] == "2 bogies (voie)").sum()), c_1b=int((e["classe"] == "2 moteurs du même bogie").sum()),
            c_iso=int((e["classe"] == "Capteur isolé").sum()),
            n_choc=int(e["kinds"].fillna("").str.contains("choc").sum()),
            lag_ok=int(lag.str.contains("même point").sum()), lag_bad=int(lag.str.contains("incohérent").sum()),
            z=None if e.empty else round(float(e["z_max"].max()), 1),
            apeak=None if e.empty else round(float(e["apeak_max"].max()), 2),
            rank=rank[z["zone"]], n_zones=len(order), site=site)


def _map_page(M: dict) -> str:
    """Page de la carte detaillee, regeneree a partir de ses donnees (meme gabarit que le notebook)."""
    html = open(MAP_TEMPLATE, encoding="utf-8").read()
    return html.replace("__TITLE__", M.get("title", "Carte")).replace(
        "/*__DATA__*/null", json.dumps(M, ensure_ascii=False, separators=(",", ":")))


SHELL = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#0b0b0b;--bar:#191919;--line:rgba(255,255,255,.10);--ink:#efefef;--ink2:#a3a3a3;--acc:#338ced}
html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
body{display:flex;flex-direction:column}
.bar{display:flex;align-items:center;gap:14px;padding:6px 14px;background:var(--bar);border-bottom:1px solid var(--line);flex:none}
.bar b{font-size:13px;font-weight:650;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tabs{display:inline-flex;gap:2px;padding:3px;border-radius:999px;background:#141414;border:1px solid var(--line)}
.tabs button,.tabs a{font-family:inherit;font-size:12.5px;font-weight:600;line-height:1;color:var(--ink2);background:none;border:0;cursor:pointer;text-decoration:none;padding:7px 13px;border-radius:999px;white-space:nowrap}
.tabs button:hover,.tabs a:hover{color:var(--ink)}
.tabs button[aria-selected=true]{background:var(--acc);color:#fff}
.sp{flex:1}
.aud{display:inline-flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2)}
.aud .seg{display:inline-flex;gap:2px;padding:3px;border-radius:999px;background:#141414;border:1px solid var(--line)}
.aud button{font-family:inherit;font-size:12.5px;font-weight:600;line-height:1;color:var(--ink2);background:none;border:0;cursor:pointer;padding:7px 13px;border-radius:999px;white-space:nowrap}
.aud button:hover{color:var(--ink)}
.aud button[aria-checked=true]{background:#efefef;color:#111}
.hint{font-size:11.5px;color:var(--ink2);white-space:nowrap}
main{flex:1;position:relative;min-height:0}
iframe{position:absolute;inset:0;width:100%;height:100%;border:0;display:none;background:var(--bg)}
iframe.on{display:block}
@media (max-width:1100px){.hint{display:none}}
@media (max-width:760px){.bar b{display:none}}
</style></head><body>
<div class="bar">
 <b>Métro de Pau · vibrations des moteurs</b>
 <nav class="tabs" role="tablist" aria-label="Vues">
  <button role="tab" data-v="carte" aria-selected="true" aria-keyshortcuts="C">Carte détaillée</button>
  <button role="tab" data-v="direct" aria-selected="false" aria-keyshortcuts="D">Tableau de bord en direct</button>
  __NOTETAB__
 </nav>
 <span class="sp"></span><span class="hint" id="hint"></span>
 <div class="aud"><span>Je suis</span><div class="seg" role="radiogroup" aria-label="Public">
  <button role="radio" data-a="metier" aria-checked="true" aria-keyshortcuts="M">Expert métier</button>
  <button role="radio" data-a="ia" aria-checked="false" aria-keyshortcuts="I">Expert IA</button></div></div>
</div>
<main><iframe id="f-carte" class="on" title="Carte détaillée"></iframe><iframe id="f-direct" title="Tableau de bord en direct"></iframe><iframe id="f-note" title="Note de synthèse"></iframe></main>
<script>
const PAGES = {direct: __DIRECT__, carte: __CARTE__};
const NOTE = __NOTE__; if (NOTE) PAGES.note = NOTE;
const loaded = {};
const HINT = {metier: 'Vue métier : où intervenir et qui fait quoi · touches M et I', ia: 'Vue IA : le jumeau, sa validation, ses limites · touches M et I'};
let AUD = 'metier';
try { AUD = localStorage.getItem('metroAud') || (/[?&]public=ia/.test(location.search) ? 'ia' : 'metier'); } catch (e) {}
function sendAud(f){ try { f.contentWindow.postMessage({metroAud: AUD}, '*'); } catch (e) {} }
function setAud(a){
  AUD = a === 'ia' ? 'ia' : 'metier';
  try { localStorage.setItem('metroAud', AUD); } catch (e) {}
  document.querySelectorAll('[data-a]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.a === AUD)));
  document.getElementById('hint').textContent = HINT[AUD];
  document.querySelectorAll('iframe').forEach(sendAud);
}
function show(v){
  if (!PAGES[v]) v = 'carte';
  for (const k of Object.keys(PAGES)){
    const f = document.getElementById('f-' + k), on = k === v;
    if (on && !loaded[k]){ f.onload = () => sendAud(f); f.srcdoc = PAGES[k]; loaded[k] = true; }   // chaque vue n'est chargee qu'a sa premiere ouverture
    f.classList.toggle('on', on);
    document.querySelector(`[data-v="${k}"]`).setAttribute('aria-selected', on);
  }
  if (location.hash.slice(1) !== v) history.replaceState(null, '', '#' + v);
  document.getElementById('f-' + v).focus();
}
document.querySelectorAll('[data-v]').forEach(b => b.onclick = () => show(b.dataset.v));
document.querySelectorAll('[data-a]').forEach(b => b.onclick = () => setAud(b.dataset.a));
addEventListener('keydown', e => { if (e.target.closest && e.target.closest('input,textarea')) return;
  if (e.key === 'c' || e.key === 'C') show('carte'); if (e.key === 'd' || e.key === 'D') show('direct'); if (NOTE && (e.key === 'n' || e.key === 'N')) show('note');
  if (e.key === 'm' || e.key === 'M') setAud('metier'); if (e.key === 'i' || e.key === 'I') setAud('ia'); });
addEventListener('message', e => { if (e.data && e.data.metroView) show(e.data.metroView); if (e.data && e.data.metroKey) setAud(e.data.metroKey); });
addEventListener('hashchange', () => show(location.hash.slice(1)));
setAud(AUD);
show(location.hash.slice(1) || 'carte');
</script>
</body></html>
"""


NOTE_EMBED = """<script>(function(){ if (window.parent === window) return;
const go = v => parent.postMessage({metroView: v}, '*');
document.addEventListener('click', e => { const a = e.target.closest && e.target.closest('a[href]'); if (!a) return;
  const h = a.getAttribute('href');
  if (h.startsWith('#')){ e.preventDefault(); const t = document.getElementById(h.slice(1)); if (t) t.scrollIntoView({behavior: 'smooth', block: 'start'}); return; }
  const m = /tableau_de_bord\.html#?(\w*)/.exec(h); if (m){ e.preventDefault(); go(m[1] || 'carte'); return; }
  if (/NOTE_DE_SYNTHESE/.test(h)) e.preventDefault(); }, true);
addEventListener('keydown', e => { if (e.target.closest && e.target.closest('input,textarea')) return; const k = e.key.toLowerCase();
  if (k === 'c') go('carte'); if (k === 'd') go('direct'); if (k === 'm') parent.postMessage({metroKey: 'metier'}, '*'); if (k === 'i') parent.postMessage({metroKey: 'ia'}, '*'); });
})();</script>"""


def _shell(pages: dict, title: str) -> str:
    BS = chr(92)   # barre oblique inverse : echappe "</" et "<!--" dans le JSON place dans un <script>
    js = lambda h: json.dumps(h, ensure_ascii=False).replace("</", "<" + BS + "/").replace("<!--", "<" + BS + "u0021--")
    return (SHELL.replace("__TITLE__", title)
            .replace("__DIRECT__", js(pages["direct"])).replace("__CARTE__", js(pages["carte"]))
            .replace("__NOTE__", js(pages.get("note")))
            .replace("__NOTETAB__", '<button role="tab" data-v="note" aria-selected="false" aria-keyshortcuts="N">Note de synthèse</button>'
                     if pages.get("note") else '<a href="../NOTE_DE_SYNTHESE.md" title="Note de synthèse">Note de synthèse ↗</a>'))


def _r(x, nd: int):
    """Arrondi pour le JSON : NaN ou infini -> None."""
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def _get(d: dict, *keys):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


SHAP_LBL = {"vitesse_kmh": "vitesse", "bogie_B2": "bogie B2", "train_2": "rame 2", "motor_TM2": "moteur TM2",
            "abs_acceleration": "|accélération|", "acceleration_ms2": "accélération", "sens_est": "sens est", "car_M1": "voiture M1"}


def _fr(x, nd=0):
    return f"{x:.{nd}f}".replace(".", ",")


def _audience(K: dict, sites: list, rel: dict) -> dict:
    """Contenu propre a chaque public du bouton « Expert métier / Expert IA » (aucun chiffre recopie a la main)."""
    ins = [str(t["rank"]) for t in sites if t.get("decision") == "Inspecter"]
    wat = [str(t["rank"]) for t in sites if t.get("decision") != "Inspecter"]
    metier = []
    if ins:
        metier.append(["Maintenance voie", f"Inspecter les sites {', '.join(ins)} : joints, appareils de voie, état du rail. Remesurer après intervention.", "crit"])
    b2 = [v["rapport médian"] for k, v in (_get(K, "nouvelle_rame", "comparaison") or {}).items() if "-B2-" in k]
    if b2:
        metier.append(["Matériel roulant", f"Bogie B2 de la rame 1 : il vibre ×{_fr(min(b2), 1)} à ×{_fr(max(b2), 1)} plus que celui de la rame 2 aux mêmes endroits. "
                       "Vérifier la fixation des boîtiers, puis roulements et suspension moteur.", "mat"])
    raie = K.get("raie") or {}
    if raie.get("v_saut"):
        metier.append(["Exploitation", f"Éviter de rouler en vitesse stabilisée entre {_fr(raie['v_saut'])} et 80 km/h : "
                       f"une résonance vers {_fr(raie.get('f_saut', 0))} Hz y multiplie l’énergie vibratoire par {_fr(raie.get('saut', 0))}.", "warn"])
    if wat:
        metier.append(["Surveillance", f"Sites {', '.join(wat)} : suivre au fil des passages, pas d’intervention immédiate.", "surv"])

    mod, ref = K.get("modele"), K.get("reference")
    V, P = K.get("validation") or {}, K.get("portions") or {}
    tests = []
    if mod in V:
        tests.append(["Endroits jamais vus (validation croisée spatiale)", _get(V, mod, "R2"), _get(V, ref, "R2")])
    if P:
        tests.append([f"{P.get('n')} portions de 1,2 km retirées une à une (pire : {_fr(P.get('R2_min', 0), 2)}, gagne {P.get('n_gagne')}/{P.get('n')})",
                      P.get("R2_moy"), P.get("R2_ref")])
    pj = K.get("passages_jamais_vus") or {}
    if mod in pj:
        tests.append(["Passages jamais vus", _get(pj, mod, "R2"), _get(pj, ref, "R2")])
    transfer = [[k, v.get("R2")] for k, v in (_get(K, "nouvelle_rame", "tableau") or {}).items()]
    shap = sorted(((SHAP_LBL.get(k, k), v) for k, v in (_get(K, "shap", "effet_moyen_pct") or {}).items() if v > 0.5), key=lambda x: -x[1])
    ia = dict(model=mod, reference=ref, features=len(K.get("variables") or []), tests=tests, transfer=transfer, shap=shap[:6],
              fidelity=[["Écart au jumeau (IA)", rel.get("top20_ia")],
                        ["Pic a_peak (maths)", _get(K, "fidelite", "a_peak (statistique)", "top20_commun")],
                        ["Vrms brut (maths)", rel.get("top20_vrms")]],
              cmp=K.get("comparaison") or {})
    return dict(metier=metier, ia=ia)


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

    # plusieurs journees : la carte a retire les temps morts du rejeu ; on applique les memes trous aux fenetres
    gaps = M.get("gaps") or []
    days = sorted({pd.Timestamp(x, unit="s", tz="UTC").tz_convert("Europe/Paris").date() for x in W["t_start"].quantile([0, 1]).tolist()}
                  | {pd.Timestamp(x, unit="s", tz="UTC").tz_convert("Europe/Paris").date() for x in W["t_start"].iloc[::500]})
    if gaps:
        dur = W["t_end"] - W["t_start"]

        def _rt(t):
            sh = 0.0
            for r, d in gaps:
                if t - sh >= r + d:
                    sh += d
                elif t - sh >= r:
                    return r
                else:
                    break
            return t - sh
        W["t_start"] = W["t_start"].map(_rt)
        W["t_end"] = W["t_start"] + dur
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
    if os.path.exists(psg_path) and stops and not gaps:   # demi-tour des navettes : seulement pour une nuit seule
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

    audience = _audience(K, M.get("sites", []), reliability)

    ts = pd.Timestamp(t0 + 2.0, unit="s", tz="UTC").tz_convert("Europe/Paris")
    date = f"{int(ts.day)} {MOIS[int(ts.month) - 1]} {int(ts.year)}"
    if gaps:
        ds = [days[0]] + [d for a, d in zip(days[:-1], days[1:]) if (d - a).days > 1]
        date = " et ".join(f"{d.day} {MOIS[d.month - 1]}" for d in ds) + f" {ds[-1].year}"
    data = dict(
        title=TITLE, date=date, t0=round(t0, 2), t_end=t_end, gaps=gaps,
        sensors=sorted(win), win=win,
        thr=dict(apeak=round(float(thr["apeak_thr"]), 3), crest=float(thr["crest_thr"]), z=Z_ALERT),
        n_alerts=n_alerts, n_shocks=int(W["shock"].astype(bool).sum()), passes=passes,
        reliability=reliability, model=K.get("modele"), audience=audience,
        sites=M.get("sites", []),   # top 10 des sites a inspecter (section 11 du notebook)
        map=dict(line=M["line"], line_step=M["line_step"], segs=M["segs"], shock=M["shock"], stops=stops,
                 zones=zones, events=events, decisions=decisions, frames=frames, verdicts=M["verdicts"],
                 event_classes=M["event_classes"], kpi=M["kpi"], bounds=M["bounds"], health=M["health"]),
    )
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = open(TEMPLATE, encoding="utf-8").read()
    html = html.replace("__TITLE__", TITLE).replace("/*__DATA__*/null", blob)
    # une seule page livree : tableau de bord et carte detaillee, en deux onglets
    with open(out_html, "w", encoding="utf-8") as f:
        t10p = os.path.join(out_dir, "top10_sites.csv")   # nombre de sites candidats, pour l'explication des indicateurs
        if os.path.exists(t10p):
            M.setdefault("kpi", {})["n_cand"] = int(pd.read_csv(t10p)["n_sites_candidats"].iloc[0])
            _site_evidence(M, out_dir, pd.read_csv(t10p))
        _zone_evidence(M, out_dir)
        note_p = os.path.join(HERE, "NOTE_DE_SYNTHESE.html")   # produite par build_note.py ; integree comme 3e onglet
        note = open(note_p, encoding="utf-8").read() if os.path.exists(note_p) else None
        if note:   # dans l'onglet : ancres internes, liens vers les autres onglets et raccourcis clavier passent par la page mere
            note = note.replace("</body>", NOTE_EMBED + "</body>", 1)
        f.write(_shell({"direct": html, "carte": _map_page(M), "note": note}, "Métro de Pau · tableau de bord, carte et note"))
    old_map = os.path.join(out_dir, MAP_HTML)
    if os.path.exists(old_map) and os.path.exists(os.path.join(out_dir, MAP_JSON)):
        os.remove(old_map)
    return out_html


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(*(sys.argv[1:3])))
