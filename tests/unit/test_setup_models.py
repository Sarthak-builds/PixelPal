import socket
from pathlib import Path

import pytest

from pixelpal.config import Settings
from pixelpal.setup.models import (
    ModelStatus,
    OsFileProbe,
    all_ready,
    check_models,
)


class FakeFileProbe:
    """Stand-in for the disk: sizes and hashes keyed by path. Missing path has no size."""

    def __init__(self, sizes: dict[Path, int], hashes: dict[Path, str]) -> None:
        self._sizes = sizes
        self._hashes = hashes

    def size(self, path: Path) -> int | None:
        return self._sizes.get(path)

    def sha256(self, path: Path) -> str:
        return self._hashes[path]


def _by_key(statuses: list[ModelStatus]) -> dict[str, ModelStatus]:
    return {status.key: status for status in statuses}


def _settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Settings:
    # Point the Hugging Face cache at an empty folder so the real machine cache never counts.
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    return Settings(**overrides)


def test_face_model_missing_when_file_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    statuses = _by_key(check_models(settings, fs=FakeFileProbe({}, {})))

    detector = statuses["face_detector"]
    assert detector.present is False
    assert detector.verified is None
    assert detector.size_mb is None


def test_face_model_verified_when_hash_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch, faces_yunet_sha256="abc123")
    probe = FakeFileProbe(
        sizes={settings.faces_yunet_path: 2 * 1024 * 1024},
        hashes={settings.faces_yunet_path: "abc123"},
    )

    detector = _by_key(check_models(settings, fs=probe))["face_detector"]

    assert detector.present is True
    assert detector.verified is True
    assert detector.size_mb == 2.0


def test_face_model_unverified_false_when_hash_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch, faces_sface_sha256="expected")
    probe = FakeFileProbe(
        sizes={settings.faces_sface_path: 10},
        hashes={settings.faces_sface_path: "something-else"},
    )

    recogniser = _by_key(check_models(settings, fs=probe))["face_recogniser"]

    assert recogniser.present is True
    assert recogniser.verified is False


def test_embedder_present_when_hf_folder_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch, embedder_model_id="google/embeddinggemma-2")
    (tmp_path / "hf" / "hub" / "models--google--embeddinggemma-2").mkdir(parents=True)

    embedder = _by_key(check_models(settings, fs=FakeFileProbe({}, {})))["embedder"]

    assert embedder.present is True
    assert embedder.verified is None


def test_how_to_fix_has_no_path_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(tmp_path, monkeypatch, faces_sface_sha256="expected")
    probe = FakeFileProbe(
        sizes={settings.faces_sface_path: 10},
        hashes={settings.faces_sface_path: "other"},
    )

    for status in check_models(settings, fs=probe):
        assert not any(char in status.how_to_fix for char in "/\\:"), status.key


def test_embedder_how_to_fix_mentions_hugging_face_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch)

    embedder = _by_key(check_models(settings, fs=FakeFileProbe({}, {})))["embedder"]

    assert "Hugging Face" in embedder.how_to_fix
    assert "terms" in embedder.how_to_fix
    assert "sign in" in embedder.how_to_fix


def test_all_ready_false_when_any_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(tmp_path, monkeypatch)
    statuses = check_models(settings, fs=FakeFileProbe({}, {}))

    assert all_ready(statuses) is False


def test_check_makes_no_network_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class ForbiddenSocket:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("network call attempted")

    monkeypatch.setattr(socket, "socket", ForbiddenSocket)
    settings = _settings(tmp_path, monkeypatch)

    statuses = check_models(settings, fs=FakeFileProbe({}, {}))

    assert len(statuses) == 4


def test_os_probe_sha256_matches_hashlib_when_file_is_large(tmp_path: Path) -> None:
    import hashlib

    data = b"x" * (2 * 1024 * 1024 + 17)
    target = tmp_path / "model.onnx"
    target.write_bytes(data)

    probe = OsFileProbe()

    assert probe.size(target) == len(data)
    assert probe.sha256(target) == hashlib.sha256(data).hexdigest()
    assert probe.size(tmp_path / "missing.onnx") is None
