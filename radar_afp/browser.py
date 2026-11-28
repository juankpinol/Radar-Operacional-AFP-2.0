from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from radar_afp.config import AppConfig
from radar_afp.models import ExtractedBlock, PageInspectionResult, SourceConfig, now_santiago_iso
from radar_afp.ocr import LocalOCREngine

logger = logging.getLogger("radar_afp.browser")

SECURITY_BLOCK_MARKERS = (
    "verify you are human",
    "cf-turnstile",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
    "access denied",
    "request blocked",
)


def _classify_navigation_error(exc: Exception, http_status: Optional[int]) -> str:
    msg = str(exc).lower()
    if isinstance(exc, PlaywrightTimeoutError) or "timeout" in msg:
        return "timeout"
    if "err_name_not_resolved" in msg or "dns" in msg:
        return "dns_error"
    if "err_connection_refused" in msg or "err_connection_reset" in msg:
        return "connection_error"
    if http_status and http_status >= 400:
        return f"http_{http_status}"
    return "playwright_error"


class BrowserInspector:
    """Real Chromium inspector via Playwright for public AFP portals."""

    def __init__(
        self,
        app_config: AppConfig,
        ocr_engine: Optional[LocalOCREngine] = None,
        headless: bool = True,
    ) -> None:
        self.app_config = app_config
        self.ocr_engine = ocr_engine or LocalOCREngine()
        self.headless = headless

    def inspect(
        self,
        source: SourceConfig,
        run_id: str,
        target_url_override: Optional[str] = None,
        is_local_test: bool = False,
        max_retries_override: Optional[int] = None,
    ) -> PageInspectionResult:
        url = target_url_override or source.url
        run_evidence_dir = self.app_config.evidences_dir / run_id
        run_evidence_dir.mkdir(parents=True, exist_ok=True)

        last_error_category: Optional[str] = None
        last_error_detail: Optional[str] = None
        last_http_status: Optional[int] = None

        retries = self.app_config.max_retries if max_retries_override is None else max_retries_override
        max_attempts = 1 + retries
        for attempt in range(1, max_attempts + 1):
            logger.info(
                "[%s] Iniciando inspeccion intento %d/%d en %s",
                run_id,
                attempt,
                max_attempts,
                url,
            )
            try:
                result = self._inspect_once(
                    source=source,
                    url=url,
                    run_id=run_id,
                    evidence_dir=run_evidence_dir,
                    is_local_test=is_local_test,
                    retries_used=attempt - 1,
                )
                return result
            except (PlaywrightTimeoutError, PlaywrightError) as exc:
                last_error_category = _classify_navigation_error(exc, last_http_status)
                last_error_detail = str(exc)
                logger.warning(
                    "[%s] Error de navegacion (%s) en intento %d/%d: %s",
                    run_id,
                    last_error_category,
                    attempt,
                    max_attempts,
                    last_error_detail,
                )
                if attempt < max_attempts:
                    time.sleep(self.app_config.retry_backoff_seconds * attempt)

        return PageInspectionResult(
            source_id=source.id,
            afp=source.name,
            source_url=url,
            inspected_at=now_santiago_iso(),
            success=False,
            http_status=last_http_status,
            error_category=last_error_category or "navigation_error",
            error_detail=last_error_detail,
            is_local_test=is_local_test,
            retries_used=self.app_config.max_retries,
        )

    def _inspect_once(
        self,
        source: SourceConfig,
        url: str,
        run_id: str,
        evidence_dir: Path,
        is_local_test: bool,
        retries_used: int,
    ) -> PageInspectionResult:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(
                viewport={
                    "width": self.app_config.viewport_width,
                    "height": self.app_config.viewport_height,
                },
                user_agent=self.app_config.user_agent,
                locale="es-CL",
                timezone_id=self.app_config.timezone,
            )
            page = context.new_page()
            page.set_default_timeout(self.app_config.timeout_ms)

            try:
                response = page.goto(url, wait_until="domcontentloaded")
                http_status = response.status if response else None

                # Wait for dynamic content without failing if long-polling stays open
                try:
                    page.wait_for_load_state(
                        "networkidle", timeout=self.app_config.network_idle_timeout_ms
                    )
                except PlaywrightTimeoutError:
                    logger.debug("[%s] networkidle timeout; continuando con DOM cargado.", run_id)

                page.wait_for_timeout(1200)

                # Capture full-page screenshot BEFORE closing any modal or banner
                safe_id = source.id.replace(":", "_")
                screenshot_path = evidence_dir / f"{safe_id}_fullpage.png"
                page.screenshot(path=str(screenshot_path), full_page=True)

                dom_snapshot_path = evidence_dir / f"{safe_id}_dom.html"
                dom_snapshot_path.write_text(page.content(), encoding="utf-8")

                page_title = page.title() or ""
                body_text = self._safe_inner_text(page, "body")

                # Check for WAF / CAPTCHA / social login wall without bypassing
                combined_check = f"{page_title}\n{body_text}".lower()
                current_url_lower = (page.url or "").lower()
                is_login_wall = (source.kind == "social") and (
                    "/accounts/login" in current_url_lower
                    or "/login" in current_url_lower
                    or (
                        len(body_text.strip()) < 500
                        and any(
                            m in combined_check
                            for m in ("inicia sesión", "iniciar sesión", "log in", "sign in to x")
                        )
                    )
                )
                blocked = (http_status in (403, 429)) or any(
                    marker in combined_check for marker in SECURITY_BLOCK_MARKERS
                ) or is_login_wall
                if blocked and source.id.split(":")[0] not in page_title.lower():
                    detail = (
                        "Requiere inicio de sesión (muro de autenticación)"
                        if is_login_wall
                        else f"Bloqueo de seguridad / anti-bot detectado (HTTP {http_status})"
                    )
                    logger.warning("[%s] %s. No se elude.", run_id, detail)
                    return PageInspectionResult(
                        source_id=source.id,
                        afp=source.name,
                        source_url=url,
                        inspected_at=now_santiago_iso(),
                        success=False,
                        http_status=http_status,
                        page_title=page_title,
                        screenshot_path=str(screenshot_path),
                        dom_snapshot_path=str(dom_snapshot_path),
                        blocked_by_security=True,
                        error_category="login_required" if is_login_wall else "security_block",
                        error_detail=detail,
                        is_local_test=is_local_test,
                        retries_used=retries_used,
                    )

                blocks: List[ExtractedBlock] = []
                selectors = source.selectors or {}

                # 1. Inspect modals/popups
                blocks.extend(
                    self._extract_selector_group(
                        page, selectors.get("modals", []), "dom_modal"
                    )
                )
                # 2. Inspect banners/alerts
                blocks.extend(
                    self._extract_selector_group(
                        page, selectors.get("banners", []), "dom_banner"
                    )
                )
                # 3. Inspect carousels
                blocks.extend(
                    self._extract_selector_group(
                        page, selectors.get("carousels", []), "dom_carousel"
                    )
                )
                # 4. Inspect public iframes
                blocks.extend(self._extract_iframes(page))
                # 5. Inspect visible notice images with local Tesseract OCR
                blocks.extend(self._extract_images_with_ocr(page, evidence_dir))
                # 6. Full visible body text as fallback
                if body_text.strip():
                    blocks.append(
                        ExtractedBlock(
                            source_kind="dom_body",
                            text=body_text,
                            selector="body",
                        )
                    )

                return PageInspectionResult(
                    source_id=source.id,
                    afp=source.name,
                    source_url=url,
                    inspected_at=now_santiago_iso(),
                    success=True,
                    http_status=http_status,
                    page_title=page_title,
                    screenshot_path=str(screenshot_path),
                    dom_snapshot_path=str(dom_snapshot_path),
                    blocks=blocks,
                    is_local_test=is_local_test,
                    retries_used=retries_used,
                )
            finally:
                context.close()
                browser.close()

    @staticmethod
    def _safe_inner_text(page: Page, selector: str) -> str:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                return locator.inner_text() or ""
        except Exception:
            return ""
        return ""

    def _extract_selector_group(
        self, page: Page, selector_list: List[str], source_kind: str
    ) -> List[ExtractedBlock]:
        found: List[ExtractedBlock] = []
        seen_texts: set[str] = set()
        for selector in selector_list:
            try:
                loc = page.locator(selector)
                count = min(loc.count(), 15)
                for idx in range(count):
                    el = loc.nth(idx)
                    if not el.is_visible():
                        continue
                    text = (el.inner_text() or "").strip()
                    if len(text) < 10 or text in seen_texts:
                        continue
                    seen_texts.add(text)
                    found.append(
                        ExtractedBlock(
                            source_kind=source_kind,
                            text=text,
                            selector=selector,
                        )
                    )
            except Exception:
                continue
        return found

    def _extract_iframes(self, page: Page) -> List[ExtractedBlock]:
        blocks: List[ExtractedBlock] = []
        for idx, frame in enumerate(page.frames):
            if frame == page.main_frame:
                continue
            try:
                text = (frame.locator("body").inner_text(timeout=2000) or "").strip()
                if len(text) >= 15:
                    blocks.append(
                        ExtractedBlock(
                            source_kind="dom_iframe",
                            text=text,
                            selector=f"iframe[{idx}]:{frame.url}",
                        )
                    )
            except Exception:
                continue
        return blocks

    def _extract_images_with_ocr(
        self, page: Page, evidence_dir: Path
    ) -> List[ExtractedBlock]:
        blocks: List[ExtractedBlock] = []
        try:
            imgs = page.locator("img")
            count = min(imgs.count(), 25)
        except Exception:
            return blocks

        for idx in range(count):
            try:
                img = imgs.nth(idx)
                if not img.is_visible():
                    continue
                box = img.bounding_box()
                if not box or box["width"] < 180 or box["height"] < 60:
                    # Ignore tiny icons/logos
                    continue

                src = img.get_attribute("src") or ""
                alt = (img.get_attribute("alt") or "").strip()
                parsed = urlparse(src)
                ext = Path(parsed.path).suffix or ".png"
                if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    ext = ".png"

                img_path = evidence_dir / f"notice_img_{idx}.png"
                img.screenshot(path=str(img_path))

                ocr_text, engine = self.ocr_engine.extract_text(img_path)
                combined_text = " ".join(part for part in (alt, ocr_text) if part).strip()
                if combined_text:
                    blocks.append(
                        ExtractedBlock(
                            source_kind="ocr_image",
                            text=combined_text,
                            selector=f"img[{idx}]",
                            image_path=str(img_path),
                            image_url=src,
                            ocr_applied=bool(ocr_text),
                            ocr_engine=engine,
                        )
                    )
            except Exception:
                continue

        return blocks
