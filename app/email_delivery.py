"""Explicitly configured SMTP delivery for account verification and recovery.

No provider is contacted unless all required SMTP settings are present. This module
never logs message bodies, recipients, links, passwords or one-time tokens.
"""
from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import urlencode, urlsplit, urlunsplit


class EmailDeliveryNotConfigured(RuntimeError):
    """Raised when account email delivery has not been explicitly configured."""


class EmailDeliveryError(RuntimeError):
    """Raised when the configured SMTP provider cannot accept a message."""


@dataclass(frozen=True)
class EmailSettings:
    host: str
    port: int
    username: str
    password: str
    sender: str
    app_url: str
    security: str = "starttls"
    timeout_seconds: float = 10.0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "EmailSettings":
        values = os.environ if env is None else env
        required = (
            "CLIENT_ONE_SMTP_HOST", "CLIENT_ONE_SMTP_PORT",
            "CLIENT_ONE_SMTP_USERNAME", "CLIENT_ONE_SMTP_PASSWORD",
            "CLIENT_ONE_EMAIL_FROM", "CLIENT_ONE_APP_URL",
        )
        if any(not values.get(key, "").strip() for key in required):
            raise EmailDeliveryNotConfigured("SMTP email delivery is not configured")
        try:
            port = int(values["CLIENT_ONE_SMTP_PORT"])
            timeout = float(values.get("CLIENT_ONE_SMTP_TIMEOUT", "10"))
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid SMTP port or timeout") from exc
        security = values.get("CLIENT_ONE_SMTP_SECURITY", "starttls").strip().lower()
        if security not in {"starttls", "ssl"}:
            raise ValueError("SMTP security must be starttls or ssl")
        if not 1 <= port <= 65535 or not 1 <= timeout <= 30:
            raise ValueError("SMTP port or timeout is outside the allowed range")
        sender = values["CLIENT_ONE_EMAIL_FROM"].strip()
        address = parseaddr(sender)[1]
        if not address or "@" not in address or any(ch in sender for ch in "\r\n"):
            raise ValueError("CLIENT_ONE_EMAIL_FROM must be a valid email address")
        app_url = values["CLIENT_ONE_APP_URL"].strip()
        parsed = urlsplit(app_url)
        is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            (parsed.scheme != "https" and not (parsed.scheme == "http" and is_local))
            or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment
        ):
            raise ValueError("CLIENT_ONE_APP_URL must be an HTTPS origin or local development URL")
        normalized_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))
        return cls(
            host=values["CLIENT_ONE_SMTP_HOST"].strip(),
            port=port,
            username=values["CLIENT_ONE_SMTP_USERNAME"],
            password=values["CLIENT_ONE_SMTP_PASSWORD"],
            sender=sender,
            app_url=normalized_url,
            security=security,
            timeout_seconds=timeout,
        )


class SmtpEmailSender:
    """Small synchronous SMTP adapter; call from async APIs via asyncio.to_thread."""

    def __init__(self, settings: EmailSettings):
        self.settings = settings

    def send_verification(self, recipient: str, token: str) -> None:
        self._send_account_link(
            recipient=recipient,
            token=token,
            path="/verify-email",
            subject="Verifica tu correo de Client One",
            intro="Confirma tu dirección de correo para activar tu cuenta de Client One.",
            action="Verificar correo",
            expires="Este enlace caduca en 30 minutos y solo se puede utilizar una vez.",
        )

    def send_password_reset(self, recipient: str, token: str) -> None:
        self._send_account_link(
            recipient=recipient,
            token=token,
            path="/reset-password",
            subject="Restablece tu contraseña de Client One",
            intro="Hemos recibido una solicitud para cambiar la contraseña de tu cuenta.",
            action="Cambiar contraseña",
            expires="Este enlace caduca en 30 minutos y solo se puede utilizar una vez. Si no lo has solicitado, ignora este correo.",
        )

    def _send_account_link(
        self, *, recipient: str, token: str, path: str,
        subject: str, intro: str, action: str, expires: str,
    ) -> None:
        if not isinstance(token, str) or not 20 <= len(token) <= 256:
            raise ValueError("invalid account action token")
        address = parseaddr(recipient)[1]
        if not address or address != recipient.strip() or any(ch in address for ch in "\r\n"):
            raise ValueError("invalid recipient email")
        link = f"{self.settings.app_url}{path}?{urlencode({'token': token})}"
        safe_link = html.escape(link, quote=True)
        safe_intro = html.escape(intro)
        safe_action = html.escape(action)
        safe_expires = html.escape(expires)
        message = EmailMessage()
        message["From"] = self.settings.sender
        message["To"] = address
        message["Subject"] = subject
        message.set_content(f"{intro}\n\n{action}: {link}\n\n{expires}\n")
        message.add_alternative(
            f"<html><body><p>{safe_intro}</p>"
            f'<p><a href="{safe_link}">{safe_action}</a></p>'
            f"<p>{safe_expires}</p></body></html>",
            subtype="html",
        )
        context = ssl.create_default_context()
        try:
            if self.settings.security == "ssl":
                with smtplib.SMTP_SSL(
                    self.settings.host, self.settings.port,
                    timeout=self.settings.timeout_seconds, context=context,
                ) as smtp:
                    smtp.login(self.settings.username, self.settings.password)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(
                    self.settings.host, self.settings.port,
                    timeout=self.settings.timeout_seconds,
                ) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                    smtp.login(self.settings.username, self.settings.password)
                    smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            # Do not propagate provider responses: they can contain addresses or
            # message fragments and should never reach API responses or logs.
            raise EmailDeliveryError("email provider rejected or could not deliver the message") from exc
