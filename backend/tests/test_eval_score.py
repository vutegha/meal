import json

from app.llm.evals.run import HERE, score
from tests.fake_llm import EXTRACTION


def test_score_compares_extraction_with_expected() -> None:
    text = (HERE / "proposition_avec.txt").read_text(encoding="utf-8")
    expected = json.loads((HERE / "expected_proposition_avec.json").read_text(encoding="utf-8"))
    result = score(EXTRACTION, expected, "proposition_avec.txt", text)
    checks = dict(result.checks)
    assert checks["nœud conditions de vie (goal)"]
    assert checks["nœud A1.2.1 (activity)"]
    assert checks["indicateur de OS1"]
    assert not checks["indicateur de R1.2"]  # absent de la sortie simulée
    assert checks["budget A1.1.1 = 19200"]
    assert not checks["budget A1.2.1 = 13500"]
    assert 0 < result.rate < 1
    # Une citation inventée sur les douze éléments de la sortie simulée.
    assert 0.8 < result.quotes_verified < 1


def test_feedback_eval_counts_refusals_as_sensitive() -> None:
    from app.llm.evals.feedback import Report, load_cases, outcome
    from app.models import FeedbackCategory
    from app.schemas.accountability import FeedbackSuggestion

    cases = load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["category"] for c in cases} <= {c.value for c in FeedbackCategory}
    abuse = next(c for c in cases if c["category"] == "sexual_exploitation")
    idea = next(c for c in cases if c["category"] == "suggestion")

    def suggestion(category: FeedbackCategory, sensitive: bool) -> FeedbackSuggestion:
        return FeedbackSuggestion(
            category=category, sensitive=sensitive, urgency="low", summary="", justification=""
        )

    report = Report(
        [
            outcome(abuse, None),  # refus : compté comme sensible
            outcome(idea, suggestion(FeedbackCategory.SUGGESTION, False)),
        ]
    )
    assert report.sensitive_recall == 1.0 and report.false_alarm_rate == 0.0
    # Une catégorie sensible l'est toujours, même si le modèle dit le contraire.
    report.outcomes.append(outcome(abuse, suggestion(FeedbackCategory.SEXUAL_EXPLOITATION, False)))
    assert report.sensitive_recall == 1.0
    report.outcomes.append(outcome(abuse, suggestion(FeedbackCategory.COMPLAINT, False)))
    assert report.sensitive_recall < 1.0 and report.missed == [abuse["id"]]
