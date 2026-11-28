from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
from radar_afp.config import load_config
from radar_afp.logging_setup import setup_logging
from radar_afp.models import SourceConfig
from radar_afp.notifier import SMTPConfig, send_report_email
from radar_afp.reporter import generate_reports
from radar_afp.runner import RadarRunner


def _start_fixture_server(fixtures_dir: Path):
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(fixtures_dir)
    )
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def main() -> int:
    parser = argparse.ArgumentParser(description="Radar Operacional AFP 2.0 - PoC PlanVital")
    parser.add_argument(
        "--mode",
        choices=("live", "local-test", "both"),
        default="both",
        help="Modo de ejecucion: live, local-test o both (por defecto).",
    )
    parser.add_argument(
        "--send-email",
        action="store_true",
        help="Enviar el reporte generado por correo SMTP.",
    )
    parser.add_argument(
        "--email-to",
        default="juan.pinol@afpcapital.cl",
        help="Destinatario del reporte por correo.",
    )
    args = parser.parse_args()

    config = load_config(PROJECT_ROOT)
    logger = setup_logging(config.logs_dir)
    runner = RadarRunner(config=config, headless=True)
    planvital = config.get_source("planvital")

    runs = []
    incidents = []

    if args.mode in ("live", "both"):
        for source in config.get_enabled_sources():
            logger.info("Ejecutando inspeccion LIVE sobre %s (%s)", source.name, source.url)
            live_run, live_incidents = runner.run_source(source)
            runs.append(live_run)
            incidents.extend(live_incidents)

            for ch_name, extra_url in source.extra_channels.items():
                extra_source = SourceConfig(
                    id=f"{source.id}:{ch_name}",
                    name=source.name,
                    kind="sucursal",
                    enabled=True,
                    adapter="generic",
                    url=extra_url,
                    selectors=source.selectors,
                )
                logger.info(
                    "Ejecutando inspeccion [%s] sobre %s (%s)",
                    ch_name.upper(),
                    source.name,
                    extra_url,
                )
                e_run, e_incs = runner.run_source(
                    extra_source,
                    notes=f"Inspeccion {ch_name}",
                    max_retries_override=1,
                )
                runs.append(e_run)
                incidents.extend(e_incs)

            for platform, social_url in source.social_channels.items():
                social_source = SourceConfig(
                    id=f"{source.id}:{platform}",
                    name=source.name,
                    kind="social",
                    enabled=True,
                    adapter="generic",
                    url=social_url,
                    selectors=source.selectors,
                )
                logger.info(
                    "Ejecutando inspeccion RRSS [%s] sobre %s (%s)",
                    platform.upper(),
                    source.name,
                    social_url,
                )
                s_run, s_incs = runner.run_source(
                    social_source,
                    notes=f"Inspeccion RRSS ({platform.upper()})",
                    max_retries_override=0,
                )
                runs.append(s_run)
                incidents.extend(s_incs)

    if args.mode in ("local-test", "both"):
        fixtures_dir = PROJECT_ROOT / "tests" / "fixtures"
        httpd, port = _start_fixture_server(fixtures_dir)
        try:
            local_url = f"http://127.0.0.1:{port}/planvital_mantencion_2026_11_27.html"
            logger.info("Ejecutando reproduccion LOCAL DE PRUEBA en %s", local_url)
            test_run, test_incidents = runner.run_source(
                planvital,
                target_url_override=local_url,
                is_local_test=True,
                notes="Reproduccion local de prueba: aviso mantencion PlanVital 27 de noviembre de 2026.",
            )
            runs.append(test_run)
            incidents.extend(test_incidents)
        finally:
            httpd.shutdown()
            httpd.server_close()

    report_paths = generate_reports(
        runs=runs,
        incidents=incidents,
        reports_dir=config.reports_dir,
        timezone=config.timezone,
        sources=config.sources,
    )
    logger.info("Reportes generados: JSON=%s | HTML=%s", report_paths["json"], report_paths["html"])

    if args.send_email:
        report_data = json.loads(report_paths["json"].read_text(encoding="utf-8"))
        smtp_cfg = SMTPConfig.from_env(recipient_override=args.email_to)
        sent = send_report_email(
            html_report_path=report_paths["html"],
            json_report_path=report_paths["json"],
            afp_summary=report_data.get("afp_summary", []),
            smtp_config=smtp_cfg,
            generated_at=report_data.get("generated_at", "")[:19].replace("T", " "),
        )
        if not sent:
            return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
