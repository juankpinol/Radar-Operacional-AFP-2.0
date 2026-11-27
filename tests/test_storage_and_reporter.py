import json
from pathlib import Path

from radar_afp.models import Incident, ScanRun
from radar_afp.reporter import generate_reports
from radar_afp.storage import SQLiteStorage


def test_sqlite_and_reports(tmp_path: Path):
    db_path = tmp_path / "radar.db"
    storage = SQLiteStorage(db_path)

    run = ScanRun(
        run_id="RUN-UNIT-1",
        source_id="planvital",
        afp="AFP PlanVital",
        source_url="http://127.0.0.1:9999/fixture.html",
        started_at="2026-11-27T11:00:00-03:00",
        finished_at="2026-11-27T11:00:05-03:00",
        outcome="AVISOS_DETECTADOS",
        http_status=200,
        screenshot_path="evidences/RUN-UNIT-1/planvital_fullpage.png",
        is_local_test=True,
        incidents_count=1,
        notes="Prueba unitaria",
    )
    inc = Incident(
        incident_id="TEST-AFPPLANVITAL-123456",
        afp="AFP PlanVital",
        detected_at="2026-11-27T11:00:03-03:00",
        published_at="2026-11-27",
        maintenance_start="2026-11-27T22:00:00-03:00",
        maintenance_end="2026-11-28T02:00:00-03:00",
        affected_services=["Traspasos", "Sucursal Virtual"],
        raw_text="Mantención programada el 27 de noviembre de 2026.",
        source_url="http://127.0.0.1:9999/fixture.html",
        screenshot_path="evidences/RUN-UNIT-1/planvital_fullpage.png",
        traspasos_impact="confirmado",
        risk_level="critico",
        status="prueba_local",
        confidence=0.95,
        detection_source="dom_modal",
        matched_keywords=["mantención"],
        is_local_test=True,
        run_id="RUN-UNIT-1",
    )

    storage.save_scan_run(run)
    storage.save_incidents([inc])

    runs = storage.list_recent_runs()
    incidents = storage.list_recent_incidents()
    assert len(runs) == 1
    assert len(incidents) == 1
    assert incidents[0]["affected_services"] == ["Traspasos", "Sucursal Virtual"]

    paths = generate_reports([run], [inc], tmp_path / "reports")
    assert paths["json"].exists()
    assert paths["html"].exists()

    json_data = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert json_data["summary"]["total_incidents"] == 1
    assert "Mantención programada el 27 de noviembre de 2026." in paths["html"].read_text(encoding="utf-8")
