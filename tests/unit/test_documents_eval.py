import re
from pathlib import Path

import pytest
from eval._common import MemoryKeyStore
from eval.documents_eval import index_cards, run_documents, score_index
from eval.generator.cards import DOC_TYPES, EASY, Card, card_lines, generate_cards
from test_ocr_stage import has_valid_window, to_text

from pixelpal.db.connection import open_encrypted
from pixelpal.db.writer import Writer
from pixelpal.perception.ocr import FakeOcrEngine


def raw_number_places(db_path: Path, key: str, cards: list[Card]) -> list[str]:
    """Where a raw card number was found. Names the place, never the number."""
    numbers = {re.sub(r"\s", "", c.number) for c in cards}
    with Writer(db_path, key) as writer:  # checkpoint the WAL so the -wal file is scanned too
        writer.submit(lambda c: c.execute("pragma wal_checkpoint(passive)")).result()
    found: list[str] = []
    conn = open_encrypted(db_path, key)
    try:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            for row in conn.execute(f'select * from "{table}"').fetchall():  # noqa: S608
                for value in row:
                    text = value.decode("latin-1") if isinstance(value, bytes) else str(value)
                    squashed = re.sub(r"\s", "", text)
                    found += [table for n in numbers if n in squashed]
    finally:
        conn.close()
    for file in (db_path, db_path.with_name(db_path.name + "-wal")):
        if file.exists():
            text = file.read_bytes().decode("latin-1")
            found += [file.name for n in numbers if n in text]
    return found


def valid_number_places(db_path: Path, key: str) -> list[str]:
    """Where a valid 12-digit window (Verhoeff) sits in any table, shadow table or the -wal file.

    Integers are skipped in FTS5 shadow tables: their segment ids are 12 to 13 digits long and
    pass the check by chance (found by this test: 3 of 6 hits were such ids). They are not text.
    """
    found: list[str] = []
    conn = open_encrypted(db_path, key)
    try:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            for row in conn.execute(f'select * from "{table}"').fetchall():  # noqa: S608
                values = [v for v in row if not (table.startswith("fts_") and isinstance(v, int))]
                found += [table for v in values if has_valid_window(to_text(v))]
    finally:
        conn.close()
    for file in (db_path, db_path.with_name(db_path.name + "-wal")):
        if file.exists() and has_valid_window(file.read_bytes().decode("latin-1")):
            found.append(file.name)
    return found


def fake_engine(cards: list[Card]) -> FakeOcrEngine:
    return FakeOcrEngine({c.data: card_lines(c) for c in cards})


def test_db_wide_sweep_finds_no_raw_number(tmp_path: Path) -> None:
    cards = generate_cards(seed=7, entities=8)  # two of each type, Aadhaar with a back card
    assert {c.doc_type for c in cards} == set(DOC_TYPES)

    db_path, key, _ = index_cards(tmp_path, cards, fake_engine(cards))

    assert raw_number_places(db_path, key, cards) == []  # also checkpoints the WAL
    assert valid_number_places(db_path, key) == []


def test_front_and_back_cards_dedup_to_one_entity(tmp_path: Path) -> None:
    cards = generate_cards(seed=3, entities=8)
    db_path, key, by_hash = index_cards(tmp_path, cards, fake_engine(cards))

    _, _, dedup = score_index(db_path, key, by_hash)

    conn = open_encrypted(db_path, key)
    try:
        aadhaar = conn.execute("select count(*) from documents where doc_type = 'aadhaar'")
        entities = aadhaar.fetchone()[0]
        links = conn.execute(
            "select count(*) from document_photos join documents on id = document_id"
            " where doc_type = 'aadhaar'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert [c.side for c in cards if c.doc_type == "aadhaar"].count("back") == 2
    assert (entities, links) == (2, 4)  # two people, each with a front and a back photo
    assert dedup == 1.0


def test_per_type_f1_above_floor_when_fake_engine_reads_easy_cards(tmp_path: Path) -> None:
    result = run_documents(tmp_path, seed=1, entities=40, noise_name="easy", engine_name="fake")

    # Measured 2026-12-13 (seed 1, 40 entities, easy, fake engine): every F1 = 1.000, dedup = 1.000.
    # The floor is lower on purpose: it catches a real drop, not a rounding change.
    for doc_type in DOC_TYPES:
        assert result.scores[doc_type].f1 >= 0.95, doc_type
    assert result.macro >= 0.95
    assert result.dedup >= 0.95
    assert EASY.label() == result.noise


@pytest.mark.integration
def test_real_engine_reads_easy_cards(tmp_path: Path) -> None:
    result = run_documents(tmp_path, seed=1, entities=8, noise_name="easy", engine_name="rapidocr")

    # Measured 2026-12-13 (seed 1, 8 entities, easy, rapidocr): macro F1 = 1.000, dedup = 1.000.
    assert result.macro >= 0.9
    assert result.dedup >= 0.9


def test_card_lines_and_key_store_are_shared_public_names() -> None:
    card = generate_cards(1, 1)[0]
    store = MemoryKeyStore()
    store.set_key("ab")
    assert card_lines(card)[0] == "NOT A REAL DOCUMENT"
    assert store.get_key() == "ab"
