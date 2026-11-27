from radar_afp.detector import analyze_blocks, extract_affected_services, extract_dates_and_times
from radar_afp.models import ExtractedBlock


def test_extract_dates_and_overnight_window():
    text = (
        "Publicado el 27 de noviembre de 2026. "
        "Mantención programada el 27 de noviembre de 2026 desde las 22:00 hasta las 02:00 horas."
    )
    published_at, start, end = extract_dates_and_times(text)
    assert published_at == "2026-11-27"
    assert start is not None and start.startswith("2026-11-27T22:00:00-03:00")
    assert end is not None and end.startswith("2026-11-28T02:00:00-03:00")


def test_analyze_blocks_detects_maintenance_and_traspasos_impact():
    blocks = [
        ExtractedBlock(
            source_kind="dom_modal",
            text=(
                "Aviso de Mantención Programada: el 27 de noviembre de 2026 entre las 22:00 y las 02:00 hrs "
                "habrá indisponibilidad en Sucursal Virtual, Sitio Web y Traspasos."
            ),
            selector="[role='dialog']",
        )
    ]
    incidents = analyze_blocks(
        blocks=blocks,
        afp="AFP PlanVital",
        source_url="https://www.planvital.cl/afiliado/inicio",
        screenshot_path="evidences/test/planvital_fullpage.png",
        run_id="RUN-TEST-001",
        is_local_test=True,
    )
    assert len(incidents) == 1
    inc = incidents[0]
    assert inc.afp == "AFP PlanVital"
    assert inc.traspasos_impact == "confirmado"
    assert inc.risk_level == "critico"
    assert inc.status == "prueba_local"
    assert "Traspasos" in inc.affected_services
    assert "Sucursal Virtual" in inc.affected_services
    assert inc.confidence >= 0.8


def test_analyze_blocks_ignores_clean_navigation_text():
    blocks = [
        ExtractedBlock(
            source_kind="dom_body",
            text="Inicio Fondos Certificados Sucursal Virtual Contacto Revisa tus ahorros previsionales.",
            selector="body",
        )
    ]
    incidents = analyze_blocks(
        blocks=blocks,
        afp="AFP PlanVital",
        source_url="https://www.planvital.cl/afiliado/inicio",
        screenshot_path=None,
        run_id="RUN-TEST-002",
        is_local_test=False,
    )
    assert incidents == []
