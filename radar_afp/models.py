from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import pytz

SANTIAGO_TZ = pytz.timezone("America/Santiago")


def now_santiago() -> datetime:
    """Return current timezone-aware datetime in America/Santiago."""
    return datetime.now(SANTIAGO_TZ)


def now_santiago_iso() -> str:
    """Return current ISO-8601 timestamp in America/Santiago."""
    return now_santiago().isoformat()


class ScanOutcome(str, Enum):
    AVISOS_DETECTADOS = "AVISOS_DETECTADOS"
    SIN_AVISOS_VISIBLES = "SIN_AVISOS_VISIBLES"
    ERROR_NAVEGACION = "ERROR_NAVEGACION"
    BLOQUEO_SEGURIDAD = "BLOQUEO_SEGURIDAD"


class RiskLevel(str, Enum):
    CRITICO = "critico"
    ALTO = "alto"
    MEDIO = "medio"
    BAJO = "bajo"
    INFORMATIVO = "informativo"


class TraspasosImpact(str, Enum):
    CONFIRMADO = "confirmado"
    POTENCIAL = "potencial"
    BAJO = "bajo"
    NO_DETERMINADO = "no_determinado"


class IncidentStatus(str, Enum):
    ACTIVO = "activo"
    PROGRAMADO = "programado"
    FINALIZADO = "finalizado"
    EN_INVESTIGACION = "en_investigacion"
    PRUEBA_LOCAL = "prueba_local"


@dataclass
class SourceConfig:
    id: str
    name: str
    kind: str
    enabled: bool
    adapter: str
    url: str
    notes: str = ""
    selectors: Dict[str, List[str]] = field(default_factory=dict)
    social_channels: Dict[str, str] = field(default_factory=dict)
    extra_channels: Dict[str, str] = field(default_factory=dict)


@dataclass
class ExtractedBlock:
    """Raw text or image OCR block captured from DOM, modal, banner, carousel, or iframe."""

    source_kind: str  # dom_modal, dom_banner, dom_carousel, dom_iframe, dom_body, ocr_image
    text: str
    selector: str = ""
    image_path: Optional[str] = None
    image_url: Optional[str] = None
    ocr_applied: bool = False
    ocr_engine: Optional[str] = None


@dataclass
class PageInspectionResult:
    """Result of inspecting a target URL with Playwright."""

    source_id: str
    afp: str
    source_url: str
    inspected_at: str
    success: bool
    http_status: Optional[int] = None
    page_title: str = ""
    screenshot_path: Optional[str] = None
    dom_snapshot_path: Optional[str] = None
    blocks: List[ExtractedBlock] = field(default_factory=list)
    error_category: Optional[str] = None
    error_detail: Optional[str] = None
    blocked_by_security: bool = False
    is_local_test: bool = False
    retries_used: int = 0


@dataclass
class Incident:
    incident_id: str
    afp: str
    detected_at: str
    published_at: Optional[str]
    maintenance_start: Optional[str]
    maintenance_end: Optional[str]
    affected_services: List[str]
    raw_text: str
    source_url: str
    screenshot_path: Optional[str]
    traspasos_impact: str
    risk_level: str
    status: str
    confidence: float
    detection_source: str = "dom"
    matched_keywords: List[str] = field(default_factory=list)
    is_local_test: bool = False
    run_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScanRun:
    run_id: str
    source_id: str
    afp: str
    source_url: str
    started_at: str
    finished_at: str
    outcome: str
    http_status: Optional[int]
    screenshot_path: Optional[str]
    is_local_test: bool
    incidents_count: int
    error_category: Optional[str] = None
    error_detail: Optional[str] = None
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
