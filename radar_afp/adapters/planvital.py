from __future__ import annotations

from typing import List

from radar_afp.adapters.base import BaseSourceAdapter
from radar_afp.models import Incident, PageInspectionResult


class PlanVitalAdapter(BaseSourceAdapter):
    """Adapter for AFP PlanVital public affiliate portal."""

    def detect_incidents(
        self,
        inspection: PageInspectionResult,
        run_id: str,
    ) -> List[Incident]:
        return super().detect_incidents(inspection=inspection, run_id=run_id)
