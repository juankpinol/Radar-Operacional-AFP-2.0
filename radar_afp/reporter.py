from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from jinja2 import Template

from radar_afp.models import Incident, ScanOutcome, ScanRun, SourceConfig, now_santiago_iso


def _format_dt_display(iso_str: Optional[str]) -> Optional[str]:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%d-%m-%Y %H:%M:%S")
    except ValueError:
        return iso_str[:19].replace("T", " ")

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Radar Operacional AFP 2.0 - Estado de las 7 AFP</title>
  <style>
    :root {
      --bg: #f8fafc;
      --card: #ffffff;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #64748b;
      --red-bg: #fee2e2;
      --red-fg: #991b1b;
      --green-bg: #dcfce7;
      --green-fg: #166534;
      --amber-bg: #fef3c7;
      --amber-fg: #92400e;
      --gray-bg: #f1f5f9;
      --gray-fg: #475569;
    }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      margin: 0;
      padding: 28px 20px;
      line-height: 1.5;
    }
    .container { max-width: 980px; margin: 0 auto; }
    h1 { margin: 0 0 4px; font-size: 24px; }
    .subtitle { color: var(--muted); font-size: 14px; margin-bottom: 20px; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 20px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td {
      text-align: left;
      padding: 12px 10px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }
    th { color: var(--muted); font-weight: 600; font-size: 13px; }
    tr:last-child td { border-bottom: none; }
    .pill {
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
    }
    .pill-alert { background: var(--red-bg); color: var(--red-fg); }
    .pill-ok { background: var(--green-bg); color: var(--green-fg); }
    .pill-warn { background: var(--amber-bg); color: var(--amber-fg); }
    .pill-pending { background: var(--gray-bg); color: var(--gray-fg); }
    .detail-text { font-size: 13px; color: #334155; margin-top: 4px; }
    .meta { font-size: 12px; color: var(--muted); margin-top: 4px; }
    .footnote { font-size: 12px; color: var(--muted); margin-top: 12px; }
  </style>
</head>
<body>
  <div class="container">
    <h1>Radar Operacional AFP 2.0</h1>
    <div class="subtitle">
      Última actualización: {{ generated_at_display }}
    </div>

    <div class="card">
      <h2 style="margin-top:0; font-size:18px;">Estado de las 7 AFP</h2>
      <table>
        <thead>
          <tr>
            <th style="width:18%;">AFP</th>
            <th style="width:16%;">Revisión</th>
            <th style="width:30%;">Resultado</th>
            <th style="width:36%;">Detalle</th>
          </tr>
        </thead>
        <tbody>
          {% for row in afp_summary %}
          <tr>
            <td><strong>{{ row.afp }}</strong></td>
            <td>{{ row.review_status }}</td>
            <td>
              <span class="pill {{ row.pill_class }}">{{ row.finding_label }}</span>
            </td>
            <td>
              {% if row.detail %}
                <div class="detail-text">{{ row.detail }}</div>
              {% else %}
                <div class="meta">-</div>
              {% endif %}
              {% if row.checked_at %}
                <div class="meta">Revisado: {{ row.checked_at }}</div>
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
      <div class="footnote">
        Nota: "No se encontró evidencia de indisponibilidad" indica que no se observaron avisos públicos al revisar el sitio; no garantiza disponibilidad total de los sistemas internos.
      </div>
    </div>

    {% if transversal_summary %}
    <div class="card">
      <h2 style="margin-top:0; font-size:18px;">Plataformas Transversales</h2>
      <table>
        <thead>
          <tr>
            <th style="width:18%;">Plataforma</th>
            <th style="width:16%;">Revisión</th>
            <th style="width:30%;">Resultado</th>
            <th style="width:36%;">Detalle</th>
          </tr>
        </thead>
        <tbody>
          {% for row in transversal_summary %}
          <tr>
            <td><strong>{{ row.afp }}</strong></td>
            <td>{{ row.review_status }}</td>
            <td>
              <span class="pill {{ row.pill_class }}">{{ row.finding_label }}</span>
            </td>
            <td>
              {% if row.detail %}
                <div class="detail-text">{{ row.detail }}</div>
              {% else %}
                <div class="meta">-</div>
              {% endif %}
              {% if row.checked_at %}
                <div class="meta">Revisado: {{ row.checked_at }}</div>
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
    {% endif %}

    {% if test_incidents %}
    <div class="card">
      <h2 style="margin-top:0; font-size:16px; color: var(--muted);">Pruebas locales de validación (PoC)</h2>
      <table>
        <thead>
          <tr>
            <th>AFP</th>
            <th>Resultado de prueba</th>
            <th>Detalle</th>
          </tr>
        </thead>
        <tbody>
          {% for inc in test_incidents %}
          <tr>
            <td>{{ inc.afp }}</td>
            <td><span class="pill pill-warn">Prueba local ({{ inc.risk_level }})</span></td>
            <td>
              <div class="detail-text">{{ inc.raw_text }}</div>
              <div class="meta">Servicios: {{ inc.affected_services|join(", ") if inc.affected_services else "No especificado" }}</div>
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
    {% endif %}
  </div>
</body>
</html>
"""


def _build_afp_summary(
    sources: Optional[List[SourceConfig]],
    runs: List[ScanRun],
    incidents: List[Incident],
    kind_filter: str = "afp",
) -> List[Dict[str, Any]]:
    live_runs_by_base: Dict[str, List[ScanRun]] = {}
    for r in runs:
        if not r.is_local_test:
            base_id = r.source_id.split(":")[0]
            live_runs_by_base.setdefault(base_id, []).append(r)

    live_incidents_by_run: Dict[str, List[Incident]] = {}
    for inc in incidents:
        if not inc.is_local_test:
            live_incidents_by_run.setdefault(inc.run_id, []).append(inc)

    afp_sources = [s for s in (sources or []) if s.kind == kind_filter]
    if not afp_sources and kind_filter == "afp":
        seen = {}
        for r in runs:
            base_id = r.source_id.split(":")[0]
            if not r.is_local_test and base_id not in seen:
                seen[base_id] = SourceConfig(
                    id=base_id,
                    name=r.afp,
                    kind="afp",
                    enabled=True,
                    adapter=base_id,
                    url=r.source_url,
                )
        afp_sources = list(seen.values())

    channel_labels = {
        "web": "Web",
        "sucursal_virtual": "Sucursal Virtual",
        "x": "X",
        "facebook": "Facebook",
        "instagram": "Instagram",
        "tiktok": "TikTok",
    }

    rows: List[Dict[str, Any]] = []
    for src in afp_sources:
        afp_runs = live_runs_by_base.get(src.id, [])
        if not afp_runs:
            rows.append(
                {
                    "source_id": src.id,
                    "afp": src.name,
                    "reviewed": False,
                    "evidence_found": None,
                    "review_status": "No revisada" if not src.enabled else "Pendiente",
                    "finding_label": "Pendiente (Fase 2)" if not src.enabled else "Sin ejecución",
                    "pill_class": "pill-pending",
                    "detail": "Habilitación planificada posterior a la PoC de PlanVital."
                    if not src.enabled
                    else "",
                    "checked_at": None,
                }
            )
            continue

        all_incs: List[tuple[str, Incident]] = []
        channel_notes: List[str] = []
        any_web_ok = False
        latest_finished = afp_runs[-1].finished_at

        for r in afp_runs:
            ch = r.source_id.split(":")[1] if ":" in r.source_id else "web"
            ch_name = channel_labels.get(ch, ch.upper())
            r_incs = live_incidents_by_run.get(r.run_id, [])
            if r.outcome == ScanOutcome.AVISOS_DETECTADOS.value and r_incs:
                for inc in r_incs:
                    all_incs.append((ch_name, inc))
                channel_notes.append(f"{ch_name}: aviso detectado")
            elif r.outcome == ScanOutcome.SIN_AVISOS_VISIBLES.value:
                if ch == "web":
                    any_web_ok = True
                channel_notes.append(f"{ch_name}: sin avisos")
            elif r.outcome == ScanOutcome.BLOQUEO_SEGURIDAD.value:
                channel_notes.append(f"{ch_name}: requiere login/bloqueado")
            else:
                channel_notes.append(f"{ch_name}: error de acceso")

        if all_incs:
            ch_name, first_inc = all_incs[0]
            services = ", ".join(first_inc.affected_services) if first_inc.affected_services else "No especificado"
            detail = f"[{ch_name}] {first_inc.raw_text} (Servicios: {services})"
            if len(channel_notes) > 1:
                detail += f" | Canales: {', '.join(channel_notes)}"
            rows.append(
                {
                    "source_id": src.id,
                    "afp": src.name,
                    "reviewed": True,
                    "evidence_found": True,
                    "review_status": "Revisada",
                    "finding_label": "Se encontró evidencia de indisponibilidad",
                    "pill_class": "pill-alert",
                    "detail": detail,
                    "checked_at": _format_dt_display(latest_finished),
                }
            )
        elif any_web_ok or any(r.outcome == ScanOutcome.SIN_AVISOS_VISIBLES.value for r in afp_runs):
            rows.append(
                {
                    "source_id": src.id,
                    "afp": src.name,
                    "reviewed": True,
                    "evidence_found": False,
                    "review_status": "Revisada",
                    "finding_label": "No se encontró evidencia de indisponibilidad",
                    "pill_class": "pill-ok",
                    "detail": " | ".join(channel_notes),
                    "checked_at": _format_dt_display(latest_finished),
                }
            )
        else:
            rows.append(
                {
                    "source_id": src.id,
                    "afp": src.name,
                    "reviewed": False,
                    "evidence_found": None,
                    "review_status": "Error al revisar",
                    "finding_label": "No se pudo verificar el portal",
                    "pill_class": "pill-warn",
                    "detail": " | ".join(channel_notes),
                    "checked_at": _format_dt_display(latest_finished),
                }
            )

    return rows


def generate_reports(
    runs: List[ScanRun],
    incidents: List[Incident],
    reports_dir: Path,
    timezone: str = "America/Santiago",
    sources: Optional[List[SourceConfig]] = None,
) -> Dict[str, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    generated_at = now_santiago_iso()

    afp_summary = _build_afp_summary(sources=sources, runs=runs, incidents=incidents, kind_filter="afp")
    transversal_summary = _build_afp_summary(
        sources=sources, runs=runs, incidents=incidents, kind_filter="transversal"
    )
    test_incidents = [i for i in incidents if i.is_local_test]

    payload: Dict[str, Any] = {
        "project": "Radar Operacional AFP 2.0",
        "phase": "PoC Fase 1 - AFP PlanVital",
        "timezone": timezone,
        "generated_at": generated_at,
        "summary": {
            "total_afps_listed": len(afp_summary),
            "afps_reviewed": sum(1 for r in afp_summary if r["reviewed"]),
            "afps_with_evidence": sum(1 for r in afp_summary if r["evidence_found"] is True),
            "transversal_reviewed": sum(1 for r in transversal_summary if r["reviewed"]),
            "total_runs": len(runs),
            "total_incidents": len(incidents),
        },
        "afp_summary": afp_summary,
        "transversal_summary": transversal_summary,
        "scan_runs": [r.to_dict() for r in runs],
        "incidents": [i.to_dict() for i in incidents],
    }

    json_path = reports_dir / "radar_report.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    template = Template(HTML_TEMPLATE)
    html_content = template.render(
        generated_at_display=_format_dt_display(generated_at),
        timezone=timezone,
        afp_summary=afp_summary,
        transversal_summary=transversal_summary,
        test_incidents=test_incidents,
    )
    html_path = reports_dir / "radar_report.html"
    html_path.write_text(html_content, encoding="utf-8")

    return {"json": json_path, "html": html_path}
