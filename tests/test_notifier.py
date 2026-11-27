from pathlib import Path
from unittest.mock import MagicMock, patch

from radar_afp.notifier import SMTPConfig, send_report_email


def test_send_report_email_missing_env_returns_false(tmp_path: Path):
    html = tmp_path / "report.html"
    js = tmp_path / "report.json"
    html.write_text("<html><body>OK</body></html>", encoding="utf-8")
    js.write_text("{}", encoding="utf-8")

    cfg = SMTPConfig(
        host="",
        port=587,
        user="",
        password="",
        sender="",
        recipient="juan.pinol@afpcapital.cl",
    )
    assert send_report_email(html, js, [], smtp_config=cfg) is False


def test_send_report_email_success_with_mock_smtp(tmp_path: Path):
    html = tmp_path / "report.html"
    js = tmp_path / "report.json"
    html.write_text("<html><body>Reporte 7 AFP</body></html>", encoding="utf-8")
    js.write_text('{"summary": {}}', encoding="utf-8")

    cfg = SMTPConfig(
        host="smtp.example.com",
        port=587,
        user="bot@example.com",
        password="secret",
        sender="bot@example.com",
        recipient="juan.pinol@afpcapital.cl",
    )
    summary = [
        {
            "afp": "AFP PlanVital",
            "reviewed": True,
            "evidence_found": True,
            "review_status": "Revisada",
            "finding_label": "Se encontró evidencia de indisponibilidad",
        }
    ]

    with patch("radar_afp.notifier.smtplib.SMTP") as mock_smtp:
        instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = instance

        result = send_report_email(html, js, summary, smtp_config=cfg)
        assert result is True
        instance.starttls.assert_called_once()
        instance.login.assert_called_once_with("bot@example.com", "secret")
        instance.send_message.assert_called_once()
        sent_msg = instance.send_message.call_args[0][0]
        assert sent_msg["To"] == "juan.pinol@afpcapital.cl"
        assert "1 con evidencia" in sent_msg["Subject"]


def test_smtp_config_reads_dotenv_file(tmp_path: Path, monkeypatch):
    for var in (
        "RADAR_SMTP_HOST",
        "RADAR_SMTP_PORT",
        "RADAR_SMTP_USER",
        "RADAR_SMTP_PASSWORD",
        "RADAR_SMTP_FROM",
        "RADAR_EMAIL_TO",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "RADAR_SMTP_HOST=smtp.gmail.com\n"
        "RADAR_SMTP_PORT=587\n"
        "RADAR_SMTP_USER=usuario@gmail.com\n"
        "RADAR_SMTP_PASSWORD=abcd efgh ijkl mnop\n"
        "RADAR_SMTP_FROM=usuario@gmail.com\n"
        "RADAR_EMAIL_TO=juan.pinol@afpcapital.cl\n",
        encoding="utf-8",
    )

    cfg = SMTPConfig.from_env(env_path=env_file)
    assert cfg.host == "smtp.gmail.com"
    assert cfg.port == 587
    assert cfg.user == "usuario@gmail.com"
    assert cfg.password == "abcd efgh ijkl mnop"
    assert cfg.recipient == "juan.pinol@afpcapital.cl"
    assert cfg.validate() == []
