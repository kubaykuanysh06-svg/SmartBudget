"""Compute meal totals from quantities entered by the eater."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import BadRequest, NotFound
from src.family.models import Meal
from src.family.schemas import MealDraft, NutritionSettings
from src.family.services import membership
from src.transactions.receipt_insights import ZERO, money, number

FIELDS = ("kcal", "protein", "fat", "carbs")


async def settings(db: AsyncSession, user_id, body: NutritionSettings):
    member = await membership(db, user_id)
    member.nutrition = body.model_dump(mode="json")
    return member.nutrition


def values(data):
    if not data["basis"]:
        return {key: None for key in FIELDS}
    quantity = number(data["amount"])
    if data["unit"] in ("kg", "l"):
        quantity *= 1000
    if data["basis"] != "pc":
        quantity /= 100
    return {key: money(quantity * number(data["nutrients"][key])) if data["nutrients"][key] is not None else None
            for key in FIELDS}


async def create(db: AsyncSession, user_id, body: MealDraft):
    await membership(db, user_id)
    row = Meal(user_id=user_id, day=body.day, data=body.model_dump(mode="json", exclude={"day"}))
    db.add(row)
    await db.flush()
    return {"id": row.id, "day": row.day, **row.data, "consumed": values(row.data)}


async def remove(db: AsyncSession, user_id, meal_id):
    row = await db.get(Meal, meal_id)
    if row is None or row.user_id != user_id:
        raise NotFound("Meal not found")
    await db.delete(row)


async def diary(db: AsyncSession, user_id, day: date):
    member = await membership(db, user_id)
    if day.year < 2 or day.year > 9998:
        raise BadRequest("Invalid day")
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    found = list(await db.scalars(select(Meal).where(Meal.user_id == user_id, Meal.day.between(start, end))
                                  .order_by(Meal.day.desc(), Meal.id)))
    items = [{"id": row.id, "day": row.day, **row.data, "consumed": values(row.data)} for row in found]
    daily = [row for row in items if row["day"] == day]
    targets = member.nutrition.get("targets", {})
    def totals(rows, days):
        return {key: {
            "amount": money(sum((number(row["consumed"][key]) for row in rows), ZERO)) if any(
                row["consumed"][key] is not None for row in rows) else None,
            "missing": sum(row["consumed"][key] is None for row in rows),
            "target": money(number(targets[key]) * days) if targets.get(key) is not None else None,
        } for key in FIELDS}
    return {"day": day, "week_from": start, "week_to": end, "items": daily,
            "day_total": totals(daily, 1), "week_total": totals(items, 7), "settings": member.nutrition}

