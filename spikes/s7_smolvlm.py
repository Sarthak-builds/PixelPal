"""Spike S7: can SmolVLM caption photos on a 4 GB GPU next to the embedder? Throwaway.

Measures only what fake images can show: peak VRAM, speed, JSON validity, and a co-residence
check with the S2 embedder. Caption QUALITY is not measured: fake images have no real scene
content, and spikes never read real photos. Run with the spikes venv, from the repo root:
    HF_HOME=D:/pixelpal-cache/hf D:/pixelpal-cache/spikes-venv/Scripts/python spikes/s7_smolvlm.py
"""

import gc
import json
import random
import sys
import time
from pathlib import Path

import torch
from PIL import Image, ImageDraw
from transformers import AutoModelForImageTextToText, AutoProcessor

sys.path.insert(0, str(Path(__file__).parent))
from s2_embed import load_embedder  # noqa: E402

MODELS = ("HuggingFaceTB/SmolVLM-500M-Instruct", "HuggingFaceTB/SmolVLM-256M-Instruct")
N_SCENES, N_CARDS = 25, 25
# Option 1 (grill, 2026-12-22): a plain "reply with JSON" prompt gave 0/2 valid JSON on 500M.
# So each field has its own short prompt, and code builds the JSON. It is valid by construction.
FIELD_PROMPTS = {
    "scene": "What kind of scene is this? Answer with one short phrase.",
    "objects": "List the main objects you see, separated by commas. No other words.",
    "activity": "What is happening? Answer with one short phrase.",
    "text_seen": "Copy the text visible in the image exactly. If there is no text, answer: none",
}
MAX_NEW_TOKENS = 40  # per field
MAX_OBJECTS = 8
LONGEST_EDGE = 512  # caps image tokens; SmolVLM default splits big images into many tiles


def scene_images(count: int, seed: int) -> list[Image.Image]:
    """Drawn scenes at phone-like size: sky, ground, a few shapes. Fake data only."""
    rng = random.Random(seed)
    images = []
    for _ in range(count):
        img = Image.new("RGB", (1024, 768), (rng.randrange(90, 200), rng.randrange(150, 230), 235))
        draw = ImageDraw.Draw(img)
        draw.rectangle(
            (0, 520, 1024, 768), fill=(rng.randrange(40, 120), rng.randrange(100, 180), 60)
        )
        for _ in range(rng.randrange(3, 8)):
            x, y, r = rng.randrange(60, 960), rng.randrange(300, 700), rng.randrange(20, 90)
            draw.ellipse(
                (x - r, y - r, x + r, y + r), fill=tuple(rng.randrange(256) for _ in range(3))
            )
        images.append(img)
    return images


def card_images(count: int, seed: int) -> list[Image.Image]:
    """SPECIMEN-style cards with an invalid fake number. Fake data only."""
    rng = random.Random(seed)
    images = []
    for _ in range(count):
        img = Image.new("RGB", (640, 400), (250, 250, 240))
        draw = ImageDraw.Draw(img)
        number = " ".join(f"{rng.randrange(10000):04d}" for _ in range(3))
        draw.text((30, 40), "SPECIMEN - NOT A REAL DOCUMENT", fill=(160, 0, 0))
        draw.text((30, 140), f"No. {number}", fill=(0, 0, 0))
        draw.text((30, 200), f"Name: TEST PERSON {rng.randrange(100)}", fill=(0, 0, 0))
        images.append(img)
    return images


def build_caption(raw: dict[str, str]) -> dict[str, object]:
    """Turn four raw answers into the caption object. Bounded, so it is always safe to store."""
    objects = [o.strip(" .") for o in raw["objects"].split(",") if o.strip(" .")]
    text_seen = "" if raw["text_seen"].strip(" .").lower() == "none" else raw["text_seen"].strip()
    return {
        "scene": raw["scene"].strip()[:120],
        "objects": objects[:MAX_OBJECTS],
        "activity": raw["activity"].strip()[:120],
        "text_seen": text_seen[:300],
    }


def usable(caption: dict[str, object]) -> bool:
    """JSON round-trips AND the model said something for scene, objects and activity."""
    back = json.loads(json.dumps(caption))
    return bool(back["scene"] and back["objects"] and back["activity"])


def free_gpu() -> None:
    gc.collect()
    torch.cuda.empty_cache()


def run(model_id: str, images: list[Image.Image], with_embedder: bool) -> None:
    embedder = load_embedder(torch.bfloat16, "cuda", 280) if with_embedder else None
    torch.cuda.reset_peak_memory_stats()
    base = torch.cuda.memory_allocated() / 2**20
    processor = AutoProcessor.from_pretrained(
        model_id, size={"longest_edge": LONGEST_EDGE}, do_image_splitting=False
    )
    model = AutoModelForImageTextToText.from_pretrained(model_id, dtype=torch.bfloat16).to("cuda")
    templates = {
        key: processor.apply_chat_template(
            [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}],
            add_generation_prompt=True,
        )
        for key, prompt in FIELD_PROMPTS.items()
    }
    ok, seconds, samples = 0, [], []
    try:
        for i, image in enumerate(images):
            raw: dict[str, str] = {}
            torch.cuda.synchronize()
            start = time.perf_counter()
            for key, template in templates.items():
                inputs = processor(text=template, images=[image], return_tensors="pt").to("cuda")
                with torch.inference_mode():
                    out = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
                raw[key] = processor.batch_decode(
                    out[:, inputs["input_ids"].shape[1] :], skip_special_tokens=True
                )[0]
            torch.cuda.synchronize()
            seconds.append(time.perf_counter() - start)
            caption = build_caption(raw)
            ok += usable(caption)
            print(f"  img {i} {seconds[-1]:.1f}s", flush=True)
            if i in (0, N_SCENES):  # one scene and one card, for the eye
                samples.append(json.dumps(caption)[:300])
        free_mib, total_mib = (x / 2**20 for x in torch.cuda.mem_get_info())
        peak = torch.cuda.max_memory_allocated() / 2**20
        seconds_sorted = sorted(seconds)
        p50, p95 = seconds_sorted[len(seconds) // 2], seconds_sorted[int(len(seconds) * 0.95) - 1]
        print(
            f"{model_id} embedder={with_embedder} n={len(images)} caption_usable={ok}/{len(images)} "
            f"s_per_img_p50={p50:.2f} p95={p95:.2f} total_s={sum(seconds):.1f} "
            f"peak_alloc_mib={peak:.0f} embedder_mib={base:.0f} "
            f"gpu_free_mib={free_mib:.0f}/{total_mib:.0f}",
            flush=True,
        )
        for s in samples:
            print("  sample:", s.replace("\n", " "), flush=True)
    except torch.OutOfMemoryError:
        print(f"{model_id} embedder={with_embedder} OOM", flush=True)
    del model, processor, embedder
    free_gpu()


def main() -> None:
    images = scene_images(N_SCENES, seed=7) + card_images(N_CARDS, seed=8)
    print(f"torch {torch.__version__} cuda={torch.cuda.is_available()} images={len(images)}")
    for model_id in MODELS:
        run(model_id, images, with_embedder=False)
        run(model_id, images, with_embedder=True)


if __name__ == "__main__":
    main()
