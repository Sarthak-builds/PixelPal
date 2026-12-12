"""Spike S2 benchmark: prints facts for the S2 result table. Throwaway.

Deviation from the spec grid (batch 8/16/32, bf16 and fp32, budgets 280 and 1120):
on the 4 GB RTX 2050, bf16 budget 280 batch 32 ran at 0.6 img/s with 3458 MiB peak
(Windows spills GPU memory to RAM and the page file). So the grid is cut and each
config has a time cap. Skipped configs are printed as such, never hidden.
"""
import gc
import time

import numpy as np
import torch
from PIL import Image
from s2_embed import embed_images, load_embedder, synthetic_images
from sentence_transformers import SentenceTransformer

N_IMAGES = 100
TIME_CAP_S = 90.0
# (dtype name, budget, batch sizes to try)
GRID = [
    ("bf16", 280, (8, 16)),
    ("bf16", 1120, (8,)),
    ("fp32", 280, (8,)),
    ("fp32", 1120, (4,)),
]
DTYPES = {"bf16": torch.bfloat16, "fp32": torch.float32}


def free_gpu() -> None:
    gc.collect()
    torch.cuda.empty_cache()


def timed_encode(
    model: SentenceTransformer, images: list[Image.Image], batch: int
) -> tuple[np.ndarray, float]:
    """Encode batch by batch; stop when the time cap is passed. Returns (vectors, seconds)."""
    chunks = []
    torch.cuda.synchronize()
    start = time.perf_counter()
    for i in range(0, len(images), batch):
        chunks.append(embed_images(model, images[i : i + batch], batch_size=batch))
        torch.cuda.synchronize()
        if time.perf_counter() - start > TIME_CAP_S:
            break
    return np.concatenate(chunks), time.perf_counter() - start


def bench_gpu(images: list[Image.Image]) -> dict[tuple[str, int], np.ndarray]:
    kept: dict[tuple[str, int], np.ndarray] = {}
    for dtype_name, budget, batches in GRID:
        model = load_embedder(DTYPES[dtype_name], "cuda", budget)
        embed_images(model, images[:2], batch_size=2)  # warm-up
        for batch in batches:
            torch.cuda.reset_peak_memory_stats()
            try:
                vectors, seconds = timed_encode(model, images, batch)
                peak = torch.cuda.max_memory_allocated() / 2**20
                partial = "" if len(vectors) == len(images) else f" PARTIAL({len(vectors)} imgs, cap hit)"
                print(f"GPU {dtype_name} budget={budget} batch={batch} "
                      f"img/s={len(vectors) / seconds:.2f} nan={int(np.isnan(vectors).sum())} "
                      f"peak_vram_mib={peak:.0f}{partial}", flush=True)
                kept.setdefault((dtype_name, budget), vectors)
            except torch.OutOfMemoryError:
                print(f"GPU {dtype_name} budget={budget} batch={batch} OOM", flush=True)
                free_gpu()
        del model
        free_gpu()
    return kept


def report_cosine(kept: dict[tuple[str, int], np.ndarray]) -> None:
    for budget in (280, 1120):
        a, b = kept.get(("bf16", budget)), kept.get(("fp32", budget))
        if a is None or b is None:
            print(f"COSINE budget={budget} missing", flush=True)
            continue
        n = min(len(a), len(b))  # partial runs: compare the common prefix
        cos = np.sum(a[:n] * b[:n], axis=1)  # rows are unit length
        print(f"COSINE bf16-vs-fp32 budget={budget} n={n} min={cos.min():.4f} "
              f"mean={cos.mean():.4f}", flush=True)


def shared_space_check() -> None:
    """Does a red image sit nearer to the word red than to blue (and the reverse)?"""
    model = load_embedder(torch.bfloat16, "cuda")
    red = Image.new("RGB", (256, 256), (255, 0, 0))
    blue = Image.new("RGB", (256, 256), (0, 0, 255))
    img = embed_images(model, [red, blue], batch_size=2)
    txt = model.encode(["a solid red image", "a solid blue image"],
                       prompt_name="Document", convert_to_numpy=True).astype(np.float32)
    txt /= np.linalg.norm(txt, axis=1, keepdims=True)
    sims = img @ txt.T
    ok = bool(sims[0, 0] > sims[0, 1] and sims[1, 1] > sims[1, 0])
    print(f"SHARED_SPACE pass={ok} sims={np.round(sims, 3).tolist()}", flush=True)
    del model
    free_gpu()


def bench_cpu(images: list[Image.Image]) -> None:
    model = load_embedder(torch.float32, "cpu", 280)
    subset = images[:8]
    embed_images(model, subset[:2], batch_size=2)  # warm-up
    start = time.perf_counter()
    embed_images(model, subset, batch_size=4)
    print(f"CPU fp32 budget=280 images=8 img/s={8 / (time.perf_counter() - start):.2f}", flush=True)
    model.encode("who was with me at the cafe", prompt_name="SearchQuery")  # warm-up
    times = []
    for _ in range(20):
        start = time.perf_counter()
        model.encode("how many times did I go to the gym", prompt_name="SearchQuery")
        times.append((time.perf_counter() - start) * 1000)
    print(f"CPU text query ms p50={np.percentile(times, 50):.0f} "
          f"p95={np.percentile(times, 95):.0f}", flush=True)


if __name__ == "__main__":
    print("torch", torch.__version__, "gpu", torch.cuda.get_device_name(0), flush=True)
    # Copied from s2_bench.log (first run, 100 images); not measured by this run.
    print("OBSERVED earlier (log s2_bench.log): GPU bf16 budget=280 batch=32 "
          "img/s=0.6 nan=0 peak_vram_mib=3458", flush=True)
    pics = synthetic_images(N_IMAGES, seed=7)
    report_cosine(bench_gpu(pics))
    shared_space_check()
    bench_cpu(pics)
    print("DONE", flush=True)
