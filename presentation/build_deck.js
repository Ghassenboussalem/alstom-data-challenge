// Presentation au jury (10 min + 5 min de questions), sujet Alstom.
// Fil conducteur : probleme -> demarche -> 4 hypotheses (observation, interpretation, decision, experience, resultat)
// -> top 10 -> cout carbone -> valeur ajoutee -> limites. Notes orales dans chaque diapositive.
// Chiffres lus dans deck_data.json (python presentation/deck_data.py) et outputs/cout_calcul_energie.csv.
//   NODE_PATH=<dossier node_modules> APPLY_THEME_JS=<apply_theme.js> node presentation/build_deck.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const sizeOf = require("image-size").imageSize || require("image-size");

const HERE = __dirname;
const ROOT = path.join(HERE, "..");
const FIG = path.join(ROOT, "outputs", "figures");
const D = JSON.parse(fs.readFileSync(path.join(HERE, "deck_data.json"), "utf8"));
const OUT = process.env.DECK_OUT || path.join(HERE, "Presentation_Alstom_Vibrations.pptx");
const APPLY_THEME = process.env.APPLY_THEME_JS;

const COUT = {};
fs.readFileSync(path.join(ROOT, "outputs", "cout_calcul_energie.csv"), "utf8").split(/\r?\n/).slice(1).forEach(l => {
  const i = l.lastIndexOf(","); if (i > 0) COUT[l.slice(0, i).replace(/^"|"$/g, "")] = parseFloat(l.slice(i + 1));
});
const cout = k => { const key = Object.keys(COUT).find(x => x.startsWith(k)); return key ? COUT[key] : NaN; };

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
const fr = (x, d = 0) => Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/ | /g, " ");

const SITES = D.sites, N_INSP = SITES.filter(t => t.decision === "Inspecter").length, N_SURV = SITES.length - N_INSP;
const CMPK = Object.keys(D.comparaison), cmpv = k => D.comparaison[CMPK.find(x => x.startsWith(k))];

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";   // 10 x 5,625 pouces
  pres.title = "Où la voie secoue-t-elle les moteurs du métro de Pau ?";
  pres.subject = "Data Challenge IA PAU 2026, sujet Alstom";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "TITRE", background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.9, w: 8.8, h: 1.5, fontSize: 34, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.6, w: 8.8, h: 1.1, fontSize: 17, color: C.accent2, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENU", background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.45, y: 0.36, w: 9.1, h: 0.62, fontSize: 22, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 9.2, y: 5.28, w: 0.5, h: 0.24, fontSize: 9, color: "8A94A3", align: "right" },
  });

  // ------------------------------------------------------------ briques
  let curSection = "";
  const sect = t => { curSection = t; pres.addSection({ title: t }); };
  const slide = (tagTxt, title) => {
    const s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
    s.addText(tagTxt, { x: 0.45, y: 0.12, w: 8, h: 0.26, fontSize: 10, bold: true, color: C.accent3, margin: 0, isTextBox: true, objectName: "Repere" });
    s.addText(title, { placeholder: "title" });
    return s;
  };
  const retenir = (s, txt) => {
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 4.9, w: 10, h: 0.36, fill: { color: C.background2 }, line: { type: "none" }, objectName: "Bandeau a retenir" });
    s.addText([{ text: "À retenir  ", options: { bold: true, color: C.accent1 } }, { text: txt, options: { color: C.text1 } }],
      { x: 0.45, y: 4.9, w: 8.7, h: 0.36, fontSize: 12, valign: "middle", margin: 0, isTextBox: true, objectName: "A retenir" });
  };
  const bullets = (s, items, box, fs = 12) => s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
    { ...box, fontSize: fs, color: C.text1, valign: "top", paraSpaceAfter: 5, margin: 0, isTextBox: true, objectName: "Points cles" });
  const img = (s, file, x, y, maxW, maxH, alt, dir = FIG) => {
    const d = sizeOf(path.join(dir, file)), r = d.width / d.height;
    let w = maxW, h = w / r; if (h > maxH) { h = maxH; w = h * r; }
    s.addImage({ path: path.join(dir, file), x: x + (maxW - w) / 2, y, w, h, altText: alt, objectName: "Figure" });
    return { w, h };
  };
  const card = (s, x, y, w, h, big, small, color, bigSize = 24) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: C.background2 }, line: { type: "none" }, objectName: "Carte" });
    s.addText(big, { x: x + 0.12, y: y + 0.06, w: w - 0.24, h: h * 0.5, fontSize: bigSize, bold: true, color: color || C.accent3, valign: "bottom", margin: 0, isTextBox: true, objectName: "Chiffre" });
    s.addText(small, { x: x + 0.12, y: y + h * 0.56, w: w - 0.24, h: h * 0.42, fontSize: 10.5, color: C.text2, valign: "top", margin: 0, isTextBox: true, objectName: "Legende" });
  };
  const flow = (s, steps, y, h = 1.0, last = true) => {
    const n = steps.length, gap = 0.2, w = (9.1 - gap * (n - 1)) / n;
    steps.forEach(([big, small], i) => {
      const x = 0.45 + i * (w + gap), hot = last && i === n - 1;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: hot ? HEX.accent1 : HEX.lt2 }, line: { type: "none" }, objectName: "Etape" });
      s.addText(big, { x, y: y + 0.06, w, h: h * 0.46, fontSize: 15, bold: true, align: "center", valign: "middle", color: hot ? HEX.lt1 : HEX.dk1, margin: 0, isTextBox: true, objectName: "Etape titre" });
      s.addText(small, { x: x + 0.05, y: y + h * 0.52, w: w - 0.1, h: h * 0.46, fontSize: 9.5, align: "center", valign: "top", color: hot ? HEX.lt1 : HEX.dk2, margin: 0, isTextBox: true, objectName: "Etape texte" });
      if (i < n - 1) s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: x + w + 0.03, y: y + h / 2 - 0.1, w: 0.14, h: 0.2, rotate: 90, fill: { color: HEX.accent6 }, line: { type: "none" }, objectName: "Fleche" });
    });
  };
  // le raisonnement rendu visible : observation -> interpretation -> decision -> experience -> resultat
  const reasoning = (s, texts) => {
    const L = ["Observation", "Interprétation", "Décision", "Expérience", "Résultat"], n = 5, gap = 0.1, w = (9.1 - gap * 4) / n, y = 1.04, h = 0.92;
    texts.forEach((t, i) => {
      const x = 0.45 + i * (w + gap), last = i === n - 1;
      s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: last ? HEX.accent5 : HEX.lt2 }, line: { type: "none" }, objectName: "Raisonnement " + L[i] });
      s.addText([{ text: L[i], options: { bold: true, fontSize: 9.5, color: last ? HEX.lt1 : HEX.accent3, breakLine: true } },
                 { text: t, options: { fontSize: 9.5, color: last ? HEX.lt1 : HEX.dk1 } }],
        { x: x + 0.07, y: y + 0.04, w: w - 0.14, h: h - 0.08, valign: "top", margin: 0, isTextBox: true, objectName: "Texte " + L[i] });
    });
  };

  // ============================================================ 1. titre et promesse
  sect("Introduction");
  let s = pres.addSlide({ masterName: "TITRE", sectionTitle: curSection });
  s.addText("Où la voie secoue-t-elle les moteurs du métro de Pau ?", { placeholder: "title" });
  s.addText(`Notre solution permet de dire à la maintenance où envoyer une équipe, et pourquoi : ${N_INSP} sites à inspecter, ${N_SURV} à surveiller.`, { placeholder: "body" });
  s.addText("Data Challenge IA PAU 2026 · sujet Alstom", { x: 0.6, y: 4.7, w: 8.8, h: 0.35, fontSize: 12, color: C.background2, margin: 0, isTextBox: true, objectName: "Pied de titre" });
  s.addNotes(`Bonjour. Notre question est simple : sur la ligne de métro de Pau, à quels endroits la voie secoue-t-elle les moteurs ? Notre réponse tient en une phrase : ${N_INSP} sites où il faut envoyer une équipe, ${N_SURV} à surveiller, chacun avec ses preuves mesurées. On va vous montrer comment on y arrive, et pourquoi vous pouvez nous croire.`);

  // ============================================================ 2. probleme
  s = slide("Le problème", "Une question de maintenance, sans étiquettes");
  bullets(s, [
    "La question du client : où la voie abîme-t-elle les moteurs, et où envoyer une équipe en premier ?",
    "Aucune étiquette : personne ne nous dit où sont les défauts. Il faut les trouver dans le signal.",
    "Le piège : un moteur vibre aussi parce que le train roule vite. Vibrer fort ne veut pas dire défaut.",
  ], { x: 0.45, y: 1.15, w: 4.6, h: 2.4 }, 13);
  card(s, 5.3, 1.1, 2.05, 1.1, String(D.n_capteurs), "capteurs sur les moteurs");
  card(s, 7.5, 1.1, 2.05, 1.1, `${fr(D.n_echantillons / 1e6, 1)} M`, "mesures à 200 Hz");
  card(s, 5.3, 2.35, 2.05, 1.1, String(D.n_passages), `passages, 2 rames, 2 jours`);
  card(s, 7.5, 2.35, 2.05, 1.1, `${fr(D.longueur_km, 1)} km`, `de ligne, coupée en ${fr(D.n_troncons)} tronçons de 20 m`);
  bullets(s, ["Avant tout : on ne fait pas confiance aux données brutes. L'accéléromètre corrige le GPS (4 503 positions corrigées, 13 133 comblées)."],
    { x: 0.45, y: 3.75, w: 9.1, h: 0.8 }, 12);
  retenir(s, "Il faut séparer ce qui vient de la voie de ce qui vient de la vitesse.");
  s.addNotes("Le client veut savoir où envoyer ses équipes. On a 7 capteurs sur les moteurs, 24 millions de mesures, mais aucune étiquette. Et il y a un piège : un moteur vibre aussi parce qu'on roule vite. Si on classe simplement les endroits qui vibrent le plus, on envoie l'équipe là où le train va vite, pas là où la voie est abîmée. Tout notre travail consiste à séparer les deux.");

  // ============================================================ 3. demarche
  sect("Démarche");
  s = slide("Notre démarche", "Du signal brut à une liste d'interventions");
  flow(s, [["Données", "7 capteurs, GPS corrigé par l'accéléromètre"], ["Fenêtres 20 m", `${fr(D.n_fenetres)} fenêtres : vibration moyenne et pic`],
           ["4 méthodes", "statistique, jumeau IA, chocs, agents"], ["Croisement", "238 tronçons signalés, 40 sites candidats"],
           ["Top 10", "classé sur 4 critères"], ["2 livrables", "un pour le métier, un pour l'IA"]], 1.2, 1.15);
  bullets(s, [
    "Chaque étape répond à une hypothèse qu'on teste (diapo suivante), avec la même logique : observation, interprétation, décision, expérience, résultat.",
    "Quatre méthodes indépendantes : un site n'est retenu que si les preuves convergent.",
    "Tout est validé sur des données jamais vues (passages ou portions de ligne retirés de l'apprentissage).",
  ], { x: 0.55, y: 2.7, w: 8.9, h: 2.0 }, 13);
  retenir(s, "Notre approche repose sur une idée : retirer l'effet de la vitesse, puis exiger que les preuves convergent.");
  s.addNotes("Voici la démarche. On nettoie, on coupe la ligne en tronçons de 20 mètres, et sur chaque tronçon on applique quatre méthodes indépendantes : une étude statistique, un jumeau numérique, une détection de chocs et un système d'agents. On croise leurs résultats pour arriver à un top 10. Chaque étape répond à une hypothèse, et on les a toutes testées.");

  // ============================================================ 4. deux clients
  s = slide("Deux clients, deux besoins", "Une même analyse, deux façons de la livrer");
  const colW = 4.45;
  [[0.45, "Client métier", "Maintenance voie", HEX.accent1, [
      "Sa question : où envoyer une équipe, et sur quelle preuve ?",
      `Ce qu'on lui donne : le top 10 avec une décision (${N_INSP} à inspecter, ${N_SURV} à surveiller) et la carte avec une fiche par site.`,
      "Comment : une règle lisible. Un choc mesuré, ressenti par les deux bogies, désigne la voie.",
      "Dans le tableau de bord : mode « Expert métier », sans jargon.",
    ]], [5.1, "Client IA", "Équipe data d'Alstom", HEX.accent3, [
      "Sa question : est-ce fiable, explicable, déployable ?",
      `Ce qu'on lui donne : validation sur données jamais vues (R² ${fr(D.passages_r2, 2)}), test-retest ${D.fidelite.ia}/20, SHAP, coût mesuré.`,
      "Comment : un jumeau numérique sans variable de position, des agents testés avec un capteur en panne.",
      "Dans le tableau de bord : mode « Expert IA », avec z, a_peak et le journal des agents.",
    ]]].forEach(([x, t, sub, col, items]) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.08, w: colW, h: 0.62, fill: { color: col }, line: { type: "none" }, objectName: "Entete " + t });
    s.addText([{ text: t, options: { bold: true, fontSize: 16, color: HEX.lt1 } }, { text: "   " + sub, options: { fontSize: 12, color: HEX.lt1 } }],
      { x: x + 0.15, y: 1.08, w: colW - 0.3, h: 0.62, valign: "middle", margin: 0, isTextBox: true, objectName: "Titre " + t });
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.7, w: colW, h: 3.05, fill: { color: HEX.lt2 }, line: { type: "none" }, objectName: "Fond " + t });
    bullets(s, items, { x: x + 0.15, y: 1.82, w: colW - 0.3, h: 2.85 }, 12);
  });
  retenir(s, "Le métier reçoit une décision ; l'IA reçoit les preuves que cette décision est solide.");
  s.addNotes("Nous avons deux clients. Le métier, la maintenance voie, veut savoir où aller et pourquoi : on lui donne une liste, une carte, une fiche par site, avec des mots simples. L'équipe data d'Alstom veut savoir si c'est fiable et déployable : on lui donne la validation, l'explicabilité et le coût. Le tableau de bord a d'ailleurs un bouton pour passer d'un public à l'autre.");

  // ============================================================ 5. hypotheses
  sect("Hypothèses testées");
  s = slide("Le raisonnement", "Quatre hypothèses, chacune testée");
  [["H1", "Les vibrations fortes viennent de la voie", "Les deux bogies, à 11 m l'un de l'autre, ressentent-ils le même choc au même endroit ?"],
   ["H2", "La vitesse fausse la lecture", "Un modèle de la vibration normale pour la vitesse change-t-il le classement ?"],
   ["H3", "Un vrai défaut revient à chaque passage", "Le classement se reproduit-il sur deux moitiés indépendantes des passages ?"],
   ["H4", "On peut détecter à bord, en direct", "Des agents embarqués trouvent-ils les mêmes zones, même avec un capteur en panne ?"]].forEach(([h, t, q], i) => {
    const x = 0.45 + (i % 2) * 4.6, y = 1.12 + Math.floor(i / 2) * 1.85;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 4.45, h: 1.7, rectRadius: 0.08, fill: { color: HEX.lt2 }, line: { type: "none" }, objectName: "Hypothese " + h });
    s.addShape(pres.shapes.OVAL, { x: x + 0.18, y: y + 0.2, w: 0.62, h: 0.62, fill: { color: HEX.accent3 }, line: { type: "none" }, objectName: "Pastille " + h });
    s.addText(h, { x: x + 0.18, y: y + 0.2, w: 0.62, h: 0.62, fontSize: 15, bold: true, color: HEX.lt1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Label " + h });
    s.addText(t, { x: x + 0.95, y: y + 0.15, w: 3.35, h: 0.7, fontSize: 14, bold: true, color: HEX.dk1, valign: "middle", margin: 0, isTextBox: true, objectName: "Titre " + h });
    s.addText("Test : " + q, { x: x + 0.95, y: y + 0.85, w: 3.35, h: 0.78, fontSize: 11, color: HEX.dk2, valign: "top", margin: 0, isTextBox: true, objectName: "Test " + h });
  });
  retenir(s, "Chaque hypothèse a été confirmée ou corrigée par une expérience, pas supposée.");
  s.addNotes("Notre raisonnement repose sur quatre hypothèses. Un : les vibrations fortes viennent de la voie. Deux : la vitesse fausse la lecture. Trois : un vrai défaut revient à chaque passage. Quatre : on peut faire la détection à bord, en direct. Pour chacune, on a conçu une expérience. On les prend une par une.");

  // ============================================================ 6. H1
  s = slide("H1 · Les vibrations viennent de la voie", "Les deux bogies ressentent le même choc, 11 m plus loin");
  reasoning(s, ["Des chocs reviennent toujours aux mêmes PK.", "Si c'est la voie, les deux bogies doivent le ressentir au même endroit.",
                "Utiliser les 2 bogies comme validation naturelle, sans étiquette.", "Pour chaque site : part des passages ressentis par les deux bogies.",
                "Sites 1 à 4 : 95 à 100 % des passages."]);
  s.addChart(pres.charts.BAR, [{ name: "2 bogies", labels: SITES.map(t => "Site " + t.rang), values: SITES.map(t => Math.round(t.deux_bogies * 100)) }], {
    x: 0.45, y: 2.05, w: 5.6, h: 2.75, barDir: "col", chartColors: SITES.map(t => t.decision === "Inspecter" ? HEX.accent1 : HEX.accent6),
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelFontSize: 9, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 9, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: HEX.dk2, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 110,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "Part des passages ressentis par les deux bogies (rouge = à inspecter)", titleFontSize: 11, titleFontFace: "+mn-lt", titleColor: HEX.dk1,
  });
  bullets(s, [
    "Le bogie de tête alerte en premier, puis l'autre, au même point de la voie : c'est la signature d'un défaut fixe.",
    "Quand un seul capteur alerte, toujours le même, c'est le capteur ou le moteur : on l'envoie au matériel roulant, pas à la voie.",
  ], { x: 6.3, y: 2.2, w: 3.25, h: 2.55 }, 12);
  retenir(s, "Les deux bogies servent de preuve : sans aucune étiquette, on sait que c'est la voie.");
  s.addNotes("Première hypothèse. On observe que des chocs reviennent toujours aux mêmes endroits. Si c'est la voie, les deux bogies, séparés de 11 mètres, doivent les ressentir au même point. On a donc utilisé les deux bogies comme une validation naturelle. Résultat : sur les sites 1 à 4, 95 à 100 % des passages sont ressentis par les deux. C'est la voie.");

  // ============================================================ 7. H2
  const MN0 = Object.keys(D.modeles);
  s = slide("H2 · La vitesse fausse la lecture", "Un jumeau numérique retire l'effet de la vitesse");
  reasoning(s, ["Ça vibre fort là où le train roule vite.", "Un classement brut enverrait l'équipe aux endroits rapides, pas aux défauts.",
                "Apprendre la vibration normale pour la vitesse, sans aucune variable de position.", "5 modèles, validés sur des portions de ligne jamais vues.",
                `R² ${fr(D.modeles[MN0[MN0.length - 1]], 2)} contre ${fr(D.modeles[MN0[0]], 2)} en test spatial ; ${cmpv("Explique")} tronçons « forts » expliqués par la vitesse.`]);
  const MN = Object.keys(D.modeles);
  const shortName = k => k.replace("Reference : loi puissance de la vitesse", "Loi de la vitesse").replace("Regression lineaire (splines)", "Régression").replace("Gradient Boosting robuste (mediane)", "GB robuste (retenu)").replace("Gradient Boosting (HGB)", "Gradient boosting");
  s.addChart(pres.charts.BAR, [{ name: "R²", labels: MN.map(shortName), values: MN.map(k => D.modeles[k]) }], {
    x: 0.45, y: 2.05, w: 4.6, h: 2.75, barDir: "bar", chartColors: [HEX.accent6, HEX.accent6, HEX.accent3, HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", dataLabelFontSize: 9, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 9, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: HEX.dk2, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "R² en test spatial (tronçons jamais vus)", titleFontSize: 11, titleFontFace: "+mn-lt", titleColor: HEX.dk1,
  });
  card(s, 5.3, 2.1, 2.05, 1.25, fr(cmpv("Explique")), "forts, mais normaux pour la vitesse : rien à réparer", HEX.accent3);
  card(s, 7.5, 2.1, 2.05, 1.25, fr(cmpv("Anomalie")), "anomalies cachées, vues par l'IA seule", HEX.accent4);
  card(s, 5.3, 3.5, 2.05, 1.25, fr(cmpv("Point chaud")), "points chauds confirmés par les deux méthodes", HEX.accent1);
  card(s, 7.5, 3.5, 2.05, 1.25, `${D.portions.gagne}/${D.portions.n}`, "portions de 1,2 km où le jumeau bat la référence", HEX.accent5);
  retenir(s, `Sans le jumeau, on enverrait des équipes sur ${cmpv("Explique")} tronçons qui vibrent seulement parce qu'on y roule vite.`);
  s.addNotes(`Deuxième hypothèse : la vitesse fausse la lecture. Décision : apprendre la vibration normale pour une vitesse donnée, avec un modèle qui ne sait pas où il se trouve, sinon il apprendrait les défauts comme normaux. On a comparé cinq modèles sur des portions de ligne jamais vues : le gradient boosting atteint un R² de ${fr(D.modeles[MN0[MN0.length - 1]], 2)} en test spatial, contre ${fr(D.modeles[MN0[0]], 2)} pour la loi de la vitesse, et ${fr(D.passages_r2, 2)} sur des passages jamais vus. On a retenu la version robuste, à peine en dessous : elle apprend la médiane, donc les chocs ne la tirent pas vers le haut. Conséquence concrète : ${cmpv("Explique")} tronçons qui vibrent fort sont en fait normaux pour leur vitesse, et ${cmpv("Anomalie")} anomalies étaient cachées.`);

  // ============================================================ 8. H3
  s = slide("H3 · Un vrai défaut revient à chaque passage", "Le classement de l'IA se reproduit, pas celui du brut");
  reasoning(s, ["Le niveau brut d'un tronçon varie d'un passage à l'autre.", "Un indicateur utile doit désigner les mêmes endroits si on recommence la mesure.",
                "Test-retest : couper les passages en deux moitiés indépendantes.", "Comparer les 20 tronçons les plus critiques de chaque moitié.",
                `L'IA retrouve ${D.fidelite.ia}/20 tronçons, le brut ${D.fidelite.vrms}/20.`]);
  img(s, "13_fidelite_test_retest.png", 0.45, 2.1, 9.1, 2.15, "Fidélité test-retest");
  bullets(s, [`Calibration du seuil : ${fr(D.fausses_alertes * 100, 1)} % de fausses alertes, ${fr(D.chocs_detectes * 100)} % des chocs détectés.`,
              "Top 10 stable : si on retire un des 4 critères du classement, 8 à 10 sites restent."], { x: 0.55, y: 4.3, w: 8.9, h: 0.55 }, 11);
  retenir(s, `Une mesure fiable donne deux fois la même réponse : l'IA ${D.fidelite.ia} fois sur 20, le brut ${D.fidelite.vrms}.`);
  s.addNotes(`Troisième hypothèse : un vrai défaut revient. Un indicateur utile doit désigner les mêmes endroits si on recommence la mesure. On a coupé les passages en deux moitiés indépendantes. Les 20 tronçons les plus critiques selon l'IA se retrouvent ${D.fidelite.ia} fois sur 20 d'une moitié à l'autre ; avec le niveau brut, seulement ${D.fidelite.vrms}. Le classement est donc fiable.`);

  // ============================================================ 9. H4
  s = slide("H4 · On peut détecter à bord, en direct", "Des agents par capteur, un coordinateur qui recoupe");
  reasoning(s, ["Envoyer tout le signal brut au sol coûte cher.", "Chaque capteur peut juger seul ; il faut recouper pour éviter les fausses alertes.",
                "Un agent par capteur et un coordinateur qui regarde qui a ressenti.", "Rejouer les passages, puis simuler un capteur qui dérive.",
                "9 zones P1, et aucune fausse zone avec la quarantaine."]);
  flow(s, [["2 071", "alertes des agents capteurs"], ["840", "évènements regroupés par passage et par endroit"], ["9", "zones P1 : défaut de voie habituel"]], 2.1, 1.05);
  card(s, 0.45, 3.35, 4.45, 1.35, "7 → 0", "fausses zones P1 quand un capteur dérive : 7 sans quarantaine, 0 avec", HEX.accent5);
  card(s, 5.1, 3.35, 4.45, 1.35, "8 / 9", "zones P1 des agents qui tombent dans notre top 10", HEX.accent3);
  retenir(s, "Les agents trouvent les mêmes défauts que l'analyse complète, et une panne de capteur ne crée pas de fausse alerte.");
  s.addNotes("Quatrième hypothèse : peut-on le faire à bord ? Chaque capteur a son agent, qui compare sa mesure à son jumeau et alerte seul. Un coordinateur recoupe : si les deux bogies ont ressenti, c'est la voie. Sur nos données, 2 071 alertes deviennent 840 évènements puis 9 zones de priorité 1, dont 8 tombent dans notre top 10. Et quand on simule un capteur qui dérive, la quarantaine évite toute fausse alerte.");

  // ============================================================ 10. methodologie + top 10
  sect("Résultat");
  s = slide("Méthodologie du classement", "De quatre méthodes à dix sites");
  flow(s, [["4 méthodes", "chacune signale des tronçons"], ["238", "tronçons signalés par au moins une"], ["40", "sites candidats (tronçons voisins regroupés)"],
           ["10", "classés sur 4 critères à poids égaux"], [`${N_INSP} + ${N_SURV}`, "à inspecter, à surveiller"]], 1.1, 1.0);
  const hdr = ["Rang", "PK (m)", "Décision", "Problème", "Preuve"].map(t => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }));
  const rows = SITES.map(t => [String(t.rang), `${fr(t.pk0)} – ${fr(t.pk1)}`,
    { text: t.decision, options: { bold: true, color: t.decision === "Inspecter" ? HEX.accent1 : HEX.dk2 } }, t.probleme,
    t.n_choc ? `chocs sur ${t.n_choc}/${t.n_pass} passages` : `aucun choc · ${t.n_al}/${t.n_pass} en alerte`]);
  s.addTable([hdr, ...rows], { x: 0.45, y: 2.25, w: 9.1, colW: [0.55, 1.35, 1.0, 3.6, 2.6], fontSize: 9, fontFace: THEME.bodyFontFace, color: HEX.dk1,
    border: { type: "solid", pt: 0.5, color: "D5DAE0" }, rowH: 0.22, valign: "middle", margin: 0.03 });
  retenir(s, "Critères : force, anomalie pour la vitesse, répétition, 2 bogies. Décision : un choc mesuré désigne la voie.");
  s.addNotes("Voici comment on passe à dix sites. Les quatre méthodes signalent 238 tronçons, regroupés en 40 sites candidats. On les classe sur quatre critères à poids égaux : la force, l'anomalie pour la vitesse, la répétition d'un passage à l'autre et la confirmation par les deux bogies. La décision dépend du type de problème : un choc mesuré désigne la voie, donc on inspecte ; une vibration expliquée par la vitesse, on surveille.");

  s = slide("Où sont les sites", "Là où chocs et vibration anormale coïncident, c'est la voie");
  img(s, "14_top10_sites.png", 0.45, 1.05, 9.1, 3.05, "Profil de la ligne et top 10");
  bullets(s, ["Chaque barre couvre 100 m. Au-dessus (rouge) : part des passages avec un choc. En dessous (orange) : part des passages plus forts que prévu pour la vitesse.",
              "Une barre haute des deux côtés, au même endroit : c'est la voie (sites 1 à 4). Chaque site a sa fiche de preuves dans le tableau de bord."],
    { x: 0.55, y: 4.15, w: 8.9, h: 0.7 }, 11);
  retenir(s, `${N_INSP} sites à inspecter en priorité, ${N_SURV} à surveiller sans intervention immédiate.`);
  s.addNotes("Cette vue montre toute la ligne. Au-dessus de l'axe, la part des passages avec un choc ; en dessous, la part des passages plus forts que ce que la vitesse explique. Quand les deux sont hauts au même endroit, c'est la voie : ce sont nos sites 1 à 4. Dans le tableau de bord, chaque site a sa fiche, construite avec ses propres mesures.");

  // ============================================================ 12. carbone
  sect("Impact et valeur");
  s = slide("Conséquences environnementales et carbone", "Mesuré avec CodeCarbon, sur le mix électrique français");
  const E = cout("énergie des sections"), G = cout("émissions des sections"), DUR = cout("durée des sections");
  card(s, 0.45, 1.12, 2.9, 1.3, `${fr(E, 0)} Wh`, `pour tout le notebook (${fr(DUR / 60, 0)} min de calcul)`, HEX.accent5);
  card(s, 3.55, 1.12, 2.9, 1.3, `${fr(G, 1)} g CO₂e`, "émissions de tout le notebook", HEX.accent5);
  card(s, 6.65, 1.12, 2.9, 1.3, `${fr(cout("énergie de l'apprentissage"), 2)} Wh`, `pour entraîner le jumeau (${fr(cout("apprentissage du jumeau"), 1)} s)`, HEX.accent5);
  card(s, 0.45, 2.6, 2.9, 1.3, `${fr(cout("taille du modèle"), 0)} ko`, "taille du modèle", HEX.accent3);
  card(s, 3.55, 2.6, 2.9, 1.3, `${fr(cout("prédiction d'une fenêtre isolée"), 1)} ms`, `par calcul à bord, pour ${fr(cout("durée de traversée"), 0)} ms de traversée d'un tronçon à 80 km/h`, HEX.accent3);
  card(s, 6.65, 2.6, 2.9, 1.3, `÷ ${fr(cout("réduction du volume"), 0)}`, `données envoyées au sol : ${fr(cout("alertes des agents"), 0)} ko d'alertes au lieu de ${fr(cout("signal brut"), 0)} Mo`, HEX.accent3);
  bullets(s, ["Choix assumé : un modèle léger plutôt qu'un réseau profond. Il tourne à bord, et on envoie des alertes, pas des données."],
    { x: 0.55, y: 4.12, w: 8.9, h: 0.6 }, 12);
  retenir(s, "L'IA la plus utile ici est aussi la plus sobre.");
  s.addNotes(`On a mesuré le coût. Tout le notebook consomme ${fr(E, 0)} wattheures, soit ${fr(G, 1)} gramme de CO2. Entraîner le jumeau prend moins de deux secondes. Le modèle pèse ${fr(cout("taille du modèle"), 0)} kilo-octets et calcule en 5 millisecondes, alors que le train met 900 millisecondes à traverser un tronçon : il tient à bord. Et en envoyant des alertes plutôt que le signal, on divise le volume transmis par 1 750.`);

  // ============================================================ 13. valeur ajoutee
  s = slide("Notre valeur ajoutée", "Ce qui distingue notre solution : un compromis rare");
  [["Fiable", HEX.accent5, `${D.fidelite.ia}/20`, `classement reproduit d'une moitié des passages à l'autre (${D.fidelite.vrms}/20 en brut) ; panne de capteur : 0 fausse alerte`],
   ["Explicable", HEX.accent3, "4 preuves", "chaque site dit qui l'a vu, combien de chocs, ressenti par les 2 bogies ou non, écart à la normale ; SHAP par site"],
   ["Embarquable", HEX.accent1, `${fr(cout("taille du modèle"), 0)} ko`, `${fr(cout("prédiction d'une fenêtre isolée"), 0)} ms par calcul pour ${fr(cout("durée de traversée"), 0)} ms de traversée ; ${fr(cout("réduction du volume"), 0)} fois moins de données envoyées ; ${fr(G, 1)} g CO₂e pour tout le notebook`]].forEach(([t, col, big, txt], i) => {
    const x = 0.45 + i * 3.08;
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.1, w: 2.94, h: 0.55, fill: { color: col }, line: { type: "none" }, objectName: "Entete " + t });
    s.addText(t, { x, y: 1.1, w: 2.94, h: 0.55, fontSize: 17, bold: true, color: HEX.lt1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Titre " + t });
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.65, w: 2.94, h: 2.45, fill: { color: HEX.lt2 }, line: { type: "none" }, objectName: "Fond " + t });
    s.addText(big, { x: x + 0.15, y: 1.8, w: 2.64, h: 0.7, fontSize: 28, bold: true, color: col, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "Chiffre " + t });
    s.addText(txt, { x: x + 0.18, y: 2.6, w: 2.58, h: 1.45, fontSize: 13, color: HEX.dk1, align: "center", valign: "top", margin: 0, isTextBox: true, objectName: "Preuve " + t });
  });
  s.addText("Ce qu'on ne prétend pas : être les meilleurs en précision brute, ni se transférer sans réglage à une autre rame.",
    { x: 0.45, y: 4.35, w: 9.1, h: 0.4, fontSize: 11.5, italic: true, color: C.text2, margin: 0, isTextBox: true, objectName: "Ce qu'on ne pretend pas" });
  retenir(s, "Fiable, explicable et assez léger pour tourner dans le train.");
  s.addNotes(`Ce qui distingue notre solution, c'est un compromis rare. Elle est fiable : son classement se reproduit ${D.fidelite.ia} fois sur 20. Explicable : chaque alerte dit qui l'a vue et pourquoi. Et embarquable : ${fr(cout("taille du modèle"), 0)} kilo-octets, 5 millisecondes par calcul. On ne prétend pas être les meilleurs partout : la précision brute n'est pas notre argument principal, et le passage à une autre rame demande une calibration.`);

  // ============================================================ 14. limites
  s = slide("Limites et perspectives", "Ce qu'on sait, et ce qu'il reste à prouver");
  s.addText("Limites", { x: 0.45, y: 1.1, w: 4.4, h: 0.38, fontSize: 15, bold: true, color: C.accent1, margin: 0, isTextBox: true });
  bullets(s, [
    "Seulement 2 jours de mesures.",
    `Autre rame : R² ≈ ${fr(D.transfert.transfert, 2)} sans réglage, ${fr(D.transfert["+"], 2)} avec une calibration par capteur.`,
    "Pas de vérité terrain : aucune inspection ne confirme encore nos sites.",
    "Le site 6 ne compte que 3 passages : confiance limitée.",
  ], { x: 0.45, y: 1.6, w: 4.4, h: 3.2 }, 14.5);
  s.addText("Perspectives", { x: 5.15, y: 1.1, w: 4.4, h: 0.38, fontSize: 15, bold: true, color: C.accent5, margin: 0, isTextBox: true });
  bullets(s, [
    `Faire inspecter les ${N_INSP} sites : c'est la vraie validation.`,
    "Ajouter des semaines de mesures pour suivre l'évolution des défauts.",
    "Calibrer automatiquement chaque nouvelle rame sur sa première heure.",
    "Embarquer les agents à bord et n'envoyer que les alertes.",
  ], { x: 5.15, y: 1.6, w: 4.4, h: 3.2 }, 14.5);
  retenir(s, `Prochaine étape : inspecter les ${N_INSP} sites, puis embarquer les agents.`);
  s.addNotes(`Nos limites : deux jours de mesures seulement, un transfert à une autre rame qui demande une calibration, et surtout pas encore de vérité terrain. La prochaine étape est donc simple : inspecter les ${N_INSP} sites. Ensuite, accumuler des semaines de mesures et embarquer les agents. Merci, nous sommes prêts pour vos questions.`);

  await pres.writeFile({ fileName: OUT });
  if (APPLY_THEME) { const { applyTheme } = require(APPLY_THEME); await applyTheme(OUT, THEME); }
  console.log(OUT);
})();
