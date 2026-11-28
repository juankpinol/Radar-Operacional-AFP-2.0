from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from radar_afp.adapters import get_adapter
from radar_afp.browser import BrowserInspector
from radar_afp.config import AppConfig
from radar_afp.models import Incident, ScanOutcome, ScanRun, SourceConfig, now_santiago_iso
from radar_afp.ocr import LocalOCREngine
from radar_afp.reporter import generate_reports
from radar_afp.storage import SQLiteStorage

logger = logging.getLogger("radar_afp.runner")


class RadarRunner:
    """Orchestrates browser inspection, detection, SQLite persistence, and reporting."""

    def __init__(
        self,
        config: AppConfig,
        headless: bool = True,
        ocr_engine: Optional[LocalOCREngine] = None,
    ) -> None:
        self.config = config
        self.storage = SQLiteStorage(config.db_path)
        self.inspector = BrowserInspector(
            app_config=config,
            ocr_engine=ocr_engine or LocalOCREngine(),
            headless=headless,
        )

    def run_source(
        self,
        source: SourceConfig,
        target_url_override: Optional[str] = None,
        is_local_test: bool = False,
        notes: str = "",
        max_retries_override: Optional[int] = None,
    ) -> Tuple[ScanRun, List[Incident]]:
        started_at = now_santiago_iso()
        safe_source_id = source.id.replace(":", "_")
        run_id = f"RUN-{safe_source_id.upper()}-{uuid.uuid4().hex[:8].upper()}"
        adapter = get_adapter(source.adapter)

        inspection = adapter.inspect(
            inspector=self.inspector,
            source=source,
            run_id=run_id,
            target_url_override=target_url_override,
            is_local_test=is_local_test,
            max_retries_override=max_retries_override,
        )
        incidents = adapter.detect_incidents(inspection=inspection, run_id=run_id)
        finished_at = now_santiago_iso()

        if inspection.blocked_by_security:
            outcome = ScanOutcome.BLOQUEO_SEGURIDAD.value
            run_notes = notes or "Bloqueo de seguridad / anti-bot detectado; no eludido."
        elif not inspection.success:
            outcome = ScanOutcome.ERROR_NAVEGACION.value
            run_notes = notes or f"Error de navegacion ({inspection.error_category}): {inspection.error_detail}"
        elif incidents:
            outcome = ScanOutcome.AVISOS_DETECTADOS.value
            run_notes = notes or f"Se detectaron {len(incidents)} aviso(s) operacional(es)."
        else:
            outcome = ScanOutcome.SIN_AVISOS_VISIBLES.value
            run_notes = (
                notes
                or "Sin avisos visibles en DOM/imagenes publicas. NO confirma disponibilidad operacional."
            )

        scan_run = ScanRun(
            run_id=run_id,
            source_id=source.id,
            afp=source.name,
            source_url=inspection.source_url,
            started_at=started_at,
            finished_at=finished_at,
            outcome=outcome,
            http_status=inspection.http_status,
            screenshot_path=inspection.screenshot_path,
            is_local_test=is_local_test,
            incidents_count=len(incidents),
            error_category=inspection.error_category,
            error_detail=inspection.error_detail,
            notes=run_notes,
        )

        self.storage.save_scan_run(scan_run)
        self.storage.save_incidents(incidents)

        logger.info(
            "[%s] Finalizado | AFP=%s | outcome=%s | incidentes=%d",
            run_id,
            source.name,
            outcome,
            len(incidents),
        )
        return scan_run, incidents

    def run_enabled_sources(self) -> Tuple[List[ScanRun], List[Incident], Dict[str, Path]]:
        runs: List[ScanRun] = []
        all_incidents: List[Incident] = []
        for source in self.config.get_enabled_sources():
            run, incs = self.run_source(source)
            runs.append(run)
            all_incidents.extend(incs)
        report_paths = generate_reports(
            runs=runs,
            incidents=all_incidents,
            reports_dir=self.config.reports_dir,
            timezone=self.config.timezone,
            sources=self.config.sources,
        )
        return runs, all_incidents, report_paths
