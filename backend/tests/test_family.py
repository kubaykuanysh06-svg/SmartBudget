"""Family acceptance scenarios against the real API and PostgreSQL."""

from datetime import date, timedelta
from decimal import Decimal

from src.deals import comparison, locations
from tests.conftest import register_and_login
from tests.test_receipt_insights import upload_token


async def create_family(client):
    owner = await register_and_login(client, "FamilyAdmin")
    member = await register_and_login(client, "FamilyMember")
    result = await client.post("/api/family", json={"name": "Test household"}, headers=owner["headers"])
    assert result.status_code == 201, result.text
    invite = await client.post("/api/family/invitations", headers=owner["headers"])
    assert invite.status_code == 201, invite.text
    joined = await client.post("/api/family/join", json={"code": invite.json()["code"]}, headers=member["headers"])
    assert joined.status_code == 200, joined.text
    assert len(joined.json()["members"]) == 2
    return owner, member, invite.json()["code"]


def operation(scope, payer=None, lines=None):
    return {"scope": scope, "payer_id": payer, "lines": lines or {}}


def receipt_body(user, tag, household=None):
    return {
        "merchant": "Family shop", "purchase_date": date.today().isoformat(),
        "receipt_number": tag, "paid": "6000",
        "upload_token": upload_token(user["user"]["id"], tag),
        "items": [{"name": "Milk 1 l", "brand": "Test", "package_size": "1", "package_unit": "l",
                   "quantity": "1", "unit": "pc", "unit_price": "6100", "line_total": "6100",
                   "discount": "100", "line_total_is_net": False}],
        "family": household,
    }


def totals_query(**params):
    return {"date_from": date.today().isoformat(), "date_to": date.today().isoformat(), **params}


async def test_receipt_allocations_budget_and_duplicate_visibility(client):
    owner, member, code = await create_family(client)
    outsider = await register_and_login(client, "FamilyOutsider")
    assert (await client.post("/api/family/join", json={"code": code}, headers=outsider["headers"])).status_code == 404
    owner_id, member_id = owner["user"]["id"], member["user"]["id"]
    budget = await client.put("/api/family/budget", json={"month": date.today().isoformat(), "limit": "10000"}, headers=owner["headers"])
    assert budget.status_code == 200, budget.text
    assert (await client.put("/api/family/budget", json={"month": date.today().isoformat(), "limit": "0"}, headers=member["headers"])).status_code == 403

    draft = operation("shared", member_id, {"0": {"method": "exact", "amounts": {owner_id: "3500", member_id: "2500"}, "food": True}})
    data = receipt_body(owner, "family-receipt-one", draft)
    result = await client.post("/api/receipts", json=data, headers=owner["headers"])
    assert result.status_code == 201, result.text
    transaction = result.json()["transaction"]
    url = f"/api/family/operations/{transaction['id']}"
    res = await client.get(url, headers=member["headers"])
    assert res.status_code == 200, res.text
    detail = res.json()
    assert detail["payer_id"] == member_id and detail["owner_id"] == owner_id
    assert detail["items"][0]["allocation"]["shares"] == {owner_id: "3500.00", member_id: "2500.00"}
    assert detail["items"][0]["discount"] == "100"
    assert not detail["editable"]
    assert (await client.get(url, headers=outsider["headers"])).status_code == 404

    again = await client.post("/api/receipts", json=data, headers=owner["headers"])
    assert again.status_code == 201 and again.json()["duplicate"]
    another = await client.post("/api/receipts", json=receipt_body(member, "family-receipt-one", operation("shared")),
                                headers=member["headers"])
    assert another.status_code == 409 and another.json()["detail"]["id"] == transaction["id"]
    listing = await client.get("/api/transactions", headers=member["headers"])
    assert listing.json()["items"] == []

    response = await client.get("/api/family/analytics", params=totals_query(), headers=member["headers"])
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["total"]["current"] == "6000.00" and report["food"]["current"] == "6000.00"
    assert report["food"]["percent"] is None
    assert report["budgets"][0]["remaining"] == "4000.00"
    assert {row["key"]: row["amount"] for row in report["people"]} == {owner_id: "3500.00", member_id: "2500.00"}
    drill = await client.get("/api/family/analytics/lines", params=totals_query(group="food"), headers=member["headers"])
    assert drill.json()["rows"][0]["id"] == transaction["id"]

    invalid = operation("shared", member_id, {"0": {"method": "exact", "amounts": {owner_id: "6000.01"}}})
    assert (await client.put(url, json=invalid, headers=owner["headers"])).status_code == 400
    updated = operation("shared", owner_id, {"0": {"method": "exact", "amounts": {owner_id: "3499.99", member_id: "2500"}, "food": True}})
    assert (await client.put(url, json=updated, headers=owner["headers"])).status_code == 200
    report = (await client.get("/api/family/analytics", params=totals_query(), headers=member["headers"])).json()
    assert report["unassigned"] == "0.01" and report["total"]["current"] == "6000.00"
    assert (await client.delete(f"/api/transactions/{transaction['id']}", headers=owner["headers"])).status_code == 204
    report = (await client.get("/api/family/analytics", params=totals_query(), headers=member["headers"])).json()
    assert report["total"]["current"] == "0.00" and report["budgets"][0]["remaining"] == "10000.00"


async def test_private_operations_and_meals_require_owner_access(client):
    owner, member, _ = await create_family(client)
    owner_id = owner["user"]["id"]
    transaction = await client.post("/api/transactions", headers=owner["headers"], json={
        "type": "expense", "amount": "501", "description": "Private spending", "transaction_date": date.today().isoformat(),
    })
    assert transaction.status_code == 201, transaction.text
    url = f"/api/family/operations/{transaction.json()['id']}"
    assert (await client.get(url, headers=member["headers"])).status_code == 404
    own = await client.get("/api/family/analytics", params=totals_query(scope="member"), headers=owner["headers"])
    assert own.json()["total"]["current"] == "501.00"
    other = await client.get("/api/family/analytics", params=totals_query(scope="member", member_id=owner_id), headers=member["headers"])
    assert other.json()["total"]["current"] == "0.00"
    assert (await client.put(url, json=operation("personal"), headers=owner["headers"])).status_code == 200
    assert (await client.get(url, headers=member["headers"])).status_code == 200
    assert (await client.put(url, json=operation("private"), headers=owner["headers"])).status_code == 200
    assert (await client.get(url, headers=member["headers"])).status_code == 404

    goals = {"adult": True, "mode": "maintain", "shared": False, "targets": {"kcal": "2100"}}
    assert (await client.put("/api/family/nutrition", json=goals, headers=owner["headers"])).status_code == 200
    shared = (await client.get("/api/family", headers=member["headers"])).json()
    assert next(row for row in shared["members"] if row["id"] == owner_id)["nutrition"] is None

    purchased = await client.post("/api/receipts", headers=owner["headers"], json=receipt_body(
        owner, "family-purchased-milk", operation("shared", lines={"0": {"method": "common", "food": True}}),
    ))
    assert purchased.status_code == 201, purchased.text
    food = await client.get("/api/family/analytics/lines", params=totals_query(group="purchased"), headers=member["headers"])
    assert food.json()["rows"][0]["name"] == "Milk 1 l"
    meal = await client.post("/api/family/nutrition/meals", headers=owner["headers"], json={
        "day": date.today().isoformat(), "name": "Milk", "amount": "200", "unit": "ml", "basis": "100ml",
        "source": "Milk package label", "nutrients": {"kcal": "60", "protein": "3", "fat": "3.2", "carbs": "4.7"},
    })
    assert meal.status_code == 201, meal.text
    assert meal.json()["consumed"] == {"kcal": "120.00", "protein": "6.00", "fat": "6.40", "carbs": "9.40"}
    diary = (await client.get("/api/family/nutrition", params={"day": date.today().isoformat()}, headers=owner["headers"])).json()
    assert diary["day_total"]["kcal"] == {"amount": "120.00", "missing": 0, "target": "2100.00"}
    assert diary["week_total"]["kcal"]["target"] == "14700.00"
    goals["shared"] = True
    assert (await client.put("/api/family/nutrition", json=goals, headers=owner["headers"])).status_code == 200
    shared = (await client.get("/api/family", headers=member["headers"])).json()
    assert next(row for row in shared["members"] if row["id"] == owner_id)["nutrition"]["mode"] == "maintain"
    diary = (await client.get("/api/family/nutrition", params={"day": date.today().isoformat()}, headers=member["headers"])).json()
    assert diary["items"] == []
    assert (await client.delete(f"/api/family/nutrition/meals/{meal.json()['id']}", headers=member["headers"])).status_code == 404


async def test_basket_recommends_complete_branch_and_lists_missing_items(client, monkeypatch):
    owner, member, _ = await create_family(client)
    area = {"lat": 44.8488, "lon": 65.4823, "radius": 3}
    day = comparison.datetime.now(comparison.ZoneInfo("Asia/Qyzylorda")).date()
    goods = [{"name": "Milk", "barcode": "4870000000001", "package_size": "1", "package_unit": "l"},
             {"name": "Bread", "barcode": "4870000000002"}]
    for data in goods:
        res = await client.post("/api/family/basket", json={"product": data, "packs": 1}, headers=owner["headers"])
        assert res.status_code == 201, res.text
    assert len((await client.get("/api/family/basket", headers=member["headers"])).json()) == 2

    async def nearby(*args):
        return {"available": True, "branches": []}

    async def feed():
        rows = []
        for store, lat, prices in (("Near", 44.850, ("650", "400")), ("Cheaper", 44.856, ("600", "250")),
                                   ("Incomplete", 44.860, ("590", None))):
            for product, price in zip(goods, prices):
                if price:
                    rows.append(comparison.CatalogOffer(
                        **product, store=store, branch="1", address=store + " 1", package_price=Decimal(price),
                        date=day, source_name="Test feed", source_url="https://example.com/prices",
                        available=True, lat=lat, lon=area["lon"],
                    ))
        return rows, True
    monkeypatch.setattr(locations, "nearby", nearby)
    monkeypatch.setattr(comparison, "load_catalog", feed)

    res = await client.post("/api/family/basket/compare", json=area, headers=member["headers"])
    assert res.status_code == 200, res.text
    result = res.json()
    assert result["recommendation"]["total"] == "850.00"
    assert result["recommendation"]["alternative_name"] == "Near · 1"
    assert result["recommendation"]["savings"] == "200.00"
    missing = next(row for row in result["branches"] if row["name"].startswith("Incomplete"))
    assert missing["missing"] == ["Bread"] and missing["total"] is None


async def test_family_report_uses_equal_periods_and_separates_price_and_quantity(client):
    owner, member, _ = await create_family(client)
    for day, price, packs in ((date.today() - timedelta(days=1), 500, 1), (date.today(), 600, 2)):
        draft = operation("shared", lines={"0": {"method": "equal", "members": [owner["user"]["id"], member["user"]["id"]], "food": True}})
        data = receipt_body(owner, f"price-{packs}", draft)
        total = str(price * packs)
        data.update(purchase_date=day.isoformat(), paid=total)
        data["items"][0].update(quantity=str(packs), unit_price=str(price), line_total=total, discount="0")
        saved = await client.post("/api/receipts", json=data, headers=owner["headers"])
        assert saved.status_code == 201, saved.text
    report = await client.get("/api/family/analytics", params=totals_query(scope="shared"), headers=owner["headers"])
    assert report.status_code == 200, report.text
    value = report.json()
    assert value["food"] == {"current": "1200.00", "previous": "500.00", "difference": "700.00", "percent": "140.00"}
    assert value["products"][0]["movement"]["price_effect"] == "100.00"
    assert value["products"][0]["movement"]["quantity_effect"] == "600.00"
    assert [row["amount"] for row in value["people"]] == ["600.00", "600.00"]

