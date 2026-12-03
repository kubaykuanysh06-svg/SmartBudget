"""Password reset acceptance against PostgreSQL and an isolated TLS SMTP sink."""

import asyncio
import re
import socketserver
import ssl
import threading
import uuid
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from sqlalchemy import select

from src.auth import password_resets
from src.auth.models import PasswordReset
from src.core.config import settings
from tests.conftest import TestSession

BASE = "/api/auth/password-reset"
OLD_PASSWORD = "Old-test-password!"
NEW_PASSWORD = "New-test-password!"


class MailHandler(socketserver.BaseRequestHandler):
    def handle(self):
        connection = self.request
        reader = connection.makefile("rb")
        try:
            connection.sendall(b"220 localhost test SMTP\r\n")
            while received := reader.readline():
                command = received.split(None, 1)[0].upper()
                if command == b"EHLO" and self.server.starttls:
                    connection.sendall(b"250-localhost\r\n250 STARTTLS\r\n")
                    continue
                if command == b"STARTTLS":
                    connection.sendall(b"220 Begin TLS\r\n")
                    reader.close()
                    connection = self.server.context.wrap_socket(connection, server_side=True)
                    reader = connection.makefile("rb")
                    continue
                if command == b"DATA":
                    connection.sendall(b"354 Finish with a dot\r\n")
                    payload = bytearray()
                    while (line := reader.readline()) and line != b".\r\n":
                        payload.extend(line[1:] if line.startswith(b"..") else line)
                    self.server.messages.append(BytesParser(policy=policy.default).parsebytes(bytes(payload)))
                if command == b"QUIT":
                    connection.sendall(b"221 Bye\r\n")
                    return
                connection.sendall(b"250 OK\r\n")
        finally:
            reader.close()
            connection.close()


@pytest.fixture(params=("ssl", "starttls"))
def smtp_sink(tmp_path, monkeypatch, request):
    timestamp = datetime.now(timezone.utc)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(timestamp - timedelta(minutes=1))
        .not_valid_after(timestamp + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "smtp-test.pem"
    key_path = tmp_path / "smtp-test.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)

    with socketserver.TCPServer(("127.0.0.1", 0), MailHandler) as server:
        server.starttls = request.param == "starttls"
        server.context = context
        if not server.starttls:
            server.socket = context.wrap_socket(server.socket, server_side=True)
        server.messages = []
        monkeypatch.setenv("SSL_CERT_FILE", str(cert_path))
        monkeypatch.setattr(settings, "SMTP_HOST", "localhost")
        monkeypatch.setattr(settings, "SMTP_PORT", server.server_address[1])
        monkeypatch.setattr(settings, "SMTP_SECURITY", request.param)
        monkeypatch.setattr(settings, "SMTP_USERNAME", "")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "notifications@example.com")
        monkeypatch.setattr(settings, "PASSWORD_RESET_BASE_URL", "https://budget.example.com")
        monkeypatch.setattr(password_resets, "async_session", TestSession)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.messages
        finally:
            server.shutdown()
            worker.join(timeout=5)


async def prepare_account(client):
    address = f"smartbudget-qa-{uuid.uuid4().hex}@gmail.com"
    registered = await client.post("/api/auth/register", json={"email": address, "password": OLD_PASSWORD, "name": "Reset QA"})
    assert registered.status_code == 201
    return address


def read_link(message):
    text = message.get_body(preferencelist=("plain",)).get_content()
    link = urlsplit(re.search(r"https://\S+", text).group())
    assert (link.scheme, link.hostname, link.path) == ("https", "budget.example.com", "/auth/reset-password")
    assert not link.query
    return parse_qs(link.fragment)


async def test_unconfigured_mail_returns_the_same_unavailable_response(client, db, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    address = await prepare_account(client)
    missing = "missing-" + address
    known, unknown = await asyncio.gather(*(
        client.post(BASE + "/request", json={"email": email}) for email in (address, missing)
    ))
    assert known.status_code == unknown.status_code == 503
    assert known.json() == unknown.json() == {"detail": "Password reset email is unavailable"}
    assert known.headers["cache-control"] == "no-store"
    row = await db.scalar(select(PasswordReset.id).where(
        PasswordReset.email_key.in_([password_resets._email_key(email) for email in (address, missing)])
    ))
    assert row is None


async def test_password_reset_sends_tls_email_and_consumes_link_once(client, smtp_sink, db):
    address = await prepare_account(client)
    login = await client.post("/api/auth/login", json={"email": address, "password": OLD_PASSWORD})
    old = login.json()
    body = {"email": address, "language": "kk"}
    known = await client.post(BASE + "/request", json=body)
    unknown = await client.post(BASE + "/request", json={**body, "email": "unknown-" + address})
    throttled = await client.post(BASE + "/request", json={**body, "email": address.upper()})
    assert {known.status_code, unknown.status_code, throttled.status_code} == {202}
    assert known.json() == unknown.json() == throttled.json()
    assert known.headers["cache-control"] == "no-store"
    assert smtp_sink == []

    await password_resets.deliver_pending()
    await password_resets.deliver_pending()
    assert len(smtp_sink) == 1
    message = smtp_sink[0]
    assert message["From"].addresses[0].display_name == "SmartBudget"
    assert message["To"].addresses[0].addr_spec == address
    assert "Құпиясөзді қалпына келтіру</a>" in message.get_body(preferencelist=("html",)).get_content()
    link = read_link(message)
    assert link["lang"] == ["kk"]
    token = link["token"][0]

    row = await db.scalar(select(PasswordReset).where(PasswordReset.email_key == password_resets._email_key(address)))
    assert row.token_digest == password_resets._digest(token) and row.token_digest != token
    assert row.email is None and row.expires_at - row.created_at >= timedelta(minutes=30)
    assert (await client.post(BASE + "/check", json={"token": token})).status_code == 204
    invalid_payload = {"token": token, "password": "я" * 37, "password_confirmation": NEW_PASSWORD}
    rejected = await client.post(BASE + "/confirm", json=invalid_payload)
    assert rejected.status_code == 422 and all(value not in rejected.text for value in invalid_payload.values())

    data = {"token": token, "password": NEW_PASSWORD, "password_confirmation": NEW_PASSWORD}
    first, second = await asyncio.gather(client.post(BASE + "/confirm", json=data), client.post(BASE + "/confirm", json=data))
    assert sorted((first.status_code, second.status_code)) == [204, 400]
    assert (await client.post(BASE + "/check", json={"token": token})).status_code == 400
    assert (await client.post("/api/auth/login", json={"email": address, "password": OLD_PASSWORD})).status_code == 400
    new_login = await client.post("/api/auth/login", json={"email": address, "password": NEW_PASSWORD})
    assert new_login.status_code == 200
    assert (await client.get("/api/auth/me", headers={"Authorization": "Bearer " + old["access_token"]})).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refresh_token": old["refresh_token"]})).status_code == 400
    assert (await client.post("/api/auth/refresh", json={"refresh_token": new_login.json()["refresh_token"]})).status_code == 200


async def test_expired_links_and_hourly_limit(client, smtp_sink, monkeypatch):
    address = await prepare_account(client)
    timestamp = password_resets.now()
    monkeypatch.setattr(password_resets, "now", lambda: timestamp)
    for language in ("ru", "en", "kk", "en"):
        response = await client.post(BASE + "/request", json={"email": address, "language": language})
        assert response.status_code == 202
        await password_resets.deliver_pending()
        timestamp += timedelta(minutes=2)
    assert [read_link(message)["lang"][0] for message in smtp_sink] == ["ru", "en", "kk"]
    assert "Восстановить пароль</a>" in smtp_sink[0].get_body(preferencelist=("html",)).get_content()
    assert "Reset password</a>" in smtp_sink[1].get_body(preferencelist=("html",)).get_content()
    timestamp += timedelta(minutes=30)
    expired = read_link(smtp_sink[0])["token"][0]
    assert (await client.post(BASE + "/check", json={"token": expired})).status_code == 400
    data = {"token": expired, "password": NEW_PASSWORD, "password_confirmation": NEW_PASSWORD}
    assert (await client.post(BASE + "/confirm", json=data)).status_code == 400
    assert (await client.post("/api/auth/login", json={"email": address, "password": OLD_PASSWORD})).status_code == 200

    timestamp += timedelta(hours=1)
    await client.post(BASE + "/request", json={"email": address})
    await password_resets.deliver_pending()
    assert (await client.post(BASE + "/check", json={"token": read_link(smtp_sink[-1])["token"][0]})).status_code == 204

