from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import CsvImport, MonthlyBudget, Transaction
from app.schemas import PdfImportResponse, PdfImportSummary
from app.services.budget import quantize_money
from app.services.categorizer import (
    BatchCategorizerClient,
    build_default_llm_client,
    categorize_expenses,
)
from app.services.classifier import TransactionKind, classify_transaction
from app.services.common import get_or_create_profile
from app.services.dedup import compute_dedup_hashes, filter_new_rows
from app.services.parsers.base import RawRow, StatementParseError
from app.services.parsers.registry import resolve_parser

router = APIRouter(prefix="/api/imports", tags=["imports"])


def get_llm_client() -> BatchCategorizerClient | None:
    return build_default_llm_client()


def _sanitize_filename(filename: str | None) -> str:
    if not filename:
        return "statement.pdf"
    base = Path(filename).name.strip()
    return base or "statement.pdf"


@router.post("/pdf", response_model=PdfImportResponse)
def import_pdf_statement(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    llm_client: Annotated[BatchCategorizerClient | None, Depends(get_llm_client)],
    statement_type: Annotated[str | None, Form(alias="statementType")] = None,
) -> PdfImportResponse:
    settings = get_settings()
    safe_filename = _sanitize_filename(file.filename)
    content_type = (file.content_type or "").lower()

    # 1. Read and validate file size & type
    max_bytes = settings.max_pdf_upload_bytes
    file_bytes = file.file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        max_mb = max(1, max_bytes // (1024 * 1024))
        raise ApiError(
            status_code=413,
            code="PAYLOAD_TOO_LARGE",
            message=f"PDF file exceeds the {max_mb} MB upload limit.",
        )

    if not file_bytes:
        raise ApiError(
            status_code=422,
            code="EMPTY_FILE",
            message="Uploaded PDF file is empty.",
        )

    has_pdf_name = safe_filename.lower().endswith(".pdf")
    has_pdf_mime = "pdf" in content_type
    has_pdf_magic = file_bytes.startswith(b"%PDF-")
    if not has_pdf_magic or (not has_pdf_name and not has_pdf_mime):
        raise ApiError(
            status_code=422,
            code="INVALID_FILE_TYPE",
            message="Please upload a valid .pdf bank statement file.",
        )

    # 2 & 3. Resolve bank parser via registry (using selected statementType when provided)
    try:
        parser = resolve_parser(file_bytes, safe_filename, statement_type=statement_type)
        parsed = parser.parse(file_bytes)
    except StatementParseError as exc:
        raise ApiError(
            status_code=422,
            code=exc.code,
            message=exc.message,
        ) from exc

    # Ensure user profile exists before querying/writing user-scoped data
    profile = get_or_create_profile(db, current_user)
    existing_tx_count = db.scalar(
        select(func.count(Transaction.id)).where(Transaction.user_id == current_user.user_id)
    ) or 0

    # 4. Deduplicate against existing user transactions
    hashed_rows = compute_dedup_hashes(parsed.rows)
    new_rows, skipped_duplicates = filter_new_rows(db, current_user.user_id, hashed_rows)

    # 5. Classify expenses vs excluded items
    expense_entries: list[tuple[RawRow, str]] = []
    excluded_entries: list[tuple[RawRow, str, TransactionKind]] = []

    for row, dedup_hash in new_rows:
        kind = classify_transaction(row, account_holder=parsed.account_holder)
        if kind == "expense":
            expense_entries.append((row, dedup_hash))
        else:
            excluded_entries.append((row, dedup_hash, kind))

    effective_currency = (
        parsed.currency
        if parsed.currency and existing_tx_count == 0
        else profile.currency
    )

    # 6. Categorize expenses (saved custom rules -> LLM batch -> safe fallback)
    categorizations = categorize_expenses(
        db=db,
        user_id=current_user.user_id,
        expense_rows=[row for row, _ in expense_entries],
        currency=effective_currency,
        location_context=profile.location_context,
        llm_client=llm_client,
    )

    # 7. Persist csv_imports + transactions + missing monthly_budgets atomically
    affected_months = sorted({row.date.strftime("%Y-%m") for row, _ in new_rows})
    latest_month = affected_months[-1] if affected_months else None

    if parsed.currency and existing_tx_count == 0 and new_rows:
        profile.currency = parsed.currency

    import_record = CsvImport(
        user_id=current_user.user_id,
        file_name=safe_filename,
        detected_bank=parsed.bank_name,
        imported_expenses=len(expense_entries),
        excluded_items=len(excluded_entries),
        skipped_duplicates=skipped_duplicates,
    )
    db.add(import_record)
    db.flush()

    for (row, dedup_hash), cat_result in zip(expense_entries, categorizations, strict=True):
        db.add(
            Transaction(
                user_id=current_user.user_id,
                import_id=import_record.id,
                month=row.date.strftime("%Y-%m"),
                date=row.date,
                merchant=row.merchant,
                amount=quantize_money(abs(row.signed_amount)),
                kind="expense",
                category_id=cat_result.category_id,
                ai_reasoning=cat_result.ai_reasoning,
                short_reasoning=cat_result.short_reasoning,
                is_custom_rule=cat_result.is_custom_rule,
                dedup_hash=dedup_hash,
            )
        )

    for row, dedup_hash, kind in excluded_entries:
        db.add(
            Transaction(
                user_id=current_user.user_id,
                import_id=import_record.id,
                month=row.date.strftime("%Y-%m"),
                date=row.date,
                merchant=row.merchant,
                amount=quantize_money(abs(row.signed_amount)),
                kind=kind,
                category_id=None,
                ai_reasoning="",
                short_reasoning=None,
                is_custom_rule=False,
                dedup_hash=dedup_hash,
            )
        )

    if affected_months:
        existing_budget_months = set(
            db.scalars(
                select(MonthlyBudget.month).where(
                    MonthlyBudget.user_id == current_user.user_id,
                    MonthlyBudget.month.in_(affected_months),
                )
            ).all()
        )
        for month in affected_months:
            if month not in existing_budget_months:
                db.add(
                    MonthlyBudget(
                        user_id=current_user.user_id,
                        month=month,
                        target=quantize_money(profile.default_monthly_target),
                    )
                )

    db.commit()

    return PdfImportResponse(
        import_id=str(import_record.id),
        status="completed",
        file_name=import_record.file_name,
        detected_bank=import_record.detected_bank,
        latest_month=latest_month,
        affected_months=affected_months,
        summary=PdfImportSummary(
            imported_expenses=len(expense_entries),
            excluded_items=len(excluded_entries),
            skipped_duplicates=skipped_duplicates,
        ),
    )
