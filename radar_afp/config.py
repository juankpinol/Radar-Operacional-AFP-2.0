from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List
import yaml

from radar_afp.models import SourceConfig


@dataclass
class AppConfig:
    base_dir: Path
    config_path: Path
    timezone: str
    timeout_ms: int
    network_idle_timeout_ms: int
    max_retries: int
    retry_backoff_seconds: float
    user_agent: str
    viewport_width: int
    viewport_height: int
    sources: List[SourceConfig] = field(default_factory=list)

    @property
    def data_dir(self) -> Path:
        return self.base_dir / "data"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "radar_afp.db"

    @property
    def evidences_dir(self) -> Path:
        return self.base_dir / "evidences"

    @property
    def reports_dir(self) -> Path:
        return self.base_dir / "reports"

    @property
    def logs_dir(self) -> Path:
        return self.base_dir / "logs"

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.evidences_dir,
            self.reports_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def get_enabled_sources(self) -> List[SourceConfig]:
        return [s for s in self.sources if s.enabled]

    def get_source(self, source_id: str) -> SourceConfig:
        for source in self.sources:
            if source.id == source_id:
                return source
        raise KeyError(f"Fuente no encontrada en configuracion: {source_id}")


def load_config(base_dir: Path | str | None = None) -> AppConfig:
    root = Path(base_dir) if base_dir else Path(__file__).resolve().parent.parent
    cfg_path = root / "config" / "sources.yaml"
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw: Dict[str, Any] = yaml.safe_load(fh) or {}

    defaults = raw.get("defaults", {})
    viewport = defaults.get("viewport", {})
    default_selectors = defaults.get("selectors", {})

    sources = [
        SourceConfig(
            id=item["id"],
            name=item["name"],
            kind=item.get("kind", "afp"),
            enabled=bool(item.get("enabled", False)),
            adapter=item.get("adapter", "generic"),
            url=item["url"],
            notes=item.get("notes", ""),
            selectors=item.get("selectors") or default_selectors,
            social_channels=item.get("social_channels") or {},
            extra_channels=item.get("extra_channels") or {},
        )
        for item in raw.get("sources", [])
    ]

    app_cfg = AppConfig(
        base_dir=root,
        config_path=cfg_path,
        timezone=raw.get("timezone", "America/Santiago"),
        timeout_ms=int(defaults.get("timeout_ms", 30000)),
        network_idle_timeout_ms=int(defaults.get("network_idle_timeout_ms", 8000)),
        max_retries=int(defaults.get("max_retries", 2)),
        retry_backoff_seconds=float(defaults.get("retry_backoff_seconds", 2.0)),
        user_agent=defaults.get(
            "user_agent",
            "RadarOperacionalAFP/2.0 (Monitoreo Continuidad Operacional)",
        ),
        viewport_width=int(viewport.get("width", 1440)),
        viewport_height=int(viewport.get("height", 900)),
        sources=sources,
    )
    app_cfg.ensure_directories()
    return app_cfg
