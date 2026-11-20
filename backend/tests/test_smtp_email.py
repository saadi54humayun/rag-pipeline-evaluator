"""Unit tests for SMTP OTP delivery; no network connections are made."""

from unittest.mock import MagicMock, patch

from app.config.settings import settings
from app.services.auth_service import AuthService


def _configure_smtp(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_port", 465)
    monkeypatch.setattr(settings, "smtp_secure", True)
    monkeypatch.setattr(settings, "smtp_user", "sender@example.com")
    monkeypatch.setattr(settings, "smtp_pass", "app-password")
    monkeypatch.setattr(settings, "mail_from", "RAG Pipeline Evaluator <sender@example.com>")


def test_send_verification_otp_uses_ssl_smtp_and_preserves_template(monkeypatch):
    _configure_smtp(monkeypatch)
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    tls_context = MagicMock()

    with patch("app.services.auth_service.ssl.create_default_context", return_value=tls_context), patch(
        "app.services.auth_service.smtplib.SMTP_SSL", return_value=smtp
    ) as smtp_ssl:
        assert AuthService().send_otp_email("recipient@example.com", "123456") is True

    smtp_ssl.assert_called_once_with(
        "smtp.gmail.com", 465, context=tls_context, timeout=10
    )
    smtp.login.assert_called_once_with("sender@example.com", "app-password")
    message = smtp.send_message.call_args.args[0]
    assert message["Subject"] == "Email Verification"
    assert message["From"] == "RAG Pipeline Evaluator <sender@example.com>"
    assert message["To"] == "recipient@example.com"
    assert message.get_content().strip() == "Your OTP is: 123456. Valid for 10 minutes."


def test_send_password_reset_otp_preserves_subject(monkeypatch):
    _configure_smtp(monkeypatch)
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp

    with patch("app.services.auth_service.smtplib.SMTP_SSL", return_value=smtp):
        assert AuthService().send_otp_email(
            "recipient@example.com", "654321", "password_reset"
        ) is True

    message = smtp.send_message.call_args.args[0]
    assert message["Subject"] == "Password Reset"
    assert message.get_content().strip() == "Your OTP is: 654321. Valid for 10 minutes."


def test_send_otp_returns_false_when_smtp_delivery_fails(monkeypatch, caplog):
    _configure_smtp(monkeypatch)

    with patch(
        "app.services.auth_service.smtplib.SMTP_SSL", side_effect=OSError("connection failed")
    ):
        assert AuthService().send_otp_email("recipient@example.com", "123456") is False

    assert "SMTP OTP email delivery failed" in caplog.text
    assert "123456" not in caplog.text
    assert "app-password" not in caplog.text


def test_send_otp_returns_false_for_incomplete_smtp_configuration(monkeypatch):
    _configure_smtp(monkeypatch)
    monkeypatch.setattr(settings, "smtp_pass", None)

    with patch("app.services.auth_service.smtplib.SMTP_SSL") as smtp_ssl:
        assert AuthService().send_otp_email("recipient@example.com", "123456") is False

    smtp_ssl.assert_not_called()
