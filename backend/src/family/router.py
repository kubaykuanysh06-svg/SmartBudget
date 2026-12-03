"""Authenticated endpoints for one family group per account."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User
from src.core.dependencies import get_current_user, get_db
from src.core.exceptions import NotFound
from src.deals.shopping_router import Area
from src.family import analytics, basket, nutrition, services
from src.family.schemas import (
    AcceptInvitation, BasketDraft, BudgetDraft, FamilyDraft, MealDraft, NutritionSettings, OperationDraft,
)
from src.transactions.repositories import get_by_id

router = APIRouter(prefix="/family", tags=["family"])
Database = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("")
async def overview(db: Database, user: CurrentUser):
    return await services.overview(db, user.id)


@router.post("", status_code=201)
async def create(body: FamilyDraft, db: Database, user: CurrentUser):
    return await services.create(db, user.id, body)


@router.post("/invitations", status_code=201)
async def invite(db: Database, user: CurrentUser):
    return await services.invite(db, user.id)


@router.post("/join")
async def join(body: AcceptInvitation, db: Database, user: CurrentUser):
    return await services.accept(db, user.id, body.code)


@router.put("/budget")
async def set_budget(body: BudgetDraft, db: Database, user: CurrentUser):
    return await services.set_budget(db, user.id, body)


@router.get("/operations/{operation_id}")
async def operation(operation_id: UUID, db: Database, user: CurrentUser):
    return await services.detail(db, user.id, operation_id)


@router.put("/operations/{operation_id}")
async def set_operation(operation_id: UUID, body: OperationDraft, db: Database, user: CurrentUser):
    transaction = await get_by_id(db, operation_id, user.id, for_update=True)
    if transaction is None:
        raise NotFound("Operation not found")
    await services.save_operation(db, user.id, transaction, body)
    return await services.detail(db, user.id, operation_id)


@router.get("/analytics")
async def report(date_from: date, date_to: date, db: Database, user: CurrentUser,
                 scope: analytics.Scope = "family", member_id: UUID | None = None):
    member = await services.membership(db, user.id)
    return await analytics.report(db, member, date_from, date_to, scope, member_id)


@router.get("/analytics/lines")
async def report_lines(date_from: date, date_to: date, db: Database, user: CurrentUser,
                       scope: analytics.Scope = "family", member_id: UUID | None = None,
                       group: Literal["total", "food", "purchased", "person", "product", "store", "category", "common", "unassigned"] = "total",
                       key: str = Query("", max_length=1000), offset: int = Query(0, ge=0)):
    member = await services.membership(db, user.id)
    return await analytics.drilldown(db, member, date_from, date_to, scope, member_id, group, key, offset)


@router.get("/nutrition")
async def diary(day: date, db: Database, user: CurrentUser):
    return await nutrition.diary(db, user.id, day)


@router.put("/nutrition")
async def set_goals(body: NutritionSettings, db: Database, user: CurrentUser):
    return await nutrition.settings(db, user.id, body)


@router.post("/nutrition/meals", status_code=201)
async def add_meal(body: MealDraft, db: Database, user: CurrentUser):
    return await nutrition.create(db, user.id, body)


@router.delete("/nutrition/meals/{meal_id}", status_code=204)
async def delete_meal(meal_id: UUID, db: Database, user: CurrentUser):
    await nutrition.remove(db, user.id, meal_id)


@router.get("/basket")
async def shopping_list(db: Database, user: CurrentUser):
    return await basket.list_items(db, await services.membership(db, user.id))


@router.post("/basket", status_code=201)
async def add_basket_item(body: BasketDraft, db: Database, user: CurrentUser):
    return await basket.add(db, await services.membership(db, user.id), body)


@router.put("/basket/{item_id}")
async def update_basket_item(item_id: UUID, body: BasketDraft, db: Database, user: CurrentUser):
    item = await basket.existing(db, await services.membership(db, user.id), item_id)
    item.data = body.model_dump(mode="json")
    return {"id": item.id, **item.data}


@router.delete("/basket/{item_id}", status_code=204)
async def delete_basket_item(item_id: UUID, db: Database, user: CurrentUser):
    item = await basket.existing(db, await services.membership(db, user.id), item_id)
    await db.delete(item)


@router.post("/basket/compare")
async def compare_basket(body: Area, db: Database, user: CurrentUser):
    return await basket.compare_basket(db, await services.membership(db, user.id), body)

