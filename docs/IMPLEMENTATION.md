# Research PDF Converter Windows beta — Implementation Plan

**Goal:** Build a working Windows-first BYOK research PDF conversion client; keep Mac port independent.
**Architecture:** A lightweight PDFium native text layer and page slicing, isolated Responses API requests A/B, source-referenced IR, strict validation, selective C, local durable cache and bounded learning. No local AI.
**Tech Stack:** Python 3.11–3.12, Tkinter, pypdfium2, httpx, jsonschema. HTTP adapter isolated from UI.
**Spec:** DESIGN.md (approved design); this beta documents any unimplemented capabilities.

## Constraints and review focus
- No loss by selecting content, no translation, no unsourced invented values. Unresolved content is explicit; PDF remains read-only.
- Untrusted PDF and API output are data, never executable instructions. HTTPS, no redirects, no secret logs, no auto-upgrade or charge without user action.
- Visual evidence to both A and B; blind independent calls. C only on substantive disagreement or validation failure. Same-model shared error remains possible.
- Native text layer not ground truth. Check missing/duplicated anchors, misassigned cells, scan-only pages, partial/truncated responses, cross-page boundaries, changed configuration, duplicates, resume and budget.
- Scope beta: Responses API compatible endpoints only; no claim of universal compatibility. Real API and Windows installer must be validated on actual device. Batch API and signed EXE/Mac distribution may follow; no forced extra purchase.

## Work units (test first, then implementation, run suite)
1. `rpc/source.py`: stable native anchors, file hash, PDF page groups with physical page ownership and adjacent context. Tests: source unchanged, 3 modes, scan, duplicate filenames.
2. `rpc/ir.py`: strict structured schema, page completeness, table grid, exact source refs, material diff and conservative normalization, Markdown renderer. Tests: missing/duplicate refs, swapped cells, visual additions, unsafe HTML, significant punctuation, figure deferral.
3. `rpc/api.py`: HTTPS Responses adapter, model list, strict JSON, request status and usage, budget/reservation, explicit retry. Tests: request body, no A response in B, truncation and budget.
4. `rpc/learning.py`: per-profile case logs, curated deterministic rule promotions from repeated verified errors, candidate-only uncertain cases, frozen snapshot, revision rollback. Tests: repeated verified vs unverified evidence; no deletion or unsafe prompt modifications.
5. `rpc/engine.py`: pipeline with document-level concurrency and A/B concurrency, persistent stage cache, source identifiers, inline markers, per-role usage and partial result separation. Tests: fake transport integration, C called only on required disputes, pause/resume, failure statuses.
6. `app.py`: independent model settings, test and model list, input directory and output, modes, budget, pause/resume, local learning UI and safety consent. Windows launcher, optional native build script, README, license notes. Validate headless import and Tk construction where available. Final run full suite, audit scope, zip source distribution.
