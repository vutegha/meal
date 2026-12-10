// Pitch deck Trasséo en PowerPoint, reconstruit à partir du deck Slides (16 diapos).
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.APPLY_THEME || "./apply_theme.js");

const HEX = {
  kivu: "0F5F58", lagon: "1A9C91", mangue: "E59A2F", encre: "17242A", brume: "EEF3F2",
  blanc: "FFFFFF", texte: "44535A", clair: "BFD8D5", menthe: "9FD3CC", gris: "9AAAA8",
  carteSombre: "13706A", bordSombre: "2A8079", bord: "DCE6E4", surligne: "FDF1E0", source: "6B7B80",
};
const THEME = {
  name: "Trasséo",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: HEX.encre, lt1: HEX.blanc, dk2: HEX.kivu, lt2: HEX.brume,
    accent1: HEX.kivu, accent2: HEX.lagon, accent3: HEX.mangue, accent4: HEX.menthe,
    accent5: HEX.texte, accent6: HEX.clair, hlink: HEX.lagon, folHlink: HEX.kivu,
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13,333 × 7,5 po
pres.title = "Trasséo — Pitch deck";
pres.author = "LED Initiatives SARL";
pres.company = "LED Initiatives SARL (LedInX)";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const S = pres.ShapeType;

const W = 13.333, X0 = 0.8, CW = W - 2 * X0;

// ---------- Dispositions (layouts) ----------
function layout(name, bg, eyebrowColor, titleColor, numColor) {
  pres.defineSlideMaster({
    title: name,
    background: { color: bg },
    objects: [
      { placeholder: { options: { name: "eyebrow", type: "body", x: X0, y: 0.55, w: CW, h: 0.35, fontSize: 12, bold: true,
        color: eyebrowColor, charSpacing: 3, margin: 0, valign: "top" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.95, w: CW, h: 1.05, fontSize: 30, bold: true,
        color: titleColor, fontFace: THEME.headFontFace, margin: 0, valign: "top", align: "left" }, text: "" } },
    ],
    slideNumber: { x: W - 1.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: numColor, align: "right" },
  });
}
layout("Contenu clair", HEX.blanc, C.accent2, C.text1, HEX.source);
layout("Contenu brume", HEX.brume, C.accent2, C.text1, HEX.source);
layout("Contenu sombre", HEX.kivu, C.accent3, C.background1, HEX.clair);
pres.defineSlideMaster({ title: "Couverture", background: { color: HEX.kivu }, objects: [] });
pres.defineSlideMaster({ title: "Fin", background: { color: HEX.mangue }, objects: [] });

// ---------- Aides ----------
function head(slide, eyebrow, title) {
  slide.addText(eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  slide.addText(title, { placeholder: "title" });
}
function card(slide, x, y, w, h, { dark = false, brume = false, border = null, name = "Carte" } = {}) {
  slide.addShape(S.roundRect, {
    x, y, w, h, rectRadius: 0.12, objectName: name,
    fill: { color: dark ? HEX.carteSombre : brume ? HEX.brume : HEX.blanc },
    line: { color: border || (dark ? HEX.bordSombre : HEX.bord), width: border ? 2.5 : 1 },
  });
}
function txt(slide, text, o) {
  slide.addText(text, Object.assign({ isTextBox: true, margin: 0, valign: "top", fontSize: 14, color: C.accent5 }, o));
}
function source(slide, text, dark = false) {
  txt(slide, text, { x: X0, y: 6.85, w: CW - 0.8, h: 0.4, fontSize: 10, color: dark ? C.accent6 : HEX.source, valign: "bottom", objectName: "Source" });
}

const sections = [
  ["Le problème et la réponse", ["cover", "probleme", "solution", "produit", "ia"]],
  ["Marché, concurrence, modèle", ["marche", "concurrence", "comparatif", "modele"]],
  ["Stratégie et avancement", ["gtm", "etat"]],
  ["Prévisions, équipe, levée", ["previsions", "scenarios", "equipe", "levee", "contact"]],
];
const sectionOf = {};
for (const [t, ids] of sections) ids.forEach((id) => (sectionOf[id] = t));
const started = new Set();
function newSlide(id, masterName) {
  const sec = sectionOf[id];
  if (!started.has(sec)) { pres.addSection({ title: sec }); started.add(sec); }
  return pres.addSlide({ masterName, sectionTitle: sec });
}

// ---------- 1. Couverture ----------
{
  const s = newSlide("cover", "Couverture");
  txt(s, "PITCH · DÉCEMBRE 2026", { x: X0, y: 0.8, w: 8, h: 0.4, fontSize: 12, bold: true, color: C.accent3, charSpacing: 3 });
  txt(s, [
    { text: "Trass", options: { color: C.background1 } },
    { text: "é", options: { color: C.accent3 } },
    { text: "o", options: { color: C.background1 } },
  ], { x: X0, y: 1.35, w: 8, h: 1.4, fontSize: 72, bold: true, fontFace: THEME.headFontFace, objectName: "Logo texte" });
  txt(s, "Tout le cycle MEAL dans un seul outil, du projet à la décision. Vous pilotez, Trasséo fait le travail lourd.",
    { x: X0, y: 2.95, w: 8.4, h: 1.3, fontSize: 24, color: C.background1 });
  txt(s, "Plateforme de suivi-évaluation, redevabilité et apprentissage pour les ONG, agences et entreprises d’Afrique francophone",
    { x: X0, y: 5.6, w: 10, h: 0.7, fontSize: 15, color: C.accent6 });
  txt(s, "LED Initiatives SARL (LedInX) · Kinshasa · Goma · traceo.ledinitiatives.com",
    { x: X0, y: 6.4, w: 10, h: 0.35, fontSize: 12, color: C.accent6 });
  // motif : boucle MEAL (quatre arcs autour d'un point)
  const cx = 10.9, cy = 2.4, r = 1.25;
  [[200, 250], [290, 340], [20, 70], [110, 160]].forEach(([a, b], i) => {
    s.addShape(S.blockArc, { x: cx - r, y: cy - r, w: 2 * r, h: 2 * r, angleRange: [a, b], arcThicknessRatio: 0.22,
      fill: { color: i === 3 ? HEX.mangue : HEX.lagon }, line: { color: i === 3 ? HEX.mangue : HEX.lagon, width: 0 }, objectName: "Boucle MEAL" });
  });
  s.addShape(S.ellipse, { x: cx - 0.22, y: cy - 0.22, w: 0.44, h: 0.44, fill: { color: HEX.mangue }, line: { color: HEX.mangue, width: 0 }, objectName: "Point" });
  s.addNotes("Trasséo est déjà en ligne : la démo publique tourne sur une organisation de 10 projets. Nous cherchons 150 000 $ pour passer de l’outil construit à l’entreprise rentable en 2029.");
}

// ---------- 2. Problème ----------
{
  const s = newSlide("probleme", "Contenu clair");
  head(s, "Le problème", "Le suivi-évaluation se fait encore dans Excel, Word et WhatsApp");
  const items = [
    ["Ressaisies", "Les mêmes données passent de l’outil de collecte au tableau des indicateurs, puis au rapport du bailleur. Erreurs de cumul et retards."],
    ["Outils partiels", "Kobo collecte sans cadre logique ni rapports. Les suites complètes sont chères, facturées par utilisateur, en anglais."],
    ["Plaintes non tracées", "Les bailleurs exigent un mécanisme de plaintes fiable. Il est souvent tenu dans un cahier ou un groupe WhatsApp."],
    ["Des jours de rédaction", "TdR, rapports mensuels et narratifs réécrits à la main alors que les données existent déjà dans le projet."],
  ];
  const gap = 0.3, w = (CW - 3 * gap) / 4, y = 2.35, h = 3.4;
  items.forEach(([t, d], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { name: `Douleur ${i + 1}` });
    s.addShape(S.ellipse, { x: x + 0.3, y: y + 0.3, w: 0.42, h: 0.42, fill: { color: HEX.mangue }, line: { color: HEX.mangue, width: 0 } });
    txt(s, String(i + 1), { x: x + 0.3, y: y + 0.3, w: 0.42, h: 0.42, fontSize: 14, bold: true, color: C.text1, align: "center", valign: "middle" });
    txt(s, t, { x: x + 0.3, y: y + 0.9, w: w - 0.6, h: 0.65, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.3, y: y + 1.65, w: w - 0.6, h: h - 1.8, fontSize: 14 });
  });
  txt(s, "Le tout avec une connexion intermittente, des paiements en mobile money et des équipes francophones.",
    { x: X0, y: 6.0, w: CW, h: 0.5, fontSize: 16, bold: true, color: C.accent1 });
  s.addNotes("Quatre douleurs que nous voyons dans nos missions de conseil MEAL en RDC. Le contexte aggrave tout : terrain enclavé, connexion intermittente, et un financement humanitaire en baisse qui oblige à faire plus avec moins.");
}

// ---------- 3. Solution ----------
{
  const s = newSlide("solution", "Contenu brume");
  head(s, "La solution", "Trasséo : tout le cycle MEAL dans un seul outil");
  const items = [
    ["1", "Concevoir", "Cadre logique, indicateurs, budget et chronogramme, lus depuis le document de projet."],
    ["2", "Suivre", "Collecte hors ligne, ITT par période, désagrégation, tableaux de bord, tâches et planning de l’équipe."],
    ["3", "Rendre compte", "Plaintes par WhatsApp et SMS, rapports aux formats des bailleurs, preuves et timesheets prêts à envoyer."],
  ];
  const gap = 0.45, w = (CW - 2 * gap) / 3, y = 2.3, h = 3.0;
  items.forEach(([n, t, d], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { name: `Étape ${n}` });
    txt(s, n, { x: x + 0.35, y: y + 0.3, w: 1, h: 0.75, fontSize: 40, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, t, { x: x + 0.35, y: y + 1.1, w: w - 0.7, h: 0.45, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.35, y: y + 1.65, w: w - 0.7, h: h - 1.8, fontSize: 14 });
    if (i < 2) s.addShape(S.rightArrow, { x: x + w + 0.08, y: y + h / 2 - 0.15, w: 0.29, h: 0.3, fill: { color: HEX.lagon }, line: { color: HEX.lagon, width: 0 } });
  });
  let px = X0;
  ["Français d’abord", "Hors ligne", "WhatsApp", "Prix en dollars", "Mobile money"].forEach((p) => {
    const w2 = 0.35 + p.length * 0.105;
    s.addShape(S.roundRect, { x: px, y: 5.85, w: w2, h: 0.45, rectRadius: 0.22, fill: { color: HEX.mangue }, line: { color: HEX.mangue, width: 0 } });
    txt(s, p, { x: px, y: 5.85, w: w2, h: 0.45, fontSize: 14, bold: true, color: C.text1, align: "center", valign: "middle" });
    px += w2 + 0.2;
  });
  s.addNotes("Un seul outil, du projet à la décision. Conçu en RDC, pour le terrain : hors ligne, WhatsApp, prix en dollars et paiement local.");
}

// ---------- tableaux ----------
function table(slide, rows, { y = 2.25, colW, hiRow = -1, rightCols = [], fontSize = 14, rowH = 0.46, name = "Tableau" }) {
  const data = rows.map((r, i) => r.map((c, j) => {
    const head = i === 0;
    const hi = i === hiRow;
    return {
      text: c,
      options: {
        bold: head || hi || (j === 0 && !head && colW.length === 2),
        color: head ? HEX.kivu : HEX.encre,
        fill: { color: hi ? HEX.surligne : HEX.blanc },
        align: rightCols.includes(j) ? "right" : "left",
        border: head ? [{ type: "none" }, { type: "none" }, { pt: 2, color: HEX.kivu }, { type: "none" }]
                     : [{ type: "none" }, { type: "none" }, { pt: 0.75, color: HEX.bord }, { type: "none" }],
        margin: [0.06, 0.14, 0.06, 0.14],
      },
    };
  }));
  slide.addTable(data, { x: X0, y, w: colW.reduce((a, b) => a + b, 0), colW, fontSize, rowH, valign: "middle", objectName: name });
}

// ---------- 4. Produit ----------
{
  const s = newSlide("produit", "Contenu clair");
  head(s, "Le produit", "Déjà construit et en ligne");
  table(s, [
    ["Domaine", "Fonctions livrées"],
    ["Suivi", "ITT par période, désagrégation, fiches PIRS, tableaux de bord"],
    ["Collecte", "Formulaires hors ligne, import XLSForm, connexion KoboToolbox"],
    ["Redevabilité", "Plaintes WhatsApp, SMS, e-mail ; cas sensibles protégés ; délais de réponse"],
    ["Équipe", "Planning, tâches avec @, preuves à la clôture, timesheet mensuel signé"],
    ["Rapports", "Rapport mensuel préparé, formats des bailleurs, exports Word, Excel, PDF"],
    ["Confiance", "Rôles par projet, double authentification, journal d’audit, RGPD"],
  ], { colW: [2.8, CW - 2.8], fontSize: 16, rowH: 0.58, name: "Fonctions livrées" });
  s.addNotes("L’application est en ligne sur traceo.ledinitiatives.com, avec une démo publique (organisation LEDINX, 10 projets) remise à zéro chaque nuit. Plus de 110 évolutions livrées depuis septembre 2026.");
}

// ---------- 5. Trasséo IA ----------
{
  const s = newSlide("ia", "Contenu sombre");
  head(s, "Trasséo IA", "Trasséo IA vous propose les brouillons lourds. L’équipe relit et décide.");
  const items = [
    ["Lire le projet", "Cadre logique et indicateurs extraits à partir du document de projet."],
    ["Rédiger", "TdR qui apprennent des corrections de l’organisation, rapports périodiques, traduction FR ↔ EN."],
    ["Trier les plaintes", "Catégorie proposée et alerte ; 100 % des cas sensibles repérés pour chaque projet."],
    ["Synthétiser", "Synthèse du tableau de bord et tendances des retours des communautés."],
    ["Répondre", "« Demander au projet » : questions en langage courant sur les données du projet."],
    ["Rédaction ProDoc", "Option payante d’aide à la rédaction de propositions de projets à partir des leçons apprises du projet, des plaintes et des histoires de succès."],
  ];
  const gap = 0.3, w = (CW - 2 * gap) / 3, h = 2.0;
  items.forEach(([t, d], i) => {
    const x = X0 + (i % 3) * (w + gap), y = 2.25 + Math.floor(i / 3) * (h + gap);
    card(s, x, y, w, h, { dark: true, name: t });
    txt(s, t, { x: x + 0.3, y: y + 0.25, w: w - 0.6, h: 0.45, fontSize: 18, bold: true, color: C.background1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.3, y: y + 0.78, w: w - 0.6, h: h - 0.9, fontSize: 14, color: C.accent6 });
  });
  s.addNotes("Le principe : Trasséo IA propose, jamais ne publie seul. Les cas sensibles sont exclus du traitement automatique, les données personnelles sont masquées, et chaque formule a un plafond d’usage. Test du tri des plaintes : 90 cas, rappel des cas sensibles 100 %, aucune fausse alerte.");
}

// ---------- grands chiffres ----------
function stat(slide, x, y, w, h, num, label, name) {
  card(slide, x, y, w, h, { name });
  txt(slide, num, { x: x + 0.35, y: y + 0.3, w: w - 0.7, h: 0.8, fontSize: 36, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
  txt(slide, label, { x: x + 0.35, y: y + 1.15, w: w - 0.7, h: h - 1.3, fontSize: 14 });
}

// ---------- 6. Marché ----------
{
  const s = newSlide("marche", "Contenu clair");
  head(s, "Le marché", "La RDC, l’une des plus grandes réponses humanitaires au monde");
  const gap = 0.35, w = (CW - 2 * gap) / 3;
  [["2,54 Md$", "demandés par le plan de réponse humanitaire RDC 2025, pour 11 millions de personnes"],
   ["24 %", "seulement de ce plan financé : les organisations doivent faire plus avec moins et prouver leurs résultats"],
   ["2 500+", "ONG en RDC seule : 565 ONG de développement membres du CNONGD et plus de 2 000 ONG de droits humains (CNDH, 2024)"],
  ].forEach(([n, l], i) => stat(s, X0 + i * (w + gap), 2.3, w, 2.5, n, l, `Chiffre ${i + 1}`));
  txt(s, [
    { text: "Clients : ", options: { bold: true, color: C.accent1 } },
    { text: "ONG nationales et internationales, agences des Nations unies, consortiums et bailleurs, entreprises avec programmes communautaires, consultants MEAL. RDC d’abord, puis Afrique francophone." },
  ], { x: X0, y: 5.25, w: CW, h: 0.9, fontSize: 15 });
  source(s, "Sources : OCHA / ReliefWeb, plans RDC 2025 et 2026 ; CNONGD (cnongdrdc.org) ; CNDH via Africa-Infos, 4 juillet 2024");
  s.addNotes("La localisation de l’aide fait passer plus de fonds par les ONG nationales, qui doivent se doter de systèmes MEAL crédibles à un prix accessible. Objectif 2031 du scénario Moyen : environ 450 organisations clientes (Équipe et Institution) et 540 consultants Solo, en RDC et en Afrique francophone. Le Ministère du Plan a délivré 242 certificats d’enregistrement à des ONG entre janvier et août 2023 (193 nationales, 49 internationales).");
}

// ---------- 7. Concurrence ----------
{
  const s = newSlide("concurrence", "Contenu clair");
  head(s, "La concurrence", "Une équipe de 10 personnes pendant un an");
  table(s, [
    ["Outil", "Coût sur un an", "Ce qu’il ne couvre pas"],
    ["Trasséo Équipe", "590 $", "Cycle MEAL complet, plaintes, équipe, Trasséo IA"],
    ["TolaData", "2 388 €", "Pas de collecte propre ni de plaintes"],
    ["KoboToolbox Teams", "2 988 $", "Collecte seule : ni cadre logique ni rapports"],
    ["ActivityInfo Programme", "3 700 €", "Ni équipe ni plaintes ni IA"],
    ["LogAlto", "6 000 $", "Anglais seulement, pas de module de rapports"],
    ["DevResults", "61 800 $", "Mise en place lourde, grands portefeuilles"],
  ], { colW: [3.4, 2.3, CW - 5.7], hiRow: 1, rightCols: [1], fontSize: 16, rowH: 0.55, name: "Coûts concurrents" });
  source(s, "Prix publics relevés le 10 décembre 2026 (sites des éditeurs, Capterra, G2), tarifs ONG où ils existent ; à revérifier avant diffusion.");
  s.addNotes("Trasséo complète Kobo plutôt qu’il ne le remplace : il importe les formulaires XLSForm et se connecte à Kobo. Ce qui n’existe que chez Trasséo : le module de plaintes et de redevabilité, les tâches, le planning et le timesheet de l’équipe, et l’IA intégrée.");
}

// ---------- 8. Comparatif ----------
{
  const s = newSlide("comparatif", "Contenu clair");
  head(s, "La concurrence en un coup d’œil", "Le moins cher, et le seul à couvrir 7 besoins MEAL sur 7");
  const tools = ["Trasséo Équipe", "TolaData", "ActivityInfo", "LogAlto", "DevResults"];
  const costs = [[590, "590 $"], [2595, "≈ 2 595 $"], [4020, "≈ 4 020 $"], [6000, "6 000 $"], [61800, "61 800 $"]];
  // coûts : barres horizontales (DevResults coupée)
  txt(s, "Coût sur un an, équipe de 10 (USD)", { x: X0, y: 2.15, w: 4.8, h: 0.35, fontSize: 14, bold: true, color: C.text1 });
  const bx = X0 + 1.75, maxW = 2.2, rowH = 0.62, y0 = 2.95;
  costs.forEach(([v, lab], i) => {
    const y = y0 + i * rowH;
    txt(s, tools[i], { x: X0, y, w: 1.6, h: 0.42, fontSize: 14, color: C.text1, align: "right", valign: "middle", bold: i === 0 });
    const w = Math.min(v, 6500) / 6500 * maxW;
    s.addShape(S.rect, { x: bx, y, w, h: 0.42, fill: { color: i === 0 ? HEX.mangue : HEX.kivu }, line: { color: i === 0 ? HEX.mangue : HEX.kivu, width: 0 }, objectName: `Barre ${tools[i]}` });
    if (v > 6500) s.addShape(S.parallelogram, { x: bx + w - 0.62, y: y - 0.04, w: 0.16, h: 0.5, fill: { color: HEX.blanc }, line: { color: HEX.blanc, width: 0 }, objectName: "Coupure" });
    txt(s, lab, { x: bx + w + 0.1, y, w: 1.3, h: 0.42, fontSize: 14, bold: true, color: C.text1, valign: "middle" });
  });
  txt(s, "Barre DevResults coupée (×10). 1 € = 1,0865 $.", { x: X0, y: y0 + 5 * rowH + 0.05, w: 4.8, h: 0.3, fontSize: 11, color: HEX.source });

  // fonctions : matrice
  const funcs = ["Cadre\nlogique", "Collecte\nhors ligne", "Kobo\nconnecté", "Plaintes,\nretours", "Équipe,\ntâches", "Formats\nbailleurs", "Rédaction\nIA", "Power\nBI"];
  const M = ["FFFFFFFN", "FNFNHHHF", "HFHHNNNF", "FH?NN?NH", "FNFNNHNF"];
  const mx = 7.55, colW = 0.62, lblW = 1.45, my = 2.95;
  txt(s, "Fonctions couvertes", { x: mx - lblW, y: 2.15, w: 4, h: 0.35, fontSize: 14, bold: true, color: C.text1 });
  funcs.forEach((f, j) => {
    const x = mx + j * colW + (j === 7 ? 0.15 : 0);
    txt(s, f, { x: x - 0.06, y: 2.45, w: colW + 0.12, h: 0.45, fontSize: 10, color: C.accent5, align: "center", valign: "bottom" });
  });
  s.addShape(S.line, { x: mx + 7 * colW + 0.07, y: 2.45, w: 0, h: 3.6, line: { color: HEX.gris, width: 1, dashType: "dash" } });
  tools.forEach((t, i) => {
    const y = my + i * rowH;
    txt(s, t === "Trasséo Équipe" ? "Trasséo" : t, { x: mx - lblW, y, w: lblW - 0.15, h: 0.42, fontSize: 14, color: C.text1, align: "right", valign: "middle", bold: i === 0 });
    [...M[i]].forEach((m, j) => {
      const cx = mx + j * colW + (j === 7 ? 0.15 : 0) + colW / 2, cy = y + 0.21, r = 0.15;
      const box = { x: cx - r, y: cy - r, w: 2 * r, h: 2 * r };
      if (m === "?") { txt(s, "?", Object.assign({}, box, { fontSize: 14, bold: true, color: HEX.source, align: "center", valign: "middle" })); return; }
      const col = m === "N" ? HEX.gris : HEX.kivu;
      s.addShape(S.ellipse, Object.assign({}, box, { fill: { color: m === "F" ? HEX.kivu : HEX.blanc }, line: { color: col, width: 1.5 } }));
      if (m === "H") s.addShape(S.pie, Object.assign({}, box, { angleRange: [90, 270], fill: { color: HEX.kivu }, line: { color: HEX.kivu, width: 0 } }));
    });
  });
  // légende
  const ly = my + 5 * rowH + 0.08;
  [["F", "couvert"], ["H", "partiel"], ["N", "absent"], ["?", "non indiqué"]].forEach(([m, l], k) => {
    const x = mx - 0.2 + k * 1.25, r = 0.11, box = { x, y: ly, w: 2 * r, h: 2 * r };
    if (m === "?") txt(s, "?", Object.assign({}, box, { fontSize: 12, bold: true, color: HEX.source, align: "center", valign: "middle" }));
    else {
      s.addShape(S.ellipse, Object.assign({}, box, { fill: { color: m === "F" ? HEX.kivu : HEX.blanc }, line: { color: m === "N" ? HEX.gris : HEX.kivu, width: 1.25 } }));
      if (m === "H") s.addShape(S.pie, Object.assign({}, box, { angleRange: [90, 270], fill: { color: HEX.kivu }, line: { color: HEX.kivu, width: 0 } }));
    }
    txt(s, l, { x: x + 0.28, y: ly - 0.03, w: 0.95, h: 0.28, fontSize: 11, color: C.accent5, valign: "middle" });
  });
  source(s, "Sources vérifiées le 10/12/2026 : pages de prix et de fonctions des éditeurs (toladata.com, activityinfo.org, logalto.com, DevResults), aides Kobo, ActivityInfo et DevResults (Power BI, Kobo). 1 € = 1,0865 $ (Banque de France, 7/12/2026).");
  s.addNotes("À gauche, le coût annuel pour une équipe de 10 : Trasséo est 4 à 100 fois moins cher (Kobo Teams, outil de collecte seule, coûte 2 988 $). À droite, les besoins que les bailleurs regardent : Trasséo est le seul à tous les couvrir, et le seul à proposer un vrai mécanisme de plaintes et la gestion des tâches de l’équipe. Connecteur Kobo : Trasséo importe le formulaire XLSForm et les réponses d’un compte Kobo ; TolaData et DevResults aussi ; ActivityInfo importe seulement le XLSForm ; LogAlto n’en parle pas. Power BI : Trasséo n’a pas encore de connecteur (prévu au second semestre 2027, export Excel en attendant), alors que les autres en ont un, dans les offres configurées seulement pour LogAlto.");
}

// ---------- 9. Modèle économique ----------
{
  const s = newSlide("modele", "Contenu brume");
  head(s, "Le modèle économique", "Un abonnement en dollars, et trois revenus complémentaires");
  const gap = 0.35, w = (CW - 2 * gap) / 3, y = 2.25, h = 2.3;
  [["Solo", "12 $", "par mois · 3 projets, 1 membre, 20 crédits Trasséo IA"],
   ["Équipe", "59 $", "par mois · 15 projets, 15 membres, 100 crédits, formulaires, rapports périodiques"],
   ["Institution", "249 $", "par mois · illimité, 500 crédits, WhatsApp et SMS, e-mails de l’organisation"],
  ].forEach(([t, p, d], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { border: i === 1 ? HEX.mangue : null, name: `Formule ${t}` });
    txt(s, t, { x: x + 0.3, y: y + 0.22, w: w - 0.6, h: 0.4, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, p, { x: x + 0.3, y: y + 0.65, w: w - 0.6, h: 0.65, fontSize: 32, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.3, y: y + 1.35, w: w - 0.6, h: 0.75, fontSize: 14 });
  });
  const y2 = 4.95;
  [["+ Options et crédits", [{ text: "Crédits Trasséo IA de 1 $ à 2 $ l’unité, en packs de 10, 50 ou 200. Rédaction ProDoc : " }, { text: "29 $/mois", options: { bold: true } }, { text: ", prix encore à fixer." }]],
   ["+ Contrats partenaires", [{ text: "Hypothèse : " }, { text: "10 000 $ par an", options: { bold: true } }, { text: ". Repères : ActivityInfo Programme ≈ 4 000 $/an, LogAlto configuré 20 000 à 35 000 $/an." }]],
   ["+ Conseil LED Initiatives", [{ text: "Hypothèse : " }, { text: "8 000 $ par mission", options: { bold: true } }, { text: ", 55 % de coûts directs. À remplacer par les tarifs réels de LED Initiatives." }]],
  ].forEach(([t, runs], i) => {
    const x = X0 + i * (w + gap);
    txt(s, t, { x, y: y2, w, h: 0.4, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, runs, { x, y: y2 + 0.5, w, h: 1.4, fontSize: 14 });
  });
  s.addNotes("Essai gratuit de 14 jours, deux mois offerts à l’année, paiement par virement ou mobile money, facture conforme RDC. Prix réels du code : formules et crédits. Hypothèses du modèle à valider : prix de Rédaction ProDoc (29 $), valeur d’un contrat partenaire (10 000 $/an, entre ActivityInfo et LogAlto configuré) et d’une mission de conseil (8 000 $).");
}

// ---------- 10. Stratégie commerciale ----------
{
  const s = newSlide("gtm", "Contenu clair");
  head(s, "La stratégie commerciale", "Prouver en RDC, étendre par les réseaux, industrialiser");
  const gap = 0.35, w = (CW - 2 * gap) / 3, y = 2.25, h = 3.7;
  [["2027", "Prouver", "Chaque mission de conseil LED Initiatives s’outille avec Trasséo. 10 organisations pilotes à Goma, Bukavu, Kinshasa, Lubumbashi. Démo publique, webinaires mensuels, conférence régionale à Goma."],
   ["2028", "Étendre", "Contrats avec des agences et consortiums qui imposent un outil commun à leurs partenaires. Revendeurs et formateurs agréés. Conférences régionales à Kinshasa et Lubumbashi. Burundi, Rwanda, Cameroun, Afrique de l’Ouest."],
   ["2029-2031", "Industrialiser", "Sièges des ONG internationales (multi-pays), entreprises (plaintes des riverains, RSE), programmes publics."],
  ].forEach(([yr, t, d], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { name: `Phase ${yr}` });
    const pw = 0.4 + yr.length * 0.11;
    s.addShape(S.roundRect, { x: x + 0.3, y: y + 0.3, w: pw, h: 0.42, rectRadius: 0.21, fill: { color: HEX.mangue }, line: { color: HEX.mangue, width: 0 } });
    txt(s, yr, { x: x + 0.3, y: y + 0.3, w: pw, h: 0.42, fontSize: 14, bold: true, color: C.text1, align: "center", valign: "middle" });
    txt(s, t, { x: x + 0.3, y: y + 0.9, w: w - 0.6, h: 0.45, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.3, y: y + 1.45, w: w - 0.6, h: h - 1.6, fontSize: 14 });
  });
  s.addNotes("L’effet réseau vient des contrats partenaires : un consortium ou une agence qui adopte Trasséo amène 5 à 20 ONG partenaires de mise en œuvre. Les webinaires mensuels et les conférences régionales servent à montrer le produit, former et signer des pilotes.");
}

// ---------- 11. État ----------
{
  const s = newSlide("etat", "Contenu brume");
  head(s, "Où nous en sommes", "Le produit est prêt ; la commercialisation commence");
  const gap = 0.4, w = (CW - gap) / 2, y = 2.25, h = 3.9;
  [["Fait", ["Application en ligne, en français et en anglais", "Démo publique : 10 projets complets", "Abonnements, factures et back-office opérationnels", "Vidéo de présentation FR et EN", "Protection des données : RGPD, 2FA, journal d’audit"]],
   ["Prochaines étapes", ["Paiement mobile money en ligne (T1 2027)", "Mesure réelle des coûts Trasséo IA", "Lien de consultation pour les bailleurs", "[Nombre] organisations pilotes signées", "Premiers témoignages clients"]],
  ].forEach(([t, items], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { name: t });
    s.addShape(i === 0 ? S.ellipse : S.ellipse, { x: x + 0.35, y: y + 0.32, w: 0.36, h: 0.36, fill: { color: i === 0 ? HEX.kivu : HEX.mangue }, line: { color: i === 0 ? HEX.kivu : HEX.mangue, width: 0 } });
    txt(s, t, { x: x + 0.85, y: y + 0.28, w: w - 1.2, h: 0.45, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace, valign: "middle" });
    txt(s, items.map((it, k) => ({ text: it, options: { bullet: true, breakLine: k < items.length - 1 } })),
      { x: x + 0.35, y: y + 0.95, w: w - 0.7, h: h - 1.1, fontSize: 16, paraSpaceAfter: 8 });
  });
  s.addNotes("À compléter avant diffusion : nombre d’organisations pilotes et de lettres d’intention, clients actuels de LED Initiatives prêts à témoigner.");
}

// ---------- 12. Prévisions ----------
{
  const s = newSlide("previsions", "Contenu clair");
  head(s, "Les prévisions · scénario Moyen", "834 k$ de CA en 2031, rentable dès 2029");
  const years = ["2027", "2028", "2029", "2030", "2031"];
  const soft = [19, 92, 207, 360, 546], tot = [58, 177, 353, 573, 834];
  const other = tot.map((t, i) => t - soft[i]);
  s.addChart([
    { type: pres.ChartType.bar, data: [
      { name: "Logiciel (abonnements, options, crédits)", labels: years, values: soft },
      { name: "Contrats partenaires et conseil", labels: years, values: other },
    ], options: { barGrouping: "stacked", chartColors: [HEX.kivu, HEX.menthe], barGapWidthPct: 60 } },
    { type: pres.ChartType.line, data: [{ name: "Total", labels: years, values: tot }],
      options: { chartColors: [HEX.encre], lineSize: 0, lineDataSymbol: "none", showValue: true, dataLabelPosition: "t",
        dataLabelFormatCode: '#,##0" k$"', dataLabelFontSize: 13, dataLabelFontBold: true, dataLabelColor: HEX.encre, dataLabelFontFace: "+mn-lt" } },
  ], {
    x: X0, y: 2.55, w: 7.3, h: 4.15, objectName: "Chiffre d’affaires par année",
    showLegend: false,
    catAxisLabelColor: HEX.texte, catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt",
    valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    valAxisMaxVal: 950, valAxisMinVal: 0,
  });
  [[HEX.kivu, "Logiciel (abonnements, options, crédits)"], [HEX.menthe, "Contrats partenaires et conseil"]].forEach(([c, l], i) => {
    const lx = X0 + 0.1 + i * 3.7;
    s.addShape(S.rect, { x: lx, y: 2.2, w: 0.2, h: 0.2, fill: { color: c }, line: { color: c, width: 0 } });
    txt(s, l, { x: lx + 0.3, y: 2.13, w: 3.3, h: 0.34, fontSize: 13, valign: "middle" });
  });
  const x = X0 + 7.7, w = CW - 7.7, h = 1.38;
  [["avr. 2029", "point mort, vers 320 comptes payants"], ["+248 k$", "EBITDA 2031 (30 % du chiffre d’affaires)"], ["69 %", "marge brute 2031, coûts Trasséo IA compris"]]
    .forEach(([n, l], i) => {
      const y = 2.2 + i * (h + 0.22);
      card(s, x, y, w, h, { name: n });
      txt(s, n, { x: x + 0.35, y: y + 0.18, w: w - 0.7, h: 0.65, fontSize: 30, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
      txt(s, l, { x: x + 0.35, y: y + 0.85, w: w - 0.7, h: 0.4, fontSize: 14 });
    });
  source(s, "Source : modèle financier Trasséo, décembre 2026 (hypothèses à valider). EBITDA : −71 k$ en 2027, −53 k$ en 2028. Montants en milliers de dollars.");
  s.addNotes("Le conseil finance le démarrage ; le logiciel devient majoritaire dès 2028 et représente 65 % du chiffre d’affaires en 2031. Les comptes payants passent de 76 fin 2027 à près de 1 000 fin 2031.");
}

// ---------- 13. Scénarios ----------
{
  const s = newSlide("scenarios", "Contenu clair");
  head(s, "Trois scénarios", "Même dans le scénario Bas, on sait où s’arrêter");
  table(s, [
    ["", "Bas", "Moyen", "Haut"],
    ["Ventes par rapport au plan", "× 0,5", "× 1", "× 1,6"],
    ["Comptes payants en 2031", "401", "987", "1 799"],
    ["Chiffre d’affaires 2031", "303 k$", "834 k$", "1 626 k$"],
    ["EBITDA 2029", "−63 k$", "+34 k$", "+218 k$"],
    ["Point mort", "après 2031", "avr. 2029", "mai 2028"],
    ["Besoin de financement", "355 k$", "152 k$", "82 k$"],
  ], { colW: [4.6, 2.35, 2.35, 2.43], hiRow: 5, rightCols: [1, 2, 3], fontSize: 16, rowH: 0.5, name: "Scénarios" });
  txt(s, [
    { text: "Point de décision fin 2027 : ", options: { bold: true, color: C.accent1 } },
    { text: "moins de 50 comptes payants, on gèle les embauches de 2028 et on mise sur les contrats partenaires et le conseil." },
  ], { x: X0, y: 5.95, w: CW, h: 0.7, fontSize: 16 });
  source(s, "Source : modèle financier Trasséo, feuille Scénarios.");
  s.addNotes("Le scénario Bas suppose aussi plus de résiliations et 30 % d’embauches en moins dès l’an 2. Le scénario Haut accélère les recrutements de 15 %.");
}

// ---------- 14. Équipe ----------
{
  const s = newSlide("equipe", "Contenu brume");
  head(s, "L’équipe", "Un éditeur qui fait aussi du MEAL sur le terrain");
  const gap = 0.35, w = (CW - 2 * gap) / 3, y = 2.25, h = 1.9;
  [["Serge [Nom]", "Direction générale, LED Initiatives SARL. [Parcours en une ligne]"],
   ["[Nom]", "Développement full-stack senior. [Parcours en une ligne]"],
   ["[Nom]", "Expertise MEAL et produit. [Parcours en une ligne]"],
  ].forEach(([t, d], i) => {
    const x = X0 + i * (w + gap);
    card(s, x, y, w, h, { name: `Membre ${i + 1}` });
    s.addShape(S.ellipse, { x: x + 0.3, y: y + 0.3, w: 0.6, h: 0.6, fill: { color: HEX.menthe }, line: { color: HEX.menthe, width: 0 }, objectName: "Photo à ajouter" });
    txt(s, t, { x: x + 1.1, y: y + 0.38, w: w - 1.4, h: 0.45, fontSize: 18, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
    txt(s, d, { x: x + 0.3, y: y + 1.05, w: w - 0.6, h: 0.75, fontSize: 14 });
  });
  txt(s, [
    { text: "LED Initiatives SARL (LedInX) : ", options: { bold: true, color: C.accent1 } },
    { text: "conseil en développement à Kinshasa et Goma. Dispositifs MEAL, rédaction de projets, évaluations, études d’impact, formation. RCCM 20-B-00343.", options: { breakLine: true } },
    { text: " ", options: { fontSize: 8, breakLine: true } },
    { text: "Plan d’équipe : ", options: { bold: true, color: C.accent1 } },
    { text: "4 personnes en 2027, 7 en 2028, 13 en 2031 (technique, support, commercial, marketing)." },
  ], { x: X0, y: 4.55, w: CW, h: 1.6, fontSize: 16 });
  s.addNotes("À compléter : noms, photos et parcours de l’équipe dirigeante, et conseillers éventuels.");
}

// ---------- 15. Levée ----------
{
  const s = newSlide("levee", "Contenu sombre");
  s.addText("CE QUE NOUS CHERCHONS", { placeholder: "eyebrow" });
  txt(s, "150 k$", { x: X0, y: 1.0, w: 4.8, h: 1.4, fontSize: 80, bold: true, color: C.accent3, fontFace: THEME.headFontFace, objectName: "Montant recherché" });
  txt(s, "en amorçage ou subvention d’innovation, en plus de 30 k$ apportés par les associés [montants à valider]",
    { x: X0, y: 2.55, w: 4.6, h: 1.3, fontSize: 18, color: C.accent6 });
  txt(s, "Ils couvrent le creux de trésorerie de 152 k$ du scénario Moyen jusqu’au point mort d’avril 2029.",
    { x: X0, y: 4.1, w: 4.6, h: 1.0, fontSize: 15, color: C.accent6 });
  const x = 6.0, w = W - X0 - x;
  txt(s, "Utilisation des 180 k$ sur 24 mois", { x, y: 0.95, w, h: 0.45, fontSize: 20, bold: true, color: C.background1, fontFace: THEME.headFontFace });
  txt(s, [{ text: "81 % ", options: { bold: true, color: C.accent3 } }, { text: "pour les équipes, la vente, le support, les partenariats et les événements", options: { color: C.background1 } }],
    { x, y: 1.45, w, h: 0.6, fontSize: 14 });
  const rows = [
    [49, "49 %", "Salaires de l’équipe : produit, MEAL, direction", "87 k$"],
    [14, "14 %", "Commercialisation, support client et partenariats", "26 k$"],
    [12, "12 %", "Marketing : campagnes, contenus, vidéos", "21 k$"],
    [6, "6 %", "Webinaires et conférences régionales", "12 k$"],
    [19, "19 %", "Hébergement, frais généraux et matériel", "34 k$"],
  ];
  const rh = 0.78, gap = 0.14, y0 = 2.2;
  rows.forEach(([p, ps, l, a], i) => {
    const y = y0 + i * (rh + gap);
    card(s, x, y, w, rh, { dark: true, name: l });
    // barre de proportion dans la carte
    s.addShape(S.rect, { x: x + 1.35, y: y + rh - 0.2, w: (w - 2.6) * p / 49, h: 0.07, fill: { color: i === 4 ? HEX.clair : HEX.mangue }, line: { color: i === 4 ? HEX.clair : HEX.mangue, width: 0 } });
    txt(s, ps, { x: x + 0.25, y, w: 1.05, h: rh, fontSize: 24, bold: true, color: i === 4 ? C.accent6 : C.accent3, valign: "middle", fontFace: THEME.headFontFace });
    txt(s, l, { x: x + 1.35, y: y + 0.12, w: w - 2.6, h: 0.42, fontSize: 14, color: C.background1, valign: "middle" });
    txt(s, a, { x: x + w - 1.15, y, w: 0.95, h: rh, fontSize: 15, bold: true, color: C.background1, align: "right", valign: "middle" });
  });
  s.addNotes("Répartition des 180 k$ au prorata des dépenses des 24 premiers mois (282 k$ hors coûts variables, le reste payé par les ventes ; feuille « Utilisation des fonds » du modèle). Conférences : Goma en 2027, Kinshasa et Lubumbashi en 2028, puis pays voisins. Pistes de financement : fonds d’amorçage et business angels de la diaspora, programmes d’innovation des bailleurs et fondations, concours de startups africaines, préfinancement par des clients pilotes en abonnement annuel.");
}

// ---------- 16. Contact ----------
{
  const s = newSlide("contact", "Fin");
  txt(s, [
    { text: "Trass", options: { color: C.text1 } },
    { text: "é", options: { color: C.background1 } },
    { text: "o", options: { color: C.text1 } },
  ], { x: X0, y: 2.2, w: 8, h: 1.4, fontSize: 72, bold: true, fontFace: THEME.headFontFace });
  txt(s, "Essayez la démo : traceo.ledinitiatives.com", { x: X0, y: 3.75, w: 10, h: 0.7, fontSize: 24, color: C.text1 });
  txt(s, "LED Initiatives SARL · info@ledinitiatives.com · +243 992 405 948 · www.ledinitiatives.com",
    { x: X0, y: 6.4, w: CW, h: 0.4, fontSize: 14, color: C.text1 });
  s.addNotes("Merci. La démo publique montre une organisation de 10 projets complets, remise à zéro chaque nuit.");
}

(async () => {
  const out = process.argv[2] || "Trasseo-pitch-deck.pptx";
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log(out);
})();
