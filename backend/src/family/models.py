"""Persistence for family sharing, splitting, meals and the shopping list."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class Family(Base):
    __tablename__ = "families"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))


class Member(Base):
    __tablename__ = "family_members"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    admin: Mapped[bool] = mapped_column(Boolean, default=False)
    nutrition: Mapped[dict] = mapped_column(JSONB, default=dict)


class Invitation(Base):
    __tablename__ = "family_invitations"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MonthlyBudget(Base):
    __tablename__ = "family_budgets"

    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    limit: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class Operation(Base):
    __tablename__ = "family_operations"

    transaction_id: Mapped[UUID] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    payer_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    scope: Mapped[str] = mapped_column(String(10))
    allocations: Mapped[dict] = mapped_column(JSONB, default=dict)


class Meal(Base):
    __tablename__ = "family_meals"
    __table_args__ = (Index("ix_family_meals_user_day", "user_id", "day"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    data: Mapped[dict] = mapped_column(JSONB)


class BasketItem(Base):
    __tablename__ = "family_basket_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    data: Mapped[dict] = mapped_column(JSONB)

