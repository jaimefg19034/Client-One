import pytest

from app.email_delivery import (
    EmailDeliveryNotConfigured,
    EmailSettings,
    SmtpEmailSender,
)


def valid_env():
    return {
        "CLIENT_ONE_SMTP_HOST": "smtp.example.test",
        "CLIENT_ONE_SMTP_PORT": "587",
        "CLIENT_ONE_SMTP_USERNAME": "client-one",
        "CLIENT_ONE_SMTP_PASSWORD": "smtp-secret",
        "CLIENT_ONE_EMAIL_FROM": "Client One <no-reply@example.test>",
        "CLIENT_ONE_APP_URL": "https://app.example.test/",
    }


def test_email_settings_require_explicit_complete_configuration():
    with pytest.raises(EmailDeliveryNotConfigured):
        EmailSettings.from_env({})
    settings = EmailSettings.from_env(valid_env())
    assert settings.host == "smtp.example.test"
    assert settings.app_url == "https://app.example.test"


@pytest.mark.parametrize("url", [
    "http://app.example.test",
    "ftp://localhost:5173",
    "https://user:pass@app.example.test",
    "https://app.example.test?next=evil",
    "https://app.example.test#fragment",
])
def test_email_settings_reject_unsafe_public_origins(url):
    env = valid_env()
    env["CLIENT_ONE_APP_URL"] = url
    with pytest.raises(ValueError):
        EmailSettings.from_env(env)


def test_email_settings_allow_local_development_http():
    env = valid_env()
    env["CLIENT_ONE_APP_URL"] = "http://127.0.0.1:5173/"
    assert EmailSettings.from_env(env).app_url == "http://127.0.0.1:5173"


def test_email_settings_reject_plaintext_smtp_and_invalid_timeout():
    env = valid_env()
    env["CLIENT_ONE_SMTP_SECURITY"] = "plain"
    with pytest.raises(ValueError):
        EmailSettings.from_env(env)
    env = valid_env()
    env["CLIENT_ONE_SMTP_TIMEOUT"] = "60"
    with pytest.raises(ValueError):
        EmailSettings.from_env(env)


def test_sender_builds_no_network_message_when_token_is_invalid(monkeypatch):
    settings = EmailSettings.from_env(valid_env())
    sender = SmtpEmailSender(settings)
    monkeypatch.setattr("smtplib.SMTP", lambda *args, **kwargs: pytest.fail("unexpected SMTP call"))
    with pytest.raises(ValueError):
        sender.send_verification("owner@example.test", "short")
    with pytest.raises(ValueError):
        sender.send_password_reset("not an email", "a" * 40)
