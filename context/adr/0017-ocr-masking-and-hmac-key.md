---
status: superseded by 0025
---
# OCR text: masked before storage, keyed HMAC in a second keyring entry

**Masked storage now.** Phase 02 stores OCR text in `photo_text` only after `mask_ids` has run (ADR 0001). Aadhaar numbers (12 digits, Verhoeff valid) keep the last 4 digits. PAN numbers keep the last 4 characters. A valid 12-digit window inside a longer digit run is masked too. If phase 04 finds that UIDAI forbids even masked storage outside a Data Vault, a new migration deletes the masked rows; the code stays the same.

**HMAC key.** The keyed HMAC of each detected number uses a second keyring entry (`get_or_create_hmac_key`), separate from the database key. It is created on first use. A noisy OCR read of the same number gives the same HMAC (digit confusions are normalised first). `mask_ids` takes the key as an argument and holds no secret itself. Phase 02 computes the HMAC but does not store it; storage comes with the document work in phase 04.

**OCR gate.** One text-box detector pass. Recognition runs only at `ocr_min_boxes` or more boxes (config, start value 3). English and Hindi only; the Devanagari recogniser is a config option.

**Known limits.** A valid number split by spaces inside a longer spaced run is not masked (not measured on real cards). Rotated text loses accuracy because boxes are cropped axis-aligned. Hindi OCR with a real Devanagari model is not measured.

**Legal reading (phase 04 grill, 2026-12-13).** The UIDAI Aadhaar Data Vault FAQ v10 (03.11.2025) sets its storage rules for requesting entities (Q12, Q24), and Circular 8 of 2025 is reported to limit them to those entities (secondary source; the circular was not read). A person who keeps their own photos is not named. Q23 forbids a plain hash as a reference key and does not mention a keyed HMAC. Personal use keeps this ADR. If PixelPal is ever given to other people, ask UIDAI or a lawyer first. This is not legal advice.

**Tests.** A DB-wide sweep (all tables, shadow tables, and the `-wal` file) must find zero valid 12-digit strings after indexing fake SPECIMEN cards.
