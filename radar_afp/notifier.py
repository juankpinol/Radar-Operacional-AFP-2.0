from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("radar_afp.notifier")

DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def _load_dotenv_file(env_path: Path = DEFAULT_ENV_PATH) -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class SMTPConfig:
    host: str
    port: int
    user: str
    password: str
    sender: str
    recipient: str
    use_tls: bool = True

    @classmethod
    def from_env(
        cls,
        recipient_override: Optional[str] = None,
        env_path: Path = DEFAULT_ENV_PATH,
    ) -> "SMTPConfig":
        _load_dotenv_file(env_path)
        host = os.environ.get("RADAR_SMTP_HOST", "").strip()
        port = int(os.environ.get("RADAR_SMTP_PORT", "587"))
        user = os.environ.get("RADAR_SMTP_USER", "").strip()
        password = os.environ.get("RADAR_SMTP_PASSWORD", "").strip()
        sender = os.environ.get("RADAR_SMTP_FROM", user).strip()
        recipient = (
            recipient_override
            or os.environ.get("RADAR_EMAIL_TO", "juan.pinol@afpcapital.cl").strip()
        )
        use_tls = os.environ.get("RADAR_SMTP_TLS", "true").lower() in ("1", "true", "yes")
        return cls(
            host=host,
            port=port,
            user=user,
            password=password,
            sender=sender,
            recipient=recipient,
            use_tls=use_tls,
        )

    def validate(self) -> List[str]:
        missing: List[str] = []
        if not self.host:
            missing.append("RADAR_SMTP_HOST")
        if not self.user:
            missing.append("RADAR_SMTP_USER")
        if not self.password:
            missing.append("RADAR_SMTP_PASSWORD")
        if not self.sender:
            missing.append("RADAR_SMTP_FROM")
        if not self.recipient:
            missing.append("RADAR_EMAIL_TO")
        return missing


def _build_email_html(
    afp_summary: List[Dict[str, Any]],
    generated_at: str = "",
) -> str:
    """Build an email-client-safe HTML body using inline CSS (Outlook/Gmail compatible)."""
    pill_styles = {
        "pill-alert": "background-color:#fee2e2;color:#991b1b;border:1px solid #fecaca;",
        "pill-ok": "background-color:#dcfce7;color:#166534;border:1px solid #bbf7d0;",
        "pill-warn": "background-color:#fef3c7;color:#92400e;border:1px solid #fde68a;",
        "pill-pending": "background-color:#f1f5f9;color:#475569;border:1px solid #e2e8f0;",
    }

    rows_html = []
    for row in afp_summary:
        afp_name = escape(str(row.get("afp", "")))
        review_status = escape(str(row.get("review_status", "")))
        finding_label = escape(str(row.get("finding_label", "")))
        detail = escape(str(row.get("detail") or "-"))
        checked_at = escape(str(row.get("checked_at") or ""))
        pill_css = pill_styles.get(row.get("pill_class", "pill-pending"), pill_styles["pill-pending"])

        checked_html = (
            f'<div style="font-size:11px;color:#64748b;margin-top:4px;">Revisado: {checked_at}</div>'
            if checked_at
            else ""
        )

        rows_html.append(
            f"""
            <tr>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;font-weight:600;color:#0f172a;vertical-align:top;">{afp_name}</td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;color:#334155;vertical-align:top;">{review_status}</td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;vertical-align:top;">
                <span style="display:inline-block;padding:4px 10px;border-radius:12px;font-size:12px;font-weight:600;{pill_css}">{finding_label}</span>
              </td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;color:#334155;font-size:13px;vertical-align:top;">
                <div>{detail}</div>
                {checked_html}
              </td>
            </tr>
            """
        )

    subtitle = (
        f'<p style="margin:0 0 16px 0;font-size:13px;color:#64748b;">Última actualización: {escape(generated_at)}</p>'
        if generated_at
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<body style="margin:0;padding:20px;background-color:#f8fafc;font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
  <div style="max-width:860px;margin:0 auto;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:8px;padding:20px;">
    <h2 style="margin:0 0 6px 0;font-size:20px;color:#0f172a;">Radar Operacional AFP 2.0</h2>
    {subtitle}
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px;width:100%;">
      <thead>
        <tr>
          <th align="left" style="padding:10px;border-bottom:2px solid #cbd5e1;color:#475569;font-size:12px;text-transform:uppercase;">AFP</th>
          <th align="left" style="padding:10px;border-bottom:2px solid #cbd5e1;color:#475569;font-size:12px;text-transform:uppercase;">Revisión</th>
          <th align="left" style="padding:10px;border-bottom:2px solid #cbd5e1;color:#475569;font-size:12px;text-transform:uppercase;">Resultado</th>
          <th align="left" style="padding:10px;border-bottom:2px solid #cbd5e1;color:#475569;font-size:12px;text-transform:uppercase;">Detalle</th>
        </tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>
    <p style="margin:14px 0 0 0;font-size:12px;color:#64748b;">
      Nota: "No se encontró evidencia de indisponibilidad" indica que no se observaron avisos públicos al revisar el sitio; no garantiza disponibilidad total de los sistemas internos.
    </p>
  </div>
</body>
</html>
"""


def send_report_email(
    html_report_path: Path,
    json_report_path: Path,
    afp_summary: List[Dict[str, Any]],
    smtp_config: Optional[SMTPConfig] = None,
    generated_at: str = "",
) -> bool:
    """Send the daily 7-AFP HTML & JSON report via SMTP."""
    cfg = smtp_config or SMTPConfig.from_env()
    missing = cfg.validate()
    if missing:
        logger.error(
            "Envio de correo omitido: faltan variables de entorno SMTP (%s).",
            ", ".join(missing),
        )
        return False

    reviewed_count = sum(1 for r in afp_summary if r.get("reviewed"))
    evidence_count = sum(1 for r in afp_summary if r.get("evidence_found") is True)
    subject = (
        f"[Radar AFP 2.0] Revisión {reviewed_count}/7 AFP — "
        f"{evidence_count} con evidencia de indisponibilidad"
    )

    plain_lines = ["Radar Operacional AFP 2.0 - Resumen diario", ""]
    for row in afp_summary:
        plain_lines.append(
            f"- {row['afp']}: {row['review_status']} | {row['finding_label']}"
        )
    plain_body = "\n".join(plain_lines)
    html_body = _build_email_html(afp_summary=afp_summary, generated_at=generated_at)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.sender
    msg["To"] = cfg.recipient
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    for attachment_path, maintype, subtype in (
        (html_report_path, "text", "html"),
        (json_report_path, "application", "json"),
    ):
        if attachment_path.exists():
            msg.add_attachment(
                attachment_path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                filename=attachment_path.name,
            )

    with smtplib.SMTP(cfg.host, cfg.port, timeout=30) as server:
        if cfg.use_tls:
            server.starttls()
        server.login(cfg.user, cfg.password)
        server.send_message(msg)

    logger.info("Reporte enviado por correo a %s", cfg.recipient)
    return True
