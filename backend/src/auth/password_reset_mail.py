"""Localized password reset email and SMTP transport."""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html import escape
from urllib.parse import urlencode

from src.core.config import settings

COPY = {
    "kk": (
        "SmartBudget құпиясөзін қалпына келтіру",
        "SmartBudget аккаунтына жаңа құпиясөз орнату үшін төмендегі сілтемені ашыңыз.",
        "Құпиясөзді қалпына келтіру",
        "Сілтеме 30 минут жарамды және бір рет қолданылады.",
        "Егер бұл сұрауды өзіңіз жібермесеңіз, хатты елемей қойыңыз.",
    ),
    "ru": (
        "Восстановление пароля SmartBudget",
        "Откройте ссылку ниже, чтобы установить новый пароль для вашего аккаунта SmartBudget.",
        "Восстановить пароль",
        "Ссылка действует 30 минут и может быть использована один раз.",
        "Если вы не отправляли этот запрос, проигнорируйте письмо.",
    ),
    "en": (
        "Reset your SmartBudget password",
        "Open the link below to set a new password for your SmartBudget account.",
        "Reset password",
        "The link expires after 30 minutes and can be used once.",
        "If you did not request this change, you can ignore this email.",
    ),
}


def send_email(recipient: str, language: str, token: str) -> None:
    subject, intro, action, expiry, ignore = COPY[language]
    fragment = urlencode({"token": token, "lang": language})
    link = f"{settings.PASSWORD_RESET_BASE_URL.rstrip('/')}/auth/reset-password#{fragment}"
    message = EmailMessage()
    message["From"] = formataddr(("SmartBudget", settings.SMTP_FROM_EMAIL))
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = formatdate(usegmt=True)
    message["Message-ID"] = make_msgid(domain=settings.SMTP_FROM_EMAIL.rsplit("@", 1)[1])
    message.set_content(f"{intro}\n\n{action}\n{link}\n\n{expiry}\n{ignore}")
    message.add_alternative(
        f'<html lang="{language}"><body>'
        f'<h1 style="font:600 22px sans-serif">{escape(subject)}</h1>'
        f'<p>{escape(intro)}</p><p><a href="{escape(link, quote=True)}" '
        f'style="display:inline-block;background:#6548d2;color:white;padding:12px 18px;'
        f'border-radius:8px;text-decoration:none">{escape(action)}</a></p>'
        f'<p>{escape(expiry)}</p><p>{escape(ignore)}</p></body></html>',
        subtype="html",
    )

    context = ssl.create_default_context()
    if settings.SMTP_SECURITY == "ssl":
        connection = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8, context=context)
    else:
        connection = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8)
    with connection as smtp:
        if settings.SMTP_SECURITY == "starttls":
            smtp.starttls(context=context)
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
        smtp.send_message(message)

