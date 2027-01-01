# Connecter un assistant IA à Trasséo (serveur MCP)

Trasséo expose un serveur **MCP** (Model Context Protocol), en lecture seule, à l'adresse :

```
https://<adresse de Trasséo>/api/v1/mcp
```

Un assistant compatible (Claude, ChatGPT, Copilot, Claude Code…) peut alors répondre à des questions comme « Quels indicateurs du projet EDU-BK-02 sont en retard ce trimestre ? » à partir des données de l'espace.

## Accès

- Formule **Organisation**, comme l'accès API pour Power BI.
- Un administrateur crée un jeton dans **Organisation > Accès API**. Le jeton fixe les projets couverts et dit si les réponses aux formulaires sont incluses.
- Le jeton passe dans l'en-tête `Authorization: Bearer trs_…`.

## Configuration

Claude Code :

```
claude mcp add --transport http trasseo https://<adresse>/api/v1/mcp --header "Authorization: Bearer VOTRE_JETON"
```

Claude Desktop, ou un autre client qui lance des serveurs locaux, se configure via `mcp-remote` :

```json
{
  "mcpServers": {
    "trasseo": {
      "command": "npx",
      "args": ["mcp-remote", "https://<adresse>/api/v1/mcp", "--header", "Authorization: Bearer ${TRASSEO_TOKEN}"],
      "env": { "TRASSEO_TOKEN": "VOTRE_JETON" }
    }
  }
}
```

## Outils

| Outil | Contenu |
|---|---|
| `list_projects` | Projets : code, intitulé, bailleur, statut, dates, zones, groupes cibles |
| `list_indicators` | Indicateurs : niveau, base, cible, réalisé, taux, attendu à date, état |
| `get_itt` | ITT par mois, trimestre ou année (`step`) |
| `list_indicator_values` | Valeurs saisies, ventilées ou non |
| `list_forms` | Formulaires de collecte (`form_id`) |
| `get_form_submissions` | Réponses anonymisées d'un formulaire. Proposé seulement si le jeton inclut les réponses |

Tous les outils sauf `list_projects` acceptent `project_code`. Chaque réponse contient au plus 300 lignes, avec le total.

## Protection des données

- Ce sont les mêmes tables que l'accès API : jamais de questions marquées « Donnée personnelle », ni de photos, ni de noms, ni de contacts.
- Les positions sont arrondies à environ 1 km.
- Chaque usage du jeton est inscrit au journal de l'organisation, dans la limite de 1 000 requêtes par heure.
- Les réponses de l'assistant passent ensuite par le fournisseur d'IA choisi par l'utilisateur. Cela doit figurer dans le registre des traitements de l'organisation.

## Technique

- Transport « Streamable HTTP » : messages JSON-RPC 2.0 en POST, réponses JSON, sans flux SSE.
- Versions du protocole acceptées : 2025-11-25, 2025-06-18 et 2025-03-26.
- Code : `backend/app/api/mcp.py`. Tests : `backend/tests/test_mcp.py`.
