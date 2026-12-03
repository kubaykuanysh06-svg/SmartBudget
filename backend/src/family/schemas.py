"""Request contracts for the family section."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from src.deals.shopping_router import ProductQuery

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Money = Annotated[Decimal, Field(ge=0, le=999999999999.99, decimal_places=2, allow_inf_nan=False)]
Measure = Annotated[Decimal, Field(gt=0, le=100000, decimal_places=3, allow_inf_nan=False)]
Nutrient = Annotated[Decimal, Field(ge=0, le=100000, decimal_places=3, allow_inf_nan=False)]
Mode = Literal["gain", "maintain", "lose", "monitor"]


class FamilyDraft(BaseModel):
    name: Annotated[Text, Field(max_length=100)]


class AcceptInvitation(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{32,64}$")


class BudgetDraft(BaseModel):
    month: date
    limit: Money


class Split(BaseModel):
    method: Literal["unassigned", "equal", "exact", "common"] = "unassigned"
    members: list[UUID] = Field(default_factory=list, max_length=30)
    amounts: dict[UUID, Money] = Field(default_factory=dict, max_length=30)
    food: bool | None = None


class OperationDraft(BaseModel):
    scope: Literal["private", "personal", "shared"] = "private"
    payer_id: UUID | None = None
    lines: dict[int, Split] = Field(default_factory=dict, max_length=250)


class Nutrients(BaseModel):
    kcal: Nutrient | None = None
    protein: Nutrient | None = None
    fat: Nutrient | None = None
    carbs: Nutrient | None = None


class NutritionSettings(BaseModel):
    adult: bool = False
    mode: Mode = "monitor"
    shared: bool = False
    targets: Nutrients = Field(default_factory=Nutrients)

    @model_validator(mode="after")
    def confirm_adult(self):
        if not self.adult and (self.mode != "monitor" or self.shared or any(v is not None for v in self.targets.model_dump().values())):
            raise ValueError("Adult confirmation is required for goals")
        return self


class MealDraft(BaseModel):
    day: date
    name: Text
    amount: Measure
    unit: Literal["g", "kg", "ml", "l", "pc"]
    basis: Literal["100g", "100ml", "pc"] | None = None
    source: str = Field("", max_length=255)
    nutrients: Nutrients = Field(default_factory=Nutrients)

    @model_validator(mode="after")
    def check_basis(self):
        if self.basis and self.unit not in {"100g": {"g", "kg"}, "100ml": {"ml", "l"}, "pc": {"pc"}}[self.basis]:
            raise ValueError("Consumption unit does not match the nutrition label")
        if any(v is not None for v in self.nutrients.model_dump().values()) and (not self.basis or not self.source.strip()):
            raise ValueError("Enter the nutrition basis and source")
        return self


class BasketDraft(BaseModel):
    product: ProductQuery
    packs: int = Field(1, ge=1, le=99)
    checked: bool = False

    @model_validator(mode="after")
    def check_product(self):
        if not self.product.name.strip():
            raise ValueError("Enter a product name")
        return self

