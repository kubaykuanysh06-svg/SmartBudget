"""Authenticated receipt review and storage endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.dependencies import get_current_user, get_db
from src.family import services as family
from src.family.schemas import OperationDraft
from src.transactions import receipts
from src.transactions.repositories import get_by_id
from src.transactions.receipt_schemas import (
    ReceiptCreate, ReceiptDraft, ReceiptResult, ReceiptTotals, ReceiptUpload,
)

router = APIRouter(prefix="/receipts", tags=["receipts"])


class FamilyReceiptCreate(ReceiptCreate):
    family: OperationDraft | None = None


class FamilyReceiptUpdate(ReceiptDraft):
    family: OperationDraft | None = None


@router.post("/upload", response_model=ReceiptUpload)
async def upload_receipt(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = await file.read(receipts.MAX_UPLOAD_BYTES + 1)
    return await receipts.extract_receipt(db, user.id, data)


@router.post("/preview", response_model=ReceiptTotals)
async def preview_receipt(body: ReceiptDraft, _user=Depends(get_current_user)):
    totals = receipts.calculate_totals(body)
    if body.paid:
        totals.allocated_amounts = receipts.allocate_payment(body.paid, totals.line_amounts)
    return totals


@router.post("", response_model=ReceiptResult, status_code=201)
async def save_receipt(
    body: FamilyReceiptCreate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    result = await receipts.save_receipt(db, user.id, body)
    if body.family is not None and not result.duplicate:
        row = await get_by_id(db, result.transaction.id, user.id, for_update=True)
        await family.save_operation(db, user.id, row, body.family)
    return result


@router.put("/{transaction_id}", response_model=ReceiptResult)
async def revise_receipt(
    transaction_id: UUID, body: FamilyReceiptUpdate,
    db: AsyncSession = Depends(get_db), user=Depends(get_current_user),
):
    row = await get_by_id(db, transaction_id, user.id, for_update=True)
    previous = family.items_and_amounts(row) if row else []
    result = await receipts.revise_receipt(db, user.id, transaction_id, body)
    if body.family is not None:
        await family.save_operation(db, user.id, row, body.family)
    else:
        await family.reconcile(db, row, previous, row.type)
    return result
