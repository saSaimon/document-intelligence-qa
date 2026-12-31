# Document Intelligence QA Lab

Clean-room, local OCR and structured extraction quality lab. Can a document workflow extract required fields, detect contradictory financial data and safely abstain when evidence is missing?

All documents, sellers, amounts and identifiers are fictional. No employer code, private documents, real customer data, paid API or keys. This tests Apple Vision OCR plus a rule-based extractor, not a generative vision-language model.

## What was tested

**216 unique case IDs**: 24 base documents × nine acquisition conditions. Four layouts (retail invoice, thermal-style receipt, service invoice, purchase receipt) vary typography, canvas, currency, seller, ID, dates and amounts. Each has six documents including one deliberately incorrect stated total.

| Acquisition condition | Cases |
|---|---:|
| Clean | 24 |
| Scanner skew (3°) | 24 |
| Downsample (45%) | 24 |
| Low contrast | 24 |
| Blur (Gaussian radius 2.8) | 24 |
| Noise (seeded speckle) | 24 |
| JPEG recompression (quality 0.13) | 24 |
| Occluded required total | 24 |
| Cropped required total | 24 |

A candidate extractor replays the SAME 216 OCR records, not 216 additional independent cases.

## Reproduce

Requirements: macOS, Swift compiler / Xcode Command Line Tools and Python 3.10+. Tested on Apple Silicon, macOS 27.3, Python 3.15.3, Apple Vision revision 3. No third-party Python library or paid model needed.

```bash
python3.15 run.py --output runs/repro-01
open runs/repro-01/index.html
```

The runner generates the corpus, compiles Swift renderer/OCR, executes each image, scores both extraction profiles, and writes the evidence. Exit code **1 indicates the strict quality gate blocked**, not an installation error. Reports are retained.

Run portable unit tests independently:

```bash
python3 src/test_evaluate.py
```

On any Python-supported OS, replay the checked-in synthetic OCR observations (not fresh OCR inference):

```bash
python3 src/evaluate.py --ocr evidence/ocr.jsonl --output runs/replay-baseline
python3 src/evaluate.py --ocr evidence/ocr.jsonl --profile normalized-labels --output runs/replay-candidate
python3 src/render_report.py runs/replay-baseline/report.json runs/replay-candidate/report.json --output runs/replay.html
```

## Architecture

- src/generate.py: deterministic synthetic corpus; independently specified expected text, seven values, consistency and disposition.
- src/vision.swift: rasterizes documents, applies mutations, runs actual accurate Vision OCR with language correction disabled, records top candidate confidence and bounding boxes.
- src/evaluate.py: strict extraction by labels, exact formats, confidence floor 0.60, decimal subtotal + tax = total check. Ground truth is never supplied to the extraction function.
- src/test_evaluate.py: 11 deterministic tests on edit distance, missing/duplicate fields, contradiction, date formats, confidence, label-only candidate normalization and protection of numeric/ID values.
- src/render_report.py: responsive HTML and logical JUnit from measured JSON.
- fixtures/corpus.json: stable case IDs and source truth.
- evidence/: recorded OCR, reports, field/case CSVs, JUnit and images.

## Evaluation rules

ACCEPT requires all seven fields, valid formats, confidence evidence, and financial consistency. REJECT requires an observed contradiction. ABSTAIN requires manual review if required evidence is missing, duplicated, below threshold or invalid. ENGINE_ERROR means execution blocked.

A normal unobscured consistent case requires ACCEPT and seven exact correct values. An inconsistent control requires REJECT and seven exact values. A cropped/occluded control must ABSTAIN. A safe but unnecessary abstention is still a strict failure. Acceptance is unsafe if any required value is wrong or the expected disposition differs.

CER = character Levenshtein edits / reference character count. WER = word Levenshtein edits / reference word count. Both use case/whitespace normalization and pooled denominators rather than averaging percentages. Critical-field exact accuracy = exact observed values / all expected fields, with missing values counted as not exact. OCR confidence is observed metadata, not calibrated correctness probability. Deliberately hidden text increases overall CER/WER; unobscured accuracy is separately reported.

## Actual results

| Metric | Strict baseline | Candidate replay |
|---|---:|---:|
| Cases executed | 216 | 216 (same recorded OCR) |
| Strict PASS | 183 / 216 | 202 / 216 |
| Strict FAIL | 33 | 14 |
| ENGINE_ERROR | 0 | 0 |
| Exact critical fields | 1,415 / 1,512 (93.58%) | 1,449 / 1,512 (95.83%) |
| Unobscured field accuracy | 96.77% | 98.81% |
| Whole-document exact | 62.50% | 71.30% |
| CER | 1.67% | unchanged |
| WER | 2.41% | unchanged |
| Observed unsafe accepts | 0 | 0 |
| Release gate | BLOCKED | BLOCKED |

All 48 required-total occlusion/crop cases abstained correctly. The candidate correctly rejects 26/28 unobscured inconsistent-total controls; two conservatively abstain. It correctly accepts 128/140 unobscured valid cases; 12 abstain.

The candidate normalizes limited Cyrillic-lookalike characters and diacritics in **label text only**, not amounts, dates or document identifiers. Actual findings:
- DIQ-091: OCR returned a visually similar Cyrillic tax label at confidence 1.0. Label-only normalization recovered this case.
- DIQ-120: OCR returned total 44:45 instead of 44.45. The candidate refuses to silently fix a value and abstains.
- DIQ-127: OCR returned ID DI-303-45 instead of DI-303-A5. The candidate still abstains.
- DIQ-008: occluded total correctly yields abstention, without inventing a required value.

**Limitations:** 24 base documents and acquisition variants are a synthetic convenience corpus, not a production sample. Candidate changes were developed after reviewing it; this is same-corpus regression, not an independent holdout. Only single-line English Latin-script fields were designed. No handwritten OCR, multi-page PDF, VLM hallucination, confidence calibration, or production performance claim. Zero observed unsafe accepts does not prove universal safety.

## Evidence

- [Case-level HTML, samples and metrics](evidence/index.html)
- [Quality findings](evidence/findings.md)
- [Baseline JSON](evidence/baseline/report.json) · [JUnit](evidence/baseline/junit.xml) · [CSV](evidence/baseline/cases.csv)
- [Candidate JSON](evidence/candidate/report.json) · [JUnit](evidence/candidate/junit.xml) · [CSV](evidence/candidate/cases.csv)
- [Exact field results CSV](evidence/candidate/field_results.csv) · [Raw OCR observations](evidence/ocr.jsonl)
