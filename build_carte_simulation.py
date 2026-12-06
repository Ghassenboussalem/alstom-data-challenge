"""Page separee : la carte detaillee avec un « mode simulation » qui rejoue les essais, et la note de synthese.

    python build_carte_simulation.py [outputs] [outputs/carte_et_simulation.html]

On reutilise build_dashboard.build() pour produire les memes donnees que le tableau de bord, puis :
  * l'onglet 1 est la carte detaillee ; un bouton « Mode simulation » remplace la carte par le rejeu
    des essais (rame, kilometrage, accelerometres, vitesse, vue 2D / 3D, pouls de la voie, decisions) ;
  * le rejeu est presente comme une simulation (pas du direct), a x10 par defaut ;
  * ce qui est deja sur la carte (top 10, zones, fiches IA) n'est pas repete dans la simulation ;
  * l'explicabilite est mise en avant : chaque decision du coordinateur est expliquee (regle verifiee avec
    les chiffres de la zone), chaque indicateur a sa definition ;
  * l'onglet 2 est la note de synthese.
"""
import json
import os
import sys

import build_dashboard as bd

HERE = os.path.dirname(os.path.abspath(__file__))


def _rep(s: str, a: str, b: str, n: int = 1) -> str:
    c = s.count(a)
    if c != n:
        raise SystemExit(f"motif trouve {c} fois au lieu de {n} : {a[:80]!r}")
    return s.replace(a, b)


# ----------------------------------------------------------------------------- carte : bouton d'entree
CARTE_SIM_BTN = """<style>
#simgo{display:flex;align-items:center;gap:12px;margin:10px 14px 4px;padding:11px 14px;border-radius:12px;border:1px solid rgba(255,193,69,.45);
  background:linear-gradient(135deg,rgba(255,193,69,.16),rgba(255,140,66,.10));color:var(--text);cursor:pointer;text-align:left;font:inherit;width:calc(100% - 28px)}
#simgo:hover{border-color:#ffc145;background:linear-gradient(135deg,rgba(255,193,69,.26),rgba(255,140,66,.16))}
#simgo .pl{width:34px;height:34px;flex:none;border-radius:50%;background:#ffc145;color:#1a1a1a;display:grid;place-items:center;font-size:15px;font-weight:700}
#simgo b{display:block;font-size:13.5px}#simgo small{display:block;font-size:11.5px;color:var(--muted);margin-top:2px;line-height:1.35}
</style><script>(function(){ if (window.parent === window) return;
const b = document.createElement('button'); b.id = 'simgo'; b.type = 'button';
b.innerHTML = '<span class="pl">▶</span><span><b>Entrer en mode simulation</b><small>Rejouer les essais : la rame, le kilométrage, les accéléromètres, la vue 2D / 3D et chaque décision des agents, expliquée.</small></span>';
b.onclick = () => parent.postMessage({metroSim: true}, '*');
const br = document.getElementById('brand'); if (br) br.after(b);
addEventListener('keydown', e => { if (e.target.closest && e.target.closest('input,textarea')) return; const k = e.key.toLowerCase();
  if (k === 's') parent.postMessage({metroSim: true}, '*'); if (k === 'n') parent.postMessage({metroView: 'note'}, '*');
  if (k === 'm') parent.postMessage({metroKey: 'metier'}, '*'); if (k === 'i') parent.postMessage({metroKey: 'ia'}, '*'); });
})();</script>"""


# ----------------------------------------------------------------------------- simulation : styles ajoutes
SIM_CSS = """<style>
/* deja visible sur la carte : pas repete dans la simulation */
#top10card,#briefM,#briefI,#tbl,.suite{display:none!important}
#simQuit{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--border);background:var(--surface2);color:var(--ink);border-radius:999px;
  padding:7px 13px 7px 10px;font:inherit;font-size:12.5px;font-weight:650;cursor:pointer;white-space:nowrap}
#simQuit:hover{border-color:var(--ink2)}
.simtag{display:inline-block;margin-left:8px;padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;letter-spacing:.04em;background:#ffc145;color:#1a1a1a;vertical-align:middle}
/* explications */
.kx{display:none;font-size:10.5px;line-height:1.35;color:var(--ink2);margin-top:4px}
:root.xon .kx{display:block}
.xhint{font-size:11px;line-height:1.4;color:var(--ink2);margin:-2px 0 8px}
:root:not(.xon) .xhint{display:none}
#xCard{border:1px solid var(--border);border-radius:10px;padding:9px 10px;background:var(--surface2)}
#xCard h3{margin:8px 0 4px;font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--ink2)}
#xCard .xh{display:flex;gap:8px;align-items:center;margin-bottom:6px}
#xCard .xh b{font-size:12.5px}
#xCard .xs{font-size:11.5px;line-height:1.45}
#xCard .xr{display:grid;grid-template-columns:16px 1fr;gap:6px;font-size:11.5px;line-height:1.35;padding:2px 0}
#xCard .xr i{font-style:normal;width:16px;height:16px;border-radius:50%;display:grid;place-items:center;font-size:10px;background:var(--border);color:var(--ink2)}
#xCard .xr i.ok{background:#1e9e5a;color:#fff}
#xCard .xm{font-family:ui-monospace,Consolas,monospace;font-size:10.5px;color:var(--ink2);margin-top:6px;word-break:break-word}
#xCard .xbar{display:flex;gap:6px;margin-top:8px}
#xCard .xbar button{border:1px solid var(--border);background:var(--surface);color:var(--ink);border-radius:7px;padding:4px 8px;font:inherit;font-size:11px;cursor:pointer}
#feed li{cursor:pointer}#feed li.sel{outline:2px solid #ffc145;outline-offset:-1px}
</style>"""

SIM_QUIT = ('<button type="button" id="simQuit" title="Quitter la simulation et revenir à la carte (touche Échap)">'
            '<span aria-hidden="true">←</span>Retour à la carte</button>\n  <div class="brand">')

# ----------------------------------------------------------------------------- simulation : explications
# insere dans l'IIFE du tableau de bord (acces a st, DECS, EVENTS, ZONES, h, E, ...)
SIM_JS = r"""
/* =================================================================== mode simulation : explicabilite */
const ZEV = /*__ZEV__*/{};
const XRULE = {
  'Défaut de voie habituel': 'ressenti par les 2 bogies sur au moins 2 passages, et alerte sur au moins la moitié des passages',
  'Défaut de voie ponctuel': 'ressenti au moins une fois par les 2 bogies, mais pas assez souvent pour être « habituel »',
  'Récurrent, vu par un seul bogie': 'alertes répétées sur les 2 moteurs d’un même bogie, jamais sur les deux bogies',
  'Récurrent, un seul capteur': 'alertes répétées, toujours du même capteur : le problème suit le capteur, pas l’endroit',
  'Alertes répétées, jamais simultanées': 'plusieurs alertes, mais jamais deux capteurs en même temps',
  'Isolé, non confirmé': 'une seule alerte, jamais confirmée',
};
const XSAY = {
  'Défaut de voie habituel': 'Un défaut de la voie, qui revient presque à chaque passage : à transmettre à la maintenance voie.',
  'Défaut de voie ponctuel': 'Un vrai défaut de voie (les deux bogies l’ont senti), mais pas encore à chaque passage.',
  'Récurrent, vu par un seul bogie': 'Ça revient, mais un seul bogie le sent : la voie n’est pas prouvée, à confirmer.',
  'Récurrent, un seul capteur': 'Un seul capteur alerte, toujours le même : c’est probablement le capteur ou le moteur.',
  'Alertes répétées, jamais simultanées': 'Plusieurs capteurs ont alerté, mais jamais ensemble : rien ne confirme un défaut.',
  'Isolé, non confirmé': 'Une alerte isolée, jamais revue : on garde un œil dessus.',
};
const sensList = s => Array.isArray(s) ? s : String(s || '').split(/[\s+,]+/).filter(Boolean);
let xSel = null, xKey = '';
function xPick() {
  const n = upper(DEC_T, st.t);
  if (xSel != null && xSel < n) return xSel;
  xSel = null;
  for (let i = n - 1; i >= 0 && i >= n - 60; i--) if (vPrio(DECS[i].verdict) <= 2) return i;   // la derniere decision importante
  return n ? n - 1 : -1;
}
function xRender() {
  const i = xPick(), t = st.t, key = `${i}|${Math.floor(t / 4)}|${xSel != null}`;
  if (key === xKey) return; xKey = key;
  const box = E('xBody'); box.textContent = '';
  $$('#feed li').forEach((li, j) => li.classList.toggle('sel', upper(DEC_T, t) - 1 - j === i));
  if (i < 0) { box.append(h('p', {class: 'empty', text: 'Lancez la simulation : à chaque décision du coordinateur, on explique ici pourquoi il l’a prise, avec les chiffres de la zone.'})); return; }
  const d = DECS[i], z = ZONES.find(q => q.zone === d.zone) || {}, zv = ZEV[d.zone] || {}, p = vPrio(d.verdict);
  const ev = EVENTS.filter(e => e.zone === d.zone && e.t <= t);
  const n2b = ev.filter(e => e.cls === '2 bogies (voie)').length, n1b = ev.filter(e => e.cls === '2 moteurs du même bogie').length,
    nIso = ev.filter(e => e.cls === 'Capteur isolé').length, nChoc = ev.filter(e => /choc/.test(e.kinds || '')).length;
  const sens = [...new Set(ev.flatMap(e => sensList(e.sensors)))].sort();
  const chk = (ok, txt) => h('div', {class: 'xr'}, h('i', {class: ok ? 'ok' : null, text: ok ? '✓' : '✗'}), h('span', {html: txt}));
  box.append(
    h('div', {class: 'xh', 'data-tone': vTone(d.verdict)}, h('span', {class: 'pbadge', text: 'P' + p}),
      h('div', null, h('b', {text: d.verdict}), h('div', {class: 'num', style: 'font-size:11px;color:var(--ink2)', text: `PK ${F0.format(z.pk0)} – ${F0.format(Math.max(z.pk1, z.pk0 + 20))} m · ${d.heure}`}))),
    h('p', {class: 'xs', text: XSAY[d.verdict] || ''}),
    h('h3', {text: 'Ce que le coordinateur a vu ici, jusqu’à maintenant'}),
    h('p', {class: 'xs', html: `<b>${ev.length}</b> évènement${ev.length > 1 ? 's' : ''} dans cette zone : ` +
      [n2b ? `<b>${n2b}</b> ressenti${n2b > 1 ? 's' : ''} par les 2 bogies` : '', n1b ? `${n1b} par un seul bogie` : '', nIso ? `${nIso} par un capteur seul` : ''].filter(Boolean).join(', ') +
      `${nChoc ? ` ; <b>${nChoc}</b> avec un choc` : ''}. Capteurs en alerte : ${sens.join(', ') || '–'}.`}),
    h('h3', {text: 'La règle, vérifiée avec ces chiffres'}),
    h('p', {class: 'xs', style: 'margin:0 0 3px', text: 'Règle : ' + (XRULE[d.verdict] || '–') + '.'}),
    chk(n2b >= 1, `ressenti par les 2 bogies au moins une fois : <b>${n2b}</b> fois <span style="opacity:.7">(sinon, la voie n’est pas prouvée)</span>`),
    chk(n2b >= 2, `ressenti par les 2 bogies à au moins 2 reprises <span style="opacity:.7">(condition pour « habituel »)</span>`),
    chk(sens.length >= 2, `<b>${sens.length}</b> capteur${sens.length > 1 ? 's' : ''} différent${sens.length > 1 ? 's' : ''} <span style="opacity:.7">(un seul : c’est le capteur qui est suspect)</span>`),
    h('h3', {text: 'Bilan à la fin des essais'}),
    h('p', {class: 'xs', html: `Sur toute la campagne, alerte sur <b>${z.n_al} / ${z.n_pass}</b> passages, dont ${z.n_2b} ressentis par les 2 bogies. ` +
      `Verdict final : <b>${z.verdict || '–'}</b> → ${z.dest || '–'}.` +
      (zv.site ? ` Elle fait partie du <b>site n° ${zv.site}</b> du top 10 (voir la carte).` : ' Elle n’est pas dans le top 10 des sites.')}),
    h('p', {class: 'xs aud-ia', html: `z max ${zv.z != null ? F1.format(zv.z) : '–'} · a_peak max ${zv.apeak != null ? zv.apeak.toFixed(2).replace('.', ',') + ' g' : '–'}` +
      ` · bogie de tête en premier ${zv.lag_ok || 0} fois · ${zv.rank ? (zv.rank === 1 ? '1ʳᵉ' : zv.rank + 'ᵉ') + ' zone sur ' + zv.n_zones : ''}`}),
    h('p', {class: 'xm aud-ia', text: d.msg}),
    h('div', {class: 'xbar'}, xSel != null ? h('button', {type: 'button', text: 'Suivre la dernière décision', onclick: () => { xSel = null; xKey = ''; xRender(); }}) : null));
}
(function simInit() {
  // carte d'explication, juste avant le fil des decisions
  const feedSec = E('feed').closest('section');
  feedSec.before(h('section', null, h('h2', {class: 'ph', text: 'Pourquoi cette décision ?'}), h('div', {id: 'xCard'}, h('div', {id: 'xBody'}))));
  E('feed').addEventListener('click', e => { const li = e.target.closest('li'); if (!li) return;
    const j = [...E('feed').children].indexOf(li); xSel = upper(DEC_T, st.t) - 1 - j; xKey = ''; xRender(); });
  // definition de chaque indicateur
  const KX = {
    tDist: 'Distance réellement parcourue par la rame pendant les essais, rejouée au fil de la simulation.',
    tAl: 'Chaque capteur alerte seul : choc mesuré, ou vibration plus forte que ce que le jumeau attend pour la vitesse (z ≥ 2,5).',
    tEv: 'Le coordinateur regroupe les alertes d’un même passage, au même endroit (à 20 m près), en un seul évènement.',
    tSh: 'Fenêtres de 20 m où le pic est à la fois fort (au-dessus du seuil) et impulsif (facteur de crête ≥ 4).',
    tP1: 'Zone courte où les 2 bogies ont senti le défaut sur au moins 2 passages, avec une alerte sur au moins la moitié des passages.',
  };
  for (const [id, txt] of Object.entries(KX)) { const el = E(id); if (el) el.append(h('small', {class: 'kx', text: txt})); }
  const sh = E('sensors').closest('section').querySelector('h2');
  sh.after(h('p', {class: 'xhint aud-metier', text: 'Une ligne par accéléromètre. La barre montre la vibration mesurée maintenant (0 à 0,40 g) ; le texte dit si elle est normale pour la vitesse.'}),
           h('p', {class: 'xhint aud-ia', text: 'Barre : Vrms mesuré · trait : Vrms attendu par le jumeau à cette vitesse · z : écart standardisé (z ≥ 2 = anormal).'}));
  const nz = E('nextZone').closest('section').querySelector('h2');
  nz.after(h('p', {class: 'xhint', text: 'Zones de priorité 1 ou 2 déjà confirmées par les agents, devant la rame : ce qu’une équipe à bord surveillerait.'}));
  const strip = document.querySelector('.strip-info');
  if (strip) strip.title = 'Kilométrage : position de la rame sur la ligne, avec les arrêts et les zones connues.';
  // interrupteur « Expliquer », actif par defaut
  document.documentElement.classList.add('xon');
  const opts = document.querySelector('.opts');
  const sw = h('label', {class: 'sw'}, h('input', {type: 'checkbox', checked: true, onchange: e => document.documentElement.classList.toggle('xon', e.target.checked)}),
    h('span', {class: 'sw-t', 'aria-hidden': 'true'}), h('span', {class: 'sw-l', text: 'Expliquer chaque indicateur'}));
  if (opts) opts.prepend(sw);
  E('simQuit').addEventListener('click', () => { setPlaying(false); parent.postMessage({metroSim: false}, '*'); });
  addEventListener('keydown', e => { if (e.key === 'Escape') { setPlaying(false); parent.postMessage({metroSim: false}, '*'); }
    const k = (e.key || '').toLowerCase(); if (e.target.closest && e.target.closest('input,textarea')) return;
    if (k === 'm') parent.postMessage({metroKey: 'metier'}, '*'); if (k === 'i') parent.postMessage({metroKey: 'ia'}, '*'); if (k === 'n') parent.postMessage({metroView: 'note'}, '*'); });
  addEventListener('message', e => { if (e.data && e.data.metroSimPause) setPlaying(false); });
  setInterval(xRender, 400); xRender();
})();
"""


# ----------------------------------------------------------------------------- page mere : 2 onglets + mode
SHELL2 = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#0b0b0b;--bar:#191919;--line:rgba(255,255,255,.10);--ink:#efefef;--ink2:#a3a3a3;--acc:#338ced;--sim:#ffc145}
html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
body{display:flex;flex-direction:column}
.bar{display:flex;align-items:center;gap:14px;padding:6px 14px;background:var(--bar);border-bottom:1px solid var(--line);flex:none}
.bar b{font-size:13px;font-weight:650;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tabs,.aud .seg{display:inline-flex;gap:2px;padding:3px;border-radius:999px;background:#141414;border:1px solid var(--line)}
.tabs button,.aud button{font-family:inherit;font-size:12.5px;font-weight:600;line-height:1;color:var(--ink2);background:none;border:0;cursor:pointer;padding:7px 13px;border-radius:999px;white-space:nowrap}
.tabs button:hover,.aud button:hover{color:var(--ink)}
.tabs button[aria-selected=true]{background:var(--acc);color:#fff}
#simBtn{font-family:inherit;font-size:12.5px;font-weight:650;line-height:1;cursor:pointer;padding:8px 14px;border-radius:999px;white-space:nowrap;
  border:1px solid rgba(255,193,69,.55);background:rgba(255,193,69,.12);color:var(--sim)}
#simBtn:hover{background:rgba(255,193,69,.22)}
#simBtn[aria-pressed=true]{background:var(--sim);color:#1a1a1a;border-color:var(--sim)}
#simBtn[hidden]{display:none}
.sp{flex:1}
.aud{display:inline-flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2)}
.aud button[aria-checked=true]{background:#efefef;color:#111}
.hint{font-size:11.5px;color:var(--ink2);white-space:nowrap}
main{flex:1;position:relative;min-height:0}
iframe{position:absolute;inset:0;width:100%;height:100%;border:0;background:var(--bg);visibility:hidden;opacity:0;transition:opacity .28s ease}
iframe.on{visibility:visible;opacity:1}
@media (max-width:1180px){.hint{display:none}}
@media (max-width:760px){.bar b{display:none}}
</style></head><body>
<div class="bar">
 <b>Métro de Pau · vibrations des moteurs</b>
 <nav class="tabs" role="tablist" aria-label="Vues">
  <button role="tab" data-v="carte" aria-selected="true" aria-keyshortcuts="C">Carte et simulation</button>
  __NOTETAB__
 </nav>
 <button type="button" id="simBtn" aria-pressed="false" aria-keyshortcuts="S" title="Rejouer les essais sur la ligne (touche S, Échap pour revenir)">▶ Mode simulation</button>
 <span class="sp"></span><span class="hint" id="hint"></span>
 <div class="aud"><span>Je suis</span><div class="seg" role="radiogroup" aria-label="Public">
  <button role="radio" data-a="metier" aria-checked="true" aria-keyshortcuts="M">Expert métier</button>
  <button role="radio" data-a="ia" aria-checked="false" aria-keyshortcuts="I">Expert IA</button></div></div>
</div>
<main><iframe id="f-carte" class="on" title="Carte détaillée"></iframe><iframe id="f-sim" title="Simulation des essais"></iframe><iframe id="f-note" title="Note de synthèse"></iframe></main>
<script>
const PAGES = {carte: __CARTE__, sim: __SIM__};
const NOTE = __NOTE__; if (NOTE) PAGES.note = NOTE;
const loaded = {};
const HINT = {metier: 'Vue métier : où intervenir et pourquoi · touches M et I', ia: 'Vue IA : le jumeau, les règles des agents, les écarts · touches M et I'};
let AUD = 'metier', VIEW = 'carte', SIM = false;
try { AUD = localStorage.getItem('metroAud') || 'metier'; } catch (e) {}
const F = k => document.getElementById('f-' + k);
function sendAud(f){ try { f.contentWindow.postMessage({metroAud: AUD}, '*'); } catch (e) {} }
function setAud(a){
  AUD = a === 'ia' ? 'ia' : 'metier';
  try { localStorage.setItem('metroAud', AUD); } catch (e) {}
  document.querySelectorAll('[data-a]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.a === AUD)));
  document.getElementById('hint').textContent = SIM ? 'Simulation : rejeu des mesures des essais, pas du temps réel · Échap pour revenir à la carte' : HINT[AUD];
  document.querySelectorAll('iframe').forEach(sendAud);
}
function load(k){ const f = F(k); if (!loaded[k]){ f.onload = () => sendAud(f); f.srcdoc = PAGES[k]; loaded[k] = true; } return f; }
function render(){
  const cur = VIEW === 'note' ? 'note' : (SIM ? 'sim' : 'carte');
  for (const k of Object.keys(PAGES)) { if (k === cur) load(k); F(k).classList.toggle('on', k === cur); }
  document.querySelectorAll('[data-v]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.v === VIEW)));
  const sb = document.getElementById('simBtn'); sb.hidden = VIEW === 'note';
  sb.setAttribute('aria-pressed', String(SIM)); sb.textContent = SIM ? '■ Quitter la simulation' : '▶ Mode simulation';
  const h = VIEW === 'note' ? 'note' : (SIM ? 'simulation' : 'carte');
  if (location.hash.slice(1) !== h) history.replaceState(null, '', '#' + h);
  setAud(AUD); F(cur).focus();
}
function show(v){ VIEW = v === 'note' && PAGES.note ? 'note' : 'carte'; if (VIEW === 'note' && SIM) pauseSim(); render(); }
function pauseSim(){ try { F('sim').contentWindow.postMessage({metroSimPause: true}, '*'); } catch (e) {} }
function setSim(on){ SIM = !!on; VIEW = 'carte'; if (!SIM) pauseSim(); render(); }
document.querySelectorAll('[data-v]').forEach(b => b.onclick = () => show(b.dataset.v));
document.querySelectorAll('[data-a]').forEach(b => b.onclick = () => setAud(b.dataset.a));
document.getElementById('simBtn').onclick = () => setSim(!SIM);
addEventListener('keydown', e => { if (e.target.closest && e.target.closest('input,textarea')) return; const k = e.key.toLowerCase();
  if (k === 'c') show('carte'); if (k === 's') setSim(!SIM); if (e.key === 'Escape' && SIM) setSim(false); if (NOTE && k === 'n') show('note');
  if (k === 'm') setAud('metier'); if (k === 'i') setAud('ia'); });
addEventListener('message', e => { const d = e.data || {};
  if ('metroSim' in d) setSim(d.metroSim);
  if (d.metroView) { if (d.metroView === 'direct') setSim(true); else show(d.metroView); }
  if (d.metroKey) setAud(d.metroKey); });
const h0 = location.hash.slice(1);
if (h0 === 'note') show('note'); else if (h0 === 'simulation') setSim(true); else render();
</script>
</body></html>
"""


def build(out_dir: str = "outputs", out_html: str = None) -> str:
    out_html = out_html or os.path.join(out_dir, "carte_et_simulation.html")
    cap = {}
    orig_map, orig_shell = bd._map_page, bd._shell

    def map_page(M):
        cap["M"] = M
        return orig_map(M)

    bd._map_page = map_page
    bd._shell = lambda pages, title: (cap.update(pages=pages), "")[1]
    tmp = out_html + ".tmp"
    try:
        bd.build(out_dir, tmp)
    finally:
        bd._map_page, bd._shell = orig_map, orig_shell
        if os.path.exists(tmp):
            os.remove(tmp)
    pages, M = cap["pages"], cap["M"]

    # --- carte : bouton d'entree dans la simulation
    carte = _rep(pages["carte"], "</body>", CARTE_SIM_BTN + "</body>")

    # --- simulation : le tableau de bord, presente comme une simulation, a x10, sans doublons, explique
    s = pages["direct"]
    s = _rep(s, '<p id="sub">Rejeu des essais</p>', '<p id="sub">Simulation des essais <span class="simtag">SIMULATION</span></p>')
    s = _rep(s, '<h2 class="ph">En direct <span class="live">', '<h2 class="ph">Simulation <span class="live">')
    s = _rep(s, "'rejeu en cours'", "'simulation en cours'")
    s = _rep(s, '<h2>Rejouer les essais</h2>', '<h2>Mode simulation</h2>')
    s = _rep(s, '<li>La rame avance à sa position mesurée ; la voie se colore tronçon par tronçon.</li>',
             '<li>Ce n’est pas du temps réel : on rejoue les mesures des essais, à l’heure où elles ont été prises.</li>'
             '<li>La rame avance à sa position mesurée ; la voie se colore tronçon par tronçon.</li>'
             '<li>À droite, chaque décision des agents est expliquée : ce qu’ils ont vu, la règle appliquée, le verdict.</li>')
    s = _rep(s, 'Lancer le rejeu</button>', 'Lancer la simulation</button>')
    s = _rep(s, "'Lancer le rejeu'", "'Lancer la simulation'")
    s = _rep(s, 'aria-label="Lancer le rejeu"', 'aria-label="Lancer la simulation"')
    s = _rep(s, 'cumul en direct', 'cumul de la simulation')
    s = _rep(s, "for (const v of [1, 5, 15, 30, 60])", "for (const v of [1, 5, 10, 30, 60])")
    s = _rep(s, "speed: 15, eff: 15", "speed: 10, eff: 10")
    s = _rep(s, "Environ 5 minutes à ×15.", "Environ 7 à 8 minutes à ×10.")
    s = _rep(s, "</head>", SIM_CSS + "</head>")
    s = _rep(s, '<div class="brand">', SIM_QUIT)
    zev = {z["zone"]: z.get("ev", {}) for z in M.get("zones", [])}
    js = SIM_JS.replace("/*__ZEV__*/{}", json.dumps(zev, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    s = _rep(s, "requestAnimationFrame(frame);\n})();", js + "\nrequestAnimationFrame(frame);\n})();")

    # --- note de synthese, comme dans la page principale
    note_p = os.path.join(HERE, "NOTE_DE_SYNTHESE.html")
    note = open(note_p, encoding="utf-8").read() if os.path.exists(note_p) else None
    if note:
        note = note.replace("</body>", bd.NOTE_EMBED + "</body>", 1)

    BS = chr(92)
    js_ = lambda h: json.dumps(h, ensure_ascii=False).replace("</", "<" + BS + "/").replace("<!--", "<" + BS + "u0021--")
    html = (SHELL2.replace("__TITLE__", "Métro de Pau · carte, simulation et note")
            .replace("__CARTE__", js_(carte)).replace("__SIM__", js_(s)).replace("__NOTE__", js_(note))
            .replace("__NOTETAB__", '<button role="tab" data-v="note" aria-selected="false" aria-keyshortcuts="N">Note de synthèse</button>' if note else ""))
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    return out_html


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(*(sys.argv[1:3])))
