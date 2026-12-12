"""Spike S3: find faces and embeddings with OpenCV YuNet + SFace. Throwaway; never in src/.

Real faces are private. The output folder must be OUTSIDE the repo (checked), and nothing
here prints a path, a folder name, or a label.
"""
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from huggingface_hub import hf_hub_download

REPO_ROOT = Path(__file__).resolve().parents[1]
YUNET_REPO, YUNET_FILE = "opencv/face_detection_yunet", "face_detection_yunet_2023mar.onnx"
SFACE_REPO, SFACE_FILE = "opencv/face_recognition_sface", "face_recognition_sface_2021dec.onnx"
SCORE_MIN = 0.7  # ADR 0009: YuNet score >= 0.7
FACE_PX_MIN = 40  # ADR 0009: faces under about 40 px skip clustering
MAX_SIDE = 1280  # shrink big photos before detection, for speed
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass(frozen=True)
class Face:
    crop: np.ndarray  # aligned 112 x 112 BGR crop
    embedding: np.ndarray  # unit length, float32


def ensure_outside_repo(path: Path) -> None:
    resolved = path.resolve()
    if resolved == REPO_ROOT or REPO_ROOT in resolved.parents:
        raise ValueError(f"{path} is inside the repo; real faces must stay outside it")


def load_models() -> tuple[cv2.FaceDetectorYN, cv2.FaceRecognizerSF]:
    detector_file = hf_hub_download(YUNET_REPO, YUNET_FILE)
    recognizer_file = hf_hub_download(SFACE_REPO, SFACE_FILE)
    detector = cv2.FaceDetectorYN.create(detector_file, "", (320, 320), score_threshold=SCORE_MIN)
    recognizer = cv2.FaceRecognizerSF.create(recognizer_file, "")
    return detector, recognizer


def extract_faces(
    detector: cv2.FaceDetectorYN, recognizer: cv2.FaceRecognizerSF, image: np.ndarray
) -> list[Face]:
    height, width = image.shape[:2]
    scale = min(1.0, MAX_SIDE / max(height, width))
    if scale < 1.0:
        image = cv2.resize(image, (int(width * scale), int(height * scale)))
        height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, rows = detector.detect(image)
    faces = []
    for row in rows if rows is not None else []:
        # ADR 0009 means face size in the ORIGINAL photo, so undo the shrink first.
        if min(row[2], row[3]) / scale < FACE_PX_MIN:
            continue
        crop = recognizer.alignCrop(image, row)
        vector = recognizer.feature(crop).reshape(-1).astype(np.float32)
        faces.append(Face(crop, vector / np.linalg.norm(vector)))
    return faces


def extract_folder(photos_dir: Path, out_dir: Path) -> dict[str, int]:
    """Save crops to out_dir/crops/unsorted and vectors to out_dir/embeddings.npz. Counts only."""
    ensure_outside_repo(out_dir)
    detector, recognizer = load_models()
    unsorted = out_dir / "crops" / "unsorted"
    unsorted.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    vectors: list[np.ndarray] = []
    photos = unreadable = 0
    for path in sorted(photos_dir.rglob("*")):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        photos += 1
        image = cv2.imread(str(path))
        if image is None:
            unreadable += 1
            continue
        for face in extract_faces(detector, recognizer, image):
            name = f"face_{len(names) + 1:06d}.jpg"
            cv2.imwrite(str(unsorted / name), face.crop)
            names.append(name)
            vectors.append(face.embedding)
    np.savez(out_dir / "embeddings.npz", names=np.array(names), vectors=np.array(vectors))
    return {"photos": photos, "unreadable": unreadable, "faces": len(names),
            "embedding_dim": int(vectors[0].shape[0]) if vectors else 0}


def load_labelled(out_dir: Path) -> tuple[np.ndarray, list[str]]:
    """Embeddings and labels from out_dir/crops/<person>/ folders (not 'unsorted')."""
    data = np.load(out_dir / "embeddings.npz")
    by_name = {str(n): v for n, v in zip(data["names"], data["vectors"], strict=True)}
    vectors, labels = [], []
    for folder in sorted((out_dir / "crops").iterdir()):
        if not folder.is_dir() or folder.name == "unsorted":
            continue
        for crop in sorted(folder.glob("*.jpg")):
            if crop.name in by_name:
                vectors.append(by_name[crop.name])
                labels.append(folder.name)
    return np.array(vectors), labels
