"""Queue email requests, issue expiring tokens and rotate sessions on reset."""

import asyncio
import base64
import hashlib
import hmac
import logging
import smtplib
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth import password_reset_mail
from src.auth.models import PasswordReset, User
from src.auth.schemas import Language
from src.core.config import settings
from src.core.database import async_session
from src.core.security import hash_password

logger = logging.getLogger(__name__)
LINK_LIFETIME = timedelta(minutes=30)
QUEUE_LIFETIME = timedelta(minutes=15)
COOLDOWN = timedelta(minutes=1)
HOURLY_LIMIT = 3
MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=2)


def now() -> datetime:
    return datetime.now(timezone.utc)


def _hmac(purpose: bytes, value: bytes) -> bytes:
    return hmac.digest(settings.SECRET_KEY.encode(), purpose + b"\0" + value, "sha256")


def _email_key(email: str) -> str:
    return _hmac(b"password-reset-address", email.casefold().encode()).hex()


def _token(reset_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(_hmac(b"password-reset-link", reset_id.bytes)).decode().rstrip("=")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def request_reset(db: AsyncSession, email: str, language: Language) -> None:
    email_key = _email_key(email)
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email_key, 0))))
    timestamp = now()
    recent = (await db.scalars(
        select(PasswordReset.created_at).where(
            PasswordReset.email_key == email_key,
            PasswordReset.created_at > timestamp - timedelta(hours=1),
        ).order_by(PasswordReset.created_at.desc()).limit(HOURLY_LIMIT)
    )).all()
    if len(recent) >= HOURLY_LIMIT or (recent and timestamp - recent[0] < COOLDOWN):
        return
    # No account lookup or SMTP work on the public request path.
    db.add(PasswordReset(email_key=email_key, email=email, language=language,
                         created_at=timestamp, due_at=timestamp))


async def _target(db: AsyncSession, email: str) -> User | None:
    exact = await db.scalar(select(User).where(User.email == email))
    if exact is not None:
        return exact
    matches = (await db.scalars(select(User).where(func.lower(User.email) == email.lower()).limit(2))).all()
    return matches[0] if len(matches) == 1 else None


async def _claim() -> list[tuple[uuid.UUID, str, str]]:
    async with async_session.begin() as db:
        timestamp = now()
        await db.execute(delete(PasswordReset).where(PasswordReset.created_at < timestamp - timedelta(days=1)))
        statement = select(PasswordReset).where(
            PasswordReset.due_at <= timestamp,
        ).order_by(PasswordReset.due_at).limit(8).with_for_update(skip_locked=True)
        jobs = []
        for row in (await db.scalars(statement)).all():
            if (row.email is None or row.created_at <= timestamp - QUEUE_LIFETIME or row.attempts >= MAX_ATTEMPTS
                    or (row.expires_at is not None and row.expires_at <= timestamp)):
                row.email = row.due_at = None
                continue
            user = await _target(db, row.email)
            if user is None or (row.token_version is not None and user.auth_version != row.token_version):
                row.email = row.due_at = None
                continue
            if row.token_digest is None:
                row.user_id = user.id
                row.token_version = user.auth_version
                row.token_digest = _digest(_token(row.id))
                row.expires_at = timestamp + LINK_LIFETIME
            row.attempts += 1
            row.due_at = timestamp + LEASE
            jobs.append((row.id, user.email, row.language))
        return jobs


async def _send(reset_id: uuid.UUID, email: str, language: str) -> None:
    try:
        await asyncio.to_thread(password_reset_mail.send_email, email, language, _token(reset_id))
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        logger.warning("Password reset email delivery failed (%s)", type(exc).__name__)
        return

    async with async_session.begin() as db:
        await db.execute(update(PasswordReset).where(PasswordReset.id == reset_id).values(email=None, due_at=None))


async def deliver_pending() -> None:
    if settings.SMTP_HOST:
        await asyncio.gather(*(_send(*job) for job in await _claim()))


async def valid(db: AsyncSession, token: str) -> bool:
    return bool(await db.scalar(
        select(PasswordReset.id).join(User, User.id == PasswordReset.user_id).where(
            PasswordReset.token_digest == _digest(token), PasswordReset.expires_at > now(),
            PasswordReset.token_version == User.auth_version,
        )
    ))


async def reset(db: AsyncSession, token: str, password: str) -> bool:
    digest = _digest(token)
    user_id = await db.scalar(select(PasswordReset.user_id).where(
        PasswordReset.token_digest == digest,
        PasswordReset.expires_at > now(),
    ))
    if user_id is None:
        return False
    # Serializes every link for this user, including simultaneous uses of different links.
    user = await db.scalar(select(User).where(User.id == user_id).with_for_update(key_share=True))
    if user is None:
        return False
    row = await db.scalar(select(PasswordReset.id).where(
        PasswordReset.token_digest == digest, PasswordReset.expires_at > now(),
        PasswordReset.token_version == user.auth_version,
    ))
    if row is None:
        return False

    user.hashed_password = await asyncio.to_thread(hash_password, password)
    user.auth_version += 1
    await db.execute(update(PasswordReset).where(
        PasswordReset.email_key == _email_key(user.email),
        PasswordReset.created_at <= now(),
        (PasswordReset.user_id == user.id) | PasswordReset.user_id.is_(None),
    ).values(email=None, due_at=None))
    return True

