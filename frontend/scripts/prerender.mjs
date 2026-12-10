// Pages publiques préconstruites pour Google : après `vite build`, chaque adresse du site
// public (accueil, fonctionnalités, tarifs…) devient un fichier HTML complet, en français et en
// anglais, avec son titre, sa description, ses liens canonical et hreflang et les données
// structurées. Caddy les sert à Google comme aux visiteurs (voir le Caddyfile) ; l'application
// démarre ensuite par-dessus. Écrit aussi robots.txt et sitemap.xml.
//
// Usage (dans `npm run build`) : node scripts/prerender.mjs
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(root, "dist");
const ssr = join(root, "dist-ssr");

// Le rendu tourne dans Node : quelques objets du navigateur, vides, suffisent aux modules.
globalThis.window ??= globalThis;
// Adresse lue par certains liens (ex. « Essayer la démo ») : celle du site en ligne.
globalThis.location ??= new URL("https://traceo.ledinitiatives.com/");
globalThis.localStorage ??= {
  getItem: () => null,
  setItem: () => undefined,
  removeItem: () => undefined,
};

const { renderPage, SEO_PAGES, SITE_URL } = await import(
  pathToFileURL(join(ssr, "prerender.js")).href
);

const LANGS = ["fr", "en"];
const OG_LOCALE = { fr: "fr_FR", en: "en_GB" };

const escapeHtml = (text) =>
  text.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** Adresse publique d'une page dans une langue (le français est la version par défaut). */
const pageUrl = (path, lang) => `${SITE_URL}${path}${lang === "en" ? "?lang=en" : ""}`;

/** Données structurées (schema.org) : l'éditeur, le site et le logiciel. */
function structuredData(lang) {
  const description = SEO_PAGES["/"][lang].description;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "@id": "https://www.ledinitiatives.com/#organization",
        name: "LED Initiatives",
        alternateName: "LedInX",
        url: "https://www.ledinitiatives.com/",
        email: "info@ledinitiatives.com",
        telephone: "+243992405948",
        address: { "@type": "PostalAddress", addressCountry: "CD" },
      },
      {
        "@type": "WebSite",
        "@id": `${SITE_URL}/#website`,
        url: `${SITE_URL}/`,
        name: "Trasséo",
        inLanguage: ["fr", "en"],
        publisher: { "@id": "https://www.ledinitiatives.com/#organization" },
      },
      {
        "@type": "SoftwareApplication",
        "@id": `${SITE_URL}/#software`,
        name: "Trasséo",
        url: `${SITE_URL}/`,
        image: `${SITE_URL}/og-image.jpg`,
        applicationCategory: "BusinessApplication",
        applicationSubCategory: "Monitoring, Evaluation, Accountability and Learning (MEAL)",
        operatingSystem: "Web, Android, iOS, Windows, macOS",
        description,
        inLanguage: ["fr", "en"],
        publisher: { "@id": "https://www.ledinitiatives.com/#organization" },
      },
    ],
  };
}

function head(shell, path, lang) {
  const { title, description } = SEO_PAGES[path][lang];
  const url = pageUrl(path, lang);
  let html = shell
    // Commentaire destiné aux développeurs (contient la syntaxe des gabarits de Caddy).
    .replace(/\s*<!--[\s\S]*?-->/, "")
    .replace(/<html lang="[^"]*"/, `<html lang="${lang}"`)
    .replace(/https:\/\/\{\{\.Host\}\}/g, SITE_URL)
    .replace(/<title>[\s\S]*?<\/title>/, `<title>${escapeHtml(title)}</title>`)
    .replace(
      /<meta\s+name="description"[\s\S]*?\/>/,
      `<meta name="description" content="${escapeHtml(description)}" />`,
    )
    .replace(/(<meta property="og:title" content=")[^"]*/, `$1${escapeHtml(title)}`)
    .replace(
      /<meta\s+property="og:description"[\s\S]*?\/>/,
      `<meta property="og:description" content="${escapeHtml(description)}" />`,
    )
    .replace(/(<meta property="og:url" content=")[^"]*/, `$1${url}`)
    .replace(/(<meta property="og:locale" content=")[^"]*/, `$1${OG_LOCALE[lang]}`)
    .replace(
      /(<meta property="og:locale:alternate" content=")[^"]*/,
      `$1${OG_LOCALE[lang === "fr" ? "en" : "fr"]}`,
    )
    .replace(/(<meta name="twitter:title" content=")[^"]*/, `$1${escapeHtml(title)}`)
    .replace(
      /<meta\s+name="twitter:description"[\s\S]*?\/>/,
      `<meta name="twitter:description" content="${escapeHtml(description)}" />`,
    );
  const links = [
    `<link rel="canonical" href="${url}" />`,
    ...LANGS.map((l) => `<link rel="alternate" hreflang="${l}" href="${pageUrl(path, l)}" />`),
    `<link rel="alternate" hreflang="x-default" href="${pageUrl(path, "fr")}" />`,
    `<meta name="robots" content="index, follow, max-image-preview:large" />`,
  ];
  if (path === "/") {
    const json = JSON.stringify(structuredData(lang)).replace(/</g, "\\u003c");
    links.push(`<script type="application/ld+json">${json}</script>`);
  }
  return html.replace("</head>", `    ${links.join("\n    ")}\n  </head>`);
}

const shell = await readFile(join(dist, "index.html"), "utf8");
if (!shell.includes('<div id="root"></div>')) throw new Error("index.html : #root introuvable");

const out = join(dist, "prerendered");
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });

for (const path of Object.keys(SEO_PAGES)) {
  for (const lang of LANGS) {
    const body = await renderPage(path, lang);
    // Les textes juridiques se chargent dans le navigateur (ils reprennent les coordonnées de
    // l'éditeur réglées au back-office) : seul leur gabarit est préconstruit.
    if (!body.includes("<main")) throw new Error(`${path} (${lang}) : page vide après le rendu`);
    const html = head(shell, path, lang).replace(
      '<div id="root"></div>',
      `<div id="root">${body}</div>`,
    );
    const name = (path === "/" ? "index" : path.slice(1)) + (lang === "en" ? ".en" : "") + ".html";
    await writeFile(join(out, name), html);
    console.log(`préconstruit : ${path}${lang === "en" ? "?lang=en" : ""} → prerendered/${name}`);
  }
}

// Sitemap : chaque page avec sa version anglaise (hreflang), pour Google Search Console.
const today = new Date().toISOString().slice(0, 10);
const entries = Object.keys(SEO_PAGES).flatMap((path) =>
  LANGS.map((lang) => {
    const alternates = [...LANGS, "x-default"]
      .map(
        (l) =>
          `    <xhtml:link rel="alternate" hreflang="${l}" href="${escapeHtml(pageUrl(path, l === "x-default" ? "fr" : l))}"/>`,
      )
      .join("\n");
    return `  <url>\n    <loc>${escapeHtml(pageUrl(path, lang))}</loc>\n    <lastmod>${today}</lastmod>\n${alternates}\n  </url>`;
  }),
);
await writeFile(
  join(dist, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${entries.join("\n")}\n</urlset>\n`,
);

// robots.txt : le site public est ouvert ; l'application, l'API et le back-office ne sont pas
// à explorer (ils demandent une connexion et n'ont rien à montrer à un moteur de recherche).
await writeFile(
  join(dist, "robots.txt"),
  [
    "User-agent: *",
    "Allow: /",
    "Disallow: /api/",
    "Disallow: /orgs/",
    "Disallow: /back-office",
    "Disallow: /admin",
    "Disallow: /partage/",
    "Disallow: /reset-password",
    "Disallow: /forgot-password",
    "",
    `Sitemap: ${SITE_URL}/sitemap.xml`,
    "",
  ].join("\n"),
);
console.log("sitemap.xml et robots.txt écrits");
// Le client de requêtes et le routeur gardent des minuteries : le rendu est fini, on sort.
process.exit(0);
