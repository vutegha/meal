import json
from typing import Any, TypeVar

from pydantic import BaseModel

from app.llm.client import LLMError, LLMResult, ModelRefusal
from app.models import FeedbackCategory
from app.schemas.accountability import (
    FeedbackSuggestion,
    FeedbackTrendsDraft,
    PeriodicDraft,
    TrendLesson,
    TrendTheme,
)
from app.schemas.ai import LogframeExtraction, TranslatedDocument
from app.schemas.dashboard import DashboardSummary
from app.schemas.drafting import SectionProposal
from app.schemas.evidence_analysis import EvidenceReading
from app.schemas.execution import NarrativeDraft
from app.schemas.form import DraftField, FormDraft
from app.schemas.meal_plan import MealPlanDraft
from app.schemas.question import AnswerDraft
from app.schemas.recording import RecordingAnalysis
from app.schemas.report import ReportDraft
from app.schemas.tor import SectionElaboration, TorDraft
from app.services.ocr import OcrPage

T = TypeVar("T", bound=BaseModel)


def node(
    ref: str,
    parent: str | None,
    level: str,
    title: str,
    quote: str,
    months: tuple[int, int] | None = None,
) -> dict[str, Any]:
    return {
        "ref": ref,
        "parent_ref": parent,
        "level": level,
        "code": ref,
        "title": title,
        "assumptions": "",
        "start_month": months[0] if months else None,
        "end_month": months[1] if months else None,
        "source_document": 1,
        "source_page": 1,
        "source_quote": quote,
    }


def budget(
    activity: str | None, code: str, label: str, qty: float, cost: float, freq: float, quote: str
) -> dict[str, Any]:
    return {
        "activity_ref": activity,
        "donor_line_code": code,
        "label": label,
        "category": "",
        "quantity": qty,
        "unit": "",
        "unit_cost": cost,
        "frequency": freq,
        "is_estimate": False,
        "source_document": 1,
        "source_page": 1,
        "source_quote": quote,
    }


# Ce que le modèle pourrait renvoyer pour app/llm/evals/proposition_avec.txt ; la dernière
# citation est volontairement inventée pour vérifier le contrôle des citations.
EXTRACTION = LogframeExtraction.model_validate(
    {
        "summary": "Projet de résilience économique à Rutshuru.",
        "currency": "USD",
        "project": {
            "donor": "Fonds de démonstration pour le développement",
            "start_date": "2026-01-01",
            "end_date": "2027-12-31",
            "duration_months": 24,
            "zones": ["Rutshuru"],
            "target_groups": ["Ménages vulnérables", "Jeunes"],
        },
        "nodes": [
            node(
                "OG",
                None,
                "goal",
                "Améliorer les conditions de vie",
                "Contribuer à l'amélioration durable des conditions de vie",
            ),
            node(
                "OS1",
                "OG",
                "outcome",
                "Les ménages diversifient leurs revenus",
                "Les ménages ciblés augmentent et diversifient leurs sources de revenus",
            ),
            node(
                "R1.1",
                "OS1",
                "output",
                "30 AVEC fonctionnelles",
                "30 associations villageoises d’épargne et de crédit (AVEC) sont créées",
            ),
            node(
                "A1.1.1",
                "R1.1",
                "activity",
                "Former les membres des AVEC",
                "Former les membres des AVEC à la gestion de l'épargne",
                (1, 3),
            ),
            node(
                "A1.1.2",
                "R1.1",
                "activity",
                "Doter les AVEC en kits",
                "Doter chaque AVEC d'un kit de démarrage",
                (3, 4),
            ),
            node(
                "R1.2",
                "OS1",
                "output",
                "Les jeunes lancent une AGR",
                "Les jeunes formés lancent une activité génératrice de revenus",
            ),
            node(
                "A1.2.1",
                "R1.2",
                "activity",
                "Former 150 jeunes",
                "Cette phrase n'existe pas dans le document source",
                (5, 9),
            ),
        ],
        "indicators": [
            {
                "node_ref": "OS1",
                "code": "OS1.a",
                "name": "Revenu mensuel moyen des ménages ciblés",
                "unit": "USD",
                "baseline": 38,
                "target": 55,
                "aggregation": "latest",
                "disaggregations": [],
                "source_of_verification": "Enquêtes de suivi semestrielles",
                "source_document": 1,
                "source_page": 1,
                "source_quote": (
                    "Revenu mensuel moyen des ménages ciblés. Valeur de référence : 38 USD"
                ),
            },
            {
                "node_ref": "R1.1",
                "code": "R1.1.a",
                "name": "Nombre de membres d'AVEC formés",
                "unit": "personnes",
                "baseline": None,
                "target": 600,
                "aggregation": "sum",
                "disaggregations": ["sexe"],
                "source_of_verification": "Listes de présence",
                "source_document": 1,
                "source_page": 1,
                "source_quote": "Nombre de membres d'AVEC formés, désagrégé par sexe",
            },
        ],
        "budget_lines": [
            budget(
                "A1.1.1",
                "1.1",
                "Formateurs AVEC",
                4,
                800,
                6,
                "4 formateurs x 800 USD par mois x 6 mois",
            ),
            budget("A1.1.2", "2.1", "Kits de démarrage", 30, 120, 1, "30 kits x 120 USD"),
            budget(None, "9.1", "Loyer du bureau", 1, 900, 24, "900 USD par mois x 24 mois"),
        ],
        "missing_information": ["Aucune valeur de référence pour R1.2.a"],
    }
)


SECTION_ELABORATION = SectionElaboration(
    content=(
        "### Démarche\n1. Pré-test des connaissances\n2. Trois jours de formation pratique\n"
        "3. Post-test et plan d'action par AVEC"
    ),
    missing_information=["Nom du formateur principal"],
)

TOR_DRAFT = TorDraft.model_validate(
    {
        "title": "TdR : formation des membres des AVEC",
        "sections": [
            {"key": "contexte", "content": "Les ménages ciblés ont un revenu moyen de 38 USD."},
            {
                "key": "objectifs",
                "content": "- Renforcer la gestion de l'épargne\n- Former 600 membres",
            },
            {"key": "budget", "content": "Ce texte doit être ignoré : le budget vient du projet."},
            {"key": "lieu_calendrier", "content": "[À compléter : dates de la formation]"},
        ],
        "missing_information": ["Dates de la formation", "Lieu exact"],
    }
)

# Le renvoi [S9] n'existe pas et doit être signalé ; la suggestion pour « X9 » doit être écartée.
REPORT_DRAFT = ReportDraft.model_validate(
    {
        "title": "Rapport : formation AVEC de Kiwanja",
        "sections": [
            {"key": "resume", "content": "36 membres ont été formés à Kiwanja [S1][P1]."},
            {"key": "deroulement", "content": "Deux groupes ont été constitués [S1] [S9]."},
            {"key": "participants", "content": "Ce texte doit être ignoré."},
            {"key": "lecons", "content": "[À compléter : retours des participants]"},
        ],
        "missing_information": ["Retours des participants"],
        "indicator_suggestions": [
            {
                "indicator_code": "I1",
                "value": 36,
                "justification": "36 participants selon le compte rendu",
                "source_ref": "S2",
            },
            {"indicator_code": "X9", "value": 3, "justification": "inconnu", "source_ref": "S1"},
        ],
    }
)

PERIODIC_DRAFT = PeriodicDraft.model_validate(
    {
        "title": "Rapport trimestriel T1 2026",
        "sections": [
            {"key": "resume", "content": "Trois AVEC formées ce trimestre [S1]."},
            {"key": "redevabilite", "content": "Un retour reçu et traité [S2] [S7]."},
            {"key": "budget", "content": "Ce texte doit être ignoré."},
        ],
        "missing_information": ["Évolution du contexte sécuritaire"],
    }
)

# Le modèle sous-estime volontairement la sensibilité : l'API doit la corriger.
FEEDBACK_SUGGESTION = FeedbackSuggestion(
    category=FeedbackCategory.FRAUD,
    sensitive=False,
    urgency="normal",
    summary="Un relais communautaire exigerait de l'argent pour l'inscription sur la liste.",
    justification="Paiement exigé en échange de l'aide : fraude.",
)

OCR_PAGE = OcrPage(
    text="COMPTE RENDU DE MISSION\nFormation des AVEC à Kiwanja : 36 participants, dont 22 femmes.",
    legible=True,
)

SECTION_PROPOSAL = SectionProposal(
    content=(
        "Dans le territoire de Rutshuru, les ménages déplacés ont perdu leurs moyens de "
        "subsistance [à vérifier : nombre de ménages déplacés en 2026]."
    ),
    to_verify=["Nombre de ménages déplacés en 2026"],
    questions=["Quelles zones de santé sont visées ?", "Q2 ?", "Q3 ?", "Q4 de trop ?"],
)

FEEDBACK_TRENDS = FeedbackTrendsDraft(
    overview="Les retours portent surtout sur des kits incomplets.",
    themes=[
        TrendTheme(
            title="Kits incomplets",
            summary="Plusieurs villages signalent des kits auxquels il manque des articles.",
            # RET-9999 n'existe pas : la référence inventée doit être écartée.
            references=["RET-0001", "RET-0002", "RET-0003", "RET-9999"],
            locations=["Inventé"],
            weak_signal=True,
        ),
        TrendTheme(
            title="Thème sans retour réel",
            summary="Rien.",
            references=["RET-8888"],
            locations=[],
            weak_signal=False,
        ),
    ],
    lessons=[
        TrendLesson(
            title="Vérifier les kits avant la distribution",
            description="Trois villages ont reçu des kits incomplets.",
            recommendation="Contrôler un échantillon de kits à la réception du fournisseur.",
        )
    ],
)
DASHBOARD_SUMMARY = DashboardSummary(
    highlights=["12 activités réalisées en novembre, contre 8 en octobre."],
    concerns=["2 retours sont en retard de réponse."],
)

FORM_DRAFT = FormDraft(
    title="Suivi post-distribution des kits",
    description="À remplir auprès des ménages un mois après la distribution.",
    fields=[
        DraftField(
            label="Le ménage a-t-il reçu le kit complet ?",
            type="yesno",
            required=True,
            options=[],
            hint="",
            personal=False,
        ),
        DraftField(
            label="Articles manquants",
            type="multiselect",
            required=False,
            options=["Bâche", "Jerrican", "Savon", "Bâche", "Autre"],
            hint="Plusieurs réponses possibles.",
            personal=False,
        ),
        # Un choix unique sans choix : transformé en question libre.
        DraftField(
            label="Articles manquants",
            type="select",
            required=False,
            options=["Seul"],
            hint="",
            personal=False,
        ),
        DraftField(label="  ", type="text", required=False, options=[], hint="", personal=False),
        DraftField(
            label="Téléphone du chef de ménage",
            type="text",
            required=False,
            options=["inutile"],
            hint="",
            personal=True,
        ),
    ],
)


def _translate(content: list[dict[str, Any]]) -> TranslatedDocument:
    """Traduction simulée : chaque texte du document reçu, préfixé de « EN »."""
    text = content[0]["text"]
    document = json.loads(text[text.index("<document>") + 10 : text.index("</document>")])
    return TranslatedDocument(
        title=f"EN {document['title']}",
        subtitle=f"EN {document['subtitle']}",
        meta=[{**m, "label": f"EN {m['label']}"} for m in document["meta"]],
        sections=[{**s, "title": f"EN {s['title']}"} for s in document["sections"]],
    )


PROJECT_ANSWER = AnswerDraft(
    answer="Le budget prévoit 19 200 USD pour la formation [D4], selon la proposition [S1]. "
    "Une source inventée [S9].",
    unknown=False,
)

MEAL_PLAN_DRAFT = MealPlanDraft.model_validate(
    {
        "sections": [
            {"key": "approche", "content": "- Enquêtes auprès des ménages\n- Fiches de présence"},
            {"key": "objectifs", "content": "Texte de Trasséo pour les objectifs."},
            {"key": "inconnue", "content": "Ignoré."},
        ],
        "indicators": [
            {
                "ref": "I2",
                "source": "Registres des AVEC",
                "method": "Comptage mensuel",
                "frequency": "Mensuelle",
                "responsible": "Agent de terrain",
                "tools": "Fiche de suivi des AVEC",
            }
        ],
        "extra_milestones": [
            {
                "kind": "collection",
                "title": "Suivi post-formation",
                "date": "2026-07-15",
                "responsible": "Agent de terrain",
            },
            {"kind": "other", "title": "Hors période", "date": "2030-01-01", "responsible": ""},
            {"kind": "other", "title": "Date illisible", "date": "bientôt", "responsible": ""},
        ],
        "missing_information": ["Taille de l'échantillon"],
    }
)


RECORDING_ANALYSIS = RecordingAnalysis.model_validate(
    {
        "minutes": (
            "## Objet de la rencontre\nLancement des AVEC du village.\n"
            "## Participants\n32 participantes, dont 5 membres du comité.\n"
            "## Points discutés\nLe rythme des réunions et le montant de la cotisation.\n"
            "## Décisions prises\nCotisation fixée à 500 FC par semaine.\n"
            "## Actions à mener\nL'animateur relance le fournisseur des kits."
        ),
        "summary": "Réunion de lancement des AVEC avec 32 participantes.",
        "key_points": ["Les AVEC se réuniront chaque semaine"],
        "decisions": ["Cotisation fixée à 500 FC par semaine"],
        "action_items": [
            {"title": "Acheter les kits AVEC", "owner_role": "Animateur", "due": "fin du mois"}
        ],
        "figures": [{"label": "Participantes", "value": "32", "indicator_ref": "I1"}],
        "indicator_observations": [
            {"indicator_ref": "I1", "observation": "Deux nouvelles AVEC sont en formation."}
        ],
        "issues": ["Les kits ne sont pas encore arrivés"],
        "community_feedback": ["Les participantes demandent des séances le samedi"],
        "quotes": [{"text": "Nous voulons épargner ensemble", "start": 12.5}],
        "report_paragraph": "La réunion de lancement a réuni 32 participantes autour des AVEC.",
    }
)

# Lecture de `tests/test_evidence_analysis.py::REPORT` : la citation du lieu est inventée, la
# ventilation par âge ne totalise pas la valeur et I9 n'existe pas.
EVIDENCE_READING = EvidenceReading.model_validate(
    {
        "summary": "Le rapport établit la formation de deux AVEC à Kiwanja.",
        "documents": [{"document": 1, "kind": "report", "caption": "Rapport de la formation"}],
        "fields": [
            {
                "field": field,
                "value": value,
                "source_document": 1,
                "source_page": 1,
                "source_quote": quote,
            }
            for field, value, quote in (
                ("title", "Formation AVEC de Kiwanja", "Formation des AVEC de Kiwanja"),
                ("start_date", "2026-03-10", "du 10 au 12 mars 2026"),
                ("end_date", "2026-03-12", "du 10 au 12 mars 2026"),
                ("location", "Kiwanja", "à la paroisse de Kiwanja centre"),
                ("women", "32", "32 femmes et 8 hommes"),
                ("men", "8", "32 femmes et 8 hommes"),
                ("notes", "Deux AVEC ont été formées.", "Deux nouvelles AVEC sont fonctionnelles"),
            )
        ],
        "indicators": [
            {
                "indicator_ref": "I1",
                "value": 2,
                "breakdown": [
                    {"dimension": "Zone", "category": "Kiwanja", "value": 2},
                    {"dimension": "Âge", "category": "Jeunes", "value": 1},
                ],
                "comment": "Nombre d'AVEC déclarées fonctionnelles.",
                "source_document": 1,
                "source_page": 1,
                "source_quote": "Deux nouvelles AVEC sont fonctionnelles",
            },
            {"indicator_ref": "I9", "value": 5},
        ],
        "warnings": ["La liste de présence n'est pas jointe."],
    }
)

FIXTURES: dict[type[BaseModel], BaseModel] = {
    RecordingAnalysis: RECORDING_ANALYSIS,
    EvidenceReading: EVIDENCE_READING,
    NarrativeDraft: NarrativeDraft(
        content="Déroulement\nLa formation a réuni 32 participantes pendant trois jours.",
        missing_information=["Suites prévues"],
    ),
    AnswerDraft: PROJECT_ANSWER,
    FormDraft: FORM_DRAFT,
    MealPlanDraft: MEAL_PLAN_DRAFT,
    FeedbackTrendsDraft: FEEDBACK_TRENDS,
    DashboardSummary: DASHBOARD_SUMMARY,
    SectionProposal: SECTION_PROPOSAL,
    OcrPage: OCR_PAGE,
    FeedbackSuggestion: FEEDBACK_SUGGESTION,
    PeriodicDraft: PERIODIC_DRAFT,
    LogframeExtraction: EXTRACTION,
    TorDraft: TOR_DRAFT,
    SectionElaboration: SECTION_ELABORATION,
    ReportDraft: REPORT_DRAFT,
}


class FakeLLM:
    def __init__(self, error: str | None = None) -> None:
        self.error = error
        # Le modèle refuse de traiter le contenu (stop_reason « refusal »).
        self.refuse = False
        # Réponses propres à un test, à la place de FIXTURES.
        self.outputs: dict[type[BaseModel], BaseModel] = {}
        self.calls: list[dict[str, Any]] = []

    async def structured(
        self,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        output_type: type[T],
        effort: str | None = "high",
        max_tokens: int = 64000,
    ) -> LLMResult[T]:
        self.calls.append({"model": model, "system": system, "content": content})
        if self.error:
            raise LLMError(self.error)
        if self.refuse:
            raise ModelRefusal("Le modèle a refusé de traiter ce document.")
        if output_type is TranslatedDocument and output_type not in self.outputs:
            fixture: BaseModel = _translate(content)
        else:
            fixture = self.outputs.get(output_type, FIXTURES[output_type])
        return LLMResult(
            output=output_type.model_validate(fixture.model_dump()),
            model=model,
            input_tokens=12_000,
            output_tokens=3_000,
            cache_write_tokens=10_000,
            duration_ms=1500,
            request_id="req_test",
        )
