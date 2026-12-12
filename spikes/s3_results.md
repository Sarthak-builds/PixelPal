# S3 results: SFace cosine threshold

Status: **tool built and tested on synthetic vectors. The real run is `not measured`** (it needs the owner's labelled faces; the agent never reads real gallery photos, CLAUDE.md §9).

Scripts: `s3_threshold.py` (pure counting, 6 tests), `s3_faces.py` (OpenCV YuNet + SFace, repo guard, folder labels, 4 tests), `s3_extract.py` and `s3_sweep.py` (the two commands you run).
Models (downloaded to `D:\pixelpal-cache\hf`): `opencv/face_detection_yunet` file `face_detection_yunet_2023mar.onnx` (232 KB) and `opencv/face_recognition_sface` file `face_recognition_sface_2021dec.onnx` (38.7 MB). OpenCV 5.1.0 (`cv2.__version__`). File sizes from the Hugging Face model listing on 2026-12-13.
Reference value to check: the OpenCV tutorial uses cosine threshold **0.363** for "same identity" (L2: 1.128). Source: https://docs.opencv.org/5.x/d0/dd4/tutorial_dnn_face.html

## How you run it (about 30 to 60 minutes of your time)
Open PowerShell in `C:\Workspace\PixelPal\spikes` and set the three folders once:
```powershell
$env:UV_CACHE_DIR="D:\pixelpal-cache\uv"; $env:UV_PROJECT_ENVIRONMENT="D:\pixelpal-cache\spikes-venv"; $env:HF_HOME="D:\pixelpal-cache\hf"
```
1. **Extract.** Pick a folder with photos of people you know (JPEG, PNG or WebP; HEIC is not read and is counted as unreadable):
   ```powershell
   uv run --group s2 --group s4 python s3_extract.py "C:\path\to\some\photos" D:\pixelpal-cache\s3
   ```
   It prints counts only. Crops go to `D:\pixelpal-cache\s3\crops\unsorted`. The output folder **cannot** be inside the repo (the tool refuses).
2. **Label.** In Explorer, make one folder per person inside `D:\pixelpal-cache\s3\crops\` (any name; it is never printed) and move that person's crops into it. Aim for about 200 crops in total, at least 2 per person, at least 5 people. Include a few hard cases (siblings, different ages, glasses, side views). Leave bad crops in `unsorted` (they are ignored).
3. **Sweep.**
   ```powershell
   uv run --group s2 --group s4 python s3_sweep.py D:\pixelpal-cache\s3
   ```
   It prints only totals and rates. Paste the lines that start with `S3` into the chat. They hold no names and no paths.

## What the numbers mean
- **False-merge rate:** share of different-person pairs scored at or above the threshold. This is the risk that two people become one person (the metric in `project-overview.md`: merge rate < 1% of persons).
- **Split rate:** share of same-person pairs scored below the threshold (one person becomes two).
- The tool reports the lowest threshold with false-merge rate ≤ 1% and ≤ 0.1%. A wrong merge hurts "who-with" answers more than a split (ADR 0011), so we choose the lowest threshold that keeps merges low.
- **Limit:** a pair rate is not the person-level merge rate of the real assigner (ADR 0011: nearest exemplars, hidden persons, review queue). The real merge rate is measured in phase 03. This sweep only sets the starting threshold.

## Result table
| Item | Value |
|---|---|
| Faces, people | not measured |
| Embedding size of SFace (architecture.md lists it as unverified) | not measured (printed by `s3_extract.py` as `embedding_dim`) |
| False-merge rate and split rate at 0.363 | not measured |
| Lowest threshold with false-merge rate ≤ 1% | not measured |
| Lowest threshold with false-merge rate ≤ 0.1% | not measured |

## What this does not cover
- Faces smaller than 40 px are skipped (ADR 0009). Photos over 1280 px are shrunk before detection; the embedding comes from the shrunk image.
- Detector quality (missed faces) is not measured, only recognition on faces that were found.
- The sweep needs your labels to be right. A wrong label counts as a model error.
- Crops from near-duplicate photos (burst shots) make same-person pairs look easy, so the split rate may look better than it is. Prefer photos from different days.
- The 40 px face-size rule is measured in the original photo (the tool undoes its own shrink first).
- `s3_extract.py` and `s3_sweep.py` need packages that groups `s2` (`huggingface_hub`, `numpy`) and `s4` (`opencv`) already install. No `s3` dependency group exists; run both groups as shown.
- `choose_threshold` returns the lowest threshold where it and every higher threshold stay within the false-merge limit. The script warns when fewer than 150 faces are labelled.
- Lint: `ruff check spikes` passes. mypy not run.

## ADR draft (for the owner to finalise in task 0.7)
Write after the real run: the chosen cosine threshold (start value), its false-merge and split rates, the embedding size, and the number of faces and people used.
