# Référencement Google du site Trasséo

Adresse de référence : **https://traceo.ledinitiatives.com** (sans www ; la version www renvoie
vers elle par une redirection 301).

## Ce que fait le code

| Élément | Où |
| --- | --- |
| Pages publiques préconstruites (HTML complet, FR et EN) | `frontend/scripts/prerender.mjs`, lancé par `npm run build` |
| Titre et description de chaque page | `frontend/src/lib/seo.ts` (60 / 155 signes au plus, testé) |
| Version anglaise d'une page | même adresse suivie de `?lang=en` |
| `canonical`, `hreflang` (fr, en, x-default) | en-tête de chaque page préconstruite |
| Données structurées (Organization, WebSite, SoftwareApplication) | page d'accueil |
| `robots.txt` et `sitemap.xml` | écrits à la construction dans `dist/` |
| Vrai code 404 pour les adresses inconnues | `frontend/Caddyfile` |
| `X-Robots-Tag: noindex` sur la connexion, les espaces et le back-office | `frontend/Caddyfile` |

Pour ajouter une page publique : une route dans `src/router.tsx`, son titre et sa description
dans `src/lib/seo.ts`, et son adresse dans la liste `@site` du `Caddyfile`.

Après chaque mise en ligne, vérifier :

```bash
curl -sI https://traceo.ledinitiatives.com/robots.txt        # 200, text/plain
curl -sI https://traceo.ledinitiatives.com/sitemap.xml       # 200, text/xml
curl -sI https://traceo.ledinitiatives.com/page-inexistante  # 404
curl -sI https://www.traceo.ledinitiatives.com/              # 301 vers l'adresse sans www
```

## Ce que seul l'éditeur peut faire

1. **Google Search Console** (https://search.google.com/search-console) : ajouter une
   propriété « Domaine » `ledinitiatives.com` (vérification par un enregistrement TXT chez le
   gestionnaire DNS) ou une propriété « Préfixe d'URL » `https://traceo.ledinitiatives.com/`.
2. Dans la Search Console : **Sitemaps** → envoyer `sitemap.xml` ; puis **Inspection de
   l'URL** → `https://traceo.ledinitiatives.com/` → « Demander une indexation » (et de même pour
   /fonctionnalites, /tarifs, /services).
3. **Bing Webmaster Tools** (https://www.bing.com/webmasters) : importer la propriété depuis
   la Search Console (Bing alimente aussi DuckDuckGo et Ecosia).
4. **Lien depuis www.ledinitiatives.com** : un lien « Trasséo, notre plateforme MEAL » vers
   `https://traceo.ledinitiatives.com/` dans le menu ou le pied de page, et une page qui présente
   Trasséo. C'est aujourd'hui le lien le plus utile : le site de l'éditeur ne cite pas Trasséo.
5. **Fiche d'établissement Google** (Google Business Profile) de LED Initiatives, avec le site
   Trasséo dans la description ou comme produit.
6. **Liens entrants** : pages LinkedIn de LED Initiatives et de Trasséo, chaîne YouTube avec la
   vidéo de présentation (lien dans la description), annuaires et réseaux du secteur (ReliefWeb,
   MEAL DPro, réseaux d'ONG en RDC), partenaires comme UCBC.
7. Patience : un nouveau site met souvent de quelques jours à quelques semaines pour apparaître,
   et plusieurs mois pour bien se classer sur des requêtes comme « logiciel MEAL ».
