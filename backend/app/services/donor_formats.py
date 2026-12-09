"""Formats de rapport des principaux bailleurs, livrés par Trasséo comme point de départ.

Chaque format est un modèle de rapport périodique (sections et consignes de rédaction) inspiré
de la structure demandée par le bailleur ; l'équipe le relit, l'ajuste à sa convention, puis
l'enregistre. Les sections « activites », « indicateurs », « budget » et « preuves » restent
les tableaux calculés par Trasséo (le tableau des indicateurs sert d'IPTT).

Les intitulés officiels changent d'un appel à l'autre : quand le bailleur fournit son propre
gabarit Word, le téléverser sur la page Modèles (structure et fond repris).
"""

from dataclasses import dataclass

Section = tuple[str, str, str, str, str]  # clé, titre FR, consigne FR, titre EN, consigne EN


@dataclass(frozen=True)
class DonorFormat:
    id: str
    name: tuple[str, str]
    donor: str
    description: tuple[str, str]
    sections: tuple[Section, ...]


_RESUME: Section = (
    "resume",
    "Résumé",
    "Une page au plus : objectif, période, principaux résultats chiffrés, écarts majeurs.",
    "Summary",
    "One page at most: objective, period, main results in figures, major deviations.",
)
_ACTIVITES: Section = (
    "activites",
    "Activités réalisées",
    "",
    "Activities carried out",
    "",
)
_INDICATEURS: Section = (
    "indicateurs",
    "Tableau de suivi des indicateurs",
    "",
    "Indicator tracking table",
    "",
)
_BUDGET: Section = ("budget", "Exécution financière", "", "Financial execution", "")
_PREUVES: Section = ("preuves", "Annexes et pièces justificatives", "", "Annexes and evidence", "")
_REDEVABILITE: Section = (
    "redevabilite",
    "Redevabilité envers les populations",
    "Mécanisme de plaintes et retours : nombre reçu, délais de réponse, changements apportés.",
    "Accountability to affected people",
    "Complaints and feedback mechanism: number received, response times, changes made.",
)

FORMATS: tuple[DonorFormat, ...] = (
    DonorFormat(
        id="ue-intermediaire",
        name=(
            "Union européenne : rapport narratif intermédiaire",
            "European Union: interim narrative report",
        ),
        donor="Union européenne",
        description=(
            "Structure inspirée du rapport intermédiaire des subventions de l'UE : mise en œuvre, "
            "cadre logique mis à jour, difficultés, partenaires, visibilité, plan de travail.",
            "Structure inspired by the EU grant interim report: implementation, updated "
            "logframe, difficulties, partners, visibility, work plan.",
        ),
        sections=(
            _RESUME,
            (
                "contexte",
                "Évaluation de la mise en œuvre de l'action",
                "Évolution du contexte et ses effets sur l'action ; écarts par rapport au "
                "calendrier et au budget prévus, et leur justification.",
                "Assessment of the implementation of the action",
                "Changes in the context and their effect on the action; deviations from the "
                "planned schedule and budget, with justification.",
            ),
            _ACTIVITES,
            (
                "progres",
                "Résultats obtenus",
                "Pour chaque résultat du cadre logique : ce qui a été atteint, par qui, et la "
                "probabilité d'atteindre la cible finale.",
                "Results achieved",
                "For each logframe result: what was achieved, for whom, and the likelihood of "
                "reaching the final target.",
            ),
            _INDICATEURS,
            (
                "difficultes",
                "Difficultés rencontrées et mesures d'atténuation",
                "Risques survenus, mesures prises, demandes de modification éventuelles.",
                "Difficulties encountered and mitigation measures",
                "Risks that materialised, measures taken, any amendment requests.",
            ),
            (
                "partenaires",
                "Partenaires et autres coopérations",
                "Rôle et contribution des partenaires et co-demandeurs, relations avec les "
                "autorités et les autres acteurs.",
                "Partners and other cooperation",
                "Role and contribution of partners and co-applicants, relations with authorities "
                "and other actors.",
            ),
            (
                "transversal",
                "Questions transversales",
                "Genre, inclusion des personnes handicapées, environnement, droits humains, "
                "protection.",
                "Cross-cutting issues",
                "Gender, disability inclusion, environment, human rights, protection.",
            ),
            (
                "visibilite",
                "Visibilité et communication",
                "Actions de visibilité menées conformément aux exigences de communication du "
                "bailleur.",
                "Visibility and communication",
                "Visibility actions carried out in line with the donor's communication "
                "requirements.",
            ),
            _BUDGET,
            (
                "perspectives",
                "Plan de travail pour la période suivante",
                "Activités prévues, calendrier, ajustements proposés.",
                "Work plan for the next period",
                "Planned activities, schedule, proposed adjustments.",
            ),
        ),
    ),
    DonorFormat(
        id="ue-final",
        name=(
            "Union européenne : rapport narratif final",
            "European Union: final narrative report",
        ),
        donor="Union européenne",
        description=(
            "Bilan de l'action sur toute sa durée : résultats, durabilité, leçons, annexes.",
            "Review of the action over its whole duration: results, sustainability, lessons, "
            "annexes.",
        ),
        sections=(
            _RESUME,
            (
                "contexte",
                "Évaluation globale de l'action",
                "Pertinence, efficacité et efficience sur toute la durée ; écarts majeurs par "
                "rapport à la proposition initiale.",
                "Overall assessment of the action",
                "Relevance, effectiveness and efficiency over the whole duration; major "
                "deviations from the initial proposal.",
            ),
            _ACTIVITES,
            (
                "progres",
                "Résultats et effets obtenus",
                "Résultats atteints par rapport aux cibles finales du cadre logique, effets "
                "observés chez les participants.",
                "Results and outcomes achieved",
                "Results achieved against the final logframe targets, effects observed among "
                "participants.",
            ),
            _INDICATEURS,
            _REDEVABILITE,
            (
                "durabilite",
                "Durabilité et stratégie de sortie",
                "Ce qui continue après la fin du financement, qui le porte, avec quelles "
                "ressources.",
                "Sustainability and exit strategy",
                "What continues after the funding ends, who carries it, with which resources.",
            ),
            (
                "lecons",
                "Leçons apprises et recommandations",
                "Ce qui a marché, ce qui n'a pas marché, ce qu'il faut refaire ou éviter.",
                "Lessons learned and recommendations",
                "What worked, what did not, what to repeat or avoid.",
            ),
            (
                "visibilite",
                "Visibilité et communication",
                "Actions de visibilité menées pendant toute l'action.",
                "Visibility and communication",
                "Visibility actions carried out throughout the action.",
            ),
            _BUDGET,
            _PREUVES,
        ),
    ),
    DonorFormat(
        id="onu-trimestriel",
        name=(
            "Nations unies : rapport trimestriel d'avancement",
            "United Nations: quarterly progress report",
        ),
        donor="Nations unies",
        description=(
            "Format courant des agences des Nations unies pour leurs partenaires : progrès vers "
            "les produits, redevabilité, genre, risques, prochaines étapes.",
            "Common format of UN agencies for their partners: progress towards outputs, "
            "accountability, gender, risks, next steps.",
        ),
        sections=(
            _RESUME,
            (
                "contexte",
                "Contexte opérationnel",
                "Situation humanitaire ou de développement, accès, sécurité, coordination "
                "(clusters, autorités).",
                "Operational context",
                "Humanitarian or development situation, access, security, coordination "
                "(clusters, authorities).",
            ),
            (
                "progres",
                "Progrès vers les produits et les effets",
                "Pour chaque produit : réalisations du trimestre et cumul, comparés au plan.",
                "Progress towards outputs and outcomes",
                "For each output: achievements of the quarter and to date, compared with the plan.",
            ),
            _ACTIVITES,
            _INDICATEURS,
            _REDEVABILITE,
            (
                "genre",
                "Genre, âge et inclusion",
                "Résultats ventilés par sexe, âge et handicap ; mesures prises pour atteindre "
                "les groupes les plus exclus.",
                "Gender, age and inclusion",
                "Results disaggregated by sex, age and disability; measures taken to reach the "
                "most excluded groups.",
            ),
            (
                "difficultes",
                "Risques, difficultés et mesures",
                "Risques survenus ou anticipés et réponses apportées.",
                "Risks, challenges and measures",
                "Risks that occurred or are anticipated and responses given.",
            ),
            _BUDGET,
            (
                "perspectives",
                "Prochaines étapes",
                "Priorités du trimestre suivant.",
                "Next steps",
                "Priorities for the next quarter.",
            ),
        ),
    ),
    DonorFormat(
        id="iptt-trimestriel",
        name=("Rapport trimestriel avec IPTT", "Quarterly report with IPTT"),
        donor="",
        description=(
            "Pour les bailleurs qui demandent un tableau de suivi des indicateurs (IPTT) et "
            "l'explication des écarts : l'IPTT est le tableau de suivi calculé par Trasséo "
            "(export Excel dans Indicateurs > Tableau de suivi).",
            "For donors asking for an indicator performance tracking table (IPTT) and an "
            "explanation of deviations: the IPTT is the tracking table computed by Trasséo "
            "(Excel export in Indicators > Tracking table).",
        ),
        sections=(
            _RESUME,
            (
                "faits",
                "Faits marquants du trimestre",
                "Trois à cinq faits marquants, avec un chiffre chacun.",
                "Highlights of the quarter",
                "Three to five highlights, each with a figure.",
            ),
            (
                "progres",
                "Progrès par objectif",
                "Pour chaque objectif spécifique : réalisations et effets observés.",
                "Progress by objective",
                "For each specific objective: achievements and observed effects.",
            ),
            _INDICATEURS,
            (
                "ecarts",
                "Explication des écarts",
                "Pour chaque indicateur à plus de 10 % de sa cible de période (au-dessus ou en "
                "dessous) : cause et mesure corrective.",
                "Explanation of deviations",
                "For each indicator more than 10% above or below its period target: cause and "
                "corrective measure.",
            ),
            _ACTIVITES,
            (
                "suivi",
                "Suivi, évaluation et apprentissage",
                "Collectes réalisées, contrôles de qualité des données, évaluations en cours, "
                "apprentissages.",
                "Monitoring, evaluation and learning",
                "Data collections carried out, data quality checks, ongoing evaluations, learning.",
            ),
            _REDEVABILITE,
            (
                "difficultes",
                "Difficultés et mesures prises",
                "",
                "Challenges and measures taken",
                "",
            ),
            _BUDGET,
            (
                "perspectives",
                "Plan du trimestre suivant",
                "",
                "Plan for the next quarter",
                "",
            ),
        ),
    ),
)


def catalog(language: str) -> list[dict[str, object]]:
    """Formats prêts à relire, dans la langue de l'interface."""
    en = language == "en"
    return [
        {
            "id": item.id,
            "name": item.name[1] if en else item.name[0],
            "description": item.description[1] if en else item.description[0],
            "template": {
                "kind": "periodic",
                "name": item.name[1] if en else item.name[0],
                "donor": item.donor,
                "is_default": False,
                "sections": [
                    {
                        "key": key,
                        "title": title_en if en else title,
                        "guidance": guidance_en if en else guidance,
                    }
                    for key, title, guidance, title_en, guidance_en in item.sections
                ],
            },
        }
        for item in FORMATS
    ]
