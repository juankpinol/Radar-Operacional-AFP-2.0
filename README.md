# Radar Operacional AFP 2.0

Robot autónomo en Python + Playwright (Chromium) + Tesseract OCR para detectar preventivamente mantenciones, caídas e intermitencias en portales públicos de AFP chilenas que puedan afectar procesos de **traspaso de cuentas**.

> **Estado actual:** Fase 1 — Prueba de Concepto (PoC) enfocada exclusivamente en **AFP PlanVital** (`https://www.planvital.cl/afiliado/inicio`).

## Arquitectura

La arquitectura es modular y extensible mediante adaptadores (`radar_afp/adapters/`) y configuración declarativa (`config/sources.yaml`), preparada para incorporar en fases posteriores a Capital, Cuprum, Habitat, Modelo, ProVida, Uno y plataformas transversales (Previred, Superintendencia de Pensiones).

- `config/sources.yaml`: Fuentes, selectores y parámetros de navegación (`America/Santiago`).
- `radar_afp/browser.py`: Inspección real en Chromium (espera de contenido dinámico, captura de pantalla completa antes de cerrar avisos, DOM de banners/modales/carruseles/iframes públicos y extracción de imágenes).
- `radar_afp/ocr.py`: Motor OCR local con Tesseract (`pytesseract`) y preprocesamiento con Pillow.
- `radar_afp/detector.py`: Detección de palabras clave operacionales, extracción de fechas/horarios/servicios y evaluación de impacto en traspasos, riesgo y confianza.
- `radar_afp/storage.py`: Persistencia en SQLite (`data/radar_afp.db`).
- `radar_afp/reporter.py`: Generación de reportes `reports/radar_report.json` y `reports/radar_report.html`.
- `radar_afp/runner.py`: Orquestador de ejecuciones, reintentos controlados y logging.

## Instalación en macOS

1. **Instalar Tesseract OCR (opcional pero recomendado para avisos en imágenes):**
   ```bash
   brew install tesseract tesseract-lang
   ```
2. **Crear entorno virtual e instalar dependencias Python:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Instalar navegador Chromium para Playwright:**
   ```bash
   playwright install chromium
   ```

## Ejecución

- **Pruebas automatizadas:**
  ```bash
  .venv/bin/pytest -v
  ```
- **Ejecución PoC (inspección live de las 7 AFP):**
  ```bash
  .venv/bin/python scripts/run_poc.py --mode live
  ```
- **Ejecución diaria con envío de correo SMTP:**
  ```bash
  export RADAR_SMTP_HOST="smtp.office365.com"
  export RADAR_SMTP_PORT="587"
  export RADAR_SMTP_USER="tu_usuario@dominio.cl"
  export RADAR_SMTP_PASSWORD="tu_password_o_app_password"
  export RADAR_SMTP_FROM="tu_usuario@dominio.cl"
  export RADAR_EMAIL_TO="juan.pinol@afpcapital.cl"

  .venv/bin/python scripts/run_poc.py --mode live --send-email --email-to juan.pinol@afpcapital.cl
  ```

## Entregables generados

- Base de datos SQLite: `data/radar_afp.db`
- Evidencias visuales y snapshots DOM: `evidences/<RUN_ID>/`
- Reportes: `reports/radar_report.json` y `reports/radar_report.html`
- Registro de ejecución: `logs/radar_execution.log`
