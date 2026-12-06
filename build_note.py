# -*- coding: utf-8 -*-
"""Note de synthese du Data Challenge (HTML autonome + version Markdown), generee a partir des
sorties du notebook.

    python build_note.py          # lit outputs/, ecrit NOTE_DE_SYNTHESE.md (note livree) et NOTE_DE_SYNTHESE.html

La note suit les attendus du sujet : construction de la cible, variables, resultats, limites et
recommandations de maintenance. Tous les chiffres viennent de outputs/ (resultats_cles.json et
CSV ecrits par le notebook) : relancer le notebook, puis ce script, suffit a la mettre a jour.
Le fichier HTML est autonome (aucune ressource externe) : il s'ouvre hors connexion et s'imprime.
"""
from __future__ import annotations

import base64
import html
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
# joblib cherche le nombre de coeurs physiques via un outil absent de certains Windows (avertissement + trace) :
# on lui donne directement l'estimation habituelle (coeurs logiques / 2).
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(max(1, (os.cpu_count() or 2) // 2)))
NB = " "          # espace fine insecable (milliers, unites)
REF = "Reference : loi puissance de la vitesse"
LEAK_OK, LEAK_BAD = "sans courbure (retenu)", "avec courbure GPS"
REL_V, REL_A, REL_Z = "Vrms brut (statistique)", "a_peak (statistique)", "écart au jumeau z (IA)"
CRIT_ORDER = {"Faible": 0, "Moderee": 1, "Modérée": 1, "Elevee": 2, "Élevée": 2, "Critique": 3}
CRIT_FR = ["Faible", "Modérée", "Élevée", "Critique"]
E = html.escape


# ------------------------------------------------------------------------------------------------
# mise en forme des nombres (francais : virgule decimale, espace fine pour les milliers)
# ------------------------------------------------------------------------------------------------
def num(x, nd=0, unit=""):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "–"
    if not np.isfinite(x):
        return "–"
    s = f"{x:,.{nd}f}".replace(",", " ").replace(".", ",").replace(" ", NB)
    if s.startswith("-"):
        s = "−" + s[1:]
    return s + (NB + unit if unit else "")


def pct(x, nd=0):
    return num(100 * float(x), nd) + NB + "%"


def pkr(a, b):
    return f"PK\u00a0{num(a)}\u2060–\u2060{num(b)}"      # gluons de mot : la plage ne se coupe pas


def hhmm(t):
    return pd.to_datetime(t, unit="s", utc=True).tz_convert("Europe/Paris").strftime("%H:%M")


def hhmmss(t):
    return pd.to_datetime(t, unit="s", utc=True).tz_convert("Europe/Paris").strftime("%H:%M:%S")


def model_label(name):
    return {"Gradient Boosting robuste (mediane)": "Gradient Boosting robuste (médiane)", REF: "Référence : vitesse seule",
            "Regression lineaire (splines)": "Régression linéaire (splines)"}.get(name, name)


def tipattr(*lines):
    return ' data-tip="' + E("|".join(str(l) for l in lines), quote=True) + '"'


# ------------------------------------------------------------------------------------------------
# donnees
# ------------------------------------------------------------------------------------------------
def load(out_dir):
    p = lambda f: os.path.join(out_dir, f)
    D = dict(K=json.load(open(p("resultats_cles.json"), encoding="utf-8")),
             st=pd.read_csv(p("troncons_20m.csv")), zones=pd.read_csv(p("zones_de_choc.csv")),
             AZ=pd.read_csv(p("agents_zones.csv")), EV=pd.read_csv(p("agents_evenements.csv")),
             stops=pd.read_csv(p("arrets_detectes.csv")))
    cols = ["t_start", "s_min", "bogie", "motor", "position", "trip", "pass_id", "seg", "direction", "speed_kmh",
            "accel_ms2", "vrms", "vrms_pred", "z", "shock", "temp"]
    W = pd.read_csv(p("fenetres_20m.csv.gz"), usecols=lambda c: c in cols)
    W["pk"] = (W["seg"] + 0.5) * 20.0
    D["W"] = W
    D["passes"] = pd.read_csv(p("passages_de_la_nuit.csv"))
    D["model"] = None
    try:
        sys.path.insert(0, HERE)
        import joblib
        mp = os.path.join(HERE, "modeles", "jumeau_numerique.joblib")
        D["model"] = joblib.load(mp if os.path.exists(mp) else p("jumeau_numerique.joblib"))
    except Exception as exc:   # la note reste generable sans le modele (courbe nominale absente)
        print("modele non charge :", exc)
    fig = p(os.path.join("figures", "08_performance_modeles.png"))
    D["fig08"] = base64.b64encode(open(fig, "rb").read()).decode() if os.path.exists(fig) else None
    # top 10 des sites a inspecter (section 11 du notebook) ; la note reste generable sans
    D["T10"] = pd.read_csv(p("top10_sites.csv")) if os.path.exists(p("top10_sites.csv")) else None
    fig = p(os.path.join("figures", "14_top10_sites.png"))
    D["fig14"] = base64.b64encode(open(fig, "rb").read()).decode() if os.path.exists(fig) else None
    fig = p(os.path.join("figures", "15_shap_sites.png"))
    D["fig15"] = base64.b64encode(open(fig, "rb").read()).decode() if os.path.exists(fig) else None
    return D



CRIT10 = [("score_stat_max", "Sévérité", "pire tronçon du site"),
          ("z_pct", "Anomalie", "écart au jumeau (rang)"),
          ("part_passages_alerte", "Répétition", "passages en alerte"),
          ("part_2_bogies", "2 bogies", "vus par les 2 bogies")]


def chart_top10_line(D, T):
    """Ou sont les 10 sites sur la ligne : etendue de chaque site et pastille de rang."""
    st, stops = D["st"], D["stops"]
    VW, X0, X1, YL = 1000, 30, 970, 118
    PKMAX = float(np.ceil(st["pk_end"].max() / 100.0) * 100)
    x = lambda pk: X0 + float(pk) / PKMAX * (X1 - X0)
    out = [svg_open(VW, 170, "Position des 10 sites sur la ligne, du PK 0 au terminus")]
    out.append(f'<line class="axis" x1="{X0}" x2="{X1}" y1="{YL}" y2="{YL}" style="stroke-width:6;stroke-linecap:round;stroke:var(--neutral)"/>')
    for pk in stops["pk"]:
        out.append(f'<line class="leader" x1="{x(pk):.1f}" x2="{x(pk):.1f}" y1="{YL - 7}" y2="{YL + 7}"/>')
    for g in range(0, int(PKMAX) + 1, 2000):
        out.append(f'<text class="tick" x="{x(g):.1f}" y="{YL + 30}" text-anchor="middle">{num(g / 1000)} km</text>')
    placed = []   # pastilles decalees en hauteur si deux sites sont trop proches
    for r in T.sort_values("pk_min").itertuples():
        insp = r.decision == "Inspecter"
        cls = "c-p1" if insp else ""
        sty = "" if insp else ' style="fill:var(--muted)"'
        xm = x((r.pk_min + r.pk_max) / 2)
        lvl = 0
        while any(abs(xm - px) < 26 and pl == lvl for px, pl in placed):
            lvl += 1
        placed.append((xm, lvl))
        yc = YL - 34 - 30 * lvl
        tip = tipattr(f"{int(r.rang)}. {pkr(r.pk_min, r.pk_max)}", f"{r.decision} · {r.probleme} · confiance {r.confiance}", str(r.preuves))
        out.append(f'<rect class="{cls}"{sty} x="{x(r.pk_min):.1f}" y="{YL - 5}" width="{max(3.0, x(r.pk_max) - x(r.pk_min)):.1f}" height="10" rx="3"/>')
        out.append(f'<line class="leader" x1="{xm:.1f}" x2="{xm:.1f}" y1="{yc + 11}" y2="{YL - 6}"/>')
        out.append(f'<g class="hit"{tip} tabindex="0"><circle class="{cls}"{sty} cx="{xm:.1f}" cy="{yc}" r="12"/>'
                   f'<text x="{xm:.1f}" y="{yc + 4.5}" text-anchor="middle" style="fill:#fff;font-weight:700;font-size:12.5px">{int(r.rang)}</text></g>')
    out.append(f'<text class="lab-sub" x="{X0}" y="{YL + 50}">trait = arrêt détecté · pastille rouge = inspecter, grise = surveiller · survoler une pastille pour ses preuves</text>')
    out.append("</svg>")
    return "".join(out)


def chart_top10_score(D, T):
    """Pourquoi ce rang : les 4 criteres (0 a 1, poids egaux) et le score final de chaque site."""
    VW, LW, CW, GAP, RH, TOP = 1000, 210, 135, 14, 30, 46
    XS = LW + 4 * (CW + GAP) + 10
    SW = VW - XS - 70
    H = TOP + RH * len(T) + 8
    out = [svg_open(VW, H, "Les quatre critères et le score final de chacun des 10 sites")]
    for j, (_, name, sub) in enumerate(CRIT10):
        cx = LW + j * (CW + GAP)
        out.append(f'<text class="lab-strong" x="{cx}" y="16">{E(name)}</text><text class="lab-sub" x="{cx}" y="32">{E(sub)}</text>')
    out.append(f'<text class="lab-strong" x="{XS}" y="16">Score final</text><text class="lab-sub" x="{XS}" y="32">moyenne des 4, de 0 à 1</text>')
    for k, r in enumerate(T.itertuples()):
        y = TOP + RH * k
        insp = r.decision == "Inspecter"
        out.append(f'<text class="lab-strong" x="0" y="{y + 16}">{int(r.rang)}. {E(pkr(r.pk_min, r.pk_max))}</text>')
        for j, (col, name, _) in enumerate(CRIT10):
            v = float(getattr(r, col)); cx = LW + j * (CW + GAP)
            out.append(f'<rect x="{cx}" y="{y + 5}" width="{CW - 34}" height="14" rx="3" style="fill:var(--neutral)"/>'
                       f'<rect class="bar-model" x="{cx}" y="{y + 5}" width="{(CW - 34) * min(max(v, 0), 1):.1f}" height="14" rx="3"{tipattr(f"{name} : {num(v, 2)}", f"site {int(r.rang)}")}/>'
                       f'<text class="tick" x="{cx + CW - 30}" y="{y + 16}">{num(100 * v)} %</text>')
        sc = float(r.score_site)
        cls = "c-p1" if insp else ""
        sty = "" if insp else ' style="fill:var(--muted)"'
        out.append(f'<rect x="{XS}" y="{y + 3}" width="{SW}" height="18" rx="4" style="fill:var(--neutral)"/>'
                   f'<rect class="{cls}"{sty} x="{XS}" y="{y + 3}" width="{SW * sc:.1f}" height="18" rx="4"/>'
                   f'<text class="val" x="{XS + SW + 8}" y="{y + 16}">{num(sc, 2)}</text>')
    out.append("</svg>")
    return "".join(out)


def top10_reading(T):
    """Explication en clair du classement, chiffres tires du tableau. Le rang mesure la force des preuves ;
    la decision depend du type de probleme (choc ou vibration anormale -> inspecter, sinon surveiller)."""
    I, S = T[T["decision"] == "Inspecter"], T[T["decision"] != "Inspecter"]
    rk = lambda X: ", ".join(str(int(r)) for r in X["rang"])
    li = []
    full = I[I["part_passages_alerte"] >= 0.95]
    txt = (f"<li><b>{len(I)} sites à inspecter</b> (rangs {rk(I)}) : on y mesure des <b>chocs</b> (sur {int(I['passages_choc'].min())} à {int(I['passages_choc'].max())} passages selon le site), "
           f"la signature d’un point singulier de la voie (joint, appareil de voie, défaut de rail).")
    if len(full):
        txt += (f" Les sites {rk(full)} sont en alerte à <b>chaque passage</b> et confirmés par les deux bogies sur au moins "
                f"{pct(full['part_2_bogies'].min())} des passages : ce sont les plus sûrs.")
    li.append(txt + "</li>")
    if len(S):
        pc = S["probleme"].value_counts()
        li.append(f"<li><b>{len(S)} sites à surveiller</b> (rangs {rk(S)}) : <b>aucun choc</b> mesuré ; "
                  + " ; ".join(f"{E(k[0].lower() + k[1:])} ({v})" for k, v in pc.items())
                  + ". Rien d’évident à réparer : on les remesure aux prochains passages.</li>")
        above = [(sr, ir) for sr in S.itertuples() for ir in I.itertuples() if sr.rang < ir.rang]
        if above:
            a_, b_ = above[0]; sr, ir = int(a_.rang), int(b_.rang)
            li.append(f"<li><b>Rang et décision ne disent pas la même chose</b> : le rang mesure la force des preuves, la décision le type de problème. "
                      f"Le site {sr} est mieux classé que le site {ir} (en alerte sur {int(a_.passages_alerte)} passages sur {int(a_.passages)}), mais sans choc il est surveillé ; "
                      f"le site {ir} a des chocs sur {int(b_.passages_choc)} passages, il est inspecté.</li>")
    r0 = T.iloc[0]
    li.append(f"<li><b>Le site 1</b> ({E(pkr(r0.pk_min, r0.pk_max))}) : {E(r0.preuves)}. Action : {E(r0.action)}.</li>")
    return "<ul>" + "".join(li) + "</ul>"


def site_profile(D, z_hi=2.0):
    """Par troncon de 20 m : part des passages mesures avec un choc, et avec une vibration plus forte que prevu (z >= z_hi)."""
    W = D["W"]
    g = W.groupby(["pass_id", "seg"]).agg(sh=("shock", "any"), z=("z", "median"))
    per = g.groupby("seg").agg(n=("sh", "size"), sh=("sh", "mean"), hi=("z", lambda v: float((v >= z_hi).mean())))
    return per


def chart_line_profile(D, T):
    """Profil de la ligne : au-dessus, part des passages avec un choc ; au-dessous, part des passages plus forts
    que prevu par le jumeau. Les sites du top 10 sont reperes par une pastille. Un site sur se lit par deux barres hautes."""
    per = site_profile(D)
    st = D["st"]
    L = 100.0                 # barres de 100 m : valeur du pire troncon de 20 m de la barre (les pics restent visibles)
    per = per.groupby(per.index // 5).max()
    VW, X0, X1 = 1000, 64, 990
    PKMAX = float(np.ceil(st["pk_end"].max() / 100.0) * 100)
    x = lambda pk: X0 + float(pk) / PKMAX * (X1 - X0)
    Y0, HU, HD = 178, 100, 76          # axe central, hauteur des barres choc (haut) et anomalie (bas)
    H = Y0 + HD + 58
    out = [svg_open(VW, H, "Profil de la ligne : part des passages avec un choc et part des passages plus forts que prévu, tronçon par tronçon, avec les 10 sites")]
    for r in T.itertuples():   # bandes des sites
        insp = r.decision == "Inspecter"
        out.append(f'<rect x="{x(r.pk_min):.1f}" y="{Y0 - HU - 4}" width="{max(2.0, x(r.pk_max) - x(r.pk_min)):.1f}" height="{HU + HD + 8}" '
                   f'style="fill:{"var(--crit)" if insp else "var(--muted)"};opacity:.10"/>')
    for v in (50, 100):
        out.append(f'<line class="grid" x1="{X0}" x2="{X1}" y1="{Y0 - HU * v / 100:.1f}" y2="{Y0 - HU * v / 100:.1f}"/>'
                   f'<text class="tick" x="{X0 - 6}" y="{Y0 - HU * v / 100 + 4:.1f}" text-anchor="end">{v} %</text>'
                   f'<line class="grid" x1="{X0}" x2="{X1}" y1="{Y0 + HD * v / 100:.1f}" y2="{Y0 + HD * v / 100:.1f}"/>'
                   f'<text class="tick" x="{X0 - 6}" y="{Y0 + HD * v / 100 + 4:.1f}" text-anchor="end">{v} %</text>')
    bw = max(1.2, x(L) - x(0) - .2)
    for seg, r in per.iterrows():
        xs = x(seg * L)
        if r.sh > 0:
            out.append(f'<rect class="c-p1" x="{xs:.1f}" y="{Y0 - HU * r.sh:.1f}" width="{bw:.1f}" height="{HU * r.sh:.1f}"/>')
        if r.hi > 0:
            out.append(f'<rect class="c-p2" x="{xs:.1f}" y="{Y0}" width="{bw:.1f}" height="{HD * r.hi:.1f}"/>')
    out.append(f'<line class="axis" x1="{X0}" x2="{X1}" y1="{Y0}" y2="{Y0}"/>')
    out.append(f'<text class="lab-strong" x="{X0}" y="18">▲ passages avec un choc</text>'
               f'<text class="lab-strong" x="{X0}" y="{Y0 + HD + 22}">▼ passages plus forts que prévu pour la vitesse (jumeau, z ≥ 2)</text>')
    for g in range(0, int(PKMAX) + 1, 1000):
        out.append(f'<text class="tick" x="{x(g):.1f}" y="{Y0 + HD + 44}" text-anchor="middle">{num(g / 1000)}{" km" if g == 0 else ""}</text>')
    placed = []
    for r in T.sort_values("pk_min").itertuples():
        insp = r.decision == "Inspecter"
        xm = x((r.pk_min + r.pk_max) / 2)
        lvl = 0
        while any(abs(xm - px) < 24 and pl == lvl for px, pl in placed):
            lvl += 1
        placed.append((xm, lvl))
        yc = Y0 - HU - 20
        xm2 = xm + (lvl * 24 if lvl else 0)
        tip = tipattr(f"{int(r.rang)}. {pkr(r.pk_min, r.pk_max)}", f"{r.decision} · {r.probleme}", str(r.preuves))
        sty = "" if insp else ' style="fill:var(--muted)"'
        out.append(f'<g class="hit"{tip} tabindex="0"><circle class="{"c-p1" if insp else ""}"{sty} cx="{xm2:.1f}" cy="{yc}" r="11"/>'
                   f'<text x="{xm2:.1f}" y="{yc + 4.5}" text-anchor="middle" style="fill:#fff;font-weight:700;font-size:12px">{int(r.rang)}</text></g>')
    out.append("</svg>")
    return "".join(out)


def pipeline_counts(D):
    st, AZ = D["st"], D["AZ"]
    a = set(st.loc[st["criticite"] == "Critique", "seg"]); b = set(st.loc[st["z_med"] >= 2, "seg"])
    c = set(st.loc[st["zone_type"].fillna("").astype(str).str.len() > 0, "seg"])
    d, nz = set(), 0
    for z in AZ[AZ["priorite"] <= 2].itertuples():
        d |= set(range(int(z.pk_min // 20), int(np.ceil(z.pk_max / 20)))); nz += 1
    return dict(stat=len(a), twin=len(b), choc=len(c), agents=len(d), agents_zones=nz, union=len(a | b | c | d),
                n_seg=int(st["seg"].nunique()))


def chart_pipeline(D, T):
    """Du signal brut au top 10, en six etapes, avec le nombre d'objets a chaque etape."""
    K, c = D["K"], pipeline_counts(D)
    n_insp = int((T["decision"] == "Inspecter").sum())
    steps = [(num(K["n_echantillons"] / 1e6, 1) + " M", "mesures", (f"{K['n_fichiers']} capteurs", "à 200 Hz")),
             (num(K["n_fenetres"]), "fenêtres de 20 m", ("capteur × passage", f"× tronçon ({c['n_seg']})")),
             (num(c["union"]), "tronçons signalés", ("par au moins une", "des 4 méthodes")),
             (num(K["n_sites_candidats"]), "sites candidats", ("tronçons voisins", "regroupés")),
             ("10", "sites classés", ("score = moyenne", "de 4 critères")),
             (f"{n_insp} + {len(T) - n_insp}", "inspecter + surv.", ("selon le type", "de problème"))]
    VW, n, gap = 1000, len(steps), 18
    bw = (VW - gap * (n - 1)) / n
    H = 300
    out = [svg_open(VW, H, "Les six étapes du signal brut au top 10, avec le nombre d'objets à chaque étape")]
    for i, (big, lab, sub) in enumerate(steps):
        x0 = i * (bw + gap)
        hot = i == n - 1
        out.append(f'<rect x="{x0:.1f}" y="6" width="{bw:.1f}" height="128" rx="12" style="fill:{"var(--crit)" if hot else "var(--surface2)"};stroke:var(--border)"/>')
        col = "#fff" if hot else "var(--ink)"
        out.append(f'<text x="{x0 + 12:.1f}" y="30" style="fill:{"#fff" if hot else "var(--ink2)"};font-size:12px;font-weight:600">ÉTAPE {i + 1}</text>'
                   f'<text x="{x0 + 12:.1f}" y="70" style="fill:{col};font-size:28px;font-weight:750">{E(big)}</text>'
                   f'<text x="{x0 + 12:.1f}" y="94" style="fill:{col};font-size:13.5px;font-weight:650">{E(lab)}</text>'
                   f'<text x="{x0 + 12:.1f}" y="113" style="fill:{"#fff" if hot else "var(--ink2)"};font-size:12px">{E(sub[0])}</text>'
                   f'<text x="{x0 + 12:.1f}" y="127" style="fill:{"#fff" if hot else "var(--ink2)"};font-size:12px">{E(sub[1])}</text>')
        if i < n - 1:
            out.append(f'<text x="{x0 + bw + gap / 2:.1f}" y="76" text-anchor="middle" style="fill:var(--ink3);font-size:18px">›</text>')
    # detail de l'etape 3 : les quatre methodes
    x3 = 2 * (bw + gap)
    meth = [("Statistique", c["stat"], "tronçons « critiques »"), ("Jumeau numérique", c["twin"], "z médian ≥ 2"),
            ("Zones de choc", c["choc"], "chocs répétés"), ("Agents embarqués", c["agents"], f"{c['agents_zones']} zones P1–P2")]
    mx = max(m[1] for m in meth)
    out.append(f'<path d="M{x3 + bw / 2:.1f} 134 L{x3 + bw / 2:.1f} 152" style="stroke:var(--ink3);fill:none"/>')
    out.append(f'<text class="lab-strong" x="0" y="172">Étape 3 en détail : quatre méthodes indépendantes signalent des tronçons ; on garde l’union ({num(c["union"])} tronçons), pour ne rien rater.</text>')
    for k, (name, v, sub) in enumerate(meth):
        y = 190 + k * 26
        out.append(f'<text class="lab" x="0" y="{y + 13}">{E(name)}</text><text class="lab-sub" x="150" y="{y + 13}">{E(sub)}</text>'
                   f'<rect class="bar-model" x="300" y="{y + 2}" width="{560 * v / mx:.1f}" height="16" rx="3"/>'
                   f'<text class="val" x="{300 + 560 * v / mx + 8:.1f}" y="{y + 15}">{num(v)}</text>')
    out.append("</svg>")
    return "".join(out)


def pipeline_text(D, T):
    K, c = D["K"], pipeline_counts(D)
    stab = K.get("top10_stabilite") or {}
    lo, hi = (min(stab.values()), max(stab.values())) if stab else (None, None)
    n_insp = int((T["decision"] == "Inspecter").sum())
    li = [f"<li><b>1. Mesurer.</b> {num(K['n_echantillons'])} mesures d’accélération sur les moteurs, à 200 fois par seconde, recalées sur la position de la rame le long de la ligne.</li>",
          f"<li><b>2. Découper.</b> La ligne est coupée en {c['n_seg']} tronçons de 20{NB}m. Pour chaque capteur et chaque passage, on calcule la vibration moyenne (Vrms) et le pic (choc) : {num(K['n_fenetres'])} fenêtres.</li>",
          f"<li><b>3. Signaler, quatre fois.</b> L’étude statistique repère les tronçons les plus sévères ({c['stat']}), le jumeau numérique ceux qui vibrent plus que prévu pour leur vitesse ({c['twin']}), "
          f"la détection de chocs ceux où les chocs reviennent ({c['choc']}), les agents embarqués ceux qu’ils ont confirmés à bord ({c['agents']}). On garde tout ce qu’au moins une méthode signale : {c['union']} tronçons.</li>",
          f"<li><b>4. Regrouper.</b> Des tronçons voisins décrivent le même défaut : ils sont réunis en {K['n_sites_candidats']} sites candidats.</li>",
          "<li><b>5. Classer.</b> Chaque site reçoit quatre notes entre 0 et 1 : <b>sévérité</b>, <b>anomalie pour la vitesse</b>, <b>répétition</b> d’un passage à l’autre, <b>confirmation</b> par les deux bogies. "
          "Le score est leur moyenne, à poids égaux : aucun réglage à la main." + (f" Si l’on retire un des quatre critères, {lo} à {hi} des 10 sites restent dans le top 10 : le classement ne dépend pas d’un seul critère." if stab else "") + "</li>",
          f"<li><b>6. Décider.</b> Le rang dit la force des preuves ; la décision dépend du type de problème. Un choc mesuré pointe un défaut de la voie : <b>{n_insp} sites à inspecter</b>. "
          f"Une vibration forte mais expliquée par la vitesse ne demande pas d’équipe : <b>{len(T) - n_insp} sites à surveiller</b>.</li>"]
    return "<ul class='clean'>" + "".join(li) + "</ul>"


def top10_html(D):
    """Section d'ouverture : les 10 sites a inspecter, leurs preuves, le schema de la methode et le profil de la ligne."""
    T = D.get("T10")
    if T is None or not len(T):
        return "", None
    n_insp = int((T["decision"] == "Inspecter").sum())
    dec = lambda d: (f'<span class="prio"><i style="background:var(--crit)"></i>{E(d)}</span>' if d == "Inspecter"
                     else f'<span class="prio"><i style="background:var(--muted)"></i>{E(d)}</span>')
    rows = [[f"<b>{int(r.rang)}</b>", f"<b class='nw'>{E(pkr(r.pk_min, r.pk_max))}</b><br><span class='small nw'>≈{NB}{num(r.vitesse_med)} km/h</span>",
             dec(r.decision), f"<b>{E(r.probleme)}</b><br><span class='small'>{E(r.preuves)}</span>", E(r.confiance), E(r.action),
             E(getattr(r, "verdict_agents", "–"))] for r in T.itertuples()]
    tbl = table(["rang", "site", "décision", "problème et preuves", "confiance", "action proposée", "agents"], rows, scroll=False)
    fig = ""   # la carte de chaleur est remplacee par le profil de la ligne (chart_line_profile)
    if D.get("fig15"):
        fig += (f'<details class="data" open><summary>Pourquoi ces sites ? Explication SHAP du jumeau : niveau attendu selon la vitesse, '
                f'la traction, le sens et le capteur, comparé au niveau mesuré (tronçon le plus anormal de chaque site)</summary>'
                f'<img src="data:image/png;base64,{D["fig15"]}" alt="Décomposition SHAP du niveau attendu et écart au niveau mesuré pour les sites à inspecter" '
                f'style="width:100%;border-radius:10px;background:#fff"></details>')
    n_cand = int(T["n_sites_candidats"].iloc[0]) if "n_sites_candidats" in T else len(T)
    per = site_profile(D)
    both = [int(r.rang) for r in T.itertuples()
            if len(q := per.loc[int(r.pk_min // 20):int(r.pk_max // 20) - 1]) and q["sh"].max() >= .5 and q["hi"].max() >= .5]
    both_txt = f" : au-delà de 50{NB}% des deux côtés pour les sites {', '.join(map(str, both))}" if both else ""
    html = f"""
<section id="top10">
 <h2>Top 10 des sites à inspecter</h2>
 <p class="sub">{n_cand} sites candidats (tronçons de 20{NB}m voisins regroupés, signalés par la statistique, le jumeau numérique, une zone de choc ou les agents).
 Classement par la moyenne, à poids égaux, de quatre critères : <b>sévérité</b> du niveau, <b>anomalie pour la vitesse</b> (écart au jumeau),
 <b>répétition</b> d’un passage à l’autre et <b>confirmation</b> par les deux bogies. <b>{n_insp} sites</b> justifient d’envoyer une équipe ; les autres sont à surveiller.</p>
 <h3>Comment on arrive à ces 10 sites</h3>
 <div class="figure">{chart_pipeline(D, T)}</div>
 {pipeline_text(D, T)}
 <h3>Où sont-ils ?</h3>
 <p class="sub">Chaque barre couvre 100{NB}m de ligne (valeur du pire tronçon de 20{NB}m). Au-dessus, la part des passages où un choc a été mesuré ; au-dessous, la part des passages où la vibration dépasse ce que le jumeau attend pour la vitesse.
 Un défaut de voie sûr se lit par une barre haute des deux côtés, au même endroit{both_txt}.</p>
 <div class="figure">{chart_line_profile(D, T)}</div>
 <h3>Pourquoi ce rang ?</h3>
 <p class="sub">Chaque critère va de 0 à 1 ; le score est leur moyenne. Les premiers sites sont au maximum sur les quatre ; plus bas, c’est la répétition et la confirmation par les deux bogies qui manquent.</p>
 <div class="figure">{chart_top10_score(D, T)}</div>
 <h3>Ce qu’il faut retenir</h3>
 {top10_reading(T)}
 <h3>Le détail, site par site</h3>
 {tbl}
 {fig}
</section>
"""
    return html, n_insp


def overlaps(a0, a1, Z, tol=20.0):
    return Z[(Z["pk_min"] <= a1 + tol) & (Z["pk_max"] >= a0 - tol)]


def night_facts(D):
    """Demi-tour des navettes, nombre de passages par sens de part et d'autre, ecarts entre capteurs."""
    st, PSG, stops, W = D["st"], D["passes"], D["stops"], D["W"]
    L = float(st["pk_end"].max())
    short = PSG[PSG["PK_max"] < 0.9 * L]
    turn = float(short["PK_max"].median()) if len(short) else L
    turn_stop = float(stops.iloc[int((stops["pk"] - turn).abs().to_numpy().argmin())]["pk"])
    n_full = int((PSG["PK_max"] >= 0.9 * L).sum())
    pv = W[~W["shock"].astype(bool)].pivot_table(index=["pass_id", "seg"], columns="position", values="vrms", aggfunc="first")
    ref = [c for c in pv.columns if c.endswith("B1-TM2")]
    ratios = {c.split("-", 2)[-1]: float((pv[c] / pv[ref[0]]).median()) for c in pv.columns} if ref else {}
    return dict(turn_stop=turn_stop, n_short=len(short), n_full=n_full, n_all=len(PSG), ratios=ratios,
                temp=(float(W["temp"].min()), float(W["temp"].max())) if "temp" in W else None)


def campaign_facts(D):
    """Une ligne par rame (voiture, capteurs, passages, periode), dans l'ordre chronologique."""
    W = D["W"]
    tr = W["position"].astype(str).str.extract(r"^T(\d+)-([^-]+)-")
    ts = pd.to_datetime(W["t_start"], unit="s", utc=True).dt.tz_convert("Europe/Paris")
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    rows = []
    for (t, car), idx in W.groupby([tr[0], tr[1]]).groups.items():
        g, tt = W.loc[idx], ts.loc[idx]
        t0, t1 = tt.min(), tt.max()
        if t0.hour >= 18 and t1.date() > t0.date():
            when = f"nuit du {t0.day} au {t1.day} {mois[t1.month - 1]}"
        elif t0.hour >= 18:
            when = f"nuit du {t0.day} {mois[t0.month - 1]}"
        else:
            when = f"{t0.day} {mois[t0.month - 1]}"
        rows.append(dict(train=int(t), car=car, n_cap=int(g["position"].nunique()), n_pass=int(g["pass_id"].nunique()),
                         t0=t0, t1=t1, when=when,
                         label=f"Rame {t} (voiture {car}, {g['position'].nunique()} capteurs) : {when}, "
                               f"{t0.strftime('%H h %M')} – {t1.strftime('%H h %M')}, {g['pass_id'].nunique()} passages"))
    return sorted(rows, key=lambda r: r["t0"])


def site_trains(D, pk0, pk1):
    """Par rame : passages en alerte (z >= 2,5 ou choc), passages, passages avec choc, entre deux PK."""
    W = D["W"]
    w = W[(W["pk"] >= pk0) & (W["pk"] <= pk1)]
    tr = w["position"].astype(str).str.extract(r"^T(\d+)")[0]
    out = {}
    for t, g in w.groupby(tr):
        sh = g["shock"].astype(bool)
        out[int(t)] = (g.loc[(g["z"] >= 2.5) | sh, "pass_id"].nunique(), g["pass_id"].nunique(), g.loc[sh, "pass_id"].nunique())
    return out


def new_zone_story(D, f):
    """Pourquoi une zone de priorite 1 n'est pas vue comme recurrente par la statistique seule."""
    z, s, W = f["zone"], f["stat"], D["W"]
    wz = W[(W["pk"] >= z.pk_min) & (W["pk"] <= z.pk_max)]
    an = wz[wz["z"] >= 2.5]
    best = None
    for d, g in wz.groupby("direction"):
        npass = g["pass_id"].nunique()
        na = an.loc[an["direction"] == d, "pass_id"].nunique()
        key = (na / npass if npass else 0.0, na)
        if best is None or key > best[0]:
            best = (key, d, na, npass, float(g["speed_kmh"].median()))
    if best is None or best[2] == 0:
        return None
    _, d, na, npass, v = best
    ad = an[an["direction"] == d]
    vmax = float(ad["vrms"].max())
    return dict(sens="vers l’ouest" if d < 0 else "vers l’est", n_an=na, n_pass=npass, v=v,
                ratio=float((ad["vrms"] / ad["vrms_pred"]).max()), vmin=float(ad["vrms"].min()), vmax=vmax,
                share_above=float((W["vrms"] > vmax).mean()),
                stat=(f"des chocs isolés ({int(s.n_trips_shock)} passages sur {int(s.n_trips)})" if s is not None else "un niveau ordinaire"))


def zone_facts(D):
    """Une fiche par zone des agents : preuves statistiques, IA et multi-agent."""
    st, zones, AZ, W = D["st"], D["zones"], D["AZ"], D["W"]
    hab = zones[zones["type"] == "Choc habituel"]
    rows = []
    for z in AZ.sort_values(["priorite", "pk_min"]).itertuples():
        s = overlaps(z.pk_min, z.pk_max, zones)
        s = s.sort_values("n_trips_shock", ascending=False).iloc[0] if len(s) else None
        seg = st[(st["pk_start"] >= z.pk_min - 20) & (st["pk_start"] < z.pk_max + 20)]
        rows.append(dict(
            zone=z, habituel=len(overlaps(z.pk_min, z.pk_max, hab)) > 0, stat=s,
            z_max=float(seg["z_med"].max()) if len(seg) else np.nan,
            vrms_max=float(seg["vrms_med"].max()) if len(seg) else np.nan,
            crit=max((CRIT_ORDER.get(c, -1) for c in seg["criticite"].dropna()), default=-1)))
    return rows


# ------------------------------------------------------------------------------------------------
# graphiques (SVG en ligne, couleurs par variables CSS pour suivre le mode clair / sombre)
# ------------------------------------------------------------------------------------------------
def svg_open(w, h, label):
    return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{E(label, quote=True)}" '
            f'preserveAspectRatio="xMidYMid meet">')


def chart_line_strip(D, facts):
    """La ligne en un coup d'oeil : statistique, jumeau et agents sur un meme axe de PK."""
    st, AZ, stops = D["st"], D["AZ"], D["stops"]
    VW, X0, X1 = 1000, 168, 984
    PKMAX = float(np.ceil((st["pk_end"].max()) / 100.0) * 100)
    x = lambda pk: X0 + float(pk) / PKMAX * (X1 - X0)
    ROW = [("Statistique", "criticité du tronçon", 46), ("Jumeau numérique", "écart z au niveau attendu", 84),
           ("Agents embarqués", "verdict du coordinateur", 122)]
    RH, YAX = 24, 162
    out = [svg_open(VW, 196, "Bandeau de la ligne : criticité statistique, écart du jumeau et verdicts des agents par tronçon de 20 m")]
    # bandes verticales des zones de priorite 1 et etiquettes (decalees si proches)
    p1 = [f for f in facts if f["zone"].priorite == 1]
    labs = []
    for f in p1:
        z = f["zone"]
        xa, xb = x(z.pk_min), max(x(z.pk_max), x(z.pk_min) + 3)
        out.append(f'<rect class="p1band" x="{xa - 2:.1f}" y="30" width="{xb - xa + 4:.1f}" height="{122 + RH - 30 + 4}" rx="3"/>')
        labs.append([(xa + xb) / 2, f"{pkr(z.pk_min, z.pk_max)}", "middle"])
    labs.sort()
    for i in range(len(labs) - 1):
        if labs[i + 1][0] - labs[i][0] < 110:
            labs[i][2], labs[i + 1][2] = "end", "start"
    for xc, t, anc in labs:
        dx = {"end": 4, "start": -4, "middle": 0}[anc]
        out.append(f'<text class="lab-strong" x="{xc + dx:.1f}" y="22" text-anchor="{anc}">{E(t)}</text>')
    # libelles des lignes
    for name, sub, y in ROW:
        out.append(f'<text class="lab-strong" x="0" y="{y + 10}">{E(name)}</text>'
                   f'<text class="lab-sub" x="0" y="{y + 23}">{E(sub)}</text>')
    # ligne 1 : criticite (pire des deux sens) ; ligne 2 : z median (le plus eleve des deux sens)
    for seg, g in st.groupby("seg"):
        a, b = float(g["pk_start"].iloc[0]), float(g["pk_end"].iloc[0])
        xa, w = x(a), max(x(b) - x(a), 0.6)
        crit = [(CRIT_ORDER.get(c, -1), d) for c, d in zip(g["criticite"], g["direction"]) if isinstance(c, str)]
        cmax = max((c for c, _ in crit), default=-1)
        per_dir = "  ·  ".join(f"sens {'est' if d > 0 else 'ouest'} : {CRIT_FR[c] if c >= 0 else '–'}" for c, d in sorted(crit, key=lambda t: -t[1]))
        tip = tipattr(f"{pkr(a, b)} · {CRIT_FR[cmax] if cmax >= 0 else 'non classé'}", per_dir,
                      f"Vrms médian max {num(g['vrms_med'].max(), 3, 'g')} · a_peak max {num(g['apeak_max'].max(), 2, 'g')}")
        out.append(f'<rect class="c-crit{cmax}" x="{xa:.2f}" y="{ROW[0][2]}" width="{w:.2f}" height="{RH}"{tip}/>')
        zs = g["z_med"].dropna()
        if len(zs):
            zmax, zmin = float(zs.max()), float(zs.min())
            cls = ("z3" if zmax >= 3 else "z2" if zmax >= 2 else "z1" if zmax >= 1 else "zlow" if zmin <= -2 else "z0")
            zdir = "  ·  ".join(f"sens {'est' if d > 0 else 'ouest'} : z = {num(v, 1)}" for d, v in zip(g["direction"], g["z_med"]) if pd.notna(v))
            tip = tipattr(f"{pkr(a, b)} · z max {num(zmax, 1)}", zdir,
                          f"Vrms mesuré {num(g['vrms_med'].max(), 3, 'g')} · attendu {num(g['vrms_pred_med'].max(), 3, 'g')}")
            out.append(f'<rect class="c-{cls}" x="{xa:.2f}" y="{ROW[1][2]}" width="{w:.2f}" height="{RH}"{tip}/>')
    # ligne 3 : zones des agents (priorite 1 a 3)
    out.append(f'<rect class="track" x="{X0}" y="{ROW[2][2]}" width="{X1 - X0}" height="{RH}" rx="3"/>')
    for z in AZ[AZ["priorite"] <= 3].sort_values("priorite", ascending=False).itertuples():
        xa, xb = x(z.pk_min), x(z.pk_max)
        w = max(xb - xa, 4.0)
        tip = tipattr(f"{pkr(z.pk_min, z.pk_max)} · priorité {z.priorite}", z.verdict, f"→ {z.destinataire}",
                      f"alerte sur {z.n_passages_alerte} passage(s) sur {z.n_passages} · confirmée par les 2 bogies : {z.n_2bogies}")
        out.append(f'<rect class="c-p{z.priorite}" x="{xa:.1f}" y="{ROW[2][2]}" width="{w:.1f}" height="{RH}" rx="2" tabindex="0"{tip}/>')
    # axe des PK et arrets
    out.append(f'<line class="axis" x1="{X0}" x2="{X1}" y1="{YAX}" y2="{YAX}"/>')
    for k in range(0, int(PKMAX) + 1, 1000):
        out.append(f'<line class="axis" x1="{x(k):.1f}" x2="{x(k):.1f}" y1="{YAX}" y2="{YAX + 5}"/>'
                   f'<text class="tick" x="{x(k):.1f}" y="{YAX + 19}" text-anchor="middle">{k // 1000} km</text>')
    for s in stops.itertuples():
        out.append(f'<path class="stop" d="M{x(s.pk):.1f},{YAX - 1} l-4,-7 h8 z"'
                   + tipattr(f"Arrêt de la rame · PK {num(s.pk)}", f"{s.n_stops} arrêt(s), {num(s.dwell_med_s)} s en médiane") + "/>")
    out.append(f'<text class="lab-sub" x="0" y="{YAX + 19}">PK (m) ▲ arrêts</text>')
    out.append("</svg>")
    return "".join(out)


def chart_night(D, facts):
    """La nuit : trace de la rame (PK en fonction de l'heure) et evenements du coordinateur."""
    W, EV = D["W"], D["EV"]
    # plusieurs journees (et plusieurs rames) : on trace la journee qui compte le plus de passages
    day = (pd.to_datetime(W["t_start"], unit="s", utc=True).dt.tz_convert("Europe/Paris") - pd.Timedelta(hours=6)).dt.date
    best_day = day.value_counts().idxmax()
    W = W[day == best_day]
    EV = EV[(EV["t"] >= W["t_start"].min() - 60) & (EV["t"] <= W["t_start"].max() + 60)]
    D["night_day"], D["n_days"] = best_day, int(day.nunique())
    VW, X0, X1, Y0, Y1 = 1000, 54, 828, 30, 318
    b1 = W[W["bogie"] == "B1"].sort_values("t_start")
    t0, t1 = float(b1["t_start"].min()) - 60, float(b1["t_start"].max()) + 60
    PKMAX = float(np.ceil(W["pk"].max() / 100.0) * 100)
    x = lambda t: X0 + (float(t) - t0) / (t1 - t0) * (X1 - X0)
    y = lambda pk: Y1 - float(pk) / PKMAX * (Y1 - Y0)
    out = [svg_open(VW, 352, "Les passages de la rame : position en fonction de l'heure, et alertes classées par le coordinateur")]
    for k in range(0, int(PKMAX) + 1, 1000):
        out.append(f'<line class="grid" x1="{X0}" x2="{X1}" y1="{y(k):.1f}" y2="{y(k):.1f}"/>'
                   f'<text class="tick" x="{X0 - 8}" y="{y(k) + 4:.1f}" text-anchor="end">{k // 1000} km</text>')
    step = next(m for m in (10, 15, 30, 60, 120) if (t1 - t0) / 60 / m <= 14)
    first = pd.Timestamp(t0, unit="s", tz="UTC").tz_convert("Europe/Paris").ceil(f"{step}min")
    tk = first
    while tk.timestamp() <= t1:
        xt = x(tk.timestamp())
        out.append(f'<line class="grid" x1="{xt:.1f}" x2="{xt:.1f}" y1="{Y0}" y2="{Y1}"/>'
                   f'<text class="tick" x="{xt:.1f}" y="{Y1 + 18}" text-anchor="middle">{tk.strftime("%H:%M")}</text>')
        tk += pd.Timedelta(minutes=step)
    # zones de priorite 1
    p1 = sorted([f for f in facts if f["zone"].priorite == 1], key=lambda f: -f["zone"].pk_max)
    lab_y = []
    for f in p1:
        z = f["zone"]
        ya, yb = y(z.pk_max), y(z.pk_min)
        out.append(f'<rect class="p1band" x="{X0}" y="{ya - 1:.1f}" width="{X1 - X0}" height="{max(yb - ya, 3) + 2:.1f}"/>')
        lab_y.append([(ya + yb) / 2, z])
    for i in range(1, len(lab_y)):                       # etiquettes sans chevauchement
        lab_y[i][0] = max(lab_y[i][0], lab_y[i - 1][0] + 15)
    for (yl, z), f in zip(lab_y, p1):
        yz = (y(z.pk_max) + y(z.pk_min)) / 2
        out.append(f'<path class="leader" d="M{X1},{yz:.1f} L{X1 + 8},{yl:.1f}"/>'
                   f'<text class="lab-strong" x="{X1 + 12}" y="{yl + 4:.1f}">P1 · {E(pkr(z.pk_min, z.pk_max))}</text>')
    # trace de la rame, trajet par trajet
    for _, g in b1.groupby("trip"):
        pts = " ".join(f"{x(t):.1f},{y(s):.1f}" for t, s in zip(g["t_start"], g["s_min"]))
        out.append(f'<polyline class="trace" points="{pts}"/>')
    # numero et sens des passages
    every = 1 if W["pass_id"].nunique() <= 16 else 2
    for k_, (pid, g) in enumerate(W.groupby("pass_id")):
        if k_ % every:
            continue
        d = int(g["direction"].mode().iloc[0])
        tm = float(g["t_start"].median())
        out.append(f'<text class="tick" x="{x(tm):.1f}" y="{Y0 - 12}" text-anchor="middle">{int(pid) + 1} {"→" if d > 0 else "←"}</text>')
    out.append(f'<text class="lab-sub" x="{X0}" y="{Y0 - 12}" text-anchor="end">passage</text>')
    # evenements
    cls_of = {"2 bogies (voie)": ("ev2b", 4.5), "2 moteurs du même bogie": ("ev1b", 3.6), "Capteur isolé": ("ev1", 2.8),
              "Non vérifiable": ("ev1", 2.8)}
    for e in EV.sort_values("classe", key=lambda s: s.eq("2 bogies (voie)")).itertuples():
        c, r = cls_of.get(e.classe, ("ev1", 2.8))
        tip = tipattr(f"{hhmmss(e.t)} · PK {num(e.pk)} · {num(e.speed)} km/h", f"{e.alerting} ({e.kinds})", f"→ {e.classe}",
                      f"passage {int(e.pass_id) + 1} {'vers l’est' if e.direction > 0 else 'vers l’ouest'}")
        out.append(f'<g class="hit"{tip}><circle class="hitarea" cx="{x(e.t):.1f}" cy="{y(e.pk):.1f}" r="9"/>'
                   f'<circle class="{c}" cx="{x(e.t):.1f}" cy="{y(e.pk):.1f}" r="{r}"/></g>')
    out.append("</svg>")
    return "".join(out)


def nominal_curve(D, v):
    M = D["model"]
    if M is None:
        return None
    feats = M["features"]
    preds = []
    for b2, tm2 in [(0, 1), (1, 0), (1, 1)]:
        for sens in (0, 1):
            X = pd.DataFrame(0.0, index=range(len(v)), columns=feats)
            X["vitesse_kmh"] = v
            X["sens_est"] = sens
            if "bogie_B2" in X: X["bogie_B2"] = b2
            if "motor_TM2" in X: X["motor_TM2"] = tm2
            preds.append(M["model"].predict(X.to_numpy(float)))
    return np.median(np.vstack(preds), axis=0)


def chart_twin(D, facts):
    """Mesure contre attendu : chaque fenetre de 20 m, la courbe nominale du jumeau et le seuil d'alerte."""
    W, zones, K = D["W"], D["zones"], D["K"]
    VW, X0, X1, Y0, Y1 = 1000, 62, 900, 34, 334
    shock = W["shock"].astype(bool).to_numpy()
    new = [f["zone"] for f in facts if f["zone"].priorite == 1 and not f["habituel"]]
    hi = np.zeros(len(W), bool)
    for z in new:
        hi |= (W["pk"] >= z.pk_min).to_numpy() & (W["pk"] <= z.pk_max).to_numpy()
    hi &= (W["z"] >= 2.5).to_numpy()          # les fenetres de la zone ou le jumeau leve l'alerte
    YMAX = float(np.ceil(np.quantile(W["vrms"], 0.999) * 10) / 10)
    VMAX = 95.0
    x = lambda v: X0 + float(v) / VMAX * (X1 - X0)
    y = lambda g: Y1 - min(float(g), YMAX) / YMAX * (Y1 - Y0)
    out = [svg_open(VW, 366, "Vrms de chaque fenêtre de 20 m en fonction de la vitesse, niveau attendu par le jumeau, et écart à l'attendu des chocs et des alertes")]
    step = 0.1 if YMAX <= 0.8 else 0.2
    for k in np.arange(0, YMAX + 1e-9, step):
        out.append(f'<line class="grid" x1="{X0}" x2="{X1}" y1="{y(k):.1f}" y2="{y(k):.1f}"/>'
                   f'<text class="tick" x="{X0 - 8}" y="{y(k) + 4:.1f}" text-anchor="end">{num(k, 1)}</text>')
    for v in range(0, 91, 10):
        out.append(f'<text class="tick" x="{x(v):.1f}" y="{Y1 + 18}" text-anchor="middle">{v}</text>')
    out.append(f'<line class="axis" x1="{X0}" x2="{X1}" y1="{Y1}" y2="{Y1}"/>'
               f'<text class="lab-sub" x="{X1}" y="{Y1 + 34}" text-anchor="end">vitesse (km/h)</text>'
               f'<text class="lab-sub" x="{X0 - 8}" y="{Y0 - 18}" text-anchor="end">Vrms (g)</text>')
    rng = np.random.default_rng(0)
    base = np.flatnonzero(~shock & ~hi)
    if len(base) > 3200:
        base = np.sort(rng.choice(base, 3200, replace=False))
    sp, vr = W["speed_kmh"].to_numpy(), W["vrms"].to_numpy()
    out.append('<g class="pts-muted">' + "".join(f'<circle cx="{x(sp[i]):.1f}" cy="{y(vr[i]):.1f}" r="1.7"/>' for i in base) + "</g>")
    vv = np.arange(4, 91, 1.0)
    cur = nominal_curve(D, vv)
    if cur is not None:
        path = "M" + " L".join(f"{x(a):.1f},{y(b):.1f}" for a, b in zip(vv, cur))
        out.append(f'<path class="curve" d="{path}"/>'
                   f'<text class="lab" x="{x(vv[-1]) + 6:.1f}" y="{y(cur[-1]) + 4:.1f}">attendu (typique)</text>')
    tpos = W["position"].astype(str).str.replace(r"^T(\d+)-[^-]+-", r"rame \1 · ", regex=True).to_numpy()
    for i in np.flatnonzero(hi | shock):
        r = W.iloc[i]
        c = "pt-shock" if shock[i] else "pt-hi"
        tip = tipattr(f"Vrms {num(r.vrms, 3, 'g')} · attendu {num(r.vrms_pred, 3, 'g')}",
                      f"PK {num(r.pk)} · {num(r.speed_kmh)} km/h · {tpos[i]} · {hhmm(r.t_start)}",
                      ("choc (a_peak ≥ seuil et crête ≥ 4)" if shock[i] else "zone révélée par le jumeau") + f" · z = {num(r.z, 1)}")
        xa, ym, ye = x(r.speed_kmh), y(r.vrms), y(r.vrms_pred)
        out.append(f'<g class="hit"{tip}><line class="gap" x1="{xa:.1f}" x2="{xa:.1f}" y1="{ye:.1f}" y2="{ym:.1f}"/>'
                   f'<circle class="pt-exp" cx="{xa:.1f}" cy="{ye:.1f}" r="2.4"/><circle class="hitarea" cx="{xa:.1f}" cy="{ym:.1f}" r="8"/>'
                   f'<circle class="{c}" cx="{xa:.1f}" cy="{ym:.1f}" r="{3.6 if shock[i] else 3.2}"/></g>')
    out.append("</svg>")
    n_above = int((W["vrms"] > YMAX).sum())
    ratio_hi = float(np.median(W["vrms"].to_numpy()[hi] / W["vrms_pred"].to_numpy()[hi])) if hi.any() else np.nan
    return "".join(out), len(base), int((~shock & ~hi).sum()), n_above, YMAX, ratio_hi


def chart_tests(D):
    """Dumbbell : R2 de la reference (vitesse seule) et du jumeau, test par test."""
    K = D["K"]
    best = K["modele"]
    P, T, V, X_, PS = K["portions"], K["temporel"], K["validation"], K["exemple"], K["passages_jamais_vus"]
    n_tr = D["W"]["position"].astype(str).str.extract(r"^T(\d+)")[0].nunique()
    t_sub = f"{K.get('temporel_libelle', 'fin de campagne')} · " + ("autre rame, jamais vue" if n_tr > 1 else "jamais vue")
    rows = [("Validation · 5 blocs spatiaux", "choix du modèle, hors portion d’exemple", V[REF]["R2"], V[best]["R2"], V[REF]["MAE"], V[best]["MAE"]),
            ("portions de 1,2 km retirées une à une", "endroits jamais vus · test de référence", P["R2_ref"], P["R2_moy"], P["MAE_ref"], P["MAE_moy"]),
            (f"Exemple : PK {num(K['exemple_pk'][0])}–{num(K['exemple_pk'][1])}", "portion jamais vue, choisie a posteriori", X_[REF]["R2"], X_[best]["R2"], X_[REF]["MAE"], X_[best]["MAE"]),
            ("Test temporel", t_sub, T[REF]["R2"], T[best]["R2"], T[REF]["MAE"], T[best]["MAE"]),
            (f"Passages jamais vus · {K['n_passages']} plis", "chaque aller ou retour retiré tour à tour", PS[REF]["R2"], PS[best]["R2"], PS[REF]["MAE"], PS[best]["MAE"])]
    VW, X0, X1, RH, TOP = 1000, 330, 790, 46, 34
    lo, hi = -0.1, 1.0
    x = lambda r: X0 + (min(max(r, lo), hi) - lo) / (hi - lo) * (X1 - X0)
    H = TOP + RH * len(rows) + 10
    out = [svg_open(VW, H, "R² de la référence vitesse seule et du jumeau numérique pour chaque test")]
    for g in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        out.append(f'<line class="{"axis" if g == 0 else "grid"}" x1="{x(g):.1f}" x2="{x(g):.1f}" y1="{TOP - 8}" y2="{H - 8}"/>'
                   f'<text class="tick" x="{x(g):.1f}" y="{TOP - 14}" text-anchor="middle">{num(g, 1)}</text>')
    out.append(f'<text class="lab-sub" x="{X0 - 12}" y="{TOP - 14}" text-anchor="end">R² (plus haut = mieux)</text>'
               f'<text class="lab-sub" x="{X1 + 24}" y="{TOP - 14}">MAE jumeau (réf.)</text>')
    for k, (name, sub, r_ref, r_m, m_ref, m_m) in enumerate(rows):
        yc = TOP + RH * k + RH / 2
        out.append(f'<text class="lab-strong" x="0" y="{yc - 2:.1f}">{E(name)}</text><text class="lab-sub" x="0" y="{yc + 14:.1f}">{E(sub)}</text>')
        out.append(f'<line class="dumb" x1="{x(r_ref):.1f}" x2="{x(r_m):.1f}" y1="{yc:.1f}" y2="{yc:.1f}"/>')
        tip = tipattr(f"R² {num(r_m, 2)} · MAE {num(m_m, 3, 'g')}", f"{name} · jumeau", f"référence vitesse seule : R² {num(r_ref, 2)} · MAE {num(m_ref, 3, 'g')}")
        out.append(f'<g class="hit"{tip} tabindex="0"><circle class="hitarea" cx="{x(r_m):.1f}" cy="{yc:.1f}" r="12"/>'
                   f'<circle class="dot-ref" cx="{x(r_ref):.1f}" cy="{yc:.1f}" r="5.5"/><circle class="dot-model" cx="{x(r_m):.1f}" cy="{yc:.1f}" r="6.5"/></g>')
        out.append(f'<text class="val" x="{x(r_m) + 12:.1f}" y="{yc + 4:.1f}">{num(r_m, 2)}</text>')
        out.append(f'<text class="lab-sub" x="{x(r_ref) - 10:.1f}" y="{yc + 4:.1f}" text-anchor="end">{num(r_ref, 2) if r_ref >= lo else "< " + num(lo, 1)}</text>')
        out.append(f'<text class="val" x="{X1 + 24}" y="{yc + 4:.1f}">{num(m_m, 3)} g</text>'
                   f'<text class="lab-sub" x="{X1 + 92}" y="{yc + 4:.1f}">({num(m_ref, 3)})</text>')
    out.append("</svg>")
    return "".join(out), rows


def chart_reliability(D):
    K = D["K"]
    R = K["fidelite"]
    names = [(REL_V, "Vrms brut", "statistique"), (REL_A, "a_peak", "statistique"), (REL_Z, "Écart au jumeau z", "IA")]
    VW, LW, RH, TOP = 1000, 170, 40, 46
    panels = [("Classement d’ensemble · ρ de Spearman", "rho_test_retest", 1.0, 2, 196, 560),
              ("Liste d’intervention · top 20 commun", "top20_commun", 20.0, 0, 628, 984)]
    H = TOP + RH * 3 + 8
    out = [svg_open(VW, H, "Fidélité test-retest des indicateurs : corrélation entre les deux moitiés de la campagne et nombre de tronçons communs au top 20")]
    for k, (key, lab, fam) in enumerate(names):
        yc = TOP + RH * k + RH / 2
        out.append(f'<text class="lab-strong" x="0" y="{yc - 1:.1f}">{E(lab)}</text><text class="lab-sub" x="0" y="{yc + 14:.1f}">{fam}</text>')
    for title, col, vmax, nd, a, b in panels:
        out.append(f'<text class="lab-strong" x="{a}" y="18">{E(title)}</text>')
        out.append(f'<line class="axis" x1="{a}" x2="{a}" y1="{TOP - 6}" y2="{H - 6}"/>')
        for k, (key, lab, fam) in enumerate(names):
            v = float(R[key][col])
            yc = TOP + RH * k + RH / 2
            w = v / vmax * (b - a - 60)
            cls = "bar-model" if fam == "IA" else "bar-muted"
            d = f"M{a},{yc - 10:.1f} h{max(w - 4, 0):.1f} q4,0 4,4 v12 q0,4 -4,4 h{-max(w - 4, 0):.1f} z"
            txt = num(v, nd) + ("/20" if col == "top20_commun" else "")
            out.append(f'<path class="{cls}" d="{d}"' + tipattr(f"{txt}", f"{lab} ({fam})", title) + ' tabindex="0"/>'
                       f'<text class="val" x="{a + w + 8:.1f}" y="{yc + 5:.1f}">{txt}</text>')
    out.append("</svg>")
    return "".join(out)


# ------------------------------------------------------------------------------------------------
# page
# ------------------------------------------------------------------------------------------------
CSS = r"""
:root{color-scheme:light;
 --page:#f4f5f7;--surface:#ffffff;--surface2:#f1f3f6;--ink:#191919;--ink2:#5d636c;--ink3:#80868f;
 --grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);
 --blue:#257de0;--blue-wash:rgba(37,125,224,.10);--muted:#b9bfc8;--neutral:#e6e8eb;--below:#84b9f3;
 --crit:#dc3c3d;--serious:#f18a59;--warn:#fbb315;--good:#0aac23;
 --r1:#f19a9a;--r2:#ec4647;--r3:#a8201f;--band:rgba(220,60,61,.09);
 --hero-a:#0c1322;--hero-b:#1a2a48;--hero-ink:#eef3fb;--hero-ink2:#a9b8d0}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
 --page:#0b0b0b;--surface:#191919;--surface2:#222428;--ink:#efefef;--ink2:#a4a9b1;--ink3:#7f858e;
 --grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);
 --blue:#338ced;--blue-wash:rgba(51,140,237,.15);--muted:#5b616b;--neutral:#2c2f35;--below:#2370cd;
 --r1:#9a3a3a;--r2:#e05555;--r3:#ff9e9e;--band:rgba(235,98,99,.13);
 --hero-a:#070b14;--hero-b:#13203a}}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.62 "Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--blue)}
.hero{background:radial-gradient(1200px 500px at 85% -10%,#2b4f8f55,transparent),linear-gradient(160deg,var(--hero-a),var(--hero-b));color:var(--hero-ink);padding:56px 24px 40px}
.wrap{max-width:1060px;margin:0 auto}
.kicker{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--hero-ink2);margin:0 0 14px}
.hero h1{font-size:44px;line-height:1.12;margin:0 0 16px;font-weight:700;letter-spacing:-.01em;max-width:820px}
.hero .lead{font-size:18.5px;color:var(--hero-ink2);max-width:820px;margin:0}
.hero .lead b{color:var(--hero-ink);font-weight:600}
.hero-grid{display:grid;grid-template-columns:minmax(220px,300px) 1fr;gap:26px;margin-top:34px;align-items:stretch}
.hero-fig{background:#ffffff0d;border:1px solid #ffffff1f;border-radius:16px;padding:20px 22px}
.hero-fig .n{font-size:64px;line-height:1;font-weight:700}
.hero-fig .l{font-size:15px;color:var(--hero-ink2);margin-top:8px}
.hero-tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.ht{background:#ffffff0a;border:1px solid #ffffff17;border-radius:14px;padding:16px}
.ht b{display:block;font-size:26px;font-weight:650;line-height:1.1}
.ht span{display:block;font-size:13px;color:var(--hero-ink2);margin-top:6px;line-height:1.35}
.meta{margin-top:18px;font-size:13px;color:var(--hero-ink2)}
nav.toc{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--surface) 88%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--border)}
nav.toc .wrap{display:flex;gap:4px;overflow-x:auto;padding:8px 16px}
nav.toc a{color:var(--ink2);text-decoration:none;font-size:14px;padding:6px 11px;border-radius:8px;white-space:nowrap}
nav.toc a:hover,nav.toc a.on{background:var(--surface2);color:var(--ink)}
nav.toc .suite{margin-left:auto;display:inline-flex;gap:2px;padding:3px;border-radius:999px;background:var(--surface2);border:1px solid var(--border);flex:none}
nav.toc .suite a{font-size:12px;font-weight:600;padding:5px 11px;border-radius:999px}
nav.toc .suite a[aria-current]{background:var(--accent,#257de0);color:#fff}
main.wrap{padding:28px 16px 60px}
section{background:var(--surface);border:1px solid var(--border);border-radius:18px;padding:30px 34px;margin:0 0 22px}
section h2{font-size:27px;line-height:1.2;margin:0 0 6px;letter-spacing:-.005em}
section .sub{color:var(--ink2);margin:0 0 20px;font-size:15.5px}
h3{font-size:19px;margin:28px 0 8px}
p{margin:0 0 12px}
.num{font-variant-numeric:tabular-nums}
.take{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.tk{border:1px solid var(--border);border-radius:14px;padding:18px 20px;background:var(--surface2)}
.tk h4{margin:0 0 6px;font-size:16.5px;display:flex;gap:10px;align-items:center}
.tk p{margin:0;font-size:15px;color:var(--ink2)}
.tk p b{color:var(--ink)}
.dot{width:12px;height:12px;border-radius:50%;flex:none;display:inline-block}
.figure{margin:18px 0 6px}
.chart{width:100%;height:auto;display:block;overflow:visible}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13.5px;color:var(--ink2);margin:4px 0 10px}
.legend span{display:inline-flex;align-items:center;gap:7px}
.sw{width:14px;height:10px;border-radius:2px;display:inline-block}
.sw.ln{height:2px;width:18px;border-radius:1px}
.sw.dash{height:0;width:18px;border-top:2px dashed var(--ink2);background:none}
.sw.ci{width:10px;height:10px;border-radius:50%}
figcaption,.cap{font-size:13.5px;color:var(--ink2);margin-top:8px}
details.data{margin-top:10px;font-size:14px}
details.data summary{cursor:pointer;color:var(--ink2)}
details.data[open] summary{margin-bottom:8px}
.tblwrap{overflow-x:auto;max-height:420px;overflow-y:auto;border:1px solid var(--border);border-radius:10px}
.tblwrap.free{max-height:none;overflow-y:visible}
.nw{white-space:nowrap}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:7px 10px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
th{font-weight:600;color:var(--ink2);background:var(--surface2);position:sticky;top:0}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:14px 0}
.tile{border:1px solid var(--border);border-radius:14px;padding:14px 16px;background:var(--surface2)}
.tile .l{font-size:13px;color:var(--ink2)}
.tile .v{font-size:28px;font-weight:650;line-height:1.15;margin:4px 0 2px}
.tile .s{font-size:12.5px;color:var(--ink2)}
.pipe{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:14px 0 18px}
.pipe div{background:var(--surface2);border:1px solid var(--border);border-radius:12px;padding:12px;font-size:13.5px;position:relative}
.pipe div b{display:block;font-size:14.5px;margin-bottom:3px}
.pipe div:not(:last-child)::after{content:"→";position:absolute;right:-12px;top:50%;transform:translateY(-50%);color:var(--ink3);font-size:15px}
.formula{font-family:Cambria,"Cambria Math","Times New Roman",serif;font-size:17px;background:var(--surface2);border-radius:10px;padding:10px 14px;margin:8px 0 12px;display:inline-block}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:22px}
.matrix{display:grid;grid-template-columns:150px 1fr 1fr;gap:8px;margin:12px 0}
.matrix .h{font-size:13px;color:var(--ink2);display:flex;align-items:flex-end;padding:0 4px 2px}
.matrix .r{font-size:13px;color:var(--ink2);display:flex;align-items:center}
.matrix .c{border:1px solid var(--border);border-radius:12px;padding:12px 14px;background:var(--surface2)}
.matrix .c b{font-size:26px;display:block;line-height:1.1}
.matrix .c span{font-size:13.5px}
.matrix .c small{display:block;color:var(--ink2);font-size:12.5px;margin-top:4px;line-height:1.35}
.matrix .c i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.prio{display:inline-flex;align-items:center;gap:6px;font-weight:600;white-space:nowrap}
.prio i{width:10px;height:10px;border-radius:50%;display:inline-block}
ul.clean{padding-left:20px;margin:6px 0 12px}
ul.clean li{margin:4px 0}
.callout{border-left:4px solid var(--blue);background:var(--blue-wash);border-radius:0 12px 12px 0;padding:12px 16px;margin:14px 0}
.small{font-size:13.5px;color:var(--ink2)}
footer{color:var(--ink2);font-size:13px;text-align:center;padding:10px 16px 40px}
/* marques des graphiques */
.chart text{fill:var(--ink);font-size:12.5px}
.chart .tick{fill:var(--ink2);font-size:12px;font-variant-numeric:tabular-nums}
.chart .lab{fill:var(--ink2);font-size:12.5px}
.chart .lab-strong{fill:var(--ink);font-size:13px;font-weight:600}
.chart .lab-sub{fill:var(--ink2);font-size:11.5px}
.chart .val{fill:var(--ink);font-size:12.5px;font-weight:600;font-variant-numeric:tabular-nums}
.chart .grid{stroke:var(--grid);stroke-width:1}
.chart .axis{stroke:var(--axis);stroke-width:1}
.chart .leader{stroke:var(--ink3);stroke-width:1;fill:none}
.c-crit-1,.c-crit0{fill:var(--neutral)}.c-crit1{fill:var(--warn)}.c-crit2{fill:var(--serious)}.c-crit3{fill:var(--crit)}
.c-z0{fill:var(--neutral)}.c-zlow{fill:var(--below)}.c-z1{fill:var(--r1)}.c-z2{fill:var(--r2)}.c-z3{fill:var(--r3)}
.c-p1{fill:var(--crit)}.c-p2{fill:var(--serious)}.c-p3{fill:var(--warn)}
.track{fill:var(--neutral)}
.p1band{fill:var(--band)}
.stop{fill:var(--ink2)}
.trace{fill:none;stroke:var(--ink3);stroke-width:1.4;stroke-linejoin:round;opacity:.75}
.ev2b{fill:var(--crit);stroke:var(--surface);stroke-width:2}
.ev1b{fill:var(--serious);stroke:var(--surface);stroke-width:1.5}
.ev1{fill:var(--muted);stroke:var(--surface);stroke-width:1}
.pts-muted circle{fill:var(--muted);opacity:.55}
.pt-shock{fill:var(--crit);stroke:var(--surface);stroke-width:1.6}
.pt-hi{fill:var(--blue);stroke:var(--surface);stroke-width:1.6}
.curve{fill:none;stroke:var(--ink);stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.gap{stroke:var(--ink3);stroke-width:1}
.pt-exp{fill:var(--surface);stroke:var(--ink2);stroke-width:1.2}
.dumb{stroke:var(--axis);stroke-width:2}
.dot-ref{fill:var(--muted);stroke:var(--surface);stroke-width:2}
.dot-model{fill:var(--blue);stroke:var(--surface);stroke-width:2}
.bar-model{fill:var(--blue)}.bar-muted{fill:var(--muted)}
.hitarea{fill:transparent}
[data-tip]{cursor:default}
.chart rect[data-tip]:hover,.chart rect.hot{stroke:var(--ink);stroke-width:1}
.chart g.hit:hover circle:not(.hitarea),.chart g.hot circle:not(.hitarea){stroke:var(--ink);stroke-width:1.5}
.chart path[data-tip]:hover{filter:brightness(1.12)}
#tip{position:fixed;z-index:50;pointer-events:none;opacity:0;transition:opacity .08s;background:var(--surface);color:var(--ink);border:1px solid var(--border);
 box-shadow:0 8px 24px rgba(0,0,0,.18);border-radius:10px;padding:8px 11px;font-size:13px;line-height:1.45;max-width:340px}
#tip .h{font-weight:650;font-size:13.5px}
#tip div:not(.h){color:var(--ink2)}
@media (max-width:820px){.hero h1{font-size:32px}.hero-grid{grid-template-columns:1fr}.hero-tiles{grid-template-columns:1fr 1fr}
 .take,.grid2{grid-template-columns:1fr}section{padding:22px 18px}.pipe{grid-template-columns:1fr 1fr}.pipe div::after{display:none}
 .matrix{grid-template-columns:90px 1fr 1fr}}
@media print{body{background:#fff;font-size:11.5pt}nav.toc,#tip{display:none}.hero{padding:24px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
 section{break-inside:auto;border:0;padding:12px 0;margin:0}.figure,table,.tiles,.take,.matrix{break-inside:avoid}
 .tblwrap{max-height:none;overflow:visible}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

JS = r"""
(function(){
 const tip=document.getElementById('tip');let cur=null;
 function show(el,x,y){tip.replaceChildren();el.getAttribute('data-tip').split('|').forEach(function(t,i){const d=document.createElement('div');if(i===0)d.className='h';d.textContent=t;tip.appendChild(d);});
  tip.style.opacity=1;const r=tip.getBoundingClientRect();let L=x+16,T=y+16;if(L+r.width>innerWidth-8)L=x-r.width-16;if(T+r.height>innerHeight-8)T=y-r.height-16;
  tip.style.left=Math.max(8,L)+'px';tip.style.top=Math.max(8,T)+'px';}
 function hide(){tip.style.opacity=0;if(cur){cur.classList.remove('hot');cur=null;}}
 document.addEventListener('pointermove',function(e){const el=e.target.closest&&e.target.closest('[data-tip]');if(!el){hide();return;}
  if(cur!==el){if(cur)cur.classList.remove('hot');cur=el;el.classList.add('hot');}show(el,e.clientX,e.clientY);});
 document.addEventListener('focusin',function(e){const el=e.target.closest&&e.target.closest('[data-tip]');if(!el)return;const b=el.getBoundingClientRect();
  if(cur)cur.classList.remove('hot');cur=el;el.classList.add('hot');show(el,b.left+b.width/2,b.top+b.height/2);});
 document.addEventListener('focusout',hide);document.addEventListener('scroll',hide,{passive:true});
 const links=[...document.querySelectorAll('nav.toc a[href^="#"]')];const secs=links.map(a=>document.querySelector(a.getAttribute('href')));
 const io=new IntersectionObserver(function(es){es.forEach(function(en){if(en.isIntersecting){links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+en.target.id));}});},{rootMargin:'-45% 0px -50% 0px'});
 secs.forEach(s=>s&&io.observe(s));
 window.addEventListener('beforeprint',function(){document.querySelectorAll('details').forEach(d=>d.setAttribute('open',''));});
})();
"""


def table(headers, rows, num_cols=(), scroll=True):
    h = "".join(f'<th class="{"n" if i in num_cols else ""}">{E(c)}</th>' for i, c in enumerate(headers))
    b = "".join("<tr>" + "".join(f'<td class="{"n" if i in num_cols else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tblwrap{"" if scroll else " free"}"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def prio_html(p):
    col = {1: "var(--crit)", 2: "var(--serious)", 3: "var(--warn)"}.get(int(p), "var(--muted)")
    return f'<span class="prio"><i style="background:{col}"></i>P{int(p)}</span>'


ACTIONS = {
    "Défaut de voie habituel": "Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.",
    "Défaut de voie ponctuel": "Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.",
    "Récurrent, vu par un seul bogie": "Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.",
    "Récurrent, un seul capteur": "Matériel roulant : vérifier la fixation du capteur et l’état du moteur concerné, pas la voie.",
    "Alertes répétées, jamais simultanées": "Surveillance renforcée : suivre l’écart au jumeau du tronçon dans le temps.",
}


def build(out_dir: str = "outputs", dest: str = "NOTE_DE_SYNTHESE.html") -> str:
    out_dir = out_dir if os.path.isabs(out_dir) else os.path.join(HERE, out_dir)
    dest = dest if os.path.isabs(dest) else os.path.join(HERE, dest)
    D = load(out_dir)
    K, st, zones, AZ, W = D["K"], D["st"], D["zones"], D["AZ"], D["W"]
    facts = zone_facts(D)
    NF = night_facts(D)
    CF = campaign_facts(D)
    multi = len(CF) > 1
    n_cap = int(D["W"]["position"].nunique())
    NR = K.get("nouvelle_rame") or {}
    NRt = NR.get("tableau", {})
    nr_r2 = [v["R2"] for v in NRt.values()]
    cmpb = NR.get("comparaison", {})
    b2 = {k.split("-", 1)[1]: v["rapport médian"] for k, v in cmpb.items()}
    best = K["modele"]
    p1 = [f for f in facts if f["zone"].priorite == 1]
    p1_hab = [f for f in p1 if f["habituel"]]
    p1_new = [f for f in p1 if not f["habituel"]]
    hab = zones[zones["type"] == "Choc habituel"].sort_values("pk_min")
    comp = K["comparaison"]
    n_expl = int(comp.get("Explique par l'exploitation (stat seule)", 0))
    n_mask = int(comp.get("Anomalie masquee (IA seule)", 0))
    n_conf = int(comp.get("Point chaud confirme (stat + IA)", 0))
    n_agree = int(comp.get("Accord : normal", 0))
    v_expl = float(st.loc[st["comparaison"] == "Explique par l'exploitation (stat seule)", "speed_med"].median())
    Rv, Ra, Rz = K["fidelite"][REL_V], K["fidelite"][REL_A], K["fidelite"][REL_Z]
    c25 = K["calibration"]["z >= 2.5"]
    fa_hi, fa_mid, fa_lo = c25.get("fausses alertes > 60 km/h"), c25.get("fausses alertes 40-60 km/h"), c25.get("fausses alertes < 40 km/h")
    LK0, LK1 = K["fuite"][LEAK_OK], K["fuite"][LEAK_BAD]
    P, PS, T, V = K["portions"], K["passages_jamais_vus"], K["temporel"], K["validation"]
    raie = K["raie"]
    fault = K["panne"]
    f_no = int(fault["Panne, sans quarantaine"]["dont fausses (absentes avec capteurs sains)"])
    f_q = int(fault["Panne, avec quarantaine"]["dont fausses (absentes avec capteurs sains)"])
    ag = K["agents"]
    n2b = int(ag["evenements_par_classe"].get("2 bogies (voie)", 0))
    t_start = pd.Timestamp(K["debut"])
    t_end = pd.Timestamp(K["fin"])
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    date_fr = f"{t_start.day} {mois[t_start.month - 1]} {t_start.year}"
    sh = K["seuils"]

    # deroulement de la nuit, ecarts entre capteurs, temperature : textes calcules a partir des sorties
    PSG = D["passes"]
    sens_of = lambda r: "vers l’ouest" if "ouest" in str(r["sens"]) else "vers l’est"
    full = lambda r: float(r["PK_max"]) >= 0.9 * float(st["pk_end"].max())
    if len(PSG) >= 3 and full(PSG.iloc[0]) and full(PSG.iloc[-1]) and NF["n_full"] == 2:
        night_plan = (f"un aller complet {sens_of(PSG.iloc[0])} pour commencer, {NF['n_short'] // 2} allers-retours entre le PK 0 "
                      f"et le demi-tour du PK {num(NF['turn_stop'])}, puis un aller complet {sens_of(PSG.iloc[-1])} avant le dépôt")
    else:
        night_plan = f"{NF['n_full']} sur toute la ligne et {NF['n_short']} entre le PK 0 et le demi-tour du PK {num(NF['turn_stop'])}"
    rat = {k: v for k, v in NF["ratios"].items() if not k.endswith("B1-TM2")}
    sensor_txt = ("installations différentes : à conditions égales, " + ", ".join(f"{E(k)} mesure {pct(v - 1)} de plus" for k, v in rat.items())
                  + " que B1-TM2") if rat else "installations différentes"
    temp_txt = (f"mesure l’échauffement du boîtier ({num(NF['temp'][0])} à {num(NF['temp'][1])}{NB}°C sur la campagne), "
                f"pas les conditions de circulation ; non retenue") if NF["temp"] else "non retenue"
    seen = D["W"].groupby(["seg", "direction"])["pass_id"].nunique()
    seen_txt = f"un tronçon est vu {num(seen.median())} fois par sens en médiane, {num(seen.quantile(0.1))} fois ou moins pour les 10{NB}% les moins parcourus"
    r2_caveat = ""
    pc = (NR.get("par_capteur") or {})
    pl = next((v for k, v in pc.items() if k.startswith("plafond")), None)
    if multi and pl:
        r2_caveat = (f" Avec plusieurs rames et capteurs, une partie de ce score vient des écarts de niveau entre capteurs, faciles à expliquer "
                     f"(la rame et le capteur sont des entrées du modèle) : capteur par capteur, le R² va de {num(min(pl.values()), 2)} à {num(max(pl.values()), 2)} "
                     f"sur la rame {CF[-1]['train']}.")
    if multi:
        camp_txt = (f"{K['n_passages']} passages : " + " ; ".join(f"rame {c['train']}, {c['when']} ({c['n_pass']} passages)" for c in CF)
                    + f". Le graphique montre la journée la plus chargée ({max(CF, key=lambda c: c['n_pass'])['when']}, rame {max(CF, key=lambda c: c['n_pass'])['train']}) ; les deux rames ne roulent jamais ensemble.")
    else:
        camp_txt = f"{K['n_passages']} passages : {night_plan}."
    few = [f["zone"] for f in p1 if f["zone"].n_passages <= 2]
    few_txt = (" " + ", ".join(f"La zone {pkr(z.pk_min, z.pk_max)} ne repose que sur {z.n_passages} passages" for z in few) + ".") if few else ""

    strip = chart_line_strip(D, facts)
    night = chart_night(D, facts)
    twin_svg, n_pts, n_norm, n_above, ymax, ratio_hi = chart_twin(D, facts)
    fac = float(np.exp(K["mediane_residus"] + 2.5 * K["sigma_residus"]))
    new_lab = ", ".join(pkr(f['zone'].pk_min, f['zone'].pk_max) for f in p1_new)
    tests_svg, test_rows = chart_tests(D)
    rel_svg = chart_reliability(D)

    def zone_sentence(f):
        z, s = f["zone"], f["stat"]
        return (f"{pkr(z.pk_min, z.pk_max)}" + (f" : chocs sur {int(s.n_trips_shock)} passages sur {int(s.n_trips)}, jusqu’à {num(s.apeak_max, 1, 'g')}" if s is not None else ""))

    # ------------------------------------------------------------------ textes de synthese
    take = []
    hab_both = sum(1 for f in p1_hab if sum(1 for v in site_trains(D, f["zone"].pk_min, f["zone"].pk_max).values() if v[2] > 0) > 1)
    if p1_hab:
        s_list = " et ".join(zone_sentence(f) for f in p1_hab)
        side = ("de part et d’autre de" if any(f["zone"].pk_max < NF["turn_stop"] for f in p1_hab) and any(f["zone"].pk_min > NF["turn_stop"] for f in p1_hab)
                else "près de")
        take.append(("var(--crit)", f"{len(p1_hab)} point{'s' if len(p1_hab) > 1 else ''} dur{'s' if len(p1_hab) > 1 else ''} vu{'s' if len(p1_hab) > 1 else ''} par toutes les méthodes",
                     (f"{s_list}. Les deux bogies les frappent l’un après l’autre : défauts de voie localisés. "
                      + (f"{['Aucun', 'Un', 'Deux', 'Trois', 'Quatre', 'Cinq'][min(hab_both, 5)]} d’entre eux, sur la partie de ligne parcourue par les deux rames, sont frappés par les deux. " if hab_both else "") if multi else
                      f"{s_list}. Les deux bogies les frappent l’un après l’autre : défauts de voie localisés, {side} l’arrêt du PK {num(NF['turn_stop'])} "
                      f"où la rame fait demi-tour. ") + "Hypothèse : appareil de voie, à confirmer sur le plan de voie."))
    new_takes = []
    for f in p1_new:
        z = f["zone"]
        sto = new_zone_story(D, f)
        if sto is None:
            txt = (f"Les agents y alertent sur <b>{z.n_passages_alerte} passages sur {z.n_passages}</b>, "
                   f"confirmé{'s' if z.n_2bogies > 1 else ''} {z.n_2bogies} fois par les deux bogies.")
        else:
            txt = (f"Les agents y alertent sur <b>{z.n_passages_alerte} passages sur {z.n_passages}</b>. {sto['sens'].capitalize()} (≈{NB}{num(sto['v'])} km/h), "
                   f"le niveau y dépasse le seuil du jumeau à <b>{sto['n_an']} passages sur {sto['n_pass']}</b>, jusqu’à {num(sto['ratio'], 1)} fois le niveau attendu, "
                   f"alors que son niveau absolu ({num(sto['vmin'], 2)} à {num(sto['vmax'], 2, 'g')}) reste banal : {pct(sto['share_above'])} des fenêtres de la campagne vibrent plus fort. "
                   f"La statistique seule n’y voit que {sto['stat']}. Les deux bogies l’ont confirmé {z.n_2bogies} fois.")
        new_takes.append((sto["ratio"] if sto else 0.0, z, txt))
    if len(new_takes) == 1:
        _, z, txt = new_takes[0]
        take.append(("var(--blue)", f"Une zone de plus, révélée par le jumeau : {pkr(z.pk_min, z.pk_max)}", txt))
    elif new_takes:
        new_takes.sort(key=lambda t: -t[0])
        _, z, txt = new_takes[0]
        others = ", ".join(pkr(o.pk_min, o.pk_max) for _, o, _ in sorted(new_takes[1:], key=lambda t: t[1].pk_min))
        take.append(("var(--blue)", f"{len(new_takes)} zones de plus, révélées par le jumeau",
                     f"La plus nette, {pkr(z.pk_min, z.pk_max)} : {txt[0].lower() + txt[1:]} Les autres : {others}."))
    take.append(("var(--serious)", "Le Vrms brut confond vitesse et défaut",
                 f"<b>{n_expl} tronçons × sens</b> classés parmi les 15{NB}% les plus sollicités par la statistique sont simplement parcourus vite (≈{NB}{num(v_expl)} km/h) et normaux pour le jumeau. "
                 f"Au-delà de {num(raie['v_saut'])} km/h, une résonance (raie de {num(raie['hz_per_kmh'], 2)} Hz par km/h, ≈{NB}{num(raie['f_saut'])} Hz) "
                 f"multiplie par {num(raie['saut'])} l’énergie vibratoire de cette raie."))
    take.append(("var(--ink2)", "Statistique et IA : complémentaires, preuves à l’appui",
                 f"Sur deux moitiés indépendantes de la campagne, la liste d’intervention du jumeau se reproduit (<b>{int(Rz['top20_commun'])}/20</b> contre "
                 f"{int(Rv['top20_commun'])}/20 pour le Vrms brut), avec ≈{NB}{pct(c25['fausses alertes (fenêtres normales)'])} de fausses alertes par fenêtre. "
                 f"La statistique ordonne mieux la ligne entière (ρ = {num(Rv['rho_test_retest'], 2)} contre {num(Rz['rho_test_retest'], 2)}) et reste la référence pour les chocs et la fatigue."))
    T10 = D.get("T10")
    st10 = [site_trains(D, r.pk_min, r.pk_max) for r in T10.itertuples()] if T10 is not None else []
    n10_both = sum(1 for v in st10 if len(v) > 1)
    n10_conf = sum(1 for v in st10 if len(v) > 1 and all(a >= 0.5 * n for a, n, _ in v.values()))
    if multi and len(nr_r2) == 3 and b2:
        take.append(("var(--serious)", "Une deuxième rame : mêmes sites, un bogie à contrôler",
                     f"Sur les {n10_both} sites du top 10 que les deux rames parcourent, {n10_conf} sont en alerte sur au moins la moitié des passages de chacune ; "
                     f"les {len(st10) - n10_both} autres ne sont parcourus que par la rame {CF[-1]['train']}. Mais au même endroit et à la même vitesse, le bogie B2 de la rame {CF[-1]['train']} vibre "
                     f"×{num(b2.get('B2-TM1', np.nan), 1)} (TM1) et ×{num(b2.get('B2-TM2', np.nan), 1)} (TM2) plus que celui de la rame {CF[0]['train']}, le bogie B1 au même niveau : "
                     f"la voie est la même, l’écart vient du bogie. Le jumeau d’une rame ne transfère pas tel quel à l’autre "
                     f"(R² {num(nr_r2[0], 2)}) ; un facteur par capteur, estimé sur la première heure, le remonte à {num(nr_r2[1], 2)} (plafond {num(nr_r2[2], 2)})."))
    take_html = "".join(f'<div class="tk"><h4><span class="dot" style="background:{c}"></span>{E(h)}</h4><p>{t}</p></div>' for c, h, t in take)

    # ------------------------------------------------------------------ tableaux de donnees
    rows_strip = []
    notable = st[(st["criticite"].map(lambda c: CRIT_ORDER.get(c, -1)) >= 2) | (st["z_med"].abs() >= 2)].sort_values(["pk_start", "direction"])
    for r in notable.itertuples():
        rows_strip.append([num(r.pk_start), "est" if r.direction > 0 else "ouest", E(CRIT_FR[CRIT_ORDER.get(r.criticite, 0)] if isinstance(r.criticite, str) else "–"),
                           num(r.vrms_med, 3), num(r.apeak_max, 2), num(r.z_med, 1), E(str(r.classe)), num(r.speed_med)])
    tbl_strip = table(["PK début", "sens", "criticité", "Vrms médian (g)", "a_peak max (g)", "z médian", "classe statistique", "vitesse (km/h)"],
                      rows_strip, num_cols=(0, 3, 4, 5, 7))
    ev = D["EV"].sort_values("t")
    tbl_night = table(["heure", "PK", "vitesse (km/h)", "capteurs en alerte", "type", "classe"],
                      [[hhmmss(e.t), num(e.pk), num(e.speed), E(str(e.alerting)), E(str(e.kinds)), E(str(e.classe))] for e in ev.itertuples()],
                      num_cols=(1, 2))
    tbl_tests = table(["test", "R² référence", "R² jumeau", "MAE référence (g)", "MAE jumeau (g)"],
                      [[E(r[0]), num(r[2], 2), num(r[3], 2), num(r[4], 3), num(r[5], 3)] for r in test_rows], num_cols=(1, 2, 3, 4))
    tbl_rel = table(["indicateur", "tronçons × sens", "ρ test-retest", "top 20 commun"],
                    [[E(k), num(v["troncons_x_sens"]), num(v["rho_test_retest"], 3), f"{int(v['top20_commun'])}/20"] for k, v in K["fidelite"].items()],
                    num_cols=(1, 2, 3))
    shock_rows = [[E(pkr(z.pk_min, z.pk_max)), E(z.type), f"{int(z.n_trips_shock)}/{int(z.n_trips)}", str(int(z.n_trips_confirmed)),
                   num(z.apeak_max, 2), num(z.crest_max, 1), num(z.speed_med)] for z in zones.sort_values("pk_min").itertuples()]
    tbl_shock = table(["zone", "type", "passages avec choc", "confirmés ≥ 2 capteurs", "a_peak max (g)", "crête max", "vitesse (km/h)"],
                      shock_rows, num_cols=(2, 3, 4, 5, 6))
    leak_tbl = table(["variables du jumeau", "endroits jamais vus : MAE (g)", "R²", "passages jamais vus : R²", "test temporel : R²"],
                     [[E(LEAK_OK), num(LK0["endroits jamais vus : MAE"], 4), num(LK0["endroits jamais vus : R²"], 3), num(LK0["passages jamais vus : R²"], 3), num(LK0["test temporel : R²"], 3)],
                      [E(LEAK_BAD), num(LK1["endroits jamais vus : MAE"], 4), num(LK1["endroits jamais vus : R²"], 3), num(LK1["passages jamais vus : R²"], 3), num(LK1["test temporel : R²"], 3)]],
                     num_cols=(1, 2, 3, 4))
    # recommandations
    reco_rows = []
    for f in facts:
        z = f["zone"]
        if z.priorite > 2:
            continue
        s = f["stat"]
        ev_txt = []
        if s is not None:
            ev_txt.append(f"statistique : {s.type.lower()} sur {int(s.n_trips_shock)}/{int(s.n_trips)} passages, a_peak jusqu’à {num(s.apeak_max, 1, 'g')}")
        if np.isfinite(f["z_max"]):
            ev_txt.append(f"jumeau : z médian jusqu’à {num(f['z_max'], 1)}")
        bog = (f"dont {z.n_2bogies} vu{'s' if z.n_2bogies > 1 else ''} par les 2 bogies" if z.n_2bogies
               else "jamais par les 2 bogies à la fois")
        ev_txt.append(f"agents : alerte sur {z.n_passages_alerte}/{z.n_passages} passages, {bog}")
        reco_rows.append([prio_html(z.priorite), f"<b class='nw'>{E(pkr(z.pk_min, z.pk_max))}</b><br><span class='small nw'>≈{NB}{num(z.vitesse)} km/h</span>",
                          E(z.verdict) + "<br><span class='small'>" + E("; ".join(ev_txt)) + "</span>", E(ACTIONS.get(z.verdict, "Surveillance.")), E(z.destinataire)])
    tbl_reco = table(["priorité", "zone", "constat", "action proposée", "destinataire"], reco_rows, scroll=False)
    p3 = AZ[AZ["priorite"] == 3].sort_values("pk_min")
    p3_mat = p3[p3["verdict"] == "Récurrent, un seul capteur"]
    p3_sur = p3[p3["verdict"] != "Récurrent, un seul capteur"]
    p3_txt = ""
    if len(p3_mat):
        p3_txt += (f"<li><b>{len(p3_mat)} zones pour le matériel roulant</b> (toujours le même capteur seul) : "
                   + ", ".join(f"{pkr(r.pk_min, r.pk_max)} ({E(r.capteurs)})" for r in p3_mat.itertuples())
                   + " : vérifier la fixation des capteurs et les moteurs, pas la voie.</li>")
    if len(p3_sur):
        p3_txt += (f"<li><b>{len(p3_sur)} zones en surveillance renforcée</b> (alertes répétées mais jamais simultanées) : "
                   + ", ".join(pkr(r.pk_min, r.pk_max) for r in p3_sur.itertuples()) + ".</li>")

    exp_pk = K["exemple_pk"]
    hero_tiles = [(num(K["longueur_km"], 2, "km"), f"de ligne, soit {num(np.ceil(K['longueur_km'] * 1000 / 20))} tronçons de 20{NB}m ({num(st['seg'].nunique())} mesurés)"),
                  (f"{K['n_passages']} passages", f"{K['n_passages'] // 2} allers-retours {'des deux rames' if multi else 'de la rame'}, {K['n_trajets']} trajets entre arrêts"),
                  (num(K["n_echantillons"] / 1e6, 1, "M"), f"mesures à 200 Hz sur {n_cap} capteurs moteur"),
                  (num(K["n_fenetres"]), "fenêtres de 20 m analysées (capteur × passage × tronçon)")]
    top10_sec, n_insp10 = top10_html(D)
    T10 = D.get("T10")
    p1_in10 = sum(1 for f in p1 if T10 is not None and ((T10["pk_min"] < f["zone"].pk_max) & (T10["pk_max"] > f["zone"].pk_min)).any())
    toc_top10 = '<a href="#top10">Top 10</a>' if top10_sec else ""
    hero_tiles_html = "".join(f'<div class="ht"><b>{v}</b><span>{E(t)}</span></div>' for v, t in hero_tiles)
    fig08 = (f'<details class="data"><summary>Graphiques imposés par le sujet (notebook) : réel contre prédit, distribution des erreurs, MAE et RMSE validation / test</summary>'
             f'<img src="data:image/png;base64,{D["fig08"]}" alt="Réel contre prédit, distribution des erreurs, MAE et RMSE en validation et en test" style="width:100%;border-radius:10px;background:#fff"></details>') if D["fig08"] else ""

    body = f"""
<header class="hero"><div class="wrap">
 <p class="kicker">Data Challenge IA PAU 2026 · Sujet Alstom · Note de synthèse</p>
 <h1>Où le métro de Pau secoue-t-il ses moteurs&nbsp;?</h1>
 <p class="lead">{f"Deux journées d’essais sur <b>deux rames</b>, {n_cap} capteurs sur leurs moteurs" if multi else f"Une nuit d’essais, une rame équipée de <b>{n_cap} capteurs sur ses moteurs</b>"}, {num(K['longueur_km'], 2, 'km')} de ligne découpés en tronçons de 20{NB}m.
 Nous avons cherché les zones qui sollicitent le plus les moteurs, avec <b>deux méthodes comparées</b> (une étude statistique et un jumeau numérique)
 et <b>des agents embarqués</b> qui recoupent leurs alertes.</p>
 <div class="hero-grid">
  {(f'<div class="hero-fig"><div class="n">{n_insp10}{NB}/{NB}{len(T10)}</div><div class="l">sites du top 10 à inspecter (classement final, les autres sont à surveiller). '
    f'Les agents, eux, signalent {len(p1)} zones courtes de priorité 1 : {p1_in10} tombent dans un site du top 10.</div></div>') if n_insp10 is not None else
   f'<div class="hero-fig"><div class="n">{len(p1)}</div><div class="l">zones de voie à inspecter en priorité, dont {len(p1_new)} que l’étude statistique seule ne classait pas en défaut récurrent</div></div>'}
  <div class="hero-tiles">{hero_tiles_html}</div>
 </div>
 <p class="meta">{" · ".join(E(c["label"]) for c in CF)} · bogies B1 et B2 · données confidentielles Alstom</p>
</div></header>
<nav class="toc"><div class="wrap">
 {toc_top10}<a href="#essentiel">L’essentiel</a><a href="#nuit">{"La campagne" if multi else "La nuit"}</a><a href="#cible">Cible</a><a href="#variables">Variables</a>
 <a href="#resultats">Résultats</a><a href="#ia">Statistique ou IA ?</a><a href="#limites">Limites</a><a href="#recommandations">Recommandations</a><a href="#methode">Méthode</a>
 <span class="suite" role="navigation" aria-label="Livrables"><a href="NOTE_DE_SYNTHESE.html" aria-current="page">Note</a><a href="outputs/tableau_de_bord.html#direct">Tableau de bord</a><a href="outputs/tableau_de_bord.html#carte">Carte</a></span>
</div></nav>
<main class="wrap">
{top10_sec}
<section id="essentiel">
 <h2>L’essentiel</h2>
 <p class="sub">{["Un", "Deux", "Trois", "Quatre", "Cinq", "Six"][len(take) - 1]} constats, tous vérifiables dans le notebook et sur la carte interactive.</p>
 <div class="take">{take_html}</div>
</section>

<section id="nuit">
 <h2>{"La campagne de mesure" if multi else "La nuit de mesure"}</h2>
 <p class="sub">{camp_txt}
 Chaque point est un évènement du coordinateur multi-agent ; en rouge, ceux que <b>les deux bogies</b> ont vus au même endroit.</p>
 <div class="legend"><span><i class="sw ln" style="background:var(--ink3)"></i>position de la rame (bogie B1)</span>
  <span><i class="sw ci" style="background:var(--crit)"></i>alerte confirmée par les 2 bogies ({n2b})</span>
  <span><i class="sw ci" style="background:var(--serious)"></i>2 moteurs du même bogie</span>
  <span><i class="sw ci" style="background:var(--muted)"></i>un seul capteur</span>
  <span><i class="sw" style="background:var(--band);outline:1px solid var(--crit)"></i>zone de priorité 1</span></div>
 <div class="figure">{night}</div>
 <details class="data"><summary>Voir les données : les {len(ev)} évènements du coordinateur</summary>{tbl_night}</details>
</section>

<section id="cible">
 <h2>Construction de la cible</h2>
 <p class="sub">Une mesure brute à 200 Hz devient un indicateur par tronçon de 20 m, comparable d’un passage à l’autre.</p>
 <div class="pipe">
  <div><b>Signal brut</b>accélérations 3 axes à 200 Hz, temps reconstruit, GPS nettoyé</div>
  <div><b>Position</b>ligne de référence, PK au mètre près par consensus des capteurs d’une même rame</div>
  <div><b>Filtrage</b>passe-haut de Butterworth à 2 Hz (ordre 4, phase nulle)</div>
  <div><b>Fenêtres de 20 m</b>une par capteur, par passage et par tronçon (≈{NB}0,9 s à 80 km/h)</div>
  <div><b>Indicateurs</b>Vrms, a_peak, crête, chocs, D<sub>rel</sub>, puis écart au jumeau</div>
 </div>
 <div class="grid2">
  <div>
   <h3>Pour l’étude statistique</h3>
   <div class="formula">V<sub>rms</sub> = √( moyenne de a<sub>x</sub>² + a<sub>y</sub>² + a<sub>z</sub>² )</div>
   <ul class="clean">
    <li><b>a_peak</b> : maximum de la norme du vecteur accélération ; <b>facteur de crête</b> = a_peak / V<sub>rms</sub>.</li>
    <li><b>Choc</b> : a_peak ≥ {num(sh['apeak_thr'], 2, 'g')} (médiane + 4 écarts robustes) <b>et</b> crête ≥ {num(sh['crest_thr'])}. Il est <b>habituel</b> s’il revient sur au moins 50 % des passages de sa zone.</li>
    <li><b>Dommage relatif</b> : D<sub>rel</sub> = Σ R<sub>j</sub> (a<sub>RMS,j</sub>/g)² Δt<sub>j</sub>, avec R = 1/(1+CV) la répétabilité entre passages.</li>
    <li><b>Score de criticité (v2)</b> : moyenne de trois rangs : niveau vibratoire (V<sub>rms</sub> médian des deux accéléromètres et RMS du gyromètre), P90 de a_peak et D<sub>rel</sub> ; classes faible, modérée, élevée, critique.</li>
   </ul>
  </div>
  <div>
   <h3>Pour le jumeau numérique</h3>
   <div class="formula">z = ( log(V<sub>rms</sub> mesuré / V<sub>rms</sub> attendu) − médiane ) / σ<sub>robuste</sub></div>
   <ul class="clean">
    <li><b>Cible</b> : log V<sub>rms</sub> de chaque fenêtre. Le modèle apprend le niveau <b>normal</b> attendu selon les conditions de circulation.</li>
    <li><b>Modèle retenu</b> : {E(model_label(best))}, choisi sur la MAE de validation. Il prédit la <b>médiane</b> du niveau nominal, moins tirée par les chocs présents à l’apprentissage.</li>
    <li><b>Anomalie</b> : z ≥ 2,5 sur une fenêtre déclenche l’alerte d’un agent capteur ; par tronçon, on retient la médiane de z sur les passages et les capteurs.</li>
    <li><b>Hors échantillon</b> : chaque tronçon est jugé par un modèle qui ne l’a jamais vu (validation croisée sur 10 blocs spatiaux).</li>
   </ul>
  </div>
 </div>
</section>

<section id="variables">
 <h2>Les variables</h2>
 <p class="sub">Le jumeau ne voit que les conditions de circulation et le capteur. Tout ce qui lui permettrait de reconnaître l’endroit est exclu : sinon, il apprendrait les défauts de la voie comme « normaux ».</p>
 {table(["variable", "dans le jumeau", "pourquoi"], [
    ["Vitesse (GPS nettoyé, validée par l’accéléromètre)", "<b>oui</b>", "premier facteur du niveau vibratoire"],
    ["Accélération longitudinale et sa valeur absolue", "<b>oui</b>", "traction et freinage"],
    ["Sens de circulation", "<b>oui</b>", "les deux sens ne sont pas sollicités pareil"],
    ["Bogie et moteur du capteur", "<b>oui</b>", sensor_txt],
    ["Température interne du boîtier", "non", temp_txt],
    ["Altitude, pente", "non", "inutilisable : plusieurs mètres d’écart entre passages au même endroit"],
    ["Courbure estimée par GPS", "non", "<b>fuite détectée</b> : elle sert d’empreinte de position (voir les résultats)"],
    ["PK, coordonnées, numéro de tronçon", "non, par construction", "le modèle apprendrait les défauts comme normaux"],
    ["Gyromètres, thermocouples (« Oui* »)", "non", "exclus par le sujet"],
    ["Grandeurs calculées sur le signal vibratoire", "non", "ce serait une fuite de la cible"],
 ], scroll=False)}
</section>

<section id="resultats">
 <h2>Les résultats</h2>
 <p class="sub">Trois lectures de la même ligne, du PK 0 au PK {num(st['pk_end'].max())}. Les bandes rouges marquent les zones de priorité 1 : la même zone ressort dans plusieurs lignes du bandeau.</p>
 <div class="legend">
  <span><i class="sw" style="background:var(--neutral)"></i>faible / nominal</span>
  <span><i class="sw" style="background:var(--warn)"></i>criticité modérée</span><span><i class="sw" style="background:var(--serious)"></i>élevée</span><span><i class="sw" style="background:var(--crit)"></i>critique</span>
  <span><i class="sw" style="background:var(--r1)"></i>z ≥ 1</span><span><i class="sw" style="background:var(--r2)"></i>z ≥ 2</span><span><i class="sw" style="background:var(--r3)"></i>z ≥ 3</span><span><i class="sw" style="background:var(--below)"></i>z ≤ −2</span>
  <span><i class="sw" style="background:var(--crit)"></i>agents P1</span><span><i class="sw" style="background:var(--serious)"></i>P2</span><span><i class="sw" style="background:var(--warn)"></i>P3</span>
 </div>
 <div class="figure">{strip}</div>
 <p class="cap">Survolez un tronçon pour ses valeurs dans les deux sens. Couleur d’un tronçon : le pire des deux sens.</p>
 <details class="data"><summary>Voir les données : tronçons de criticité élevée ou critique, ou |z| ≥ 2 ({len(rows_strip)} tronçons × sens ; tous les tronçons sont dans outputs/troncons_20m.csv)</summary>{tbl_strip}</details>

 <h3>Étude statistique : deux zones de chocs habituels</h3>
 <p>{len(zones)} zones de choc au total, dont <b>{len(hab)} habituelles</b> : {" et ".join(f"<b>{pkr(z.pk_min, z.pk_max)}</b> ({int(z.n_trips_shock)} passages sur {int(z.n_trips)}, a_peak jusqu’à {num(z.apeak_max, 1, 'g')}, crête {num(z.crest_max, 1)}, ≈{NB}{num(z.speed_med)} km/h)" for z in hab.itertuples())}.
 Elles sont retrouvées dans <b>{K['sensibilite']['identiques']} réglages sur {K['sensibilite']['total']}</b> (coupure du filtre, seuils d’amplitude, de crête et de récurrence) :
 elles ne dépendent pas des paramètres choisis.</p>
 <details class="data"><summary>Voir les données : les {len(zones)} zones de choc</summary>{tbl_shock}</details>

 <h3>Jumeau numérique : le niveau normal, puis l’écart</h3>
 <p>Chaque point est une fenêtre de 20 m. La courbe donne le niveau <b>attendu</b> typique en vitesse stabilisée (médiane des capteurs et des deux sens ;
 elle est en escalier car le modèle est un ensemble d’arbres de décision). L’attendu exact de chaque fenêtre dépend aussi de son capteur, de son sens et de son accélération :
 un agent capteur alerte quand la mesure dépasse environ <b>{num(fac, 1)} fois</b> cet attendu (z ≥ 2,5). Pour les points colorés, un trait relie la mesure à son attendu.
 {(f"En bleu, les alertes de la zone {new_lab} : un niveau absolu ordinaire, mais en médiane {num(ratio_hi, 1)} fois l’attendu.") if new_lab and np.isfinite(ratio_hi) else ""}</p>
 <div class="legend"><span><i class="sw ci" style="background:var(--muted)"></i>fenêtre de 20 m ({num(n_pts)} sur {num(n_norm)} affichées)</span>
  <span><i class="sw ci" style="background:var(--crit)"></i>choc</span>
  {(f'<span><i class="sw ci" style="background:var(--blue)"></i>{new_lab} : alerte du jumeau</span>') if new_lab else ""}
  <span><i class="sw ci" style="background:var(--surface);outline:1.2px solid var(--ink2);outline-offset:-2px"></i>attendu de cette fenêtre</span>
  <span><i class="sw ln" style="background:var(--ink)"></i>niveau attendu typique</span></div>
 <div class="figure">{twin_svg}</div>
 <p class="cap">{("" if not n_above else f"{n_above} fenêtres au-dessus de {num(ymax, 1, 'g')} sont tracées au bord supérieur. ")}Survolez un point coloré pour ses valeurs.</p>

 <h3>Le jumeau est-il fiable ? Cinq tests, aucun découpage aléatoire</h3>
 <p>La référence (gris) ne connaît que la vitesse ; le jumeau (bleu) y ajoute l’accélération, le sens et le capteur. Il bat la référence sur les {P['n']} portions de 1,2 km
 ({P['n_gagne']} sur {P['n']}). Ses R² les plus faibles sont sur la portion des chocs, ce qui est voulu : un défaut de voie ne doit pas être « prévisible »
 (hors de cette portion : R² = {num(P['R2_moy_sans_chocs'], 2)}).</p>
 <div class="figure">{tests_svg}</div>
 <details class="data"><summary>Voir les données des cinq tests</summary>{tbl_tests}</details>
 {fig08}

 <div class="callout"><b>Une fuite détectée et corrigée.</b> Une première version utilisait la courbure de la voie estimée par GPS. Sur cette ligne presque droite,
 c’est surtout un bruit propre à chaque endroit : le modèle s’en servait pour <b>reconnaître les lieux</b>. Signature : la courbure améliore les tests où les mêmes
 endroits sont vus à l’apprentissage (passages jamais vus : R² {num(LK0['passages jamais vus : R²'], 2)} → {num(LK1['passages jamais vus : R²'], 2)}) mais dégrade les endroits jamais vus
 (MAE {num(LK0['endroits jamais vus : MAE'], 4)} → {num(LK1['endroits jamais vus : MAE'], 4)} g). Elle a été retirée : les scores affichés sont plus bas, mais honnêtes.</div>
 <details class="data"><summary>Voir le contrôle de fuite</summary>{leak_tbl}</details>

 <h3>Combien de fausses alertes ?</h3>
 <div class="tiles">
  <div class="tile"><div class="l">Fausses alertes par fenêtre normale</div><div class="v">{pct(c25['fausses alertes (fenêtres normales)'], 1)}</div><div class="s">seuil des agents z ≥ 2,5, hors zones de choc</div></div>
  <div class="tile"><div class="l">Fenêtres de choc détectées</div><div class="v">{pct(c25['chocs détectés'])}</div><div class="s">par le jumeau seul, sans regarder a_peak</div></div>
  <div class="tile"><div class="l">Au-dessus de 60 km/h</div><div class="v">{pct(fa_hi, 1) if fa_hi is not None else '–'}</div><div class="s">de fausses alertes, là où roule l’essentiel de la ligne</div></div>
  <div class="tile"><div class="l">Sous 40 km/h</div><div class="v">{pct(fa_lo, 1) if fa_lo is not None else '–'}</div><div class="s">traction et freinage : écarts plus dispersés (40–60 km/h : {pct(fa_mid, 1) if fa_mid is not None else '–'})</div></div>
 </div>

 <h3>Les agents embarqués : de {num(ag['n_alertes'])} alertes à {len(p1)} décisions</h3>
 <p>Chaque capteur alerte seul (choc, ou z ≥ 2,5) ; le coordinateur rejoue les passages dans l’ordre, sans voir le futur, et croise les alertes avec la géométrie de la voiture
 (11 m entre bogies). {num(ag['n_alertes'])} alertes deviennent {num(ag['n_evenements'])} évènements, dont {n2b} vus par les deux bogies au même endroit
 (le bogie de tête alerte le premier dans {ag['tete_en_premier']} cas sur {n2b}). Test de robustesse : un capteur qui dérive de +60 % crée <b>{f_no} fausse(s) zone(s) de priorité 1</b>
 sans contrôle de cohérence, <b>{f_q}</b> avec la mise en quarantaine automatique.</p>
</section>

<section id="ia">
 <h2>Statistique ou IA&nbsp;?</h2>
 <p class="sub">La question du sujet : une IA embarquée apporte-t-elle une information que la statistique ne donne pas ? Réponse au tronçon de 20 m (ρ de Spearman entre les deux classements : {num(K['rho_stat_ia'], 2)}).</p>
 <div class="matrix">
  <div></div><div class="h">jumeau : anormal (z ≥ 2)</div><div class="h">jumeau : normal (z &lt; 1)</div>
  <div class="r">statistique : parmi les 15 % les plus sollicités</div>
  <div class="c"><b>{n_conf}</b><span><i style="background:var(--crit)"></i>points chauds confirmés</span><small>les zones de chocs habituels</small></div>
  <div class="c"><b>{n_expl}</b><span><i style="background:var(--serious)"></i>expliqués par l’exploitation</span><small>vibrations fortes mais normales pour la vitesse (≈{NB}{num(v_expl)} km/h) : pas d’intervention voie</small></div>
  <div class="r">statistique : non critique</div>
  <div class="c"><b>{n_mask}</b><span><i style="background:var(--blue)"></i>anomalies masquées</span><small>niveau absolu modéré, anormal pour la vitesse (souvent à basse vitesse)</small></div>
  <div class="c"><b>{n_agree}</b><span><i style="background:var(--muted)"></i>accord : normal</span><small>dont les cas intermédiaires (1 ≤ z &lt; 2)</small></div>
 </div>
 <h3>Fidélité test-retest : chaque indicateur redonne-t-il la même réponse ?</h3>
 <p>On coupe la campagne en deux moitiés indépendantes (passages de rang pair ou impair dans chaque sens) et on compare les deux classements des tronçons.</p>
 <div class="figure">{rel_svg}</div>
 <details class="data"><summary>Voir les données</summary>{tbl_rel}</details>
 <div class="grid2" style="margin-top:14px">
  <div><h3 style="margin-top:6px">Ce que le jumeau apporte</h3><ul class="clean">
   <li><b>La vitesse remise à sa place</b> : {n_expl} tronçons × sens du haut du classement statistique n’y sont que parce qu’on y roule vite.</li>
   <li><b>Une liste d’intervention reproductible</b> : {int(Rz['top20_commun'])}/20 tronçons communs entre les deux moitiés, contre {int(Rv['top20_commun'])}/20 pour le Vrms brut, dont le haut du classement est un plateau de tronçons rapides départagés par le bruit.</li>
   <li><b>Des défauts que l’absolu masque</b> : {n_mask} anomalies masquées, dont {", ".join(pkr(f['zone'].pk_min, f['zone'].pk_max) for f in p1_new) or "aucune zone de priorité 1"} confirmée par les deux bogies.</li>
   <li><b>Une alerte dès le premier passage</b>, compatible avec un agent embarqué, et des capteurs différents ramenés sur une même échelle.</li></ul></div>
  <div><h3 style="margin-top:6px">Là où la statistique reste la référence</h3><ul class="clean">
   <li><b>Le classement de toute la ligne</b> : ρ = {num(Rv['rho_test_retest'], 2)} (V<sub>rms</sub>) et {num(Ra['rho_test_retest'], 2)} (a_peak) entre les deux moitiés, contre {num(Rz['rho_test_retest'], 2)} pour le jumeau.</li>
   <li><b>Les chocs</b> : a_peak et le facteur de crête les détectent directement, avec des seuils explicables ; le haut de leur classement est aussi reproductible ({int(Ra['top20_commun'])}/20).</li>
   <li><b>La fatigue des moteurs</b> : le moteur subit la vibration absolue, normale pour la vitesse ou non ; D<sub>rel</sub> se calcule sur le niveau brut.</li>
   <li><b>Hors du domaine appris</b> (vitesse, rame ou installation nouvelles), où le modèle extrapole mal.</li></ul></div>
 </div>
 <p class="callout"><b>Conclusion.</b> Une IA embarquée ne remplace pas l’étude statistique : elles sont complémentaires. La <b>statistique</b> fixe les seuils de choc et suit la fatigue ;
 le <b>jumeau</b> hiérarchise les interventions sur la voie et détecte tôt les dérives ; le <b>coordinateur multi-agent</b> transforme les alertes en décisions : voie, matériel roulant ou capteur suspect.</p>
</section>

<section id="limites">
 <h2>Limites</h2>
 <ul class="clean">
  <li><b>Peu de passages</b> : {(f"deux journées, deux rames qui ne roulent jamais ensemble ({', '.join(str(c['n_pass']) + ' passages pour la rame ' + str(c['train']) for c in CF)}), " if multi else "une seule nuit, une seule rame, ")}{K['n_passages']} passages ({K['n_passages'] // 2} allers-retours). {(seen_txt[0].upper() + seen_txt[1:] + '.') if multi else ('Jusqu’au PK ' + num(NF['turn_stop']) + ', chaque tronçon est vu ' + str(NF['n_all'] // 2) + ' fois par sens ; au-delà, ' + ('une seule fois' if NF['n_full'] // 2 == 1 else str(NF['n_full'] // 2) + ' fois') + '.')}{few_txt}</li>
  <li><b>Coordonnées déplacées</b> : la ligne ne correspond à aucune voie connue (confidentialité). Impossible de vérifier sur carte que les zones de choc sont des appareils de voie : à confirmer avec le plan de voie d’Alstom. Les PK restent valables.</li>
  <li><b>Vitesse et lieu confondus</b> : à un endroit donné, la rame roule presque toujours à la même vitesse. L’effet de la vitesse à lieu égal n’est mesurable que sur {K['vitesse_lieu_egal']['n']} tronçons (×{num(K['vitesse_lieu_egal']['rapport'], 2)} de 64–72 à 76–84 km/h).</li>
  <li><b>Fausses alertes à basse vitesse</b> : sous 60 km/h, les écarts au jumeau sont plus dispersés ({pct(fa_lo, 1) if fa_lo is not None else '–'} de fausses alertes sous 40 km/h). Le verdict par tronçon et le recoupement entre capteurs limitent l’effet.</li>
  <li><b>R² du jumeau sur des endroits jamais vus : {num(P['R2_moy'], 2)} en moyenne, {num(P['R2_min'], 2)} sur la portion la plus difficile</b>.{r2_caveat}
   Le reste de la variance vient de la voie elle-même, que le modèle ne doit justement pas apprendre.</li>
  <li><b>Repliement spectral</b> au-dessus de 100 Hz (bande 60–95 Hz à lire avec prudence), <b>GPS</b> à ±5 m (1 à 2 tronçons), axes des capteurs d’orientation inconnue (indicateurs en norme), boîtiers B2 muets sous ≈{NB}15 km/h.</li>
  <li><b>Règles des agents écrites à la main</b> (système expert, pas d’apprentissage) ; <b>D<sub>rel</sub></b> est un indice relatif, pas une durée de vie.</li>
  {('<li><b>Rame et jour confondus</b> : chaque rame n’a roulé qu’un jour ; l’écart entre rames peut mêler matériel, montage des capteurs et conditions du jour. Les récurrences mêlent les deux rames, et la plus mesurée pèse le plus.</li>' if multi else '')}
  <li><b>Nomenclature à confirmer</b> : {"rame 2 / voiture M1 et rame 1 / voiture DM2 dans les noms de fichiers, l’inverse dans le tableau 2 du sujet." if multi else "les fichiers indiquent la rame 2 en voiture M1 ; le tableau du sujet associe la rame 2 à la voiture DM2."}</li>
 </ul>
</section>

<section id="recommandations">
 <h2>Recommandations de maintenance</h2>
 <p class="sub">Par ordre de priorité. Chaque zone est recoupée par au moins deux sources : statistique, jumeau numérique, agents.
 {"Ce sont les zones courtes signalées par les agents ; le <a href='#top10'>top 10</a> les regroupe en sites, et c’est lui qui dit où envoyer une équipe." if n_insp10 is not None else ""}</p>
 {tbl_reco}
 <ul class="clean" style="margin-top:14px">{p3_txt}
  <li><b>Matériel roulant</b> : au-delà de ≈{NB}{num(raie['v_saut'])} km/h, la raie de rotation (≈{NB}{num(raie['hz_per_kmh'], 2)} Hz par km/h) traverse une résonance vers {num(raie['f_saut'])} Hz et son énergie est multipliée par {num(raie['saut'])}.
   À vérifier avec les données moteur d’Alstom (rapport de réduction, fréquences propres) ; si c’est confirmé, éviter une vitesse stabilisée de 74 à 80 km/h ou modifier la pièce qui résonne. C’est un enjeu de fatigue moteur.</li>
  <li><b>Surveillance continue</b> : suivre dans le temps l’écart z de chaque tronçon ; une hausse progressive signale une dégradation. Garder les seuils statistiques pour les chocs.</li>
  <li><b>Déploiement embarqué</b> : un agent par capteur, qui n’envoie que ses alertes, et un coordinateur à bord ; n’alerter la maintenance voie que sur confirmation des deux bogies ; seuil d’alerte adapté au régime de vitesse ; {"pour chaque nouvelle rame, recaler le jumeau par un facteur par capteur sur la première heure de circulation." if multi else "valider sur plusieurs nuits et plusieurs rames."}</li>
  {(f'<li><b>Bogie B2 de la rame {CF[-1]["train"]}</b> : ×{num(b2.get("B2-TM1", np.nan), 1)} et ×{num(b2.get("B2-TM2", np.nan), 1)} par rapport à l’autre rame, au même endroit et à la même vitesse. Contrôler la fixation des boîtiers puis l’état mécanique (roulements, suspension moteur).</li>' if multi and b2 else '')}
  <li><b>Données complémentaires</b> : plan de voie (appareils, courbure réelle), {"les deux rames sur la même journée" if multi else "autres nuits et autres rames"}, pour confirmer les zones et mesurer l’effet de la vitesse à lieu égal.</li>
 </ul>
</section>

<section id="methode">
 <h2>Méthode et reproductibilité</h2>
 <ul class="clean">
  <li><b>Collect – Combine – Complete</b> : {K['n_fichiers']} fichiers, temps reconstruit, {num(K['n_gps_contredits'])} points GPS invalidés (le GPS annonçait un mouvement alors que l’accéléromètre montrait la rame à l’arrêt),
   {num(K['n_pk_corriges'])} PK corrigés et {num(K['n_pk_combles'])} comblés par consensus des capteurs de chaque rame (11 m entre bogies, retrouvés aussi par corrélation des vibrations).</li>
  <li><b>Validation</b> : choix du modèle sur 5 blocs spatiaux ; tests sur les portions de 1,2 km, sur la dernière journée et sur chaque passage retiré tour à tour ; scores d’anomalie hors échantillon ; contrôle de fuite ; calibration des fausses alertes ; fidélité test-retest.</li>
  <li><b>Reproductible</b> : <code>DataChallenge_Alstom_Vibrations.ipynb</code> (exécution complète ≈{NB}3 min) et le module <code>alstom_vib.py</code> ; cette note est régénérée par <code>build_note.py</code> à partir de <code>outputs/</code>.
   Tableau de bord et carte interactive, en une seule page à deux onglets : <code>outputs/tableau_de_bord.html</code> (rejeu animé des passages et des alertes).</li>
 </ul>
</section>
</main>
<footer>Note générée automatiquement à partir des résultats du notebook · Données confidentielles Alstom, réservées au jury du Data Challenge IA PAU 2026</footer>
<div id="tip" role="tooltip"></div>
"""
    page = ("<!DOCTYPE html>\n<html lang=\"fr\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>Note de synthèse · Vibrations des moteurs du métro de Pau</title>\n<style>" + CSS + "</style>\n</head>\n<body>"
            + body + "<script>" + JS + "</script>\n</body>\n</html>\n")
    with open(dest, "w", encoding="utf-8") as f:
        f.write(page)
    write_markdown(D, facts, os.path.splitext(dest)[0] + ".md")
    return dest


def write_markdown(D, facts, path):
    """Version texte de la note (meme contenu chiffre, sans graphiques)."""
    K, zones, AZ, st = D["K"], D["zones"], D["AZ"], D["st"]
    best = K["modele"]
    P, PS, T, V, X_ = K["portions"], K["passages_jamais_vus"], K["temporel"], K["validation"], K["exemple"]
    Rv, Ra, Rz = K["fidelite"][REL_V], K["fidelite"][REL_A], K["fidelite"][REL_Z]
    c25 = K["calibration"]["z >= 2.5"]
    LK0, LK1 = K["fuite"][LEAK_OK], K["fuite"][LEAK_BAD]
    comp = K["comparaison"]
    hab = zones[zones["type"] == "Choc habituel"].sort_values("pk_min")
    fault = K["panne"]
    p1 = [f for f in facts if f["zone"].priorite == 1]
    NF = night_facts(D)
    CF = campaign_facts(D)
    multi = len(CF) > 1
    NR = K.get("nouvelle_rame") or {}
    nr_r2 = [v["R2"] for v in NR.get("tableau", {}).values()]
    b2 = {k.split("-", 1)[1]: v["rapport médian"] for k, v in NR.get("comparaison", {}).items()}
    t0 = pd.Timestamp(K["debut"])
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    bog = lambda n: f"dont {n} vu{'s' if n > 1 else ''} par les 2 bogies" if n else "jamais par les 2 bogies à la fois"
    md = [f"# Note de synthèse – Data Challenge IA PAU 2026, sujet ALSTOM",
          "",
          f"*Générée par `build_note.py` à partir des résultats du notebook, sans aucun chiffre recopié à la main. "
          + (" ; ".join(c["label"] for c in CF) + f". {K['n_passages']} passages au total, {K['n_trajets']} trajets entre arrêts, {D['W']['position'].nunique()} capteurs moteur.*" if multi else
           f"Nuit du {t0.day} {mois[t0.month - 1]} {t0.year}, {K['n_passages']} passages ({K['n_passages'] // 2} allers-retours, {K['n_trajets']} trajets entre arrêts), {D['W']['position'].nunique()} capteurs moteur.*"),
          ""]
    T = D.get("T10")
    if T is not None and len(T):
        md += ["## Top 10 des sites à inspecter", "",
               f"{int(T['n_sites_candidats'].iloc[0])} sites candidats ; classement par la moyenne à poids égaux de 4 critères "
               "(sévérité, anomalie pour la vitesse, répétition, confirmation par les 2 bogies).", "",
               "| rang | site | décision | problème | preuves | confiance | action |", "|---|---|---|---|---|---|---|"]
        md += [f"| {int(r.rang)} | {pkr(r.pk_min, r.pk_max)} | {r.decision} | {r.probleme} | {r.preuves} | {r.confiance} | {r.action} |" for r in T.itertuples()]
        md.append("")
    md += ["## 1. L'essentiel", ""]
    for f in p1:
        z, s = f["zone"], f["stat"]
        md.append(f"* **Priorité 1 – {pkr(z.pk_min, z.pk_max)}** : {z.verdict.lower()} ; alerte sur {z.n_passages_alerte}/{z.n_passages} passages, "
                  f"{bog(z.n_2bogies)}" + (f" ; statistique : {s.type.lower()} ({int(s.n_trips_shock)}/{int(s.n_trips)} passages, a_peak {num(s.apeak_max, 1, 'g')})" if s is not None else "") + ".")
    md += [f"* **{int(comp.get('Explique par l' + chr(39) + 'exploitation (stat seule)', 0))} tronçons × sens** classés parmi les 15 % les plus sollicités par la statistique sont normaux pour leur vitesse (jumeau).",
           f"* **Fidélité test-retest** (deux moitiés indépendantes de la campagne) : top 20 commun {int(Rz['top20_commun'])}/20 pour le jumeau, {int(Rv['top20_commun'])}/20 pour le Vrms brut, "
           f"{int(Ra['top20_commun'])}/20 pour a_peak ; classement d'ensemble ρ = {num(Rz['rho_test_retest'], 2)} (jumeau) contre {num(Rv['rho_test_retest'], 2)} (Vrms).",
           f"* **Calibration** : {pct(c25['fausses alertes (fenêtres normales)'], 1)} de fausses alertes par fenêtre normale à z ≥ 2,5 ; {pct(c25['chocs détectés'])} des fenêtres de choc détectées.",
           "", "## 2. Construction de la cible", "",
           "* Signal 200 Hz filtré par un passe-haut de Butterworth à 2 Hz (ordre 4, phase nulle) ; une fenêtre = un capteur × un passage × un tronçon de 20 m.",
           "* **Vrms** = √(moyenne de ax² + ay² + az²) ; **a_peak** = maximum de la norme ; facteur de crête = a_peak / Vrms.",
           f"* **Choc** : a_peak ≥ {num(K['seuils']['apeak_thr'], 2, 'g')} (médiane + 4σ robustes) et crête ≥ {num(K['seuils']['crest_thr'])} ; habituel s'il revient sur ≥ 50 % des passages de sa zone.",
           "* **Drel** = Σ R·(a_RMS/g)²·Δt, R = 1/(1+CV) ; score de criticité (v2) = moyenne des rangs du niveau vibratoire (Vrms acc1, Vrms acc2, RMS gyromètre), de a_peak P90 et de Drel.",
           f"* **Jumeau** : cible log Vrms ; modèle retenu {model_label(best)} (MAE de validation) ; anomalie z = (log(mesuré/attendu) − médiane) / σ robuste, hors échantillon.",
           "", "## 3. Variables", "",
           "* Utilisées : vitesse, accélération longitudinale et sa valeur absolue, sens, bogie et moteur du capteur.",
           "* Exclues : position (PK, coordonnées, tronçon) par construction ; courbure GPS (fuite : empreinte de position) ; altitude (inutilisable) ; température du boîtier (pas une condition de circulation) ; gyromètres et thermocouples (« Oui* ») ; toute grandeur issue du signal vibratoire.",
           "", "## 4. Résultats", "",
           "**Zones de choc habituel** : " + "; ".join(f"{pkr(z.pk_min, z.pk_max)} ({int(z.n_trips_shock)}/{int(z.n_trips)} passages, {num(z.apeak_max, 1, 'g')}, crête {num(z.crest_max, 1)}, ≈ {num(z.speed_med)} km/h)" for z in hab.itertuples())
           + f", retrouvées dans {K['sensibilite']['identiques']}/{K['sensibilite']['total']} réglages.",
           "", "| Test du jumeau | R² référence | R² jumeau | MAE référence | MAE jumeau |", "|---|---|---|---|---|"]
    for name, _, r_ref, r_m, m_ref, m_m in chart_tests(D)[1]:
        md.append(f"| {name} | {num(r_ref, 2)} | {num(r_m, 2)} | {num(m_ref, 3)} g | {num(m_m, 3)} g |")
    md += ["",
           f"**Contrôle de fuite** : avec la courbure GPS, R² passages jamais vus {num(LK0['passages jamais vus : R²'], 2)} → {num(LK1['passages jamais vus : R²'], 2)}, "
           f"mais MAE endroits jamais vus {num(LK0['endroits jamais vus : MAE'], 4)} → {num(LK1['endroits jamais vus : MAE'], 4)} g : variable retirée.",
           "",
           f"**Comparaison au tronçon** (ρ = {num(K['rho_stat_ia'], 2)}) : points chauds confirmés {comp.get('Point chaud confirme (stat + IA)', 0)}, "
           f"expliqués par l'exploitation {comp.get('Explique par l' + chr(39) + 'exploitation (stat seule)', 0)}, anomalies masquées {comp.get('Anomalie masquee (IA seule)', 0)}, accord normal {comp.get('Accord : normal', 0)}.",
           "",
           f"**Multi-agent** : {K['agents']['n_alertes']} alertes locales → {K['agents']['n_evenements']} évènements → {len(p1)} zones de priorité 1 ; "
           f"panne simulée de B2-TM2 : {fault['Panne, sans quarantaine']['dont fausses (absentes avec capteurs sains)']} fausse(s) zone(s) P1 sans quarantaine, "
           f"{fault['Panne, avec quarantaine']['dont fausses (absentes avec capteurs sains)']} avec.",
           "", "## 5. Limites", "",
           (f"* Deux journées, deux rames qui ne roulent jamais ensemble ({', '.join(str(c['n_pass']) + ' passages pour la rame ' + str(c['train']) for c in CF)}) ; "
            f"un tronçon vu {num(D['W'].groupby(['seg', 'direction'])['pass_id'].nunique().median())} fois par sens en médiane. Rame et jour confondus ; la rame la plus mesurée pèse le plus dans les récurrences."
            if multi else f"* Une nuit, une rame, {K['n_passages']} passages ; {NF['n_all'] // 2} par sens jusqu'au PK {num(NF['turn_stop'])}, "
           f"{NF['n_full'] // 2} seulement au-delà."),
           "* Coordonnées déplacées (confidentialité) : hypothèse « appareil de voie » à confirmer sur le plan de voie.",
           f"* Vitesse et lieu confondus : effet de la vitesse à lieu égal mesuré sur {K['vitesse_lieu_egal']['n']} tronçons seulement.",
           f"* Fausses alertes plus fréquentes sous 60 km/h ({pct(c25.get('fausses alertes < 40 km/h', np.nan), 1)} sous 40 km/h).",
           "* Repliement spectral au-delà de 100 Hz, GPS ±5 m, axes d'orientation inconnue, B2 muets sous ≈ 15 km/h ; règles des agents écrites à la main ; Drel relatif.",
           ("* Nomenclature : rame 2 / M1 et rame 1 / DM2 dans les fichiers, l'inverse dans le tableau 2 du sujet." if multi else "* Nomenclature : rame 2 / M1 dans les fichiers, rame 2 / DM2 dans le sujet."),
           "", "## 6. Recommandations de maintenance", "",
           *(["*Zones courtes signalées par les agents. Le top 10 (en tête de note) les regroupe en sites : c’est lui qui dit où envoyer une équipe.*", ""]
             if D.get("T10") is not None else [])]
    for f in facts:
        z = f["zone"]
        if z.priorite <= 2:
            md.append(f"* **P{z.priorite} – {pkr(z.pk_min, z.pk_max)}** ({z.verdict}) → {z.destinataire} : {ACTIONS.get(z.verdict, 'Surveillance.')}")
    raie = K["raie"]
    md += [f"* **Matériel roulant** : résonance vers {num(raie['f_saut'])} Hz traversée vers {num(raie['v_saut'])} km/h (énergie ×{num(raie['saut'])}) : à vérifier avec les données moteur.",
           "* **Surveillance continue** de l'écart z par tronçon ; seuils statistiques pour les chocs ; seuil d'alerte adapté au régime de vitesse.",
           "* **Déploiement** : un agent par capteur, un coordinateur à bord, alerte voie sur confirmation des deux bogies ; "
           + ("recaler le jumeau par un facteur par capteur sur la première heure de chaque nouvelle rame." if multi else "valider sur plusieurs nuits et rames.")]
    if multi and b2 and len(nr_r2) == 3:
        md += [f"* **Bogie B2 de la rame {CF[-1]['train']}** : ×{num(b2.get('B2-TM1', np.nan), 1)} (TM1) et ×{num(b2.get('B2-TM2', np.nan), 1)} (TM2) par rapport à l'autre rame, "
               f"même endroit, même vitesse : contrôler la fixation des boîtiers puis l'état mécanique. Transfert du jumeau entre rames : R² {num(nr_r2[0], 2)} brut, "
               f"{num(nr_r2[1], 2)} avec un facteur par capteur, plafond {num(nr_r2[2], 2)}."]
    md += [""]
    md += extra_sections_md(D.get("out_dir", "outputs"))
    open(path, "w", encoding="utf-8").write("\n".join(md).replace("\u2060", ""))


def extra_sections_md(out_dir):
    """Sections ajoutees pour la grille d'evaluation : performance, alternatives, impacts, suite du projet."""
    md = []
    pp, pa = os.path.join(out_dir, "performance_detection.csv"), os.path.join(out_dir, "alternatives_modeles.csv")
    if os.path.exists(pp):
        P_ = pd.read_csv(pp, index_col=0)
        md += ["## 7. Performance de la détection", "",
               "Sans vérité terrain, la pseudo-vérité est la statistique : une fenêtre est positive si elle contient un choc, négative si elle est normale "
               "(loin de toute zone de choc). On mesure si l'alerte du jumeau les sépare : c'est un contrôle de cohérence, pas une preuve.", "",
               "| seuil | précision | rappel | F1 | fausses alertes | exactitude équilibrée |", "|---|---|---|---|---|---|"]
        md += [f"| {i} | {num(r['précision'], 2)} | {pct(r['rappel'], 1)} | {num(r['F1'], 2)} | {pct(r['taux de fausses alertes'], 1)} | {num(r['exactitude équilibrée'], 2)} |"
               for i, r in P_.iterrows()]
        md += ["", "La précision par fenêtre reste basse parce que les chocs sont rares ; c'est pourquoi aucune décision n'est prise sur une fenêtre seule "
               "(confirmation par les 2 bogies et répétition sur plusieurs passages).", ""]
    if os.path.exists(pa):
        A_ = pd.read_csv(pa, index_col=0)
        md += ["## 8. Impacts environnementaux et sociaux", "",
               "**Alternatives comparées (précision contre coût)**", "",
               "| modèle | R² validation spatiale | apprentissage | taille |", "|---|---|---|---|"]
        md += [f"| {model_label(i)}{' (retenu)' if r['retenu'] else ''} | {num(r['R² validation spatiale'], 2)} | {num(r['apprentissage (s)'], 1)} s | {num(r['taille (ko)'])} ko |"
               for i, r in A_.iterrows()]
        md += ["",
               "* **Multicritère, cycle de vie** : le calcul est mesuré (CodeCarbon) et négligeable ; l'impact dominant en production est la fabrication des capteurs "
               "et calculateurs (ressources abiotiques, eau), d'où le choix d'un modèle léger sur les boîtiers existants. Seules les alertes sortent du train.",
               "* **Effets rebonds** : plus d'alertes, donc plus d'interventions (déplacements, fermetures de voie) ; tentation d'équiper toute la flotte. "
               "Garde-fous : fausses alertes calibrées, confirmation par les 2 bogies, priorités 1 et 2, peu de rames instrumentées.",
               "* **Impacts sociaux** : sécurité et confort des voyageurs, bruit pour les riverains, travail des équipes réorienté vers des interventions ciblées ; "
               "chaque décision est expliquée, la décision d'intervenir reste humaine.",
               "* L'arbre de conséquences est dans le notebook (section 12, figure `outputs/figures/16_arbre_consequences.png`).", "",
               "## 9. Après le Data Challenge", "",
               "1. **Vérité terrain** : inspecter les sites « Inspecter » du top 10 et noter ce qui est trouvé, pour mesurer la précision réelle et régler les seuils.",
               "2. **Pilote** de quelques semaines sur 1 ou 2 rames : agents à bord, alertes vers le poste de maintenance, suivi des fausses alertes.",
               "3. **Maintien** : recalibration par capteur sur la première heure de chaque nouvelle rame ; suivi hebdomadaire de la distribution de z sur les tronçons sains (dérive) ; "
               "réentraînement après travaux ou changement de saison (quelques secondes) ; modèle versionné dans `modeles/` ; pages et note régénérées automatiquement.", ""]
    return md   # pas de gluons invisibles en texte brut

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(*(sys.argv[1:3])))
