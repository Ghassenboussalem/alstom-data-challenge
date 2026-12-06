// Presentation 10 min, sujet Alstom. Chiffres lus dans deck_data.json (python presentation/deck_data.py).
//   NODE_PATH=<dossier node_modules> node presentation/build_deck.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const HERE = __dirname;
const D = JSON.parse(fs.readFileSync(path.join(HERE, "deck_data.json"), "utf8"));
const OUT = process.env.DECK_OUT || path.join(HERE, "Presentation_Alstom_Vibrations.pptx");
const APPLY_THEME = process.env.APPLY_THEME_JS;

const THEME = {
  name: "Voie et vibrations",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1C2128", lt1: "FFFFFF", dk2: "3A4450", lt2: "EEF1F4",
    accent1: "D9443A", accent2: "F0A53A", accent3: "2F7FB8", accent4: "7357D8", accent5: "1E9E5A", accent6: "8A94A3",
    hlink: "2F7FB8", folHlink: "7357D8",
  },
};
const HEX = THEME.colors;

// ---------------------------------------------------------------- utilitaires
const fr = (x, d = 0) => Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/ /g, " ");
const pct = (x, d = 0) => fr(100 * x, d) + " %";
async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";              // 10 x 5,625 pouces
  pres.title = "Où la voie secoue-t-elle les moteurs du métro de Pau ?";
  pres.subject = "Data Challenge IA PAU 2026, sujet Alstom";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  // ------------------------------------------------------------ dispositions
  pres.defineSlideMaster({
    title: "TITRE_SOMBRE", background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.05, w: 8.8, h: 1.5, fontSize: 38, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0, fontFace: THEME.headFontFace }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.65, w: 8.8, h: 0.5, fontSize: 16, color: C.accent2, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENU", background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.28, w: 9.0, h: 0.7, fontSize: 28, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0, fontFace: THEME.headFontFace }, text: "" } },
    ],
    slideNumber: { x: 9.2, y: 5.25, w: 0.5, h: 0.25, fontSize: 10, color: "8A94A3", align: "right" },
  });
  pres.defineSlideMaster({
    title: "FIN_SOMBRE", background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.28, w: 9.0, h: 0.7, fontSize: 28, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0, fontFace: THEME.headFontFace }, text: "" } },
    ],
    slideNumber: { x: 9.2, y: 5.25, w: 0.5, h: 0.25, fontSize: 10, color: "8A94A3", align: "right" },
  });

  const I = {
    train: await icon(fa.FaTrain, HEX.lt1), target: await icon(fa.FaBullseye, HEX.lt1), users: await icon(fa.FaUsers, HEX.lt1),
    road: await icon(fa.FaRoad, HEX.lt1), cogs: await icon(fa.FaCogs, HEX.lt1), gauge: await icon(fa.FaTachometerAlt, HEX.lt1),
    eye: await icon(fa.FaEye, HEX.lt1), tools: await icon(fa.FaTools, HEX.lt1), user: await icon(fa.FaUserTie, HEX.lt1),
    robot: await icon(fa.FaRobot, HEX.lt1), check: await icon(fa.FaCheckDouble, HEX.lt1), wave: await icon(fa.FaWaveSquare, HEX.lt1),
    stream: await icon(fa.FaStream, HEX.lt1), map: await icon(fa.FaMapMarkedAlt, HEX.lt1), ok: await icon(fa.FaCheck, HEX.lt1),
  };
  const dot = (s, img, x, y, color, d = 0.5, name = "icone") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color, width: 0 }, objectName: name + " fond" });
    s.addImage({ data: img, x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52, objectName: name });
  };
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top" }, o));
  const card = (s, x, y, w, h, fill = C.background2, name = "carte") =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: name });

  const PARTS = ["Le problème", "Les causes", "La méthode", "Agir"];
  const track = (s, k) => PARTS.forEach((p, i) => {   // repere de progression en haut de chaque diapo
    const x = 0.5 + i * 1.6, on = i === k, col = on ? HEX.accent1 : "C3CAD3";
    txt(s, `${i + 1}  ${p}`, { x, y: 0.08, w: 1.5, h: 0.2, fontSize: 9, bold: on, color: on ? C.accent1 : "98A1AD", objectName: "plan " + (i + 1) });
    s.addShape(pres.shapes.RECTANGLE, { x, y: 0.3, w: 1.45, h: on ? 0.04 : 0.02, fill: { color: col }, line: { color: col, width: 0 }, objectName: "repère " + (i + 1) });
  });
  const inspect = D.sites.filter(t => t.decision === "Inspecter");
  const watch = D.sites.filter(t => t.decision !== "Inspecter");
  const pk = (a, b) => `PK ${fr(a)}–${fr(b)}`;

  // ============================================================ 1. titre
  pres.addSection({ title: "Ouverture" });
  let s = pres.addSlide({ masterName: "TITRE_SOMBRE", sectionTitle: "Ouverture" });
  s.addText("Où la voie secoue-t-elle les moteurs du métro de Pau ?", { placeholder: "title" });
  s.addText("Data Challenge IA PAU 2026 · sujet Alstom · surveillance vibratoire", { placeholder: "body" });
  const stats1 = [[`${fr(D.longueur_km, 1)} km`, `de ligne, ${fr(D.n_troncons)} tronçons de 20 m`],
                  [`${D.n_passages} passages`, `2 rames, 2 journées d’essais`],
                  [`${fr(D.n_echantillons / 1e6)} M`, `mesures à 200 Hz, ${D.n_capteurs} capteurs moteur`]];
  stats1.forEach(([v, l], i) => {
    const x = 0.6 + i * 3.0;
    txt(s, v, { x, y: 3.75, w: 2.8, h: 0.6, fontSize: 30, bold: true, color: C.background1, fontFace: THEME.headFontFace, objectName: "chiffre " + (i + 1) });
    txt(s, l, { x, y: 4.35, w: 2.7, h: 0.5, fontSize: 13, color: "B8C0CC", objectName: "légende chiffre " + (i + 1) });
  });
  s.addNotes("Accroche (15 s). Deux rames instrumentées ont parcouru la ligne. Question du client : où envoyer la maintenance, et sur quelles preuves ? "
    + "Nous présentons le problème, ses causes, comment nous les avons trouvées, puis quoi faire.");

  // ============================================================ 2. plan
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Ouverture" });
  s.addText("Le plan : quatre questions", { placeholder: "title" });
  const QS = ['Où la voie secoue-t-elle les moteurs, et quels sont les 10 endroits à traiter ?', 'Est-ce la voie, le matériel ou la conduite ?', 'Comment l’avons-nous trouvé, et pourquoi y croire ?', 'Qui fait quoi, et comment surveiller demain ?'];
  const RG = [[3, 5], [6, 7], [8, 12], [13, 15]];
  const PCOL = [C.accent1, C.accent4, C.accent3, C.accent5];
  PARTS.forEach((p, i) => {
    const y = 1.2 + i * 0.98;
    card(s, 0.5, y, 9.0, 0.82, i % 2 ? "FFFFFF" : C.background2, "partie " + (i + 1));
    s.addShape(pres.shapes.OVAL, { x: 0.7, y: y + 0.14, w: 0.54, h: 0.54, fill: { color: PCOL[i] }, line: { color: PCOL[i], width: 0 }, objectName: "numéro partie " + (i + 1) });
    txt(s, String(i + 1), { x: 0.7, y: y + 0.14, w: 0.54, h: 0.54, fontSize: 20, bold: true, color: C.background1, align: "center", valign: "middle", objectName: "chiffre partie " + (i + 1) });
    txt(s, p, { x: 1.5, y, w: 2.2, h: 0.82, fontSize: 18, bold: true, fontFace: THEME.headFontFace, valign: "middle", objectName: "titre partie " + (i + 1) });
    txt(s, QS[i], { x: 3.7, y, w: 4.6, h: 0.82, fontSize: 14, color: C.text2, valign: "middle", objectName: "question partie " + (i + 1) });
    txt(s, `diapos ${RG[i][0]}–${RG[i][1]}`, { x: 8.3, y, w: 1.05, h: 0.82, fontSize: 11, color: "8A94A3", align: "right", valign: "middle", objectName: "diapos partie " + (i + 1) });
  });
  s.addNotes("Le plan, dans l’ordre demandé : d’abord le problème et le top 10, puis ce qui le cause, puis comment nous l’avons trouvé et pourquoi y croire, enfin qui fait quoi. "
    + "Le repère en haut de chaque diapo indique où nous en sommes.");

  // ============================================================ 2. besoin
  pres.addSection({ title: "Le problème" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Le problème" });
  track(s, 0);
  s.addText("Le besoin : savoir où envoyer la maintenance", { placeholder: "title" });
  card(s, 0.5, 1.3, 3.7, 3.6, C.text1, "question du client");
  txt(s, "« Où intervenir sur la voie, et pourquoi là ? »", { x: 0.8, y: 1.6, w: 3.1, h: 1.9, fontSize: 24, bold: true, color: C.background1, fontFace: THEME.headFontFace, objectName: "question" });
  txt(s, "Les mesures existent. Les défauts ne sont pas connus à l’avance : à nous de les trouver et de les prouver.",
    { x: 0.8, y: 3.6, w: 3.1, h: 1.1, fontSize: 14, color: "C9D0D9", objectName: "contexte" });
  [[I.train, C.accent3, "Ce que l’on mesure", "Les vibrations des moteurs, 200 fois par seconde, sur deux rames et toute la ligne"],
   [I.target, C.accent1, "Ce que le client attend", "Les 10 endroits à traiter en premier, chacun avec sa preuve et son action"],
   [I.users, C.accent4, "Deux lecteurs", "L’expert mécanique : quoi réparer et où. L’expert IA : pourquoi croire le modèle"]]
    .forEach(([img, col, h, b], i) => {
      const y = 1.35 + i * 1.2;
      dot(s, img, 4.6, y, col, 0.6, "icône besoin " + (i + 1));
      txt(s, h, { x: 5.4, y: y - 0.02, w: 4.1, h: 0.35, fontSize: 16, bold: true, objectName: "titre besoin " + (i + 1) });
      txt(s, b, { x: 5.4, y: y + 0.33, w: 4.1, h: 0.7, fontSize: 14, color: C.text2, objectName: "texte besoin " + (i + 1) });
    });
  s.addNotes("Le client ne connaît pas les défauts : il a des mesures et veut une liste d’interventions défendable. "
    + "Deux publics : pour l’expert mécanique, on parle de sites, de causes et d’actions ; pour l’expert IA, de validation et de preuves. "
    + "La démo propose une vue pour chacun.");

  // ============================================================ 5. profil de la ligne
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Le problème" });
  track(s, 0);
  s.addText("Où les chocs reviennent, le long de la ligne", { placeholder: "title" });
  const X0 = 0.75, XW = 8.75, n = D.profile.length, bw = XW / n, YA = 2.45, HU = 0.85, HD = 0.7, L = n * 100;
  const xpk = p => X0 + (p / L) * XW;
  // bandes des sites
  D.sites.forEach(t => {
    const col = t.decision === "Inspecter" ? HEX.accent1 : HEX.accent6;
    s.addShape(pres.shapes.RECTANGLE, { x: xpk(t.pk0), y: YA - HU - 0.04, w: Math.max(0.03, xpk(t.pk1) - xpk(t.pk0)), h: HU + HD + 0.08,
      fill: { color: col, transparency: 88 }, line: { color: col, width: 0, transparency: 100 }, objectName: `bande site ${t.rang}` });
  });
  // barres : chocs au-dessus, plus fort que prevu au-dessous
  D.profile.forEach(([sh, hi], i) => {
    if (sh > 0) s.addShape(pres.shapes.RECTANGLE, { x: X0 + i * bw, y: YA - HU * sh, w: bw * 0.86, h: HU * sh, fill: { color: "D0021B" }, line: { color: "D0021B", width: 0 }, objectName: `choc ${i}` });
    if (hi > 0) s.addShape(pres.shapes.RECTANGLE, { x: X0 + i * bw, y: YA, w: bw * 0.86, h: HD * hi, fill: { color: "F5A623" }, line: { color: "F5A623", width: 0 }, objectName: `anomalie ${i}` });
  });
  s.addShape(pres.shapes.LINE, { x: X0, y: YA, w: XW, h: 0, line: { color: "5A6472", width: 1 }, objectName: "axe" });
  [["100 %", YA - HU], ["100 %", YA + HD]].forEach(([l, y], k) => {
    s.addShape(pres.shapes.LINE, { x: X0, y, w: XW, h: 0, line: { color: "DDE3EA", width: 0.75, dashType: "dash" }, objectName: "repère " + k });
    txt(s, l, { x: 0.1, y: y - 0.11, w: 0.6, h: 0.22, fontSize: 9, color: "8A94A3", align: "right", objectName: "échelle " + k });
  });
  txt(s, "▲ passages avec un choc", { x: xpk(3050), y: YA - HU - 0.4, w: 2.6, h: 0.25, fontSize: 11, bold: true, color: "D0021B", objectName: "légende chocs" });
  txt(s, "▼ passages plus forts que prévu pour la vitesse", { x: X0, y: YA + HD + 0.04, w: 4.2, h: 0.25, fontSize: 11, bold: true, color: "C67C00", objectName: "légende anomalies" });
  for (let p = 0; p <= 11000; p += 1000) txt(s, `${p / 1000}`, { x: xpk(p) - 0.2, y: YA + HD + 0.3, w: 0.4, h: 0.2, fontSize: 9, color: "8A94A3", align: "center", objectName: `pk ${p}` });
  txt(s, "km", { x: X0 + XW - 0.4, y: YA + HD + 0.3, w: 0.4, h: 0.2, fontSize: 9, color: "8A94A3", align: "right", objectName: "unité pk" });
  // pastilles des sites
  const placed = [];
  D.sites.slice().sort((a, b) => (a.pk0 + a.pk1) - (b.pk0 + b.pk1)).forEach(t => {
    let cx = xpk((t.pk0 + t.pk1) / 2); const d = 0.3;
    while (placed.some(q => Math.abs(q - cx) < d + 0.03)) cx += d + 0.03;
    placed.push(cx);
    const y = YA - HU - 0.42 + 0.0, col = t.decision === "Inspecter" ? HEX.accent1 : HEX.accent6;
    s.addShape(pres.shapes.OVAL, { x: cx - d / 2, y: y - 0.02, w: d, h: d, fill: { color: col }, line: { color: "FFFFFF", width: 1.25 }, objectName: `site ${t.rang}` });
    txt(s, String(t.rang), { x: cx - d / 2, y: y - 0.02, w: d, h: d, fontSize: 11, bold: true, color: C.background1, align: "center", valign: "middle", objectName: `numéro site ${t.rang}` });
  });
  txt(s, [{ text: "Lecture : ", options: { bold: true } }, { text: "une barre haute des deux côtés, au même endroit = choc à chaque passage et niveau anormal pour la vitesse. C’est la voie, pas le train." }],
      { x: 0.5, y: 3.95, w: 5.6, h: 0.75, fontSize: 13, color: C.text1, objectName: "lecture" });
  txt(s, [{ text: String(inspect.length), options: { fontSize: 40, bold: true, color: C.accent1 } },
          { text: "  sites à inspecter", options: { fontSize: 16, color: C.text1 } }], { x: 6.3, y: 3.75, w: 3.2, h: 0.6, valign: "middle", objectName: "à inspecter" });
  txt(s, [{ text: String(watch.length), options: { fontSize: 40, bold: true, color: C.accent6 } },
          { text: "  à surveiller", options: { fontSize: 16, color: C.text1 } }], { x: 6.3, y: 4.35, w: 3.2, h: 0.6, valign: "middle", objectName: "à surveiller" });
  s.addNotes("La ligne déroulée, de l’ouest à l’est. Chaque barre couvre 100 m de voie. En rouge, au-dessus : la part des passages où un choc a été mesuré. "
    + "En orange, en dessous : la part des passages où ça vibre plus que ce que la vitesse explique, d’après le jumeau. "
    + "Un défaut de voie revient à chaque passage au même endroit : barre haute des deux côtés. C’est le cas des sites 1 à 4. "
    + "Les sites gris n’ont qu’une barre orange basse : vibration un peu forte, sans choc, on surveille.");

  // ============================================================ 6. top 10
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Le problème" });
  track(s, 0);
  s.addText("Le top 10, chaque site avec sa preuve", { placeholder: "title" });
  const hdr = ["#", "Où (PK, m)", "Problème", "Preuve", "Décision"].map(h => ({ text: h, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk1 } } }));
  const prob = t => t.probleme.startsWith("Chocs") ? "Chocs répétés" : t.probleme.includes("vitesse") ? "Vibration due à la vitesse" : "Vibration au-dessus de l’attendu";
  const proof = t => t.n_choc ? `chocs à ${t.n_choc}/${t.n_pass} passages, jusqu’à ${fr(t.apeak, 1)} g` : `alerte à ${t.n_al}/${t.n_pass} passages`;
  const rows = D.sites.map(t => {
    const ins = t.decision === "Inspecter";
    return [{ text: String(t.rang), options: { bold: true } }, { text: `${fr(t.pk0)}–${fr(t.pk1)}` }, { text: prob(t) }, { text: proof(t) },
            { text: t.decision, options: { bold: true, color: ins ? HEX.lt1 : HEX.dk1, fill: { color: ins ? HEX.accent1 : "DDE3EA" }, align: "center" } }];
  });
  s.addTable([hdr, ...rows], { x: 0.5, y: 1.15, w: 9.0, colW: [0.45, 1.6, 2.55, 3.1, 1.3], rowH: 0.34, fontSize: 12, fontFace: "Calibri", color: HEX.dk1,
    border: { type: "solid", pt: 0.5, color: "DDE3EA" }, valign: "middle", margin: [0.03, 0.08, 0.03, 0.08], fill: { color: "FFFFFF" }, objectName: "tableau top 10" });
  s.addNotes("Pour l’expert mécanique : un site, un problème, une preuve, une décision. "
    + "Les quatre premiers ont des chocs à presque chaque passage. Les sites « dus à la vitesse » vibrent fort mais normalement pour leur vitesse : "
    + "pas d’intervention voie, ce que la statistique seule n’aurait pas su dire.");

  // ============================================================ 7. causes
  pres.addSection({ title: "Les causes" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Les causes" });
  track(s, 1);
  s.addText("Trois causes, trois destinataires", { placeholder: "title" });
  const hard = D.sites.filter(t => t.n_choc >= 0.7 * t.n_pass);
  const maxg = Math.max(...hard.map(t => t.apeak));
  const causes = [
    [I.road, C.accent1, "La voie", `${hard.length} points durs`, `Chocs à presque chaque passage, jusqu’à ${fr(maxg, 1)} g. Un bogie puis l’autre les frappent au même endroit : défaut localisé (joint, appareil de voie ?)`, "Maintenance voie"],
    [I.cogs, C.accent4, "Le matériel", "Bogie B2, rame 1", `×${fr(D.rame_b2["B2-TM1"], 1)} et ×${fr(D.rame_b2["B2-TM2"], 1)} plus de vibration que la rame 2, sur la même voie à la même vitesse. Le bogie B1 est au même niveau`, "Matériel roulant"],
    [I.gauge, C.accent2, "La conduite", `Résonance vers ${fr(D.raie.v)}–80 km/h`, `Au-delà de ${fr(D.raie.v)} km/h, une vibration du moteur (≈ ${fr(D.raie.f)} Hz) entre en résonance : énergie ×${fr(D.raie.saut)}`, "Exploitation"],
  ];
  causes.forEach(([img, col, cat, h, b, who], i) => {
    const x = 0.5 + i * 3.07;
    card(s, x, 1.25, 2.86, 3.75, C.background2, "cause " + cat);
    dot(s, img, x + 0.25, 1.45, col, 0.62, "icône " + cat);
    txt(s, cat.toUpperCase(), { x: x + 1.0, y: 1.55, w: 1.75, h: 0.4, fontSize: 12, bold: true, color: col, charSpacing: 1, valign: "middle", objectName: "catégorie " + cat });
    txt(s, h, { x: x + 0.25, y: 2.25, w: 2.4, h: 0.7, fontSize: 18, bold: true, fontFace: THEME.headFontFace, objectName: "constat " + cat });
    txt(s, b, { x: x + 0.25, y: 2.95, w: 2.4, h: 1.45, fontSize: 13, color: C.text2, objectName: "détail " + cat });
    txt(s, "→ " + who, { x: x + 0.25, y: 4.5, w: 2.4, h: 0.35, fontSize: 14, bold: true, color: col, objectName: "destinataire " + cat });
  });
  s.addNotes("Ce qui cause les vibrations. Trois familles, chacune pour une équipe différente. "
    + "La voie : des points durs frappés à chaque passage. Le matériel : un bogie d’une rame vibre beaucoup plus que celui de l’autre rame au même endroit. "
    + "La conduite : une résonance du moteur autour de 77 km/h. Les points durs sont des hypothèses à confirmer sur le plan de voie (coordonnées déplacées par confidentialité).");

  // ============================================================ 8. preuves
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Les causes" });
  track(s, 1);
  s.addText("La preuve : même voie, deux rames", { placeholder: "title" });
  const cv = D.curves, speeds = Object.keys(cv["T1-B2-TM1"]).map(Number).filter(v => v >= 45 && cv["T2-B2-TM1"][String(v)] !== undefined).sort((a, b) => a - b);
  const serie = (k, name) => ({ name, labels: speeds.map(v => fr(v - 2.5) + "–" + fr(v + 2.5)), values: speeds.map(v => cv[k][String(v)] ?? null) });
  s.addChart(pres.charts.LINE, [serie("T1-B2-TM1", "Rame 1 · bogie B2"), serie("T2-B2-TM1", "Rame 2 · bogie B2"), serie("T1-B1-TM2", "Rame 1 · bogie B1"), serie("T2-B1-TM2", "Rame 2 · bogie B1")], {
    x: 0.4, y: 1.15, w: 5.6, h: 3.85, showTitle: true, title: "Même voie, même vitesse : seul le bogie B2 de la rame 1 décroche",
    titleFontSize: 12, titleColor: HEX.dk2, titleFontFace: "+mn-lt",
    chartColors: [HEX.accent1, "F2A79F", HEX.accent3, "9CC3E2"], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 5,
    catAxisLabelColor: HEX.dk2, valAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 10, valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    catAxisTitle: "vitesse (km/h)", showCatAxisTitle: true, catAxisTitleFontSize: 10, catAxisTitleColor: HEX.dk2,
    valAxisTitle: "vibration médiane (g)", showValAxisTitle: true, valAxisTitleFontSize: 10, valAxisTitleColor: HEX.dk2, valAxisLabelFormatCode: "0.0",
    valGridLine: { color: "E3E7EC", size: 0.5 }, catGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: HEX.dk2,
    objectName: "graphique deux rames",
  });
  const proofs = [[`×${fr(D.rame_b2["B2-TM1"], 1)}`, "bogie B2 de la rame 1 contre la rame 2, au même endroit : cause matériel", C.accent1],
                  [`×${fr(D.rame_b2["B1-TM1"], 1)}`, "bogie B1 : les deux rames vibrent pareil, donc la voie n’explique pas l’écart", C.accent3],
                  [`${fr(D.raie.v)} km/h`, `au-delà, résonance vers ${fr(D.raie.f)}\u00a0Hz, énergie ×${fr(D.raie.saut)} : cause conduite`, C.accent2]];
  proofs.forEach(([v, l, col], i) => {
    const y = 1.2 + i * 1.28;
    card(s, 6.3, y, 3.2, 1.12, C.background2, "preuve " + (i + 1));
    txt(s, v, { x: 6.5, y: y + 0.1, w: 2.9, h: 0.5, fontSize: 28, bold: true, color: col, fontFace: THEME.headFontFace, objectName: "chiffre preuve " + (i + 1) });
    txt(s, l, { x: 6.5, y: y + 0.6, w: 2.9, h: 0.5, fontSize: 12, color: C.text2, objectName: "texte preuve " + (i + 1) });
  });
  s.addNotes("La preuve des causes. À gauche : sur la partie commune, à vitesse égale, les bogies B1 des deux rames vibrent pareil ; le bogie B2 de la rame 1 vibre bien plus, surtout vers 77 km/h. "
    + "La voie est la même, donc l’écart vient du bogie. Le pic vers 75–80 km/h, présent partout, est la résonance : c’est la cause conduite. "
    + `Pour l’expert IA : le jumeau d’une rame transféré tel quel à l’autre donne R² ${fr(D.transfert.transfert, 2)} ; un facteur par capteur, estimé sur la première heure, le remonte à ${fr(D.transfert["+"], 2)}.`);

  // ============================================================ 3. raisonnement
  pres.addSection({ title: "La méthode" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "La méthode" });
  track(s, 2);
  s.addText("Notre raisonnement en quatre étapes", { placeholder: "title" });
  const steps = [["Découper", `La ligne en ${fr(D.n_troncons)} tronçons de 20 m : un niveau de vibration par passage`, C.accent6],
                 ["Comparer", "Chaque mesure au niveau normal pour sa vitesse, prédit par un jumeau numérique", C.accent3],
                 ["Recouper", "Deux bogies, deux rames, chaque passage : un vrai défaut de voie revient", C.accent4],
                 ["Classer", "Top 10 sur quatre preuves : sévérité, anomalie, répétition, deux bogies", C.accent1]];
  steps.forEach(([h, b, col], i) => {
    const x = 0.5 + i * 2.32;
    card(s, x, 1.35, 2.05, 2.75, C.background2, "étape " + (i + 1));
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: 1.55, w: 0.55, h: 0.55, fill: { color: col }, line: { color: col, width: 0 }, objectName: "numéro étape " + (i + 1) });
    txt(s, String(i + 1), { x: x + 0.2, y: 1.55, w: 0.55, h: 0.55, fontSize: 20, bold: true, color: C.background1, align: "center", valign: "middle", objectName: "chiffre étape " + (i + 1) });
    txt(s, h, { x: x + 0.2, y: 2.25, w: 1.7, h: 0.4, fontSize: 18, bold: true, fontFace: THEME.headFontFace, objectName: "titre étape " + (i + 1) });
    txt(s, b, { x: x + 0.2, y: 2.7, w: 1.68, h: 1.3, fontSize: 13, color: C.text2, objectName: "texte étape " + (i + 1) });
    if (i < 3) s.addShape(pres.shapes.CHEVRON, { x: x + 2.08, y: 2.6, w: 0.2, h: 0.26, fill: { color: "B8C0CC" }, line: { color: "B8C0CC", width: 0 }, objectName: "flèche " + (i + 1) });
  });
  card(s, 0.5, 4.35, 9.0, 0.7, C.text1, "règle");
  txt(s, [{ text: "Règle : ", options: { bold: true, color: C.accent2 } },
          { text: "un site n’entre au top 10 que si plusieurs preuves indépendantes concordent.", options: { color: C.background1 } }],
    { x: 0.75, y: 4.35, w: 8.6, h: 0.7, fontSize: 16, valign: "middle", objectName: "texte règle" });
  s.addNotes("Le fil rouge. Une vibration forte n’est pas forcément un défaut : à 80 km/h tout vibre plus. "
    + "D’où le jumeau numérique, qui dit ce qui est normal pour la vitesse. Ensuite on recoupe : un défaut de voie est frappé par les deux bogies, "
    + "à chaque passage, et par les deux rames. Enfin on classe.");

  // ============================================================ 4. methode
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "La méthode" });
  track(s, 2);
  s.addText("Cinq modèles essayés, un retenu", { placeholder: "title" });
  const lab = { "Reference : loi puissance de la vitesse": "Vitesse seule", "Regression lineaire (splines)": "Régression",
                "Random Forest": "Forêt aléatoire", "Gradient Boosting (HGB)": "Gradient boosting", "Gradient Boosting robuste (mediane)": "Boosting robuste (retenu)" };
  const mk = Object.keys(D.modeles);
  s.addChart(pres.charts.BAR, [{ name: "R²", labels: mk.map(k => lab[k] || k), values: mk.map(k => D.modeles[k]) }], {
    x: 0.4, y: 1.15, w: 5.3, h: 3.6, barDir: "bar", showTitle: true, title: "Précision sur des endroits jamais vus (R², 1 = parfait)",
    titleFontSize: 13, titleColor: HEX.dk2, titleFontFace: "+mn-lt",
    chartColors: mk.map(k => k === D.modele_retenu ? HEX.accent1 : "B8C0CC"),
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelColor: HEX.dk1, dataLabelFormatCode: "0.00", dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", catAxisOrientation: "maxMin",
    valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, objectName: "graphique modèles",
  });
  card(s, 6.0, 1.2, 3.5, 3.55, C.background2, "pourquoi ce modèle");
  txt(s, "Pourquoi celui-là", { x: 6.25, y: 1.35, w: 3.1, h: 0.4, fontSize: 18, bold: true, fontFace: THEME.headFontFace, objectName: "titre pourquoi" });
  txt(s, [
    { text: "Aussi précis que les meilleurs", options: { bold: true, bullet: true, breakLine: true } },
    { text: "Robuste : il apprend le niveau habituel, les chocs ressortent au lieu d’être appris", options: { bullet: true, breakLine: true } },
    { text: `Vérifié ailleurs : 10 portions de 1,2 km retirées une à une, R² ${fr(D.portions.r2, 2)}, mieux que la vitesse seule ${D.portions.gagne} fois sur ${D.portions.n}`, options: { bullet: true } },
  ], { x: 6.25, y: 1.8, w: 3.1, h: 2.85, fontSize: 14, color: C.text2, paraSpaceAfter: 8, objectName: "raisons" });
  txt(s, `Fiable : ${pct(D.chocs_detectes)} des chocs repérés, ${pct(D.fausses_alertes, 1)} de fausses alertes sur les mesures normales.`,
    { x: 0.5, y: 4.85, w: 9.0, h: 0.4, fontSize: 12, italic: true, color: C.text2, objectName: "complémentarité" });
  s.addNotes("Méthode, sans code. Nous avons comparé cinq façons de prédire le niveau normal. La vitesse seule explique un tiers de la variation ; "
    + "les modèles à arbres font beaucoup mieux. Nous retenons la version robuste : même précision, mais elle n’apprend pas les chocs, donc les chocs restent visibles. "
    + `Pour l’expert IA : validation croisée spatiale, chaque portion testée sans avoir été vue ; passages jamais vus R² ${fr(D.passages_r2, 2)}. `
    + "Honnêteté : avec plusieurs rames, une partie du score vient des écarts entre capteurs ; capteur par capteur le R² est plus bas.");

  // ============================================================ 4b. IA contre maths
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "La méthode" });
  track(s, 2);
  s.addText("L’IA peut-elle remplacer les maths ?", { placeholder: "title" });
  const CMP = D.comparaison, nTot = Object.values(CMP).reduce((a, b) => a + b, 0);
  const cells = [
    [0, 0, CMP["Explique par l'exploitation (stat seule)"], "dû à la vitesse ou à la conduite : rien à réparer", "F6D49A", C.text1],
    [0, 1, CMP["Point chaud confirme (stat + IA)"], "point chaud confirmé par les deux", HEX.accent1, C.background1],
    [1, 0, CMP["Accord : normal"], "normal pour les deux", "EEF1F4", C.text2],
    [1, 1, CMP["Anomalie masquee (IA seule)"], "anomalie cachée, vue seulement par l’IA", HEX.accent4, C.background1],
  ];
  const MX = 1.75, MW = 1.85, MY = 1.55, MH = 1.12;
  txt(s, "IA : normal", { x: MX, y: 1.15, w: MW, h: 0.3, fontSize: 12, bold: true, color: C.text2, align: "center", objectName: "colonne IA normal" });
  txt(s, "IA : anomalie", { x: MX + MW + 0.1, y: 1.15, w: MW, h: 0.3, fontSize: 12, bold: true, color: C.text2, align: "center", objectName: "colonne IA anomalie" });
  txt(s, "Statistique : alerte", { x: 0.5, y: MY, w: 1.15, h: MH, fontSize: 12, bold: true, color: C.text2, align: "right", valign: "middle", objectName: "ligne stat alerte" });
  txt(s, "Statistique : normal", { x: 0.5, y: MY + MH + 0.1, w: 1.15, h: MH, fontSize: 12, bold: true, color: C.text2, align: "right", valign: "middle", objectName: "ligne stat normal" });
  cells.forEach(([r, c, v, l, fill, tc], i) => {
    const x = MX + c * (MW + 0.1), y = MY + r * (MH + 0.1);
    card(s, x, y, MW, MH, fill, "case " + i);
    txt(s, fr(v), { x: x + 0.15, y: y + 0.06, w: MW - 0.3, h: 0.42, fontSize: 26, bold: true, color: tc, fontFace: THEME.headFontFace, objectName: "nombre case " + i });
    txt(s, l, { x: x + 0.15, y: y + 0.5, w: MW - 0.3, h: 0.58, fontSize: 11, color: tc, objectName: "texte case " + i });
  });
  txt(s, `${fr(nTot)} tronçons de 20 m (par sens) classés par les deux méthodes`, { x: MX, y: MY + 2 * MH + 0.17, w: 2 * MW + 0.1, h: 0.25, fontSize: 10, color: "8A94A3", align: "center", objectName: "total cases" });
  card(s, 5.95, 1.15, 3.55, 2.95, C.background2, "carte stabilité");
  txt(s, "Quelle liste se répète d’une moitié des passages à l’autre ?", { x: 6.15, y: 1.27, w: 3.15, h: 0.55, fontSize: 13, bold: true, objectName: "titre stabilité" });
  [["IA (jumeau)", D.fidelite.ia, HEX.accent3], ["Pic (maths)", D.fidelite_apeak, "8A94A3"], ["Niveau brut (maths)", D.fidelite.vrms, "8A94A3"]].forEach(([l, v, col], i) => {
    const y = 2.0 + i * 0.66;
    txt(s, l, { x: 6.15, y, w: 3.15, h: 0.25, fontSize: 12, color: C.text2, objectName: "méthode " + l });
    s.addShape(pres.shapes.RECTANGLE, { x: 6.15, y: y + 0.28, w: 2.4, h: 0.2, fill: { color: "DDE3EA" }, line: { color: "DDE3EA", width: 0 }, objectName: "piste " + l });
    s.addShape(pres.shapes.RECTANGLE, { x: 6.15, y: y + 0.28, w: 2.4 * v / 20, h: 0.2, fill: { color: col }, line: { color: col, width: 0 }, objectName: "barre " + l });
    txt(s, `${v}/20`, { x: 8.65, y: y + 0.2, w: 0.7, h: 0.35, fontSize: 14, bold: true, color: col, valign: "middle", objectName: "score " + l });
  });
  card(s, 0.5, 4.3, 9.0, 0.82, C.text1, "réponse");
  txt(s, [{ text: "Réponse : non, elle les complète. ", options: { bold: true, color: C.accent2 } },
          { text: `Les maths repèrent les chocs et expliquent la physique (résonance à ${D.raie.f} Hz) ; l’IA retire l’effet de la vitesse et voit ${CMP["Anomalie masquee (IA seule)"]} anomalies cachées.`, options: { color: C.background1 } }],
    { x: 0.75, y: 4.3, w: 8.6, h: 0.82, fontSize: 14, valign: "middle", objectName: "texte réponse" });
  s.addNotes("La question posée par Alstom : une IA peut-elle remplacer les maths ? Nous avons classé chaque tronçon des deux façons. "
    + `La statistique lève ${CMP["Explique par l'exploitation (stat seule)"] + CMP["Point chaud confirme (stat + IA)"]} alertes ; pour ${CMP["Explique par l'exploitation (stat seule)"]} d’entre elles, l’IA montre que la vitesse ou la conduite suffit à les expliquer. `
    + `À l’inverse, l’IA trouve ${CMP["Anomalie masquee (IA seule)"]} endroits anormaux pour leur vitesse que les seuils ne voient pas. `
    + "Et sa liste est la plus stable. Mais les chocs et la résonance restent du ressort des maths : les deux ensemble, pas l’un à la place de l’autre. "
    + `Pour l’expert IA : corrélation de rang statistique / IA ${fr(0.44, 2)}, ${D.top20_stat_ia} sites communs dans les deux top 20.`);

  // ============================================================ 6b. pourquoi le site 1
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "La méthode" });
  track(s, 2);
  s.addText("Pourquoi inspecter le site 1 ?", { placeholder: "title" });
  const S1 = D.site1;
  txt(s, `PK ${fr(S1.pk_min)}–${fr(S1.pk_max)} · ${fr(S1.longueur_m)} m de voie · ${S1.passages} passages`, { x: 0.5, y: 0.98, w: 9.0, h: 0.3, fontSize: 14, color: C.text2, objectName: "sous-titre site 1" });
  card(s, 0.5, 1.45, 4.7, 2.65, C.background2, "carte jumeau");
  txt(s, `Ce que dit le jumeau, à ${fr(S1.shap_vitesse_moy_kmh)} km/h`, { x: 0.7, y: 1.57, w: 4.3, h: 0.35, fontSize: 14, bold: true, objectName: "titre jumeau" });
  const vmax = Math.max(S1.shap_mesure_g, S1.shap_attendu_g) * 1.05, BW = 2.6;
  [["attendu", S1.shap_attendu_g, "8A94A3"], ["mesuré", S1.shap_mesure_g, HEX.accent1]].forEach(([l, v, col], i) => {
    const y = 2.07 + i * 0.55;
    txt(s, l, { x: 0.7, y, w: 0.9, h: 0.36, fontSize: 13, color: C.text2, valign: "middle", objectName: "libellé " + l });
    s.addShape(pres.shapes.RECTANGLE, { x: 1.6, y: y + 0.03, w: BW * v / vmax, h: 0.3, fill: { color: col }, line: { color: col, width: 0 }, objectName: "barre " + l });
    txt(s, `${fr(v, 2)} g`, { x: 1.7 + BW * v / vmax, y, w: 0.8, h: 0.36, fontSize: 13, bold: true, color: col, valign: "middle", objectName: "valeur " + l });
  });
  txt(s, [{ text: `×${fr(S1.shap_mesure_g / S1.shap_attendu_g, 1)}`, options: { fontSize: 24, bold: true, color: C.accent1 } },
          { text: "  non expliqué par la vitesse", options: { fontSize: 13, color: C.text1 } }],
    { x: 0.7, y: 3.25, w: 4.3, h: 0.45, valign: "middle", objectName: "rapport site 1" });
  txt(s, `tronçon le plus touché (${S1.shap_troncon.replace(/\d{4,}/g, m => fr(+m))})`, { x: 0.7, y: 3.7, w: 4.3, h: 0.25, fontSize: 10, color: "8A94A3", objectName: "note tronçon" });
  const ev = [["Sévérité", `chocs jusqu’à ${fr(S1.apeak_max_g, 1)} g`],
              ["Anomalie", `écart au jumeau z = ${fr(S1.z_max, 1)} (alerte dès 2,5)`],
              ["Répétition", `en alerte à ${S1.passages_alerte} passages sur ${S1.passages}`],
              ["Confirmation", `vu par les 2 bogies à ${S1.passages_2_bogies} passages sur ${S1.passages}`]];
  ev.forEach(([h, d], i) => {
    const y = 1.45 + i * 0.68;
    dot(s, I.ok, 5.5, y + 0.06, C.accent5, 0.44, "coche " + h);
    txt(s, h, { x: 6.1, y, w: 3.4, h: 0.28, fontSize: 14, bold: true, objectName: "preuve " + h });
    txt(s, d, { x: 6.1, y: y + 0.29, w: 3.4, h: 0.28, fontSize: 12, color: C.text2, objectName: "détail " + h });
  });
  card(s, 0.5, 4.3, 9.0, 0.82, C.text1, "action site 1");
  txt(s, [{ text: "Quatre preuves indépendantes concordent. ", options: { bold: true, color: C.accent2 } },
          { text: "Action : équipe voie, chercher un joint, un appareil de voie ou un défaut de rail, puis remesurer.", options: { color: C.background1 } }],
    { x: 0.75, y: 4.3, w: 8.6, h: 0.82, fontSize: 14, valign: "middle", objectName: "texte action site 1" });
  s.addNotes("Un exemple de raisonnement complet, sur le site 1. Le jumeau dit ce qu’on devrait mesurer à cette vitesse ; on mesure plus du double. "
    + "Ce n’est pas un passage isolé : chocs à chaque passage, sur les deux bogies, donc la cause est dans la voie, pas dans un moteur. "
    + "Chacun des dix sites a la même fiche dans la démo, au clic sur la carte. "
    + `Pour l’expert IA : décomposition SHAP du tronçon, facteur vitesse ${fr(S1["shap_facteur vitesse"], 2)}, traction ${fr(S1["shap_facteur traction / freinage"], 2)}, écart non expliqué ×${fr(S1.shap_ecart_non_explique, 1)}.`);

  // ============================================================ 11. IA
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "La méthode" });
  track(s, 2);
  s.addText("Comment nous avons travaillé avec l’IA (Claude)", { placeholder: "title" });
  const cols = [[I.user, C.accent3, "Nous décidons", ["Le découpage en tronçons de 20 m", "Les critères du top 10", "Ce que l’on affirme, et ce que l’on n’affirme pas"]],
                [I.robot, C.accent4, "Claude exécute", ["Écrit et relance le code", "Teste chaque modèle sur des données jamais vues", "Recalcule chaque chiffre des livrables"]],
                [I.check, C.accent5, "Ensemble, on corrige", ["Une variable qui « trichait » (la courbure GPS) : retirée", "Une phrase non prouvée sur les deux rames : corrigée", "Un score trop flatteur : nuancé capteur par capteur"]]];
  cols.forEach(([img, col, h, items], i) => {
    const x = 0.5 + i * 3.07;
    card(s, x, 1.2, 2.86, 3.3, C.background2, "colonne " + h);
    dot(s, img, x + 0.25, 1.4, col, 0.56, "icône " + h);
    txt(s, h, { x: x + 0.95, y: 1.4, w: 1.8, h: 0.56, fontSize: 16, bold: true, valign: "middle", objectName: "titre " + h });
    txt(s, items.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < items.length - 1 } })),
      { x: x + 0.25, y: 2.15, w: 2.45, h: 2.2, fontSize: 13, color: C.text2, paraSpaceAfter: 6, objectName: "liste " + h });
  });
  card(s, 0.5, 4.65, 9.0, 0.5, C.text1, "principe");
  txt(s, "Aucun chiffre recopié à la main : tout est recalculé à chaque exécution du notebook.", { x: 0.75, y: 4.65, w: 8.6, h: 0.5, fontSize: 14, color: C.background1, valign: "middle", objectName: "texte principe" });
  s.addNotes("Notre façon de travailler avec Claude. Nous gardons les décisions ; Claude écrit le code, le teste et vérifie les chiffres. "
    + "Les meilleurs moments sont ceux où l’un a contredit l’autre : une variable qui faisait tricher le modèle, une affirmation que les données ne prouvaient pas, "
    + "un score présenté de façon trop flatteuse. Chaque fois, on a corrigé à partir des données.");

  // ============================================================ 9. agir
  pres.addSection({ title: "Agir" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Agir" });
  track(s, 3);
  s.addText("Agir : qui fait quoi", { placeholder: "title" });
  const acts = [
    [I.tools, C.accent1, "Maintenance voie", `Inspecter les sites ${inspect.map(t => t.rang).join(", ")} : joints, appareils de voie, état du rail. Remesurer après intervention`],
    [I.cogs, C.accent4, "Matériel roulant", "Bogie B2 de la rame 1 : vérifier la fixation des boîtiers, puis roulements et suspension moteur"],
    [I.gauge, C.accent2, "Exploitation", `Éviter de rouler en vitesse stabilisée entre ${fr(D.raie.v)} et 80 km/h`],
    [I.eye, C.accent6, "Surveillance", `Sites ${watch.map(t => t.rang).join(", ")} : suivre au fil des passages, pas d’intervention immédiate`],
  ];
  acts.forEach(([img, col, who, what], i) => {
    const y = 1.2 + i * 0.98;
    card(s, 0.5, y, 9.0, 0.82, i % 2 ? "FFFFFF" : C.background2, "action " + who);
    dot(s, img, 0.7, y + 0.13, col, 0.56, "icône " + who);
    txt(s, who, { x: 1.5, y, w: 2.3, h: 0.82, fontSize: 16, bold: true, valign: "middle", objectName: "équipe " + who });
    txt(s, what, { x: 3.8, y, w: 5.5, h: 0.82, fontSize: 14, color: C.text2, valign: "middle", objectName: "tâche " + who });
  });
  s.addNotes("L’expert métier délègue : chaque ligne est une équipe et une tâche. Ordre de priorité : voie d’abord (chocs répétés), puis matériel, puis réglage de conduite. "
    + "Les sites à surveiller restent dans la liste mais sans intervention.");

  // ============================================================ 10. demo
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Agir" });
  track(s, 3);
  s.addText("La démo : une page, deux publics", { placeholder: "title" });
  s.addImage({ path: path.join(HERE, "capture_carte.png"), x: 0.5, y: 1.15, w: 5.9, h: 3.32, objectName: "capture de la carte",
               altText: "Carte interactive de la ligne avec les sites du top 10 et les zones des agents" });
  txt(s, "Ouvrir outputs/tableau_de_bord.html", { x: 0.5, y: 4.55, w: 5.9, h: 0.3, fontSize: 11, italic: true, color: "8A94A3", objectName: "chemin démo" });
  [[I.map, C.accent3, "Carte détaillée", "Top 10, statistique, jumeau, agents : un clic sur un site donne sa preuve"],
   [I.stream, C.accent1, "Tableau de bord en direct", "Le rejeu des essais, alerte par alerte, comme à bord"]]
    .forEach(([img, col, h, b], i) => {
      const y = 1.2 + i * 1.12;
      dot(s, img, 6.7, y, col, 0.5, "icône " + h);
      txt(s, h, { x: 7.35, y: y - 0.02, w: 2.2, h: 0.32, fontSize: 15, bold: true, objectName: "titre " + h });
      txt(s, b, { x: 7.35, y: y + 0.3, w: 2.2, h: 0.75, fontSize: 12, color: C.text2, objectName: "texte " + h });
    });
  // selecteur de public (a venir)
  card(s, 6.7, 3.55, 2.8, 1.35, C.text1, "sélecteur");
  txt(s, "Bouton « Je suis »", { x: 6.9, y: 3.65, w: 2.5, h: 0.3, fontSize: 12, bold: true, color: C.accent2, objectName: "titre sélecteur" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.9, y: 4.05, w: 2.4, h: 0.42, rectRadius: 0.21, fill: { color: "3A4450" }, line: { color: "3A4450", width: 0 }, objectName: "piste sélecteur" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.93, y: 4.08, w: 1.2, h: 0.36, rectRadius: 0.18, fill: { color: HEX.accent1 }, line: { color: HEX.accent1, width: 0 }, objectName: "curseur sélecteur" });
  txt(s, "Métier", { x: 6.93, y: 4.08, w: 1.2, h: 0.36, fontSize: 11, bold: true, color: C.background1, align: "center", valign: "middle", objectName: "option mécanique" });
  txt(s, "IA", { x: 8.1, y: 4.08, w: 1.2, h: 0.36, fontSize: 11, bold: true, color: "B8C0CC", align: "center", valign: "middle", objectName: "option IA" });
  txt(s, "Métier : qui fait quoi. IA : validation, SHAP, limites", { x: 6.9, y: 4.5, w: 2.5, h: 0.36, fontSize: 9, color: "C9D0D9", objectName: "texte sélecteur" });
  s.addNotes("Démo en direct (1 min 30). Carte : cliquer sur le site 1, montrer la fiche (preuve, action). Tableau de bord : lancer le rejeu, montrer une alerte confirmée par les deux bogies. "
    + "Puis le bouton « Je suis » en haut : Expert métier montre les sites, les causes et qui fait quoi ; Expert IA montre la validation du jumeau, l’explication SHAP et ses limites. Chacun ne voit que ce qui le concerne.");

  // ============================================================ 12. demain
  s = pres.addSlide({ masterName: "FIN_SOMBRE", sectionTitle: "Agir" });
  track(s, 3);
  s.addText("Et demain", { placeholder: "title" });
  card(s, 0.5, 1.2, 4.35, 3.4, "2A313B", "futur");
  dot(s, I.wave, 0.75, 1.42, C.accent2, 0.5, "icône futur");
  txt(s, "Surveillance en continu", { x: 1.4, y: 1.42, w: 3.3, h: 0.5, fontSize: 17, bold: true, color: C.background1, valign: "middle", objectName: "titre futur" });
  txt(s, [
    { text: "Un agent par capteur, à bord, qui n’envoie que ses alertes", options: { bullet: true, breakLine: true } },
    { text: "Alerte voie seulement si les deux bogies confirment", options: { bullet: true, breakLine: true } },
    { text: "Nouvelle rame recalée en une heure de circulation", options: { bullet: true, breakLine: true } },
    { text: "Liste d’interventions mise à jour à chaque passage", options: { bullet: true } },
  ], { x: 0.75, y: 2.1, w: 3.9, h: 2.4, fontSize: 14, color: "D5DAE1", paraSpaceAfter: 6, objectName: "liste futur" });
  card(s, 5.15, 1.2, 4.35, 3.4, "2A313B", "à confirmer");
  dot(s, I.check, 5.4, 1.42, C.accent3, 0.5, "icône à confirmer");
  txt(s, "À confirmer avec Alstom", { x: 6.05, y: 1.42, w: 3.3, h: 0.5, fontSize: 17, bold: true, color: C.background1, valign: "middle", objectName: "titre à confirmer" });
  txt(s, [
    { text: "Plan de voie : appareils de voie, parties souterraines (GPS absent)", options: { bullet: true, breakLine: true } },
    { text: "Plus de journées par rame : rame et jour sont aujourd’hui confondus", options: { bullet: true, breakLine: true } },
    { text: "Nomenclature rame / voiture des fichiers", options: { bullet: true } },
  ], { x: 5.4, y: 2.1, w: 3.9, h: 2.4, fontSize: 14, color: "D5DAE1", paraSpaceAfter: 6, objectName: "liste à confirmer" });
  txt(s, "Merci. Questions ?", { x: 0.5, y: 4.8, w: 9.0, h: 0.45, fontSize: 20, bold: true, color: C.accent2, fontFace: THEME.headFontFace, objectName: "merci" });
  s.addNotes("Aujourd’hui les données sont fixes ; demain, le même raisonnement peut tourner en continu à bord. "
    + "Ce qu’il faut confirmer avec Alstom : le plan de voie (dont les tunnels, où le GPS manque) et plus de journées par rame.");

  await pres.writeFile({ fileName: OUT });
  if (APPLY_THEME) { const { applyTheme } = require(APPLY_THEME); await applyTheme(OUT, THEME); }
  console.log(OUT);
})().catch(e => { console.error(e); process.exit(1); });
