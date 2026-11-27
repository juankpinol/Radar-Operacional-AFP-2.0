import functools
import http.server
import socketserver
import threading
from pathlib import Path
from PIL import Image, ImageDraw

from radar_afp.config import load_config
from radar_afp.models import ScanOutcome
from radar_afp.ocr import LocalOCREngine
from radar_afp.runner import RadarRunner


def _serve_dir(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


class _StubOCREngine(LocalOCREngine):
    """Deterministic local OCR stub when tesseract binary is absent in test environment."""

    @property
    def is_available(self) -> bool:
        return True

    def extract_text(self, image_path):
        return (
            "Aviso de contingencia e intermitencia en Sucursal Virtual y Traspasos el 27 de noviembre de 2026",
            "tesseract_stub",
        )


def test_e2e_planvital_banner_and_modal(tmp_path: Path):
    project_root = Path(__file__).resolve().parent.parent
    cfg = load_config(project_root)
    # Isolate DB/evidences/reports in tmp_path
    cfg.base_dir = tmp_path
    cfg.ensure_directories()

    fixtures_dir = project_root / "tests" / "fixtures"
    httpd, port = _serve_dir(fixtures_dir)
    try:
        runner = RadarRunner(config=cfg, headless=True)
        planvital = cfg.get_source("planvital")
        url = f"http://127.0.0.1:{port}/planvital_mantencion_2026_11_27.html"
        run, incidents = runner.run_source(
            planvital,
            target_url_override=url,
            is_local_test=True,
        )
        assert run.outcome == ScanOutcome.AVISOS_DETECTADOS.value
        assert run.screenshot_path and Path(run.screenshot_path).exists()
        assert len(incidents) >= 1
        assert any("Traspasos" in inc.affected_services for inc in incidents)
        assert all(inc.is_local_test for inc in incidents)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_e2e_planvital_no_notices_does_not_confirm_availability(tmp_path: Path):
    project_root = Path(__file__).resolve().parent.parent
    cfg = load_config(project_root)
    cfg.base_dir = tmp_path
    cfg.ensure_directories()

    fixtures_dir = project_root / "tests" / "fixtures"
    httpd, port = _serve_dir(fixtures_dir)
    try:
        runner = RadarRunner(config=cfg, headless=True)
        planvital = cfg.get_source("planvital")
        url = f"http://127.0.0.1:{port}/planvital_sin_avisos.html"
        run, incidents = runner.run_source(
            planvital,
            target_url_override=url,
            is_local_test=True,
        )
        assert run.outcome == ScanOutcome.SIN_AVISOS_VISIBLES.value
        assert "NO confirma disponibilidad" in run.notes
        assert incidents == []
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_e2e_navigation_error_differentiated_from_outage(tmp_path: Path):
    project_root = Path(__file__).resolve().parent.parent
    cfg = load_config(project_root)
    cfg.base_dir = tmp_path
    cfg.max_retries = 0
    cfg.ensure_directories()

    runner = RadarRunner(config=cfg, headless=True)
    planvital = cfg.get_source("planvital")
    # Unreachable local port
    run, incidents = runner.run_source(
        planvital,
        target_url_override="http://127.0.0.1:59999/no-existe",
        is_local_test=True,
    )
    assert run.outcome == ScanOutcome.ERROR_NAVEGACION.value
    assert run.error_category in ("connection_error", "playwright_error", "timeout")
    assert incidents == []


def test_e2e_image_ocr_pipeline(tmp_path: Path):
    project_root = Path(__file__).resolve().parent.parent
    cfg = load_config(project_root)
    cfg.base_dir = tmp_path
    cfg.ensure_directories()

    site_dir = tmp_path / "site"
    site_dir.mkdir()
    img_path = site_dir / "aviso.png"
    img = Image.new("RGB", (600, 180), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "Mantencion 27 de noviembre de 2026 - Traspasos", fill=(0, 0, 0))
    img.save(img_path)

    html_path = site_dir / "index.html"
    html_path.write_text(
        '<!DOCTYPE html><html><body><img src="aviso.png" width="600" height="180" /></body></html>',
        encoding="utf-8",
    )

    httpd, port = _serve_dir(site_dir)
    try:
        runner = RadarRunner(config=cfg, headless=True, ocr_engine=_StubOCREngine())
        planvital = cfg.get_source("planvital")
        run, incidents = runner.run_source(
            planvital,
            target_url_override=f"http://127.0.0.1:{port}/index.html",
            is_local_test=True,
        )
        assert run.outcome == ScanOutcome.AVISOS_DETECTADOS.value
        assert any(inc.detection_source == "ocr_image" for inc in incidents)
    finally:
        httpd.shutdown()
        httpd.server_close()
