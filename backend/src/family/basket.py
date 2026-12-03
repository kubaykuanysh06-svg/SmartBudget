"""Compare one shopping list across nearby branches."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import BadRequest, NotFound
from src.deals import comparison, locations
from src.deals.shopping_router import Area
from src.family.models import BasketItem, Family, Member
from src.family.schemas import BasketDraft
from src.transactions.receipt_insights import ZERO, money, normalized, number, product_from_item


async def list_items(db: AsyncSession, member: Member):
    return [{"id": item.id, **item.data} for item in await db.scalars(
        select(BasketItem).where(BasketItem.family_id == member.family_id).order_by(BasketItem.id)
    )]


async def add(db: AsyncSession, member: Member, draft: BasketDraft):
    await db.scalar(select(Family.id).where(Family.id == member.family_id).with_for_update())
    count = await db.scalar(select(func.count()).select_from(BasketItem).where(BasketItem.family_id == member.family_id))
    if count >= 30:
        raise BadRequest("The family shopping list can hold up to 30 items")
    item = BasketItem(family_id=member.family_id, data=draft.model_dump(mode="json"))
    db.add(item)
    await db.flush()
    return {"id": item.id, **item.data}


async def existing(db: AsyncSession, member: Member, item_id):
    item = await db.scalar(select(BasketItem).where(BasketItem.id == item_id, BasketItem.family_id == member.family_id)
                           .with_for_update())
    if item is None:
        raise NotFound("Shopping item not found")
    return item


async def compare_basket(db: AsyncSession, member: Member, area: Area):
    items = [item for item in await list_items(db, member) if not item["checked"]]
    if not items:
        return {"branches": [], "recommendation": None, "available": True}
    local = await locations.nearby(area.lat, area.lon, area.radius)
    branches = {branch["id"]: {"id": branch["id"], "name": branch["name"], "address": branch["address"],
                               "distance_km": branch["distance_km"], "prices": {}}
                for branch in local["branches"][:30]}
    for item in items:
        wanted = product_from_item(item["product"])
        result = await comparison.compare(db, member.user_id, wanted.name, wanted, area.lat, area.lon, area.radius,
                                          ZERO, False, local["branches"], family_id=member.family_id)
        sold_out = {offer["branch_key"] for offer in result["offers"]
                    if offer["match"] == "exact" and offer["available_today"] is False}
        for offer in result["offers"]:
            if (offer["match"] != "exact" or offer["package_price"] is None or offer["condition"]
                    or offer["distance_km"] is None or (offer["branch_key"] in sold_out and offer["available_today"] is not True)):
                continue
            branch_id = next((branch["id"] for branch in local["branches"]
                              if normalized(branch["address"]) and normalized(branch["address"]) == normalized(offer["address"])
                              and set(normalized(branch["name"]).split()) & set(normalized(offer["store"]).split())),
                             offer["branch_key"] or offer["id"])
            row = branches.setdefault(branch_id, {
                "id": branch_id, "name": " · ".join(filter(None, (offer["store"], offer["branch"]))),
                "address": offer["address"], "distance_km": offer["distance_km"], "prices": {},
            })
            price = number(offer["package_price"])
            previous = row["prices"].get(item["id"])
            verified = offer["current_price_verified"] and offer["available_today"] is True
            if previous and (previous["verified"], previous["day"]) >= (verified, offer["date"]):
                continue
            row["prices"][item["id"]] = {
                "id": item["id"], "name": item["product"]["name"], "packs": item["packs"], "amount": money(price * item["packs"]),
                "day": offer["date"], "verified": verified,
            }
    rows = []
    for branch in branches.values():
        prices = branch.pop("prices")
        missing = [item["product"]["name"] for item in items if item["id"] not in prices]
        verified = not missing and all(entry["verified"] for entry in prices.values())
        partial = sum((number(entry["amount"]) for entry in prices.values()), ZERO)
        rows.append({**branch, "missing": missing, "prices": list(prices.values()), "total": money(partial) if not missing else None,
                     "verified": verified})
    rows.sort(key=lambda row: (row["total"] is None, not row["verified"], number(row["total"]), row["distance_km"]))
    complete = [row for row in rows if not row["missing"]]
    candidate = complete[0] if complete else None
    recommendation = None
    if candidate:
        competitors = [row for row in complete[1:] if row["verified"] == candidate["verified"]]
        alternative = min(competitors, key=lambda row: row["distance_km"], default=None)
        recommendation = {"branch": candidate["id"], "total": candidate["total"], "verified": candidate["verified"],
                          "distance_km": candidate["distance_km"], "alternative": alternative["id"] if alternative else None,
                          "alternative_name": alternative["name"] if alternative else None,
                          "savings": money(number(alternative["total"]) - number(candidate["total"])) if alternative else None}
    return {"branches": rows, "recommendation": recommendation, "available": local["available"]}

