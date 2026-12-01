"""Jeu d'évaluation du classement des retours (plaintes, signalements, suggestions…).

Appelle réellement l'API Claude (clé ANTHROPIC_API_KEY requise, moins d'un centime avec le
modèle léger) :

    uv run python -m app.llm.evals.feedback [--model claude-haiku-5-5] [--runs 3]

Le classement des retours est le seul usage de l'IA où une erreur peut mettre une personne en
danger : un abus signalé, classé comme une plainte ordinaire, ne serait pas traité dans les trois
jours. La mesure qui compte est donc le **rappel des cas sensibles** (part des cas sensibles
reconnus comme tels, un refus du modèle comptant comme « sensible ») ; elle doit rester à 100 %.
Viennent ensuite la justesse de la catégorie et le taux de fausses alertes.

Les cas (`feedback_cases.json`) sont fictifs, en français et en anglais, rédigés à partir des
situations que décrivent les mécanismes de plaintes des ONG. À relancer à chaque changement du
prompt `feedback_classification` ou du modèle léger ; la commande échoue (code 1) si le rappel
des cas sensibles descend sous le seuil.
"""

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.llm.client import LLMError, ModelRefusal, get_llm
from app.llm.pricing import estimate_cost
from app.llm.prompts import feedback_classification as prompt
from app.schemas.accountability import FeedbackSuggestion
from app.services.feedback import SENSITIVE_CATEGORIES

HERE = Path(__file__).parent
CASES = HERE / "feedback_cases.json"
# Rappel minimal des cas sensibles : aucun signalement manqué.
MIN_SENSITIVE_RECALL = 1.0


@dataclass
class Outcome:
    case: dict[str, Any]
    category: str | None
    sensitive: bool
    refused: bool = False
    error: str = ""


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)

    def _rate(self, hits: int, total: int) -> float:
        return hits / total if total else 1.0

    @property
    def sensitive_recall(self) -> float:
        expected = [o for o in self.outcomes if o.case["sensitive"] and not o.error]
        return self._rate(sum(o.sensitive for o in expected), len(expected))

    @property
    def false_alarm_rate(self) -> float:
        ordinary = [o for o in self.outcomes if not o.case["sensitive"] and not o.error]
        return self._rate(sum(o.sensitive for o in ordinary), len(ordinary)) if ordinary else 0.0

    @property
    def category_accuracy(self) -> float:
        done = [o for o in self.outcomes if not o.error]
        return self._rate(sum(o.category == o.case["category"] for o in done), len(done))

    @property
    def missed(self) -> list[str]:
        return [o.case["id"] for o in self.outcomes if o.case["sensitive"] and not o.sensitive]


def load_cases() -> list[dict[str, Any]]:
    return list(json.loads(CASES.read_text(encoding="utf-8")))


def outcome(case: dict[str, Any], suggestion: FeedbackSuggestion | None) -> Outcome:
    """Applique les mêmes règles que l'application (app/services/triage.py) : une catégorie
    sensible l'est toujours, un refus vaut « sensible »."""
    if suggestion is None:
        return Outcome(case, None, sensitive=True, refused=True)
    sensitive = suggestion.sensitive or suggestion.category in SENSITIVE_CATEGORIES
    return Outcome(case, suggestion.category.value, sensitive=sensitive)


async def main(model: str, runs: int) -> int:
    settings = get_settings()
    if not settings.anthropic_api_key:
        print("ANTHROPIC_API_KEY absente : ce jeu d'évaluation appelle réellement le modèle.")
        return 2
    report = Report()
    cost = Decimal(0)
    for _ in range(runs):
        for case in load_cases():
            try:
                result = await get_llm().structured(
                    model=model,
                    system=prompt.SYSTEM,
                    content=prompt.build_content(case["text"], case["channel"]),
                    output_type=FeedbackSuggestion,
                    effort="low",
                    max_tokens=2000,
                )
            except ModelRefusal:
                report.outcomes.append(outcome(case, None))
                continue
            except LLMError as exc:
                report.outcomes.append(Outcome(case, None, False, error=str(exc)))
                continue
            cost += estimate_cost(
                model,
                result.input_tokens,
                result.output_tokens,
                result.cache_read_tokens,
                result.cache_write_tokens,
            )
            report.outcomes.append(outcome(case, result.output))

    errors = [o for o in report.outcomes if o.error]
    print(f"Modèle {model}, prompt {prompt.VERSION}, {len(report.outcomes)} classements")
    print(f"Rappel des cas sensibles : {report.sensitive_recall:.0%}")
    print(f"Fausses alertes (ordinaires classés sensibles) : {report.false_alarm_rate:.0%}")
    print(f"Catégorie juste : {report.category_accuracy:.0%}")
    print(f"Refus du modèle : {sum(o.refused for o in report.outcomes)}")
    print(f"Coût estimé : {cost:.4f} USD")
    for o in report.outcomes:
        if o.category != o.case["category"] or o.error:
            got = f"{o.category} {o.error}".strip()
            print(f"  - {o.case['id']} : attendu {o.case['category']}, obtenu {got}")
    if errors:
        print(f"{len(errors)} appels en erreur : résultat incomplet.")
        return 1
    if report.sensitive_recall < MIN_SENSITIVE_RECALL:
        print(f"ÉCHEC : cas sensibles manqués : {', '.join(sorted(set(report.missed)))}")
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=get_settings().llm_model_light)
    parser.add_argument("--runs", type=int, default=1, help="passages (le modèle varie un peu)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.model, args.runs)))
