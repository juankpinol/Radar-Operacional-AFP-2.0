from __future__ import annotations

from typing import Dict, Type

from radar_afp.adapters.base import BaseSourceAdapter
from radar_afp.adapters.planvital import PlanVitalAdapter

ADAPTER_REGISTRY: Dict[str, Type[BaseSourceAdapter]] = {
    "planvital": PlanVitalAdapter,
    "generic": BaseSourceAdapter,
}


def get_adapter(adapter_name: str) -> BaseSourceAdapter:
    cls = ADAPTER_REGISTRY.get(adapter_name, BaseSourceAdapter)
    return cls()
