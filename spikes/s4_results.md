# S4 results: OCR on fake ID cards

Run date: 2026-12-13. CPU only. Python 3.12, `paddlepaddle` + `paddleocr` 3.4.1, `rapidocr` 3.10.1 with `onnxruntime` 1.32.0.
Scripts: `s4_cards.py` (fake card generator), `s4_ocr.py` (engines), `s4_ocr_bench.py` (numbers), `test_s4_ocr.py` (5 tests).
Raw logs, outside the repo: `D:\pixelpal-cache\s4_bench.log`, `s4b_mobile.log`, `s4b_hindi.log`.

## The data is fake and easy
- 20 generated cards: 10 Aadhaar-style (with the Hindi line "भारत सरकार"), 10 PAN-style. Half are clean, half are "photographed" (tilt, blur, noise added with PIL).
- Every card is marked SPECIMEN, uses made-up names, and its Aadhaar-style number **fails** the Verhoeff checksum (tested). No real document was used.
- Cards are clean computer fonts on a plain background. Real photos (glare, folds, perspective, small print) are harder. **No result here predicts real-card accuracy.**
- Output holds only counts and booleans. No OCR text was printed or stored.

## Recall (fields found / fields expected, spaces and case ignored)
Recall is recorded per field and per group (clean, photographed), not per card: the logs hold counts only.

| Engine | Name | Date | Number | Hindi line | Init | Mean per card (max) |
|---|---|---|---|---|---|---|
| RapidOCR default (20 cards) | 20/20 | 20/20 | 20/20 | **0/10** | 1.1 s | 1.9 s (2.3 s) |
| PaddleOCR default, PP-OCRv5 server models (20 cards) | 20/20 | 20/20 | 19/20 (clean 10/10, photo 9/10) | **0/10** | 10.2 s | **42.9 s (239.8 s)** |
| PaddleOCR PP-OCRv5 **mobile** models (20 cards) | 19/20 | 20/20 | 20/20 | **0/10** | 30.8 s | 3.8 s (4.5 s) |
| RapidOCR with Devanagari model (10 Aadhaar cards) | 10/10 | 10/10 | 10/10 | **10/10** | 1.3 s | 2.2 s (8.3 s) |
| PaddleOCR `lang="hi"` (10 Aadhaar cards) | 10/10 | 10/10 | 10/10 | **10/10** | 16.7 s | 13.0 s (14.3 s) |

Clean and photographed cards scored the same, except the one PaddleOCR server-model miss (a photographed number) and one name miss with the PaddleOCR mobile model (a clean card).

## Install steps and facts
- **RapidOCR:** `rapidocr` + `onnxruntime` (14 packages). Models download on first use of each language. The package's `config.yaml` lists PP-OCRv6 small and PP-OCRv4 mobile entries; I did not confirm which models the default run used. The Hindi run used PP-OCRv5 mobile with `LangRec.DEVANAGARI`.
- **PaddleOCR:** `paddlepaddle` + `paddleocr` (49 packages). Two problems on this machine:
  - The default CPU run crashed with `NotImplementedError ... ConvertPirAttribute2RuntimeAttribute` (oneDNN). Passing `enable_mkldnn=False` fixed it.
  - It stores models in `~/.paddlex`, on C:. Set `PADDLE_PDX_CACHE_HOME` to move them (done: D:).
- Install size on disk: not measured.
- PaddleOCR init times (30.8 s mobile, 16.7 s Hindi) may include a first-time model download. Not separated.
- The default `PaddleOCR` models are the heavy server models. The ADR names the mobile models, so the mobile row is the fair PaddleOCR number.

## What this does not prove (still open)
- Accuracy on real photographed cards (glare, folds, perspective, low light). The spec acceptance wants 20 specimen cards; these are generated, not photographed.
- PAN-style cards alone (no breakdown by card kind was recorded).
- Other Indian languages (Kannada, Bengali are out of scope in ADR 0009; Tamil and Telugu exist in RapidOCR but were not tested).
- Speed on a GPU (not tried; OCR stays on CPU by plan).
- Lint: `ruff check spikes` passes. mypy not run.

## ADR draft (for the owner to finalise in task 0.7)
**Do not reverse ADR 0009 on this evidence alone.** On these easy generated cards every engine scored 19/20 to 20/20, so accuracy does not separate them. What differs is cost: RapidOCR ran about twice as fast as PaddleOCR mobile (and 20 times faster than PaddleOCR server), needs 14 packages instead of 49, and needs no oneDNN workaround. A Devanagari model read the Hindi line in both engines; the default models did not. Suggested next step: keep ADR 0009's engine order for now, add the Hindi finding, and decide the order after a test on real photographed cards.
