from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from radar_afp.models import (
    ExtractedBlock,
    Incident,
    IncidentStatus,
    RiskLevel,
    SANTIAGO_TZ,
    TraspasosImpact,
    now_santiago_iso,
)

# Keywords grouped by operational severity
CRITICAL_KEYWORDS = [
    "indisponibilidad",
    "fuera de servicio",
    "servicio caído",
    "servicio caido",
    "caída",
    "caida",
    "interrupción",
    "interrupcion",
    "contingencia",
    "suspendido",
    "suspensión",
    "suspension",
    "no disponible",
]

MAINTENANCE_KEYWORDS = [
    "mantención",
    "mantencion",
    "mantenimiento",
    "ventana de mantención",
    "ventana de mantencion",
    "trabajos programados",
    "actualización programada",
    "actualizacion programada",
    "actualización de sistemas",
    "actualizacion de sistemas",
]

DEGRADATION_KEYWORDS = [
    "intermitencia",
    "intermitencias",
    "lentitud",
    "degradación",
    "degradacion",
    "inestabilidad",
    "problemas técnicos",
    "problemas tecnicos",
    "inconvenientes",
]

ALL_KEYWORDS = CRITICAL_KEYWORDS + MAINTENANCE_KEYWORDS + DEGRADATION_KEYWORDS

SERVICE_PATTERNS: Dict[str, List[str]] = {
    "Traspasos": ["traspaso", "traspasos", "cambio de afp", "cambio de fondo"],
    "Sucursal Virtual": [
        "sucursal virtual",
        "sucursal en línea",
        "sucursal en linea",
        "oficina virtual",
        "mi cuenta",
        "portal afiliado",
        "afiliados",
    ],
    "Sitio Web": ["sitio web", "página web", "pagina web", "portal web", "web pública", "web publica"],
    "App Móvil": ["app móvil", "app movil", "aplicación móvil", "aplicacion movil", "app planvital"],
    "Certificados": ["certificado", "certificados"],
    "Pagos y Cotizaciones": ["pago", "pagos", "cotización", "cotizaciones", "recaudación", "recaudacion"],
    "Canales de Atención": ["contact center", "call center", "sucursales", "atención", "whatsapp"],
}

MONTHS_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

# Match e.g. "27 de noviembre de 2026" or "27 de noviembre 2026"
DATE_ES_RE = re.compile(
    r"(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)(?:\s+de)?\s+(\d{4})",
    re.IGNORECASE,
)

# Match dd/mm/yyyy or dd-mm-yyyy, or dd/mm (without year)
DATE_NUM_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b")

# Match time ranges like "desde las 22:00 hasta las 02:00", "de 00:00 a 06:00", "entre las 23:00 y las 04:00 hrs"
TIME_RANGE_RE = re.compile(
    r"(?:desde\s+las|de|entre\s+las)\s*(\d{1,2}[:.]\d{2})\s*(?:hrs?\.?|horas?)?\s*(?:hasta\s+las|a|y\s+las|-|–)\s*(\d{1,2}[:.]\d{2})\s*(?:hrs?\.?|horas?)?",
    re.IGNORECASE,
)
SINGLE_TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\s*(?:hrs?|horas?)?\b", re.IGNORECASE)


def _normalize_time(raw: str) -> str:
    hh_mm = raw.replace(".", ":")
    parts = hh_mm.split(":")
    return f"{int(parts[0]):02d}:{int(parts[1]):02d}"


def extract_dates_and_times(text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (published_at, maintenance_start, maintenance_end) in ISO-8601 America/Santiago when found."""
    dates_found: List[Tuple[int, int, int]] = []

    for match in DATE_ES_RE.finditer(text):
        day = int(match.group(1))
        month = MONTHS_ES[match.group(2).lower()]
        year = int(match.group(3))
        dates_found.append((year, month, day))

    for match in DATE_NUM_RE.finditer(text):
        day = int(match.group(1))
        month = int(match.group(2))
        year = int(match.group(3)) if match.group(3) else datetime.now(SANTIAGO_TZ).year
        if 1 <= month <= 12 and 1 <= day <= 31:
            dates_found.append((year, month, day))

    time_range = TIME_RANGE_RE.search(text)
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    if time_range:
        start_time = _normalize_time(time_range.group(1))
        end_time = _normalize_time(time_range.group(2))
    else:
        singles = SINGLE_TIME_RE.findall(text)
        if len(singles) >= 2:
            start_time = _normalize_time(singles[0])
            end_time = _normalize_time(singles[1])
        elif len(singles) == 1:
            start_time = _normalize_time(singles[0])

    published_at: Optional[str] = None
    pub_match = re.search(
        r"publicad[oa]\s*(?:el)?\s*(\d{1,2}\s+de\s+[a-z]+\s+(?:de\s+)?\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4})",
        text,
        re.IGNORECASE,
    )
    if pub_match:
        pub_sub = pub_match.group(1)
        m_es = DATE_ES_RE.search(pub_sub)
        m_num = DATE_NUM_RE.search(pub_sub)
        if m_es:
            dt = SANTIAGO_TZ.localize(
                datetime(int(m_es.group(3)), MONTHS_ES[m_es.group(2).lower()], int(m_es.group(1)))
            )
            published_at = dt.date().isoformat()
        elif m_num:
            dt = SANTIAGO_TZ.localize(
                datetime(int(m_num.group(3)), int(m_num.group(2)), int(m_num.group(1)))
            )
            published_at = dt.date().isoformat()

    maintenance_start: Optional[str] = None
    maintenance_end: Optional[str] = None

    if dates_found:
        y, m, d = dates_found[0]
        if start_time:
            sh, sm = map(int, start_time.split(":"))
            maintenance_start = SANTIAGO_TZ.localize(datetime(y, m, d, sh, sm)).isoformat()
        else:
            maintenance_start = SANTIAGO_TZ.localize(datetime(y, m, d, 0, 0)).date().isoformat()

        end_y, end_m, end_d = dates_found[1] if len(dates_found) > 1 else (y, m, d)
        if end_time:
            eh, em = map(int, end_time.split(":"))
            # Handle overnight window if end_time < start_time on same date
            end_dt = SANTIAGO_TZ.localize(datetime(end_y, end_m, end_d, eh, em))
            if start_time and (end_y, end_m, end_d) == (y, m, d):
                sh, sm = map(int, start_time.split(":"))
                if (eh, em) < (sh, sm):
                    from datetime import timedelta

                    end_dt = end_dt + timedelta(days=1)
            maintenance_end = end_dt.isoformat()

    return published_at, maintenance_start, maintenance_end


def extract_affected_services(text: str) -> List[str]:
    lowered = text.lower()
    services: List[str] = []
    for service_name, patterns in SERVICE_PATTERNS.items():
        if any(p in lowered for p in patterns):
            services.append(service_name)
    return services


def evaluate_risk_and_impact(
    text: str,
    matched_keywords: List[str],
    affected_services: List[str],
    source_kind: str,
    is_local_test: bool,
) -> Tuple[str, str, str, float]:
    """Return (traspasos_impact, risk_level, status, confidence)."""
    lowered = text.lower()

    has_critical = any(k in CRITICAL_KEYWORDS for k in matched_keywords)
    has_maint = any(k in MAINTENANCE_KEYWORDS for k in matched_keywords)
    has_degrad = any(k in DEGRADATION_KEYWORDS for k in matched_keywords)

    # Impact on traspasos
    if "Traspasos" in affected_services:
        traspasos_impact = TraspasosImpact.CONFIRMADO.value
    elif any(
        s in affected_services
        for s in ("Sucursal Virtual", "Sitio Web", "Certificados", "Pagos y Cotizaciones")
    ) or has_critical or has_maint:
        traspasos_impact = TraspasosImpact.POTENCIAL.value
    elif affected_services or has_degrad:
        traspasos_impact = TraspasosImpact.BAJO.value
    else:
        traspasos_impact = TraspasosImpact.NO_DETERMINADO.value

    # Risk level
    if traspasos_impact == TraspasosImpact.CONFIRMADO.value and (has_critical or has_maint):
        risk_level = RiskLevel.CRITICO.value
    elif has_critical or (traspasos_impact == TraspasosImpact.CONFIRMADO.value):
        risk_level = RiskLevel.ALTO.value
    elif has_maint or has_degrad:
        risk_level = RiskLevel.MEDIO.value
    else:
        risk_level = RiskLevel.BAJO.value

    # Status
    if is_local_test:
        status = IncidentStatus.PRUEBA_LOCAL.value
    elif any(w in lowered for w in ("programad", "próximo", "proximo", "se realizará", "se realizara")):
        status = IncidentStatus.PROGRAMADO.value
    elif any(w in lowered for w in ("finaliz", "restablecid", "normaliz")):
        status = IncidentStatus.FINALIZADO.value
    else:
        status = IncidentStatus.ACTIVO.value

    # Confidence score (0.0 - 1.0)
    score = 0.40
    if len(matched_keywords) >= 2:
        score += 0.20
    elif len(matched_keywords) == 1:
        score += 0.12
    if source_kind in ("dom_modal", "dom_banner", "ocr_image"):
        score += 0.18
    elif source_kind in ("dom_carousel", "dom_iframe"):
        score += 0.12
    if affected_services:
        score += 0.12
    if DATE_ES_RE.search(text) or DATE_NUM_RE.search(text) or TIME_RANGE_RE.search(text):
        score += 0.10

    return traspasos_impact, risk_level, status, round(min(score, 0.99), 2)


def analyze_blocks(
    blocks: List[ExtractedBlock],
    afp: str,
    source_url: str,
    screenshot_path: Optional[str],
    run_id: str,
    is_local_test: bool = False,
) -> List[Incident]:
    """Analyze extracted DOM & OCR blocks and return deduplicated Incident objects."""
    incidents: List[Incident] = []
    seen_hashes: set[str] = set()

    # Prioritize specific UI containers over full dom_body to avoid duplicate/noisy matches
    priority_order = {
        "dom_modal": 0,
        "dom_banner": 1,
        "ocr_image": 2,
        "dom_iframe": 3,
        "dom_carousel": 4,
        "dom_body": 5,
    }
    ordered_blocks = sorted(blocks, key=lambda b: priority_order.get(b.source_kind, 99))

    for block in ordered_blocks:
        raw_text = " ".join(block.text.split()).strip()
        if len(raw_text) < 15:
            continue

        lowered = raw_text.lower()
        matched_keywords = [kw for kw in ALL_KEYWORDS if kw in lowered]
        if not matched_keywords:
            continue

        # Skip nested/overlapping text already captured from a higher-priority or broader container
        normalized_sig = re.sub(r"\W+", "", lowered)[:120]
        if incidents:
            if any(
                re.sub(r"\W+", "", inc.raw_text.lower())[:80] in normalized_sig
                or normalized_sig[:80] in re.sub(r"\W+", "", inc.raw_text.lower())
                for inc in incidents
            ):
                continue

        digest = hashlib.sha256(f"{afp}|{normalized_sig}".encode("utf-8")).hexdigest()[:12]
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)

        published_at, maint_start, maint_end = extract_dates_and_times(raw_text)
        affected_services = extract_affected_services(raw_text)
        traspasos_impact, risk_level, status, confidence = evaluate_risk_and_impact(
            text=raw_text,
            matched_keywords=matched_keywords,
            affected_services=affected_services,
            source_kind=block.source_kind,
            is_local_test=is_local_test,
        )

        prefix = "TEST" if is_local_test else "INC"
        incident_id = f"{prefix}-{afp.upper().replace(' ', '')}-{digest.upper()}"

        incidents.append(
            Incident(
                incident_id=incident_id,
                afp=afp,
                detected_at=now_santiago_iso(),
                published_at=published_at,
                maintenance_start=maint_start,
                maintenance_end=maint_end,
                affected_services=affected_services,
                raw_text=raw_text[:2000],
                source_url=source_url,
                screenshot_path=block.image_path or screenshot_path,
                traspasos_impact=traspasos_impact,
                risk_level=risk_level,
                status=status,
                confidence=confidence,
                detection_source=block.source_kind,
                matched_keywords=sorted(set(matched_keywords)),
                is_local_test=is_local_test,
                run_id=run_id,
            )
        )

    return incidents
