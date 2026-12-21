# Sample invoices

All 27 invoices in this folder are **synthetic**. Vendors, addresses, tax IDs,
and invoice numbers are fictional, and the PDFs were rendered by
`generate_samples.py`. None of them are real invoices, and no real data was used.

- 27 files: 3 per locale, across 7 languages (en, de, fr, es, it, pt, nl).
- Each `<locale>-NN.pdf` has an expected answer in `<locale>-NN.json` next to it.
- The `invoice` block of each JSON uses the Invoice schema fields. Money is stored as
  strings so it can be parsed as `Decimal`.
- `scan_quality: "poor"` marks files that are skewed to imitate a bad scan
  (`en-us-03`, `de-de-03`, `es-es-03`). This is an approximation, not a real scan.
- Expected totals follow the rule `sum(line_total) + tax + freight + handling == total`.

Regenerate with `python samples/generate_samples.py` from the repo root. The output is deterministic.
