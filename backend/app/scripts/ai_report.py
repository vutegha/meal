"""Bilan des appels IA réels, par usage et par modèle (lot 0 : mesurer avant de recalibrer).

    docker compose exec api python -m app.scripts.ai_report [--days 30] [--csv bilan.csv]

Lit la table `ai_calls` (aucun texte envoyé n'y est gardé) : nombre d'appels, échecs, durée
médiane et 90e centile, jetons moyens, coût moyen et total. Sert à vérifier les crédits, les
plafonds et le choix des modèles après quelques semaines d'usage réel.
"""

import argparse
import asyncio
import csv
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.db import system_session
from app.models import AiCall


def percentile(values: list[int], share: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def summarize(calls: list[AiCall]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[AiCall]] = defaultdict(list)
    for call in calls:
        groups[(call.purpose, call.model)].append(call)
    rows = []
    for (purpose, model), items in sorted(groups.items()):
        ok = [c for c in items if c.status == "ok"]
        durations = [c.duration_ms for c in ok]
        cost = sum((c.cost_usd for c in items), Decimal(0))
        n = len(ok) or 1
        rows.append(
            {
                "usage": purpose,
                "modele": model,
                "appels": len(items),
                "echecs": len(items) - len(ok),
                "duree_mediane_s": round(percentile(durations, 0.5) / 1000, 1),
                "duree_p90_s": round(percentile(durations, 0.9) / 1000, 1),
                "jetons_entree_moy": sum(c.input_tokens for c in ok) // n,
                "jetons_sortie_moy": sum(c.output_tokens for c in ok) // n,
                "cache_lu_moy": sum(c.cache_read_tokens for c in ok) // n,
                "cout_moyen_usd": round(cost / len(items), 4),
                "cout_total_usd": round(cost, 4),
            }
        )
    return rows


async def load(days: int) -> list[AiCall]:
    since = datetime.now(UTC) - timedelta(days=days)
    async with system_session() as session:
        return list(await session.scalars(select(AiCall).where(AiCall.created_at >= since)))


def main(days: int, out: str | None) -> None:
    rows = summarize(asyncio.run(load(days)))
    if not rows:
        print(f"Aucun appel IA sur les {days} derniers jours.")
        return
    if out:
        with open(out, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} lignes écrites dans {out}")
        return
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), delimiter="\t")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--csv", dest="out", default=None)
    args = parser.parse_args()
    main(args.days, args.out)
