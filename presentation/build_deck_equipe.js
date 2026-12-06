// Presentation interne a l'equipe : tout le notebook, dans l'ordre, avec ses figures (outputs/figures).
// Chiffres lus dans deck_data.json (python presentation/deck_data.py) et outputs/cout_calcul_energie.csv.
//   NODE_PATH=<dossier node_modules> APPLY_THEME_JS=<apply_theme.js> node presentation/build_deck_equipe.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const sizeOf = require("image-size").imageSize || require("image-size");

const HERE = __dirname;
const ROOT = path.join(HERE, "..");
const FIG = path.join(ROOT, "outputs", "figures");
const D = JSON.parse(fs.readFileSync(path.join(HERE, "deck_data.json"), "utf8"));
const OUT = process.env.DECK_OUT || path.join(HERE, "Presentation_Equipe_Notebook.pptx");
const APPLY_THEME = process.env.APPLY_THEME_JS;

// cout de calcul (section 12), lu tel quel
const COUT = {};
fs.readFileSync(path.join(ROOT, "outputs", "cout_calcul_energie.csv"), "utf8").split(/\r?\n/).slice(1).forEach(l => {
  const i = l.lastIndexOf(","); if (i > 0) COUT[l.slice(0, i).replace(/^"|"$/g, "")] = parseFloat(l.slice(i + 1));
});
const cout = k => { const key = Object.keys(COUT).find(x => x.startsWith(k)); return key ? COUT[key] : NaN; };

const THEME = {
  name: "Notebook equipe",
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

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";   // 10 x 5,625 pouces
  pres.title = "Le notebook expliqué à l'équipe";
  pres.subject = "Data Challenge IA PAU 2026, sujet Alstom";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "TITRE", background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.2, w: 8.8, h: 1.4, fontSize: 36, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.75, w: 8.8, h: 1.2, fontSize: 16, color: C.accent2, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "SECTION", background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.7, w: 8.8, h: 1.0, fontSize: 34, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.85, w: 8.8, h: 1.0, fontSize: 15, color: C.background2, valign: "top", margin: 0 }, text: "" } },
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
  const section = (title, sub) => {
    curSection = title;
    pres.addSection({ title });
    const s = pres.addSlide({ masterName: "SECTION", sectionTitle: title });
    s.addText(title, { placeholder: "title" });
    if (sub) s.addText(sub, { placeholder: "body" });
    return s;
  };
  const tag = (s, txt) => s.addText(txt, { x: 0.45, y: 0.12, w: 7, h: 0.26, fontSize: 10, bold: true, color: C.accent3, margin: 0, isTextBox: true, objectName: "Repere de section" });
  const retenir = (s, txt) => {
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 4.9, w: 10, h: 0.36, fill: { color: C.background2 }, line: { type: "none" }, objectName: "Bandeau a retenir" });
    s.addText([{ text: "À retenir  ", options: { bold: true, color: C.accent1 } }, { text: txt, options: { color: C.text1 } }],
      { x: 0.45, y: 4.9, w: 8.7, h: 0.36, fontSize: 12, valign: "middle", margin: 0, isTextBox: true, objectName: "A retenir" });
  };
  const bullets = (s, items, box, fs = 12) => s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
    { ...box, fontSize: fs, color: C.text1, valign: "top", paraSpaceAfter: 5, margin: 0, isTextBox: true, objectName: "Points cles" });
  const fit = (file, maxW, maxH) => {
    const d = sizeOf(path.join(FIG, file)), r = d.width / d.height;
    let w = maxW, h = w / r; if (h > maxH) { h = maxH; w = h * r; }
    return { w, h, r };
  };
  // diapo figure : large -> figure en haut et points en dessous ; etroite -> figure a gauche et points a droite
  const figSlide = (file, title, sub, pts, ret) => {
    const s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
    tag(s, sub); s.addText(title, { placeholder: "title" });
    const r = fit(file, 9.1, 3).r;
    if (r >= 2.4) {
      const f = fit(file, 9.1, pts.length > 3 ? 2.35 : 2.65);
      s.addImage({ path: path.join(FIG, file), x: (10 - f.w) / 2, y: 1.08, w: f.w, h: f.h, altText: title, objectName: "Figure du notebook" });
      bullets(s, pts, { x: 0.55, y: 1.2 + f.h, w: 8.9, h: 4.8 - (1.2 + f.h) }, 12);
    } else {
      const f = fit(file, 5.5, 3.7);
      s.addImage({ path: path.join(FIG, file), x: 0.45, y: 1.1 + (3.7 - f.h) / 2, w: f.w, h: f.h, altText: title, objectName: "Figure du notebook" });
      bullets(s, pts, { x: 0.45 + f.w + 0.3, y: 1.15, w: 9.55 - (0.45 + f.w + 0.3), h: 3.6 }, 12);
    }
    if (ret) retenir(s, ret);
    return s;
  };
  const card = (s, x, y, w, h, big, small, color) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: C.background2 }, line: { type: "none" }, objectName: "Carte chiffre" });
    s.addText(big, { x: x + 0.12, y: y + 0.08, w: w - 0.24, h: h * 0.5, fontSize: 24, bold: true, color: color || C.accent3, valign: "bottom", margin: 0, isTextBox: true, objectName: "Chiffre" });
    s.addText(small, { x: x + 0.12, y: y + h * 0.56, w: w - 0.24, h: h * 0.4, fontSize: 11, color: C.text2, valign: "top", margin: 0, isTextBox: true, objectName: "Legende chiffre" });
  };
  const flow = (s, steps, y, color) => {   // suite de boites reliees par des fleches
    const n = steps.length, gap = 0.22, w = (9.1 - gap * (n - 1)) / n;
    steps.forEach(([big, small], i) => {
      const x = 0.45 + i * (w + gap);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 1.05, rectRadius: 0.08, fill: { color: i === n - 1 ? (color || C.accent1) : C.background2 }, line: { type: "none" }, objectName: "Etape" });
      s.addText(big, { x, y: y + 0.08, w, h: 0.5, fontSize: 20, bold: true, align: "center", valign: "middle", color: i === n - 1 ? C.background1 : C.text1, margin: 0, isTextBox: true, objectName: "Etape chiffre" });
      s.addText(small, { x: x + 0.05, y: y + 0.56, w: w - 0.1, h: 0.45, fontSize: 10, align: "center", valign: "top", color: i === n - 1 ? C.background1 : C.text2, margin: 0, isTextBox: true, objectName: "Etape texte" });
      if (i < n - 1) s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: x + w + 0.04, y: y + 0.42, w: 0.14, h: 0.22, rotate: 90, fill: { color: C.accent6 }, line: { type: "none" }, objectName: "Fleche" });
    });
  };

  // ============================================================ 0. titre et fil rouge
  pres.addSection({ title: "Introduction" }); curSection = "Introduction";
  let s = pres.addSlide({ masterName: "TITRE", sectionTitle: "Introduction" });
  s.addText("Le notebook, section par section", { placeholder: "title" });
  s.addText(`Présentation interne à l'équipe · du signal brut au top 10 des sites · ${D.n_capteurs} capteurs, ${fr(D.n_echantillons / 1e6, 1)} millions de mesures, ${fr(D.longueur_km, 1)} km de ligne`, { placeholder: "body" });

  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Introduction" });
  tag(s, "Le fil rouge"); s.addText("Ce que fait le notebook, en une ligne", { placeholder: "title" });
  flow(s, [["Données", "§2–3 charger, nettoyer, GPS corrigé"], ["Cible", "§5 fenêtres de 20 m, Vrms et a_peak"], ["Statistique", "§6 chocs, score par tronçon"],
           ["Jumeau IA", "§7–8 vibration normale pour la vitesse"], ["Agents", "§10 alertes embarquées"], ["Top 10", "§11 où envoyer une équipe"]], 1.35);
  bullets(s, [
    "Le code lourd est dans alstom_vib.py : le notebook l'importe (import alstom_vib as av) et se lit comme un raisonnement.",
    "Chaque méthode est validée sur des données jamais vues (passages ou portions de ligne retirés).",
    "Les livrables (carte, tableau de bord, note) sont générés à partir des résultats : aucun chiffre recopié à la main.",
  ], { x: 0.55, y: 2.75, w: 8.9, h: 1.9 }, 13);
  retenir(s, "Quatre méthodes indépendantes (statistique, jumeau, chocs, agents) convergent vers une seule liste de 10 sites.");

  // ============================================================ 2–4. données, qualité, exploration
  section("Données et qualité", "§2 chargement · §3 qualité et nettoyage · §4 analyse exploratoire");
  figSlide("01_deroule_essai.png", "Deux jours d'essais, deux rames", "§2 · Chargement des données", [
    `${D.n_capteurs} capteurs moteur, ${fr(D.n_echantillons / 1e6, 1)} millions de mesures à 200 Hz.`,
    `${D.n_passages} passages sur ${fr(D.longueur_km, 1)} km : ${D.passes_par_rame["1"]} pour la rame 1, ${D.passes_par_rame["2"]} pour la rame 2.`,
    "On ne garde que les colonnes utiles : accéléromètres, GPS, vitesse.",
  ], "Les données Alstom sont confidentielles : elles ne sont pas sur GitHub (dossier data/ ignoré).");
  figSlide("02_glitch_gps.png", "L'accéléromètre corrige le GPS", "§3 · Qualité et nettoyage", [
    "Le GPS annonce parfois une vitesse alors que le capteur ne vibre pas : on croit le capteur.",
    "18 231 points GPS contredits, 4 503 positions corrigées, 13 133 comblées.",
    "Le temps est reconstruit à 200 Hz : l'horloge du boîtier a des doublons et des sauts.",
  ], "On ne fait pas confiance aux données brutes : chaque position est vérifiée par le capteur.");
  figSlide("03_couverture.png", "Ce que chaque capteur voit vraiment", "§3 · Couverture et audit des voies", [
    "Le vendredi, les boîtiers B2 de la rame 2 n'enregistrent qu'au-delà d'environ 15 km/h : démarrages et arrêts vus par B1 seulement.",
    "Le samedi, la rame 1 parcourt toute la ligne.",
    "Audit des autres voies (2ᵉ accéléromètre, gyromètre) : unités, saturation, voies mortes.",
  ], "On sait où il manque des données avant d'interpréter un tronçon.");
  figSlide("03b_spectres_acc1_acc2.png", "Les 2 accéléromètres d'un boîtier diffèrent", "§3 · Audit des voies", [
    "Accéléromètre 1 : des raies marquées (jusqu'à ×7 le niveau médian du spectre), modes de bogie et rotation du moteur.",
    "Accéléromètre 2 : un spectre presque plat (×1,4), sans contenu fréquentiel exploitable ; son niveau reste utile (vitesse, endroit).",
    "Aucune voie ne sature : les pics mesurés sont réels.",
  ], "On a audité chaque voie avant de s'en servir : l'accéléromètre 1 porte l'information, le 2 seulement un niveau.");
  figSlide("00_exploration.png", "Premier regard sur les fenêtres de 20 m", "§4 · Analyse exploratoire", [
    "Statistiques descriptives, valeurs manquantes, doublons, distributions et corrélations.",
    "La vitesse pèse lourd sur le niveau vibratoire : c'est ce qui motive le jumeau numérique (§7).",
  ], "Vibrer fort ne veut pas dire défaut : il faut d'abord retirer l'effet de la vitesse.");

  // ============================================================ 5. cible
  section("Construire la cible", "§5 filtrage, découpage en tronçons, indicateurs");
  figSlide("04_spectres.png", "On garde la vibration subie par le moteur", "§5 · Choix du filtrage", [
    "Sous 1 Hz : traction, freinage, mouvements de caisse, gravité. Ce n'est pas la vibration du moteur.",
    "Filtre passe-haut à 2 Hz, choisi en lisant les spectres.",
  ], "Le filtrage est justifié par les données, pas choisi au hasard.");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§5 · Découpage et indicateurs"); s.addText("La ligne coupée en tronçons de 20 m", { placeholder: "title" });
  card(s, 0.45, 1.2, 2.9, 1.2, fr(D.n_troncons), "tronçons de 20 m sur la ligne");
  card(s, 3.55, 1.2, 2.9, 1.2, fr(D.n_fenetres), "fenêtres : un capteur qui traverse un tronçon pendant un passage");
  card(s, 6.65, 1.2, 2.9, 1.2, "3", "indicateurs par fenêtre");
  bullets(s, [
    "Vrms : la vibration moyenne sur la fenêtre (en g), sur les trois axes filtrés.",
    "a_peak : le pic le plus fort de la fenêtre (en g).",
    "Facteur de crête = a_peak / Vrms : un pic que le niveau moyen n'explique pas, c'est un choc.",
    "Par tronçon et par sens : médianes et P90 sur tous les passages.",
  ], { x: 0.55, y: 2.65, w: 8.9, h: 2.1 }, 13);
  retenir(s, "Tout le reste du notebook raisonne sur ces fenêtres de 20 m.");

  // ============================================================ 6. statistique
  section("Étude statistique", "§6 la méthode « classique » : chocs, régimes, score par tronçon");
  figSlide("05_seuils_chocs.png", "Un choc doit être fort ET impulsif", "§6 · Seuils de choc", [
    "Fort : a_peak au-dessus de la médiane + 4 écarts robustes (MAD), soit environ 1,23 g.",
    "Impulsif : facteur de crête ≥ 4.",
    "Un choc est « habituel » s'il revient sur au moins 50 % des passages.",
  ], "Deux conditions à la fois : on évite de prendre une forte vibration pour un choc.");
  figSlide("06_regimes.png", "Chaque fenêtre reçoit un régime", "§6 · Régimes de fonctionnement", [
    "Par priorité : choc habituel, choc ponctuel, comportement rare (forêt d'isolement, 1 % des fenêtres), puis régimes normaux.",
    "On sait ainsi quelle part du trajet est anormale, et pourquoi.",
  ], "Le régime résume une fenêtre en un mot lisible par le métier.");
  figSlide("07_profils_ligne.png", "Le long de la ligne, quelques endroits ressortent", "§6 · Profils et score statistique", [
    "Score = moyenne de trois rangs : niveau vibratoire, chocs (P90 a_peak), dommage.",
    "34 tronçons ont des chocs habituels, 84 une vibration forte récurrente.",
    "Test de robustesse : les résultats changent peu quand on bouge les paramètres.",
  ], "La statistique repère où ça secoue, mais ne dit pas encore si la vitesse l'explique.");

  // ============================================================ 7–8. jumeau
  section("Jumeau numérique (IA)", "§7 apprendre la vibration normale · §8 détecter ce qui s'en écarte");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§7 · Cinq modèles comparés"); s.addText("Le gradient boosting bat la loi de la vitesse", { placeholder: "title" });
  const MN = Object.keys(D.modeles), MV = MN.map(k => D.modeles[k]);
  const shortName = k => k.replace("Reference : loi puissance de la vitesse", "Loi de la vitesse").replace("Regression lineaire (splines)", "Régression (splines)").replace("Gradient Boosting robuste (mediane)", "GB robuste (retenu)").replace("Gradient Boosting (HGB)", "Gradient boosting");
  s.addChart(pres.charts.BAR, [{ name: "R² test spatial", labels: MN.map(shortName), values: MV }], {
    x: 0.45, y: 1.05, w: 5.2, h: 3.7, barDir: "bar", chartColors: [HEX.accent6, HEX.accent6, HEX.accent3, HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", dataLabelFontSize: 10, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: HEX.dk2, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "R² en test spatial (tronçons jamais vus)", titleFontSize: 12, titleFontFace: "+mn-lt", titleColor: HEX.dk1,
  });
  bullets(s, [
    "Le modèle apprend la vibration normale à partir de la vitesse, de l'accélération, du sens et de la position du capteur (bogie, moteur).",
    "Aucune variable de position (ni PK, ni coordonnées) : sinon il apprendrait les défauts comme « normaux ».",
    `Passages jamais vus : R² = ${fr(D.passages_r2, 2)}. Portions de 1,2 km retirées : il bat la référence ${D.portions.gagne} fois sur ${D.portions.n}.`,
  ], { x: 5.95, y: 1.15, w: 3.6, h: 3.6 }, 12);
  retenir(s, "Le jumeau sait ce qui est normal pour une vitesse donnée, sans savoir où il se trouve.");
  figSlide("08_performance_modeles.png", "Réel contre prédit, sur des données jamais vues", "§7 · Validation", [
    "Validation honnête : toujours sur des passages ou des portions retirés de l'apprentissage.",
    "La courbure GPS a été retirée : elle servait d'empreinte de l'endroit (contrôle de fuite).",
  ], "On ne mesure jamais la performance sur ce que le modèle a déjà vu.");
  figSlide("08b_deux_rames.png", "Une autre rame : il faut recalibrer", "§7 · Transfert à l'autre rame", [
    `Appliqué tel quel à la rame du samedi : R² ≈ ${fr(D.transfert.transfert, 2)}.`,
    `Avec un facteur par capteur, estimé sur la première heure : R² = ${fr(D.transfert["+"], 2)}.`,
    "C'est une limite écrite dans le notebook.",
  ], "Le modèle se transfère, à condition d'une courte calibration par capteur.");
  figSlide("09_facteurs.png", "Ce qui fait vibrer : surtout la vitesse", "§7 · Explicabilité", [
    "Importance par permutation : la vitesse domine, puis le bogie du capteur, la rame et le moteur ; l'accélération pèse peu.",
    "À droite : le niveau attendu monte avec la vitesse, avec un pic vers 75–80 km/h (voir le diagramme de Campbell).",
  ], "Le modèle s'appuie sur des causes physiques, pas sur des artefacts.");
  figSlide("09b_shap.png", "SHAP : la contribution de chaque variable, fenêtre par fenêtre", "§7 · Explicabilité SHAP", [
    "Pour chaque fenêtre, SHAP décompose le niveau attendu : une référence, puis un facteur par variable.",
    "Plus fin que l'importance globale : on peut expliquer une prédiction précise (utile pour les sites, §11).",
  ], "On peut dire pourquoi le jumeau attend tel niveau, à tel endroit.");
  figSlide("11_campbell.png", `Une raie de rotation qui s'amplifie vers ${fr(D.raie.v)} km/h`, "§7 · Diagramme de Campbell", [
    "Spectre en fonction de la vitesse : une raie oblique vient d'une pièce en rotation.",
    `Au-delà d'environ ${fr(D.raie.v)} km/h, cette raie s'amplifie : c'est l'effet de la vitesse que le jumeau retire.`,
  ], "L'effet de la vitesse a une origine mécanique identifiable.");
  figSlide("13_fidelite_test_retest.png", `L'IA désigne les mêmes tronçons ${D.fidelite.ia} fois sur 20`, "§8 · Anomalies et fidélité", [
    "z = écart standardisé entre le mesuré et ce que le jumeau attend ; z ≥ 2 = plus fort que prévu pour la vitesse.",
    `Calibration : ${fr(D.fausses_alertes * 100, 1)} % de fausses alertes, ${fr(D.chocs_detectes * 100)} % des chocs détectés.`,
    `On coupe les passages en deux moitiés : le top 20 de l'IA se retrouve ${D.fidelite.ia}/20, contre ${D.fidelite.vrms}/20 pour le Vrms brut.`,
  ], "Une mesure fiable donne la même réponse deux fois : c'est le cas de l'IA, pas du brut.");

  // ============================================================ 9. comparaison
  section("Statistique contre jumeau", "§9 les deux méthodes, tronçon par tronçon");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§9 · Croisement des deux méthodes"); s.addText("Ce que l'IA ajoute à la statistique", { placeholder: "title" });
  const CMPK = Object.keys(D.comparaison), cmpv = k => D.comparaison[CMPK.find(x => x.startsWith(k))];
  card(s, 0.45, 1.15, 2.15, 1.25, fr(cmpv("Point chaud")), "points chauds confirmés par les deux méthodes", HEX.accent1);
  card(s, 2.75, 1.15, 2.15, 1.25, fr(cmpv("Explique")), "forts, mais expliqués par la vitesse : rien à réparer", HEX.accent3);
  card(s, 5.05, 1.15, 2.15, 1.25, fr(cmpv("Anomalie")), "anomalies vues par l'IA seule", HEX.accent4);
  card(s, 7.35, 1.15, 2.2, 1.25, fr(cmpv("Accord")), "tronçons normaux pour les deux", HEX.accent6);
  const f10 = fit("10_comparaison_stat_ia.png", 9.1, 2.2);
  s.addImage({ path: path.join(FIG, "10_comparaison_stat_ia.png"), x: (10 - f10.w) / 2, y: 2.55, w: f10.w, h: f10.h, altText: "Comparaison statistique et jumeau", objectName: "Figure du notebook" });
  retenir(s, "L'IA évite d'envoyer une équipe sur des tronçons qui vibrent seulement parce qu'on y roule vite.");

  // ============================================================ 10. agents
  section("Système multi-agent embarqué", "§10 un agent par capteur, un coordinateur qui recoupe");
  figSlide("12_agents_nuit.png", "Des milliers d'alertes réduites à quelques zones sûres", "§10 · Agents embarqués", [
    "Chaque agent capteur compare sa mesure à son jumeau et à ses seuils de choc, et alerte seul.",
    "Le coordinateur regroupe les alertes d'un même passage et regarde qui a ressenti : 2 bogies → voie ; un seul capteur → capteur suspect.",
    "Test de panne : un capteur qui dérive donne 7 fausses zones P1 sans quarantaine, aucune avec.",
  ], "2 071 alertes → 840 évènements → 9 zones P1, et une panne de capteur ne crée pas de fausse alerte.");

  // ============================================================ 11. top 10
  section("Top 10 des sites", "§11 la réponse au client : où envoyer une équipe, et sur quelle preuve");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§11 · Le chemin vers 10 sites"); s.addText("De quatre méthodes à une seule liste", { placeholder: "title" });
  flow(s, [["4 méthodes", "statistique, jumeau, chocs, agents"], ["238", "tronçons signalés par au moins une"], ["40", "sites candidats (tronçons voisins regroupés)"], ["10", "classés sur 4 critères à poids égaux"], ["6 + 4", "à inspecter, à surveiller"]], 1.3);
  bullets(s, [
    "Les 4 critères, entre 0 et 1 : sévérité, anomalie pour la vitesse, répétition d'un passage à l'autre, confirmation par les 2 bogies.",
    "La décision dépend du type de problème : un choc mesuré (ou une vibration anormale pour la vitesse) désigne la voie → inspecter.",
    "Stabilité : si on retire un des 4 critères, 8 à 10 des sites restent dans le top 10.",
  ], { x: 0.55, y: 2.65, w: 8.9, h: 2.1 }, 13);
  retenir(s, "Le classement est reproductible et chaque décision suit une règle lisible.");

  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§11 · Le top 10"); s.addText("Les 10 sites, du plus urgent au moins urgent", { placeholder: "title" });
  const hdr = ["Rang", "PK (m)", "Décision", "Problème", "Confiance", "Alertes / passages"].map(t => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }));
  const rows = D.sites.map(t => [String(t.rang), `${fr(t.pk0)} – ${fr(t.pk1)}`,
    { text: t.decision, options: { bold: true, color: t.decision === "Inspecter" ? HEX.accent1 : HEX.dk2 } }, t.probleme, t.confiance, `${t.n_al} / ${t.n_pass}`]);
  s.addTable([hdr, ...rows], { x: 0.45, y: 1.05, w: 9.1, colW: [0.6, 1.5, 1.1, 3.6, 1.0, 1.3], fontSize: 10, fontFace: THEME.bodyFontFace, color: HEX.dk1,
    border: { type: "solid", pt: 0.5, color: "D5DAE0" }, rowH: 0.3, valign: "middle", margin: 0.04 });
  retenir(s, "6 sites à inspecter (chocs ou vibration anormale), 4 à surveiller.");
  figSlide("14_top10_sites.png", "Où sont les sites : le profil de la ligne", "§11 · Profil de la ligne", [
    "Chaque barre couvre 100 m. Au-dessus (rouge) : part des passages avec un choc. En dessous (orange) : part des passages plus forts que prévu (z ≥ 2).",
    "Une barre haute des deux côtés au même endroit : c'est la voie (sites 1 à 4).",
  ], "Les sites à inspecter sont là où chocs et anomalie coïncident.");
  figSlide("15_shap_sites.png", "Pourquoi ces sites : SHAP, site par site", "§11 · Explication des sites", [
    "Pour chaque site à inspecter : ce que le jumeau attend (référence, vitesse, traction, sens, capteur), comparé au mesuré.",
    "Si le mesuré dépasse nettement l'attendu, la vitesse n'explique pas le niveau : c'est la voie.",
  ], "Chaque site du top 10 a une explication chiffrée.");

  // ============================================================ 12. cout
  section("Coût de calcul et environnement", "§12 énergie mesurée, coût du modèle, volume transmis");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§12 · Mesuré avec CodeCarbon (mix électrique français)"); s.addText("Une IA sobre, qui tient dans le train", { placeholder: "title" });
  const E = cout("énergie des sections"), G = cout("émissions des sections"), DUR = cout("durée des sections");
  card(s, 0.45, 1.15, 2.9, 1.3, `${fr(E, 0)} Wh`, `tout le notebook (§1 à 11, ${fr(DUR / 60, 0)} min de calcul)`, HEX.accent5);
  card(s, 3.55, 1.15, 2.9, 1.3, `${fr(G, 1)} g CO₂e`, "émissions de tout le notebook", HEX.accent5);
  card(s, 6.65, 1.15, 2.9, 1.3, `${fr(cout("énergie de l'apprentissage"), 2)} Wh`, `apprentissage du jumeau (${fr(cout("apprentissage du jumeau"), 1)} s)`, HEX.accent5);
  card(s, 0.45, 2.65, 2.9, 1.3, `${fr(cout("taille du modèle"), 0)} ko`, "taille du modèle", HEX.accent3);
  card(s, 3.55, 2.65, 2.9, 1.3, `${fr(cout("prédiction d'une fenêtre isolée"), 1)} ms`, `par prédiction à bord, pour ${fr(cout("durée de traversée"), 0)} ms de traversée d'un tronçon à 80 km/h`, HEX.accent3);
  card(s, 6.65, 2.65, 2.9, 1.3, `÷ ${fr(cout("réduction du volume"), 0)}`, `données à transmettre : ${fr(cout("alertes des agents"), 0)} ko d'alertes au lieu de ${fr(cout("signal brut"), 0)} Mo de signal`, HEX.accent3);
  bullets(s, ["Le modèle tourne bien plus vite que le train ne roule : il peut calculer en direct, à bord."], { x: 0.55, y: 4.15, w: 8.9, h: 0.6 }, 12);
  retenir(s, "La partie IA la plus utile est aussi la plus sobre : un petit modèle qui envoie des alertes, pas des données.");

  // ============================================================ 13. conclusions + annexes
  section("Conclusions et annexes", "§13 ce qu'on retient, les limites · annexes A à E");
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§13 · Conclusions"); s.addText("Ce que le jumeau apporte, et ce qu'il reste à prouver", { placeholder: "title" });
  s.addText("Ce qu'on a montré", { x: 0.45, y: 1.1, w: 4.4, h: 0.35, fontSize: 14, bold: true, color: C.accent5, margin: 0, isTextBox: true });
  bullets(s, [
    "Les vibrations viennent de la voie : les 2 bogies ressentent le même choc, 11 m plus loin.",
    "Le jumeau retire l'effet de la vitesse : 159 tronçons « forts » ne sont pas des défauts.",
    `Son classement se reproduit : ${D.fidelite.ia}/20 contre ${D.fidelite.vrms}/20 en brut.`,
    "Le top 10 est stable et chaque site est expliqué.",
  ], { x: 0.45, y: 1.5, w: 4.4, h: 3.2 }, 12);
  s.addText("Limites", { x: 5.15, y: 1.1, w: 4.4, h: 0.35, fontSize: 14, bold: true, color: C.accent1, margin: 0, isTextBox: true });
  bullets(s, [
    "Seulement 2 jours de mesures.",
    `Transfert à l'autre rame : R² ≈ ${fr(D.transfert.transfert, 2)} sans calibration, ${fr(D.transfert["+"], 2)} avec.`,
    "Effet de la vitesse mesuré sur peu de tronçons.",
    "Pas de vérité terrain : aucune inspection ne confirme encore les sites.",
  ], { x: 5.15, y: 1.5, w: 4.4, h: 3.2 }, 12);
  retenir(s, "Prochaine étape : faire inspecter les 6 sites pour valider sur le terrain.");
  figSlide("05b_chocs_kurtosis_acc2.png", "Annexe A · Kurtosis oui, 2ᵉ accéléromètre non", "Annexes", [
    "La kurtosis confirme le critère d'impulsivité : médiane 13,8 dans les fenêtres de choc, contre 0,16 ailleurs.",
    "Elle repère aussi 851 fenêtres impulsives hors chocs : des impacts plus faibles, à suivre.",
    "Le 2ᵉ accéléromètre ne confirme que 5 des 430 chocs : il ne voit pas les zones de choc.",
  ], "La confirmation d'un choc de voie vient des deux bogies, pas du 2ᵉ accéléromètre.");
  figSlide("06b_redondance_indicateurs.png", "Annexe C · Quels indicateurs disent la même chose", "Annexes", [
    "Corrélation de Spearman entre indicateurs, fenêtre par fenêtre.",
    "On évite d'empiler dans un score des indicateurs redondants.",
  ], "Chaque indicateur gardé apporte une information différente.");
  figSlide("08b_portions_difficiles.png", "Annexe E · Améliorer le jumeau sans tricher", "Annexes", [
    "Trois expériences : retirer les chocs de l'apprentissage, regarder les portions difficiles, tester de nouvelles variables une à une.",
    "Toujours comparées au modèle de base, sur les mêmes plis de validation.",
  ], "Une amélioration n'est gardée que si elle tient sur des données jamais vues.");

  // ============================================================ 14. livrables
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: curSection });
  tag(s, "§14 · Livrables"); s.addText("Tout est généré à partir des résultats", { placeholder: "title" });
  const cap = path.join(HERE, "capture_carte.png");
  if (fs.existsSync(cap)) { const d = sizeOf(cap), r = d.width / d.height; let h = 3.6, w = h * r; if (w > 5.6) { w = 5.6; h = w / r; }
    s.addImage({ path: cap, x: 0.45, y: 1.1, w, h, altText: "Capture du tableau de bord", objectName: "Capture tableau de bord" }); }
  bullets(s, [
    "Tableau de bord (outputs/tableau_de_bord.html) : carte détaillée, direct, note de synthèse ; deux publics, métier et IA.",
    "Fiches dynamiques : sites, zones des agents, tronçons, arrêts, chacun avec ses propres preuves.",
    "Note de synthèse, modèle sauvegardé (modeles/), exports CSV dans outputs/.",
    "EXPLICATION_NOTEBOOK.md : la version texte de cette présentation.",
  ], { x: 6.3, y: 1.15, w: 3.25, h: 3.6 }, 12);
  retenir(s, "Relancer le notebook régénère tous les chiffres et toutes les figures.");

  await pres.writeFile({ fileName: OUT });
  if (APPLY_THEME) { const { applyTheme } = require(APPLY_THEME); await applyTheme(OUT, THEME); }
  console.log(OUT);
})();
