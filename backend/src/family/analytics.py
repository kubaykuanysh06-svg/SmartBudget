"""Recompute family reports from confirmed transactions and their visible allocations."""

from collections import defaultdict
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import Date, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.analytics.receipt_details import change_value, movement
from src.categories.models import Category
from src.core.exceptions import BadRequest, NotFound
from src.family.models import Member, MonthlyBudget, Operation
from src.family.services import items_and_amounts, membership, row_allocation
from src.transactions.models import Transaction, TransactionType
from src.transactions.receipt_insights import Line, ZERO, lines_for, money, normalized, number

Scope = Literal["family", "shared", "member"]
FOOD_NAMES = {"groceries", "dining", "азық түлік", "продукты", "food", "тамақтану", "кафе и рестораны"}


@dataclass
class Entry:
    tx: Transaction
    index: int
    line: Line | None
    name: str
    amount: Decimal
    food: bool
    category: str
    store: str
    shares: dict[str, Decimal]
    common: Decimal
    unassigned: Decimal

    @property
    def product_key(self) -> str:
        return self.line.product.key if self.line else normalized(self.name)


async def load_entries(db: AsyncSession, viewer: Member, start: date, end: date, scope: Scope, member_id: UUID | None):
    if scope == "member":
        member_id = member_id or viewer.user_id
        target = await db.get(Member, member_id)
        if target is None or target.family_id != viewer.family_id:
            raise NotFound("Family member not found")
    statement = (
        select(Transaction, Operation).outerjoin(Operation, Operation.transaction_id == Transaction.id)
        .where(Transaction.type == TransactionType.expense, Transaction.transaction_date.between(start, end))
        .order_by(Transaction.transaction_date.desc(), Transaction.id)
    )
    if scope == "shared":
        statement = statement.where(Operation.family_id == viewer.family_id, Operation.scope == "shared")
    elif scope == "member" and member_id == viewer.user_id:
        statement = statement.where(or_(Operation.family_id == viewer.family_id, Transaction.user_id == viewer.user_id))
    else:
        statement = statement.where(Operation.family_id == viewer.family_id)
    rows = (await db.execute(statement)).all()
    categories = {str(row.id): row for row in await db.scalars(
        select(Category).where(Category.user_id.in_(select(Member.user_id).where(Member.family_id == viewer.family_id)))
    )}
    result = []
    for tx, operation in rows:
        receipt = lines_for(tx)
        for index, (raw, amount) in enumerate(items_and_amounts(tx)):
            line = receipt[index] if receipt else None
            category = categories.get(str(raw.get("category_id")))
            parent = categories.get(str(category.parent_id)) if category else None
            food = bool(category and normalized(category.name) in FOOD_NAMES or parent and normalized(parent.name) in FOOD_NAMES)
            allocation = row_allocation(operation, index, amount) if operation else None
            if allocation and allocation.get("food") is not None:
                food = allocation["food"]
            if operation and operation.scope == "shared":
                shares = {key: number(value) for key, value in allocation["shares"].items()}
                common, unassigned = number(allocation["common"]), number(allocation["unassigned"])
            else:
                shares, common, unassigned = {str(tx.user_id): amount}, ZERO, ZERO
            if scope == "member":
                amount = shares.get(str(member_id), ZERO)
                if not amount:
                    continue
                shares, common, unassigned = {str(member_id): amount}, ZERO, ZERO
            result.append(Entry(tx, index, line, raw.get("name") or tx.description, amount, food,
                                category.name if category else "", (line.store_name if line else tx.merchant) or "",
                                shares, common, unassigned))
    return result


def _window(start: date, end: date):
    days = (end - start).days + 1
    if not 1 <= days <= 366 or (start - date.min).days < days:
        raise BadRequest("Choose a date range of 1 to 366 days")
    return start - timedelta(days=days), start - timedelta(days=1)


async def monthly_budgets(db: AsyncSession, viewer: Member, start: date, end: date):
    rows = list(await db.scalars(select(MonthlyBudget).where(
        MonthlyBudget.family_id == viewer.family_id,
        MonthlyBudget.month.between(start.replace(day=1), end.replace(day=1)),
    ).order_by(MonthlyBudget.month)))
    if not rows:
        return []
    month = cast(func.date_trunc("month", Transaction.transaction_date), Date)
    last = end.replace(day=monthrange(end.year, end.month)[1])
    totals = dict((await db.execute(select(month, func.sum(Transaction.amount))
        .select_from(Transaction).join(Operation, Operation.transaction_id == Transaction.id)
        .where(Operation.family_id == viewer.family_id, Operation.scope == "shared",
               Transaction.type == TransactionType.expense,
               Transaction.transaction_date >= rows[0].month, Transaction.transaction_date <= last)
        .group_by(month))).all())
    return [{"month": row.month, "limit": money(row.limit), "spent": money(totals.get(row.month, ZERO)),
             "remaining": money(row.limit - totals.get(row.month, ZERO))} for row in rows]


async def report(db: AsyncSession, viewer: Member, start: date, end: date, scope: Scope, member_id: UUID | None):
    prev_start, prev_end = _window(start, end)
    entries = await load_entries(db, viewer, prev_start, end, scope, member_id)
    now = [row for row in entries if row.tx.transaction_date >= start]
    before = [row for row in entries if row.tx.transaction_date < start]
    by_store, by_category, people = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal)
    for entry in now:
        for key, share in entry.shares.items():
            people[key] += share
        if entry.food:
            by_store[entry.store] += entry.amount
            by_category[entry.category] += entry.amount
    products = defaultdict(lambda: ([], []))
    for period, rows in enumerate((now, before)):
        for row in rows:
            if row.food:
                products[row.product_key][period].append(row)
    influences = []
    for key, (current, previous) in products.items():
        current_total, previous_total = [sum((row.amount for row in group), ZERO) for group in (current, previous)]
        effect = None
        if scope != "member" and all(row.line is not None for row in current + previous):
            effect = movement([row.line for row in current], [row.line for row in previous])
        influences.append({"key": key, "name": (current or previous)[0].name,
                           **change_value(current_total, previous_total), "movement": effect})
    influences.sort(key=lambda row: (-abs(number(row["difference"])), row["name"]))
    def breakdown(data):
        return [{"key": key, "amount": money(value)} for key, value in sorted(data.items(), key=lambda pair: (-pair[1], pair[0]))]
    return {
        "total": change_value(sum((row.amount for row in now), ZERO), sum((row.amount for row in before), ZERO)),
        "food": change_value(sum((row.amount for row in now if row.food), ZERO), sum((row.amount for row in before if row.food), ZERO)),
        "previous_from": prev_start, "previous_to": prev_end, "people": breakdown(people), "stores": breakdown(by_store),
        "categories": breakdown(by_category), "products": influences, "common": money(sum((row.common for row in now), ZERO)),
        "unassigned": money(sum((row.unassigned for row in now), ZERO)),
        "budgets": await monthly_budgets(db, viewer, start, end),
        "count": len({row.tx.id for row in now}),
    }


async def drilldown(db: AsyncSession, viewer: Member, start: date, end: date, scope: Scope, member_id: UUID | None,
                    group: str, key: str, offset: int):
    _window(start, end)
    entries = await load_entries(db, viewer, start, end, scope, member_id)
    def selected(row: Entry):
        if group == "person":
            return key in row.shares
        if group == "food":
            return row.food
        if group == "purchased":
            return row.food and row.line is not None
        if group == "product":
            return row.food and row.product_key == key
        if group == "store":
            return row.food and row.store == key
        if group == "category":
            return row.food and row.category == key
        if group == "common":
            return row.common > 0
        if group == "unassigned":
            return row.unassigned > 0
        return True
    matches = [row for row in entries if selected(row)]
    return {"total": len(matches), "rows": [{
        "id": row.tx.id, "index": row.index, "name": row.name, "day": row.tx.transaction_date,
        "store": row.store, "amount": money({"person": row.shares.get(key, ZERO), "common": row.common,
                                              "unassigned": row.unassigned}.get(group, row.amount)),
        "quantity": str(row.line.quantity) if row.line else None,
        "unit": row.line.quantity_unit if row.line else None,
    } for row in matches[offset:offset + 50]]}

