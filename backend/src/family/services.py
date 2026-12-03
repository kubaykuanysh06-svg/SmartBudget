"""Group membership and transaction visibility."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.exceptions import BadRequest, Forbidden, NotFound
from src.family.models import Family, Invitation, Member, MonthlyBudget, Operation
from src.family.schemas import BudgetDraft, FamilyDraft, OperationDraft, Split
from src.transactions.models import Transaction, TransactionType
from src.transactions.receipt_insights import ZERO, money, number
from src.transactions.receipts import allocate_payment


async def membership(db: AsyncSession, user_id: UUID, required: bool = True) -> Member | None:
    member = await db.get(Member, user_id)
    if required and member is None:
        raise NotFound("Family membership required")
    return member


async def overview(db: AsyncSession, user_id: UUID) -> dict:
    member = await membership(db, user_id, False)
    if member is None:
        return {"family": None}
    family = await db.get(Family, member.family_id)
    members = (await db.execute(
        select(Member, User.name).join(User, User.id == Member.user_id)
        .where(Member.family_id == member.family_id).order_by(User.name, Member.user_id)
    )).all()
    budgets = await db.scalars(select(MonthlyBudget).where(MonthlyBudget.family_id == member.family_id)
                               .order_by(MonthlyBudget.month.desc()))
    return {
        "family": {"id": family.id, "name": family.name}, "viewer_id": user_id, "admin": member.admin,
        "members": [{"id": row.user_id, "name": name, "admin": row.admin,
                     "nutrition": row.nutrition if row.user_id == user_id or row.nutrition.get("shared") else None}
                    for row, name in members],
        "budgets": [{"month": row.month, "limit": money(row.limit)} for row in budgets],
    }


async def _join(db: AsyncSession, user_id: UUID, family_id: UUID, admin: bool = False):
    if await membership(db, user_id, False):
        raise BadRequest("Already in a family")
    try:
        async with db.begin_nested():
            db.add(Member(user_id=user_id, family_id=family_id, admin=admin))
            await db.flush()
    except IntegrityError:
        raise BadRequest("Already in a family") from None


async def create(db: AsyncSession, user_id: UUID, draft: FamilyDraft):
    group = Family(name=draft.name)
    db.add(group)
    await db.flush()
    await _join(db, user_id, group.id, admin=True)
    return await overview(db, user_id)


def digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def invite(db: AsyncSession, user_id: UUID):
    member = await membership(db, user_id)
    if not member.admin:
        raise Forbidden("Only a family administrator can invite")
    now = datetime.now(UTC)
    await db.execute(delete(Invitation).where(Invitation.family_id == member.family_id, Invitation.expires_at <= now))
    code = secrets.token_urlsafe(32)
    expires = now + timedelta(days=2)
    db.add(Invitation(digest=digest(code), family_id=member.family_id, expires_at=expires))
    return {"code": code, "expires_at": expires}


async def accept(db: AsyncSession, user_id: UUID, code: str):
    invitation = await db.scalar(select(Invitation).where(Invitation.digest == digest(code)).with_for_update())
    if invitation is None or invitation.expires_at <= datetime.now(UTC):
        raise NotFound("Invitation expired or unavailable")
    await db.scalar(select(Family.id).where(Family.id == invitation.family_id).with_for_update())
    count = await db.scalar(select(func.count()).select_from(Member).where(Member.family_id == invitation.family_id))
    if count >= 30:
        raise BadRequest("Family member limit reached")
    await _join(db, user_id, invitation.family_id)
    await db.delete(invitation)
    return await overview(db, user_id)


async def set_budget(db: AsyncSession, user_id: UUID, draft: BudgetDraft):
    from sqlalchemy.dialects.postgresql import insert

    member = await membership(db, user_id)
    if not member.admin:
        raise Forbidden("Only a family administrator can change the budget")
    month = draft.month.replace(day=1)
    command = insert(MonthlyBudget).values(family_id=member.family_id, month=month, limit=draft.limit)
    await db.execute(command.on_conflict_do_update(
        index_elements=[MonthlyBudget.family_id, MonthlyBudget.month], set_={"limit": command.excluded.limit},
    ))
    return await overview(db, user_id)


def receipt_items(transaction: Transaction) -> list[dict]:
    return ((transaction.ai_metadata or {}).get("receipt") or {}).get("items") or []


def items_and_amounts(transaction: Transaction) -> list[tuple[dict, Decimal]]:
    items = receipt_items(transaction)
    if items:
        amounts = [number(item.get("allocated_amount")) for item in items]
        if sum(amounts, ZERO) != transaction.amount:
            totals = transaction.ai_metadata["receipt"].get("totals") or {}
            weights = totals.get("line_amounts") or []
            if len(weights) != len(items):
                weights = [item.get("line_total") for item in items]
            amounts = allocate_payment(transaction.amount, [max(ZERO, number(value)) for value in weights])
        return list(zip(items, amounts, strict=True))
    return [({"name": transaction.description, "category_id": str(transaction.category_id) if transaction.category_id else None},
             transaction.amount)]


def split_line(amount: Decimal, split: Split, members: set[UUID]) -> dict:
    if not (set(split.members) | set(split.amounts)) <= members:
        raise BadRequest("Select current members of this family")
    if split.method == "equal":
        selected = list(dict.fromkeys(split.members))
        if not selected:
            raise BadRequest("Select at least one member")
        shares = dict(zip(selected, allocate_payment(amount, [Decimal(1)] * len(selected)), strict=True))
    elif split.method == "exact":
        shares = split.amounts
        if not shares or sum(shares.values()) > amount:
            raise BadRequest("The assigned amount must fit within the item total")
    else:
        shares = {}
    common = amount if split.method == "common" else ZERO
    return {"method": split.method, "food": split.food, "shares": {str(key): money(value) for key, value in shares.items()},
            "common": money(common), "unassigned": money(amount - common - sum(shares.values(), ZERO))}


async def save_operation(db: AsyncSession, user_id: UUID, transaction: Transaction, draft: OperationDraft):
    if transaction.user_id != user_id:
        raise NotFound("Operation not found")
    if draft.scope == "private":
        await db.execute(delete(Operation).where(Operation.transaction_id == transaction.id))
        return
    member = await membership(db, user_id)
    members = set(await db.scalars(select(Member.user_id).where(Member.family_id == member.family_id)))
    payer = (draft.payer_id or user_id) if draft.scope == "shared" else user_id
    if payer not in members:
        raise BadRequest("Select a payer from this family")
    rows = items_and_amounts(transaction)
    if any(index < 0 or index >= len(rows) for index in draft.lines):
        raise BadRequest("Receipt items changed; review the split")
    allocations = {}
    receipt = (transaction.ai_metadata or {}).get("receipt") or {}
    if receipt.get("file_hash"):
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(member.family_id), 0))))
        stored = Transaction.ai_metadata["receipt"]
        same = stored["file_hash"].astext == receipt["file_hash"]
        if receipt.get("identity_hash"):
            same = or_(same, stored["identity_hash"].astext == receipt["identity_hash"])
        duplicate = await db.scalar(select(Operation.transaction_id)
            .join(Transaction, Transaction.id == Operation.transaction_id)
            .where(Operation.family_id == member.family_id,
                   Operation.transaction_id != transaction.id, same).limit(1))
        if duplicate:
            raise HTTPException(status_code=409, detail={"code": "duplicate_family_receipt", "id": str(duplicate)})
    if transaction.type == TransactionType.expense:
        for index, (_, amount) in enumerate(rows):
            split = draft.lines.get(index, Split())
            if draft.scope == "personal":
                split = Split(food=split.food)
            allocations[str(index)] = split_line(amount, split, members)
    operation = await db.get(Operation, transaction.id)
    if operation is None:
        operation = Operation(transaction_id=transaction.id, family_id=member.family_id)
        db.add(operation)
    operation.scope, operation.payer_id, operation.allocations = draft.scope, payer, allocations
    await db.flush()


def row_allocation(operation: Operation, index: int, amount: Decimal) -> dict:
    saved = operation.allocations.get(str(index), {})
    shares = saved.get("shares", {})
    common = number(saved.get("common"))
    assigned = common + sum(map(number, shares.values()), ZERO)
    if assigned > amount or (saved and assigned + number(saved.get("unassigned")) != amount):
        return {"method": "unassigned", "shares": {}, "common": "0.00", "unassigned": money(amount)}
    return {"method": saved.get("method", "unassigned"), "food": saved.get("food"), "shares": shares,
            "common": money(common), "unassigned": money(amount - assigned)}


async def reconcile(db: AsyncSession, transaction: Transaction, previous: list[tuple[dict, Decimal]], previous_type: TransactionType):
    operation = await db.get(Operation, transaction.id)
    if operation is not None:
        operation.allocations = {str(index): operation.allocations[str(index)]
                                 for index, (old, new) in enumerate(zip(previous, items_and_amounts(transaction)))
                                 if previous_type == transaction.type and old == new and str(index) in operation.allocations}


async def detail(db: AsyncSession, user_id: UUID, transaction_id: UUID):
    transaction = await db.get(Transaction, transaction_id)
    if transaction is None:
        raise NotFound("Operation not found")
    operation = await db.get(Operation, transaction_id)
    member = await membership(db, user_id, False)
    owner = transaction.user_id == user_id
    if not owner and (operation is None or member is None or member.family_id != operation.family_id):
        raise NotFound("Operation not found")
    scope = operation.scope if operation else "private"
    return {
        "id": transaction.id, "editable": owner, "scope": scope, "owner_id": transaction.user_id,
        "payer_id": operation.payer_id if operation else transaction.user_id, "type": transaction.type.value,
        "receipt": bool(receipt_items(transaction)), "merchant": transaction.merchant, "description": transaction.description,
        "day": transaction.transaction_date, "amount": money(transaction.amount),
        "items": [{
            "name": item.get("name"), "quantity": item.get("quantity"), "unit": item.get("unit"),
            "price": item.get("unit_price"), "discount": item.get("discount"), "amount": money(amount),
            "allocation": row_allocation(operation, index, amount) if operation
            and transaction.type == TransactionType.expense else None,
        } for index, (item, amount) in enumerate(items_and_amounts(transaction))],
    }

