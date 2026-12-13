import hashlib
import re
import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Transaction
from app.services.parsers.base import RawRow

_HASH_QUERY_CHUNK_SIZE = 500


def normalize_merchant(merchant: str) -> str:
    return re.sub(r"\s+", " ", merchant.strip().lower())


def build_dedup_hash(row: RawRow, occurrence_index: int) -> str:
    normalized = normalize_merchant(row.merchant)
    payload = f"{row.date.isoformat()}|{row.signed_amount:.2f}|{normalized}|{occurrence_index}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_dedup_hashes(rows: list[RawRow]) -> list[tuple[RawRow, str]]:
    """
    Compute deterministic dedup hashes for chronological RawRows.

    Including occurrence_index (0, 1, 2, ...) for identical (date, amount, merchant)
    entries within the same statement preserves legitimate duplicate charges on the
    same day while skipping all of them on re-upload.
    """
    seen_counts: dict[tuple[str, str, str], int] = defaultdict(int)
    result: list[tuple[RawRow, str]] = []

    for row in rows:
        key = (
            row.date.isoformat(),
            f"{row.signed_amount:.2f}",
            normalize_merchant(row.merchant),
        )
        occurrence_index = seen_counts[key]
        seen_counts[key] += 1
        result.append((row, build_dedup_hash(row, occurrence_index)))

    return result


def filter_new_rows(
    db: Session,
    user_id: uuid.UUID,
    hashed_rows: list[tuple[RawRow, str]],
) -> tuple[list[tuple[RawRow, str]], int]:
    """Filter out rows whose dedup_hash already exists for this user."""
    if not hashed_rows:
        return [], 0

    all_hashes = [dedup_hash for _, dedup_hash in hashed_rows]
    existing_hashes: set[str] = set()

    for start in range(0, len(all_hashes), _HASH_QUERY_CHUNK_SIZE):
        chunk = all_hashes[start : start + _HASH_QUERY_CHUNK_SIZE]
        rows_found = db.scalars(
            select(Transaction.dedup_hash).where(
                Transaction.user_id == user_id,
                Transaction.dedup_hash.in_(chunk),
            )
        ).all()
        existing_hashes.update(rows_found)

    new_rows: list[tuple[RawRow, str]] = []
    skipped = 0
    seen_in_batch: set[str] = set()

    for row, dedup_hash in hashed_rows:
        if dedup_hash in existing_hashes or dedup_hash in seen_in_batch:
            skipped += 1
        else:
            seen_in_batch.add(dedup_hash)
            new_rows.append((row, dedup_hash))

    return new_rows, skipped
