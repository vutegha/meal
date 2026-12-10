# Accès API en lecture : Power BI, Excel et autres outils

Trasséo expose les données de suivi d'une organisation en **lecture seule**. Ces flux servent à
Power BI, à Excel (Power Query) ou à tout outil qui lit du JSON ou du CSV. Disponible avec les
formules Équipe et Institution (fonction `data_api`).

## Créer un jeton

Organisation > **Accès API** (réservé à l'administrateur). Il faut choisir :

- un **nom** (« Power BI du siège ») ;
- les **projets couverts** : tous, y compris ceux créés plus tard, ou une liste ;
- l'inclusion ou non des **réponses aux formulaires** ;
- une **durée** : 90 jours, 1 an, 2 ans ou sans expiration.

Le jeton (`trs_…`) n'est montré qu'une fois. Seule son empreinte SHA-256 est gardée. On peut le
retirer à tout moment. Chaque usage est inscrit au journal de l'organisation (`api_token.used`,
une fois par heure), et la liste indique le nombre d'utilisations et la date de la dernière.

## Appeler l'API

Le jeton se passe dans l'en-tête `Authorization: Bearer trs_…`. Le JSON a la forme
`{"value": [...]}`. Ajouter `?format=csv` donne un CSV en UTF-8 avec BOM, qu'Excel ouvre avec
les bons accents.

| Adresse | Contenu |
|---|---|
| `GET /api/v1/data` | Catalogue : tables ouvertes par le jeton |
| `GET /api/v1/data/projects` | Projets : code, titre, bailleur, dates, statut, zones, groupes cibles |
| `GET /api/v1/data/indicators` | Indicateurs : niveau, résultat, unité, base, cible, réalisé, taux, valeur attendue à ce jour, état |
| `GET /api/v1/data/itt?step=quarter` | ITT en format long : une ligne par indicateur et par période (cible, réalisé, écart, taux). `step` vaut `month`, `quarter` ou `year` |
| `GET /api/v1/data/indicator_values` | Valeurs saisies, avec la ventilation (dimension et catégorie) |
| `GET /api/v1/data/forms` | Formulaires de collecte |
| `GET /api/v1/data/forms/{form_id}/submissions` | Réponses, une colonne par question, par lots de 5 000 (`?skip=`). Seulement si le jeton inclut les réponses |

## Ce qui ne sort jamais par ces flux

- les questions marquées « Donnée personnelle », y compris dans les groupes répétés ;
- les photos et les notes ;
- les plaintes et retours des communautés ;
- les noms des membres, ainsi que les auteurs, commentaires et sources des valeurs ;
- les positions exactes : latitude et longitude sont arrondies à 2 décimales, soit environ 1 km ;
- les réponses rejetées à la revue.

Limites : 1 000 requêtes par heure et par jeton. Au-delà de 30 essais de jetons inconnus en un
quart d'heure, une adresse IP est bloquée.

## Power BI pas à pas

1. Ouvrir **Obtenir les données > Requête vide**, puis **Éditeur avancé**. Dans Excel, le chemin
   est **Données > Obtenir des données > À partir d'autres sources > Requête vide**.
2. Créer un paramètre `JetonTrasseo` (type Texte) et y mettre le jeton.
3. Coller la requête suivante, en remplaçant l'adresse par celle de votre espace :

```powerquery
let
    Source = Json.Document(Web.Contents("https://traceo.ledinitiatives.com/api/v1/data/indicators",
        [Headers = [Authorization = "Bearer " & JetonTrasseo]])),
    Lignes = Table.FromRecords(Source[value])
in
    Lignes
```

4. À la question « Accès au contenu web », choisir **Anonyme** : le jeton est déjà dans
   l'en-tête.
5. Répéter l'opération pour chaque table (`itt`, `indicator_values`…). On les relie ensuite par
   `indicator_id` et `project_code`.

Pour une actualisation planifiée dans le service Power BI, la passerelle n'est pas nécessaire :
l'adresse est publique en HTTPS. Le jeton reste dans le paramètre du rapport publié.
