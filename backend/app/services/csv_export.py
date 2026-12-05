"""Exports CSV lisibles par Excel en français (séparateur « ; », BOM UTF-8)."""

import csv
import io
from datetime import datetime

from fastapi import Response


def csv_response(name: str, header: list[str], lines: list[list[object]]) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(header)
    for line in lines:
        writer.writerow(["" if value is None else cell(value) for value in line])
    return Response(
        "﻿" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def cell(value: object) -> str:
    text = value.isoformat() if isinstance(value, datetime) else str(value)
    # Une cellule qui commence par = + - @ serait lue comme une formule par le tableur.
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text
