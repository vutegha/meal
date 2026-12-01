from decimal import Decimal
from uuid import uuid4

from app.models import AiCall
from app.scripts.ai_report import percentile, summarize


def call(purpose: str, ms: int, cost: str, status: str = "ok") -> AiCall:
    return AiCall(
        organization_id=uuid4(),
        purpose=purpose,
        prompt_version="v1",
        model="claude-sonnet-5-5",
        input_tokens=1000,
        output_tokens=200,
        cache_read_tokens=0,
        cost_usd=Decimal(cost),
        duration_ms=ms,
        status=status,
    )


def test_summary_per_purpose() -> None:
    assert percentile([], 0.9) == 0 and percentile([1, 2, 3, 4, 10], 0.9) == 10
    rows = summarize(
        [
            call("tor_generation", 40_000, "0.05"),
            call("tor_generation", 60_000, "0.07"),
            call("tor_generation", 0, "0", status="error"),
            call("feedback_classification", 900, "0.0004"),
        ]
    )
    feedback, tor = rows
    assert feedback["usage"] == "feedback_classification" and feedback["appels"] == 1
    assert tor["appels"] == 3 and tor["echecs"] == 1
    assert tor["duree_mediane_s"] == 60.0 and tor["cout_total_usd"] == Decimal("0.12")
    assert tor["jetons_entree_moy"] == 1000
