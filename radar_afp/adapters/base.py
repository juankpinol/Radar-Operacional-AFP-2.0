from __future__ import annotations

from typing import List, Optional

from radar_afp.browser import BrowserInspector
from radar_afp.detector import analyze_blocks
from radar_afp.models import Incident, PageInspectionResult, SourceConfig


class BaseSourceAdapter:
    """Base adapter interface for AFPs and transversal industry platforms."""

    def inspect(
        self,
        inspector: BrowserInspector,
        source: SourceConfig,
        run_id: str,
        target_url_override: Optional[str] = None,
        is_local_test: bool = False,
        max_retries_override: Optional[int] = None,
    ) -> PageInspectionResult:
        return inspector.inspect(
            source=source,
            run_id=run_id,
            target_url_override=target_url_override,
            is_local_test=is_local_test,
            max_retries_override=max_retries_override,
        )

    def detect_incidents(
        self,
        inspection: PageInspectionResult,
        run_id: str,
    ) -> List[Incident]:
        if not inspection.success:
            return []
        return analyze_blocks(
            blocks=inspection.blocks,
            afp=inspection.afp,
            source_url=inspection.source_url,
            screenshot_path=inspection.screenshot_path,
            run_id=run_id,
            is_local_test=inspection.is_local_test,
        )
