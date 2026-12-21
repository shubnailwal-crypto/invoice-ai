"""Compare extraction results with the expected answers in samples/.

Usage (from the repo root):
    python -m worker.eval                                  # reads results/predictions/
    python -m worker.eval --predictions some/dir --out results/run.md
    python -m worker.eval --live                           # needs Textract + Ollama; not built yet

Each prediction is results/predictions/<sample-stem>.json with this shape:
    {"invoice": {...Invoice fields...}, "needs_review": ["field", ...]}

Missing predictions count as incorrect, so the report never looks better than
the coverage it actually has. --live runs the real pipeline and only runs when
you pass the flag. Unit tests never use it.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from api.schemas import Invoice, passes_math

ROOT = Path(__file__).resolve().parent.parent
FIELDS = (
    "vendor_name", "vendor_tax_id", "invoice_number", "invoice_date", "currency",
    "tax", "freight", "handling", "incoterms", "total", "line_items",
)
MONEY_FIELDS = frozenset({"tax", "freight", "handling", "total"})


@dataclass(frozen=True)
class Sample:
    stem: str
    language: str
    scan_quality: str
    expected: dict[str, Any]


@dataclass(frozen=True)
class Result:
    sample: Sample
    has_prediction: bool
    field_ok: dict[str, bool]
    clean_pass: bool  # passes_math() and no needs_review entries


def load_samples(samples_dir: Path) -> list[Sample]:
    samples = []
    for pdf in sorted(samples_dir.glob("*.pdf")):
        data = json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8"))
        samples.append(Sample(pdf.stem, data["language"], data.get("scan_quality", "clean"), data["invoice"]))
    return samples


def load_prediction(predictions_dir: Path, stem: str) -> dict[str, Any] | None:
    path = predictions_dir / f"{stem}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field in MONEY_FIELDS:
        return Decimal(str(value))  # Decimal equality: 1207.57 == 1207.570
    if field == "invoice_date":
        return date.fromisoformat(str(value))
    if field == "line_items":
        return [
            (" ".join(str(i["description"]).split()),
             Decimal(str(i["quantity"])), Decimal(str(i["unit_price"])), Decimal(str(i["line_total"])))
            for i in value
        ]
    if field == "currency":
        return str(value).strip()
    return " ".join(str(value).split())


def _same(field: str, expected: Any, predicted: Any) -> bool:
    try:
        return _normalize(field, expected) == _normalize(field, predicted)
    except (InvalidOperation, ValueError, TypeError, KeyError):
        return False


def _passes_math(invoice: dict[str, Any]) -> bool:
    try:
        return passes_math(Invoice.model_validate(invoice))
    except ValidationError:
        return False


def score(sample: Sample, prediction: dict[str, Any] | None) -> Result:
    if prediction is None:
        return Result(sample, False, {f: False for f in FIELDS}, clean_pass=False)
    invoice = prediction.get("invoice") or {}
    field_ok = {f: _same(f, sample.expected.get(f), invoice.get(f)) for f in FIELDS}
    clean = not prediction.get("needs_review") and _passes_math(invoice)
    return Result(sample, True, field_ok, clean_pass=clean)


def _pct(n: int, d: int) -> str:
    return "n/a" if d == 0 else f"{100 * n / d:.1f}%"


def render_report(results: list[Result], predictions_dir: Path) -> str:
    total = len(results)
    covered = sum(r.has_prediction for r in results)
    fully_correct = sum(all(r.field_ok.values()) for r in results)
    clean = sum(r.clean_pass for r in results)
    field_hits = sum(sum(r.field_ok.values()) for r in results)

    lines = [
        "# Baseline evaluation",
        "",
        f"Predictions read from: `{predictions_dir}`",
        (f"Coverage: {covered} of {total} samples have predictions. "
         "Missing predictions are counted as incorrect."),
        "",
    ]
    if covered == 0:
        lines += [
            ("No predictions were found. Every number below is 0 because nothing has been run yet, "
             "not because extraction failed. Run the live pipeline (Steps 6 and 8) and write "
             "its output to the predictions folder to get real numbers."),
            "",
        ]
    lines += [
        "## Overall",
        "",
        f"- Field accuracy (all fields, all samples): {_pct(field_hits, total * len(FIELDS))}",
        f"- Invoices fully correct: {_pct(fully_correct, total)}",
        f"- Invoices that pass passes_math() with no review: {_pct(clean, total)}",
        "",
        "## Accuracy per field",
        "",
        "| Field | Correct | Accuracy |",
        "|---|---:|---:|",
    ]
    for f in FIELDS:
        hits = sum(r.field_ok[f] for r in results)
        lines.append(f"| {f} | {hits}/{total} | {_pct(hits, total)} |")

    lines += [
        "",
        "## Accuracy per language",
        "",
        "| Language | Samples | Field accuracy | Fully correct | Passes math, no review |",
        "|---|---:|---:|---:|---:|",
    ]
    for language in sorted({r.sample.language for r in results}):
        group = [r for r in results if r.sample.language == language]
        g_fields = sum(sum(r.field_ok.values()) for r in group)
        g_full = sum(all(r.field_ok.values()) for r in group)
        g_clean = sum(r.clean_pass for r in group)
        lines.append(
            f"| {language} | {len(group)} | {_pct(g_fields, len(group) * len(FIELDS))} "
            f"| {_pct(g_full, len(group))} | {_pct(g_clean, len(group))} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate extraction results against samples/.")
    parser.add_argument("--samples", type=Path, default=ROOT / "samples")
    parser.add_argument("--predictions", type=Path, default=ROOT / "results" / "predictions")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "baseline.md")
    parser.add_argument("--live", action="store_true",
                        help="run the live Textract + Ollama pipeline first (not built yet)")
    args = parser.parse_args(argv)

    if args.live:
        print("--live needs the Textract (Step 6) and Ollama (Step 8) pipeline, which is not built yet.",
              file=sys.stderr)
        return 2

    samples = load_samples(args.samples)
    results = [score(s, load_prediction(args.predictions, s.stem)) for s in samples]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_report(results, args.predictions), encoding="utf-8")
    covered = sum(r.has_prediction for r in results)
    print(f"wrote {args.out}: {covered} of {len(results)} samples had predictions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
