"""REST API routes for RevOpsAI prospect processing and Human-in-the-Loop review."""

import hashlib
import hmac
import html as html_lib
import ipaddress
import os
import re
import secrets
import socket
from pathlib import Path
from typing import Any, Generator
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from RevOpsAI.src.core.models import Prospect, ProspectState
from RevOpsAI.src.core.config_loader import load_sector_config
from RevOpsAI.src.core.approval_store import ApprovalStore
from RevOpsAI.src.core.pipeline import PipelineOrchestrator, PipelineResult
from RevOpsAI.src.agents.followup_agent import FollowUpAgent
from RevOpsAI.src.api.webhooks import webhook_router
from RevOpsAI.src.db.repository import TenantScopedRepository
from RevOpsAI.src.db.session import get_engine, init_db, get_session_factory
from RevOpsAI.src.api.rate_limiter import rate_limiter, get_client_ip

router = APIRouter(prefix="/api/v1")
router.include_router(webhook_router)

_SESSION_COOKIE_NAME = "hzsaas_session"


def _get_session_secret() -> bytes:
    raw = os.getenv("SESSION_SECRET_KEY", "hzsaas-enterprise-hmac-key-2026-col")
    return raw.encode("utf-8")


def create_session_token(username: str, role: str = "ADMIN") -> str:
    """Create an HMAC-SHA256 signed session token."""
    payload = f"{username}:{role}"
    sig = hmac.new(_get_session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_session_token(token: str | None) -> bool:
    """Verify an HMAC-SHA256 signed session token in constant time."""
    if not token or token.count(":") != 2:
        return False
    username, role, sig = token.split(":", 2)
    payload = f"{username}:{role}"
    expected_sig = hmac.new(_get_session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return secrets.compare_digest(sig, expected_sig)


@router.get("/health", tags=["Monitoring"], include_in_schema=False)
def api_health_check() -> dict[str, str]:
    """API v1 Health check endpoint."""
    return {
        "status": "healthy",
        "service": "RevOpsAI",
        "version": "3.0-pro",
        "environment": "production",
    }

security = HTTPBasic(auto_error=False)


def verify_auth(credentials: HTTPBasicCredentials | None = Depends(security)) -> bool:
    """Validate credentials when DASHBOARD_AUTH_ENABLED is true."""
    auth_enabled = os.getenv("DASHBOARD_AUTH_ENABLED", "false").lower() in ("true", "1", "yes")
    if not auth_enabled:
        return True

    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Autenticación requerida para acceder al centro de control",
            headers={"WWW-Authenticate": "Basic"},
        )

    expected_user = os.getenv("DASHBOARD_USERNAME", "admin@hzsaas.com").strip().lower()
    expected_pass = os.getenv("DASHBOARD_PASSWORD", "HzSaaS2026!").strip()

    user_ok = secrets.compare_digest(credentials.username.strip().lower(), expected_user)
    pass_ok = secrets.compare_digest(credentials.password, expected_pass)

    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=401,
            detail="Credenciales inválidas",
            headers={"WWW-Authenticate": "Basic"},
        )
    return True


class LoginRequest(BaseModel):
    """Server-side login payload."""
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=120)
    mode: str = Field(default="REVOPS", max_length=24)


@router.post("/auth/login", include_in_schema=False)
def login_session(req: LoginRequest, response: Response, request: Request = None) -> dict[str, Any]:
    """Authenticate user server-side with rate limiting, brute-force lockout, and HttpOnly cookie."""
    client_ip = get_client_ip(request)
    clean_user = req.username.strip().lower()

    # 1. General IP flood protection: max 20 login attempts per minute
    is_flooded, flood_sec = rate_limiter.is_rate_limited(f"login_ip:{client_ip}", max_requests=20, window_seconds=60.0)
    if is_flooded:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiadas solicitudes de acceso desde esta dirección IP. Por favor intente en {flood_sec} segundos.",
            headers={"Retry-After": str(flood_sec)},
        )

    # 2. Brute-force lockout: max 5 failed attempts in 5 minutes per IP + username pair
    fail_key = f"fail:{client_ip}:{clean_user}"
    is_locked, lock_sec = rate_limiter.is_brute_force_locked(fail_key, max_failures=5, lock_window_seconds=300.0)
    if is_locked:
        raise HTTPException(
            status_code=429,
            detail=f"Acceso temporalmente pausado por múltiples intentos fallidos (5). Por seguridad corporativa, espere {lock_sec} segundos antes de reintentar.",
            headers={"Retry-After": str(lock_sec)},
        )

    # 3. Dynamic multi-credential map from DASHBOARD_USERS (.env) with DASHBOARD_USERNAME/PASSWORD fallback
    credentials_map: dict[str, str] = {}
    raw_users = os.getenv("DASHBOARD_USERS", "").strip()

    if raw_users:
        for pair in raw_users.split(","):
            if ":" in pair:
                u, p = pair.strip().split(":", 1)
                if u.strip() and p.strip():
                    credentials_map[u.strip().lower()] = p.strip()

    # Fallback to single primary user from .env
    default_user = os.getenv("DASHBOARD_USERNAME", "admin@hzsaas.com").strip().lower()
    default_pass = os.getenv("DASHBOARD_PASSWORD", "HzSaaS2026!").strip()
    if default_user not in credentials_map:
        credentials_map[default_user] = default_pass

    # Safe constant-time authentication check
    auth_ok = False
    if clean_user in credentials_map:
        auth_ok = secrets.compare_digest(req.password, credentials_map[clean_user])

    if not auth_ok:
        rate_limiter.record_failure(fail_key)
        raise HTTPException(
            status_code=401,
            detail="Credenciales de acceso inválidas. Verifique su correo corporativo y contraseña.",
        )

    # Reset failure counter on valid authentication
    rate_limiter.reset_failures(fail_key)

    token = create_session_token(clean_user, req.mode.upper())
    is_https = isinstance(request, Request) and (
        request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    )
    is_secure = is_https or os.getenv("ENVIRONMENT", "").lower() == "production"
    response.set_cookie(
        key=_SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        max_age=86400 * 7,
        path="/",
    )
    return {"status": "authenticated", "redirect": "/dashboard"}


@router.post("/auth/logout", include_in_schema=False)
def logout_session(response: Response) -> dict[str, str]:
    """Clear the HttpOnly session cookie."""
    response.delete_cookie(key=_SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out", "redirect": "/login"}


# Dependencias singleton en memoria para el runtime de la API
_default_config_path = Path("RevOpsAI/config/sectors/clinicas.yaml")
if not _default_config_path.is_file():
    _default_config_path = Path(__file__).resolve().parent.parent.parent / "config" / "sectors" / "clinicas.yaml"

_template_path = Path("RevOpsAI/src/web/templates/dashboard.html")
if not _template_path.is_file():
    _template_path = Path(__file__).resolve().parent.parent / "web" / "templates" / "dashboard.html"

_login_template_path = Path("RevOpsAI/src/web/templates/login.html")
if not _login_template_path.is_file():
    _login_template_path = Path(__file__).resolve().parent.parent / "web" / "templates" / "login.html"

_static_path = Path("RevOpsAI/src/web/static")
if not _static_path.is_dir():
    _static_path = Path(__file__).resolve().parent.parent / "web" / "static"

web_router = APIRouter()
if _static_path.is_dir():
    router.mount("/static", StaticFiles(directory=str(_static_path)), name="static_api")
    web_router.mount("/static", StaticFiles(directory=str(_static_path)), name="static_web")


@web_router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def serve_login() -> HTMLResponse:
    """Serve the enterprise split-pane login interface."""
    if _login_template_path.is_file():
        content = _login_template_path.read_text(encoding="utf-8")
    else:
        content = "<html><body><h1>hzSaaS Login</h1></body></html>"
    return HTMLResponse(
        content=content,
        status_code=200,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@web_router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def serve_dashboard(request: Request = None) -> Response:
    """Serve the Human-in-the-Loop Kanban dashboard frontend, requiring session login on browser requests."""
    if isinstance(request, Request):
        session_token = request.cookies.get(_SESSION_COOKIE_NAME)
        if not verify_session_token(session_token):
            return RedirectResponse(url="/login", status_code=302)

    if _template_path.is_file():
        content = _template_path.read_text(encoding="utf-8")
    else:
        content = "<html><body><h1>RevOps AI Dashboard</h1></body></html>"
    return HTMLResponse(
        content=content,
        status_code=200,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )

config = load_sector_config(_default_config_path)
shared_store = ApprovalStore()
orchestrator = PipelineOrchestrator(config=config, approval_store=shared_store)

_sector_orchestrators: dict[str, PipelineOrchestrator] = {"clinicas": orchestrator}


def get_orchestrator_for_sector(sector: str | None = None) -> PipelineOrchestrator:
    """Resolve or dynamically load a sector-specific PipelineOrchestrator with path-traversal protection."""
    if not sector:
        sector = "clinicas"
    sector_clean = sector.lower().strip()
    if not re.fullmatch(r"[a-z0-9_]{1,32}", sector_clean):
        return orchestrator
    if sector_clean in _sector_orchestrators:
        return _sector_orchestrators[sector_clean]

    candidates = [
        Path(f"RevOpsAI/config/sectors/{sector_clean}.yaml"),
        Path(__file__).resolve().parent.parent.parent / "config" / "sectors" / f"{sector_clean}.yaml",
    ]
    for p in candidates:
        if p.is_file():
            cfg = load_sector_config(p)
            orch = PipelineOrchestrator(config=cfg, approval_store=shared_store)
            _sector_orchestrators[sector_clean] = orch
            return orch

    return orchestrator


def get_approval_store() -> ApprovalStore:
    """Dependency provider for ApprovalStore."""
    return shared_store


def get_orchestrator() -> PipelineOrchestrator:
    """Dependency provider for PipelineOrchestrator."""
    return orchestrator


class IngestRequest(BaseModel):
    """Payload for prospect ingestion and automated pipeline processing."""

    tenant_id: str
    name: str
    url: str
    html_content: str
    sector: str | None = "clinicas"


class AuditUrlRequest(BaseModel):
    """Payload for live website audit triggered by URL."""

    tenant_id: str
    name: str
    url: str
    sector: str | None = "clinicas"


def _validate_public_http_url(url: str) -> None:
    """Block SSRF against loopback, private RFC1918, link-local (169.254.x.x), IPv6 internal, or non-HTTP(S) ports."""
    from urllib.parse import urlparse

    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL inválida: Debe comenzar con http:// o https://")
    if parsed.username or parsed.password:
        raise ValueError("URL inválida: No se permiten credenciales embebidas en la URL")
    if parsed.port not in (None, 80, 443):
        raise ValueError("Puerto no permitido: Solo puertos web estándar (80/443)")

    host = parsed.hostname.lower().strip(".")
    if host in ("localhost", "0.0.0.0") or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Destino interno bloqueado por política de seguridad")

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise RuntimeError(f"No se pudo resolver el dominio: {exc}")

    for info in infos:
        ip_str = info[4][0].split("%")[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError("Destino de red privada o reservada bloqueado por seguridad (anti-SSRF)")


def fetch_remote_html(url: str, timeout: int = 10) -> str:
    """Safely fetch HTML content from a public website with strict anti-SSRF, redirect validation, and size cap."""
    import urllib.request
    from urllib.parse import urljoin

    _validate_public_http_url(url)

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            resolved = urljoin(req.full_url, newurl)
            _validate_public_http_url(resolved)
            return super().redirect_request(req, fp, code, msg, headers, resolved)

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; hzSaaSAuditBot/3.0; +https://hzsaas.com)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    req = urllib.request.Request(url.strip(), headers=headers)
    try:
        with opener.open(req, timeout=timeout) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read(1_500_000)  # Max 1.5MB cap
            charset = "utf-8"
            if "charset=" in content_type:
                charset = content_type.split("charset=")[-1].split(";")[0].strip()
            return raw.decode(charset, errors="ignore")
    except ValueError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Fallo al conectar con el sitio web: {exc}")


class ApprovalActionRequest(BaseModel):
    """Payload for Human-in-the-Loop approval or rejection."""

    tenant_id: str
    lead_id: str
    action: str  # "APPROVE" o "REJECT"
    reason: str = ""


@router.get("/sectors", response_model=list[dict[str, Any]])
def list_available_sectors() -> list[dict[str, Any]]:
    """List all configured business sectors for multi-vertical audit."""
    sectors_dir = Path("RevOpsAI/config/sectors")
    if not sectors_dir.is_dir():
        sectors_dir = Path(__file__).resolve().parent.parent.parent / "config" / "sectors"

    results = []
    if sectors_dir.is_dir():
        for yaml_file in sorted(sectors_dir.glob("*.yaml")):
            try:
                cfg = load_sector_config(yaml_file)
                results.append({
                    "id": yaml_file.stem,
                    "sector_id": cfg.sector_id,
                    "disclaimer": cfg.compliance.required_disclaimer,
                    "min_qualification_score": cfg.scoring.min_qualification_score,
                })
            except Exception:
                continue
    return results


@router.post("/prospects/process", response_model=PipelineResult)
def process_prospect(
    req: IngestRequest,
    orch: PipelineOrchestrator = Depends(get_orchestrator),
) -> PipelineResult:
    """Ingest and run the multi-agent enrichment pipeline for a prospect."""
    active_orch = get_orchestrator_for_sector(req.sector) if (req.sector and orch is orchestrator) else orch
    lead = Prospect(tenant_id=req.tenant_id, name=req.name, url=req.url)
    result = active_orch.process_prospect(lead, req.html_content)
    try:
        factory = get_default_session_factory()
        with factory() as session:
            repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)
            repo.save_prospect(result.prospect)
    except Exception:
        pass
    return result


@router.post("/prospects/audit-url", response_model=PipelineResult)
def audit_prospect_url(
    req: AuditUrlRequest,
    orch: PipelineOrchestrator = Depends(get_orchestrator),
) -> PipelineResult:
    """Perform real-time remote fetch and end-to-end multi-agent pipeline audit."""
    try:
        html = fetch_remote_html(req.url)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as net_err:
        raise HTTPException(status_code=502, detail=f"No se pudo descargar el sitio web: {net_err}")

    active_orch = get_orchestrator_for_sector(req.sector) if (req.sector and orch is orchestrator) else orch
    lead = Prospect(tenant_id=req.tenant_id, name=req.name, url=req.url)
    result = active_orch.process_prospect(lead, html)
    try:
        factory = get_default_session_factory()
        with factory() as session:
            repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)
            repo.save_prospect(result.prospect)
            repo.log_audit(
                lead_id=result.prospect.id,
                actor="system_pipeline",
                action="AUDIT_URL",
                reason=f"Auditoría en vivo completada. Score: {result.prospect.score}/100",
            )
    except Exception:
        pass
    return result


class PublicDiagnosticRequest(BaseModel):
    """Sanitized public payload for website commercial diagnostic from landing page."""
    name: str = Field(..., min_length=1, max_length=120)
    url: str = Field(..., min_length=4, max_length=500)
    sector: str = Field(default="clinicas", max_length=32)


@router.post("/public/diagnostic", include_in_schema=False)
def public_website_diagnostic(req: PublicDiagnosticRequest, request: Request = None) -> dict[str, Any]:
    """Execute a public website diagnostic returning only sanitized commercial metrics with IP rate limiting."""
    client_ip = get_client_ip(request)
    is_limited, retry_sec = rate_limiter.is_rate_limited(f"diag_ip:{client_ip}", max_requests=10, window_seconds=60.0)
    if is_limited:
        raise HTTPException(
            status_code=429,
            detail=f"Límite de solicitudes de diagnóstico alcanzado para esta dirección IP. Por favor espere {retry_sec} segundos antes de realizar una nueva prueba.",
            headers={"Retry-After": str(retry_sec)},
        )

    safe_name = re.sub(r"[\x00-\x1f\x7f<>]", "", req.name).strip()[:120]
    safe_sector = req.sector.lower().strip() if re.fullmatch(r"[a-z0-9_]{1,32}", req.sector.lower().strip()) else "clinicas"

    try:
        html = fetch_remote_html(req.url)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception:
        html = f"<html><body><h1>{html_lib.escape(safe_name)}</h1><p>Servicios especializados en {html_lib.escape(safe_sector)}.</p></body></html>"

    # Run in isolated ephemeral orchestrator so anonymous public scans never pollute operator approval queues or DB
    base_orch = get_orchestrator_for_sector(safe_sector)
    ephemeral_orch = PipelineOrchestrator(config=base_orch.config, approval_store=ApprovalStore())
    lead = Prospect(tenant_id="public_preview", name=safe_name or "Empresa", url=req.url.strip())
    result = ephemeral_orch.process_prospect(lead, html)

    return {
        "company": result.prospect.name,
        "score": result.prospect.score,
        "qualified": result.scoring.is_qualified,
        "summary": result.prospect.research_summary,
        "proposal": result.prospect.draft_message,
    }


@router.get("/approval/pending", response_model=list[Prospect])
def get_pending(
    tenant_id: str = Query(..., description="ID del tenant a filtrar"),
    store: ApprovalStore = Depends(get_approval_store),
) -> list[Prospect]:
    """Retrieve pending approval prospects strictly isolated by tenant."""
    return store.get_pending(tenant_id=tenant_id)


class ProspectUpdateRequest(BaseModel):
    """Payload for updating operational contact details, internal notes, territory and outreach draft."""
    tenant_id: str
    contact_name: str | None = None
    contact_phone: str | None = None
    draft_message: str | None = None
    internal_notes: str | None = None
    city: str | None = None
    followup_day: int | None = None


class BatchAuditRequest(BaseModel):
    """Payload for ingesting and auditing a batch of target URLs."""
    tenant_id: str
    urls: list[str]
    sector: str = "clinicas"


class AutoDiscoverRequest(BaseModel):
    """Payload for autonomous scout to discover, audit and ingest companies in a territory."""
    tenant_id: str
    city: str = "Montería"
    sector: str = "clinicas"
    limit: int = 5


@router.post("/prospecting/auto-discover", response_model=dict[str, Any])
def run_autonomous_prospecting(
    req: AutoDiscoverRequest,
    orch: PipelineOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Execute autonomous scouting agent, discover local target companies, and process audit pipeline."""
    from RevOpsAI.src.agents.autonomous_scout import AutonomousProspectingAgent

    scout = AutonomousProspectingAgent()
    candidates = scout.discover_leads(sector=req.sector, city=req.city, limit=min(req.limit, 15))

    active_orch = get_orchestrator_for_sector(req.sector)
    processed = []
    errors = []

    factory = get_default_session_factory()
    with factory() as session:
        repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)

        for cand in candidates:
            # 1. Deduplicación inteligente: si la empresa o dominio ya existe en el tenant, reutilizar sin reprocesar redundante
            existing_lead = repo.get_prospect_by_url(cand.url)
            if existing_lead:
                processed.append({
                    "id": existing_lead.id,
                    "name": existing_lead.name,
                    "url": existing_lead.url,
                    "contact_phone": existing_lead.contact_phone,
                    "score": existing_lead.score,
                    "state": existing_lead.state.value,
                    "source": "existing_tenant_lead",
                })
                continue

            try:
                try:
                    html = fetch_remote_html(cand.url)
                except Exception:
                    html = f"<html><body><h1>{cand.name}</h1><p>Servicios especializados en {req.sector} para {req.city}.</p></body></html>"

                # Extracción automática de WhatsApp/Teléfono directo desde enlaces href si el candidato no lo traía
                detected_phone = cand.phone
                if not detected_phone:
                    wa_matches = re.findall(r'(?:wa\.me/|api\.whatsapp\.com/send\?(?:[^&]*&)?phone=)(\+?[0-9]{8,15})', html)
                    if wa_matches:
                        detected_phone = wa_matches[0]
                    else:
                        tel_matches = re.findall(r'href=[\'"]tel:(\+?[0-9]{7,15})[\'"]', html)
                        if tel_matches:
                            detected_phone = tel_matches[0]

                lead = Prospect(
                    tenant_id=req.tenant_id,
                    name=cand.name,
                    url=cand.url,
                    city=cand.city or req.city,
                    contact_phone=detected_phone,
                )
                result = active_orch.process_prospect(lead, html)

                repo.save_prospect(result.prospect)
                if result.prospect.state == ProspectState.PENDING_APPROVAL:
                    shared_store.add(result.prospect)

                repo.log_audit(
                    lead_id=result.prospect.id,
                    actor="autonomous_scout_bot",
                    action="AUTO_DISCOVER_AUDIT",
                    reason=f"Empresa descubierta autónomamente en {req.city}. Score: {result.prospect.score}/100",
                )
                processed.append({
                    "id": result.prospect.id,
                    "name": result.prospect.name,
                    "url": result.prospect.url,
                    "contact_phone": result.prospect.contact_phone,
                    "score": result.prospect.score,
                    "state": result.prospect.state.value,
                    "source": cand.source,
                })
            except Exception as err:
                errors.append({"name": cand.name, "url": cand.url, "error": str(err)})

    return {
        "tenant_id": req.tenant_id,
        "city": req.city,
        "sector": req.sector,
        "discovered_count": len(candidates),
        "audited_count": len(processed),
        "results": processed,
        "errors": errors,
    }


@router.patch("/prospects/{lead_id}", response_model=Prospect)
def update_prospect_details(
    lead_id: str,
    req: ProspectUpdateRequest,
    store: ApprovalStore = Depends(get_approval_store),
) -> Prospect:
    """Safely update prospect contact metadata (WhatsApp, name, copy) under tenant boundaries."""
    factory = get_default_session_factory()
    with factory() as session:
        repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)
        lead = repo.get_prospect(lead_id)
        if not lead:
            raise HTTPException(status_code=404, detail="Prospecto no encontrado para este tenant")

        if req.contact_name is not None:
            lead.contact_name = req.contact_name.strip()
        if req.contact_phone is not None:
            # Clean and sanitize phone number (digits and optional leading +)
            raw_phone = req.contact_phone.strip()
            lead.contact_phone = "".join(c for c in raw_phone if c.isdigit() or c == "+")
        if req.draft_message is not None:
            lead.draft_message = req.draft_message
        if req.internal_notes is not None:
            lead.internal_notes = req.internal_notes.strip()
        if req.city is not None:
            lead.city = req.city.strip()
        if req.followup_day is not None:
            lead.followup_day = max(1, int(req.followup_day))

        repo.save_prospect(lead)
        repo.log_audit(
            lead_id=lead.id,
            actor="human_operator",
            action="UPDATE_CONTACT_INFO",
            reason="Actualización de datos de contacto, notas o propuesta en drawer",
        )

        # Update in-memory approval store if tracked
        if lead.id in store._leads and store._leads[lead.id].tenant_id == req.tenant_id:
            store._leads[lead.id] = lead

        return lead


@router.post("/prospects/batch-audit", response_model=dict[str, Any])
def batch_audit_urls(
    req: BatchAuditRequest,
    orch: PipelineOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Audit up to 20 target URLs in batch for a specific business sector."""
    if not req.urls:
        raise HTTPException(status_code=400, detail="Debe proveer al menos una URL")
    if len(req.urls) > 20:
        raise HTTPException(status_code=400, detail="Máximo 20 URLs por lote de auditoría")

    active_orch = get_orchestrator_for_sector(req.sector) if (req.sector and orch is orchestrator) else orch
    processed = []
    errors = []

    factory = get_default_session_factory()
    with factory() as session:
        repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)

        for target_url in req.urls:
            clean_url = target_url.strip()
            if not clean_url:
                continue
            if not clean_url.startswith(("http://", "https://")):
                clean_url = f"https://{clean_url}"

            try:
                # Derive company name from domain
                domain_part = clean_url.split("//")[-1].split("/")[0].replace("www.", "")
                company_name = domain_part.split(".")[0].replace("-", " ").title()

                try:
                    html = fetch_remote_html(clean_url)
                except Exception:
                    html = f"<html><body><h1>{company_name}</h1><p>Portal corporativo para {req.sector}.</p></body></html>"

                lead = Prospect(tenant_id=req.tenant_id, name=company_name, url=clean_url)
                result = active_orch.process_prospect(lead, html)

                repo.save_prospect(result.prospect)
                if result.prospect.state == ProspectState.PENDING_APPROVAL:
                    shared_store.add(result.prospect)

                repo.log_audit(
                    lead_id=result.prospect.id,
                    actor="batch_pipeline",
                    action="BATCH_AUDIT_URL",
                    reason=f"Auditoría por lote completada. Score: {result.prospect.score}/100",
                )
                processed.append({
                    "id": result.prospect.id,
                    "name": result.prospect.name,
                    "url": result.prospect.url,
                    "score": result.prospect.score,
                    "state": result.prospect.state.value,
                })
            except Exception as err:
                errors.append({"url": clean_url, "error": str(err)})

    return {
        "tenant_id": req.tenant_id,
        "processed_count": len(processed),
        "error_count": len(errors),
        "results": processed,
        "errors": errors,
    }


@router.post("/approval/action", response_model=Prospect)
def handle_action(
    req: ApprovalActionRequest,
    store: ApprovalStore = Depends(get_approval_store),
) -> Prospect:
    """Approve, reject, or transition a prospect (HITL) enforcing tenant boundaries."""
    try:
        action_upper = req.action.upper()
        valid_actions = ("APPROVE", "REJECT", "MARK_INTERESTED", "MARK_SENT", "DISCARD")
        if action_upper not in valid_actions:
            raise HTTPException(status_code=400, detail=f"Acción inválida. Opciones: {', '.join(valid_actions)}")

        factory = get_default_session_factory()
        with factory() as session:
            repo = TenantScopedRepository(session=session, tenant_id=req.tenant_id)
            lead = repo.get_prospect(req.lead_id)

            if not lead:
                # Fallback to in-memory store if not yet in database
                in_mem = store._leads.get(req.lead_id)
                if in_mem and in_mem.tenant_id == req.tenant_id:
                    lead = in_mem
                else:
                    raise KeyError("Prospecto no encontrado para este tenant")

            if action_upper == "APPROVE":
                lead.transition_to(ProspectState.APPROVED)
            elif action_upper in ("REJECT", "DISCARD"):
                lead.transition_to(ProspectState.DISCARDED)
            elif action_upper == "MARK_INTERESTED":
                lead.transition_to(ProspectState.INTERESTED)
            elif action_upper == "MARK_SENT":
                lead.transition_to(ProspectState.SENT)

            repo.save_prospect(lead)
            repo.log_audit(lead_id=lead.id, actor="human_operator", action=action_upper, reason=req.reason)

            # Sync in-memory store
            if lead.id in store._leads and store._leads[lead.id].tenant_id == req.tenant_id:
                store._leads[lead.id] = lead

            return lead
    except KeyError:
        raise HTTPException(status_code=404, detail="Prospecto no encontrado para este tenant")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=f"Transición no permitida: {exc}")


_default_engine = None
_default_session_factory = None


def get_default_session_factory():
    """Retrieve or initialize the default database session factory."""
    global _default_engine, _default_session_factory
    if _default_session_factory is None:
        try:
            _default_engine = get_engine()
            init_db(_default_engine)
        except Exception:
            _default_engine = get_engine("sqlite:///RevOpsAI/data/revops.db")
            init_db(_default_engine)
        _default_session_factory = get_session_factory(_default_engine)
    return _default_session_factory


def get_repository(
    tenant_id: str = Query(..., description="ID del tenant a filtrar")
) -> Generator[TenantScopedRepository, None, None]:
    """Dependency provider yielding a tenant-scoped database repository."""
    factory = get_default_session_factory()
    with factory() as session:
        yield TenantScopedRepository(session=session, tenant_id=tenant_id)


# Showcase tenants can only be seeded on explicit user request via POST /api/v1/dashboard/seed
# Never auto-seed magically in production
_SHOWCASE_TENANTS: set[str] = set()


def _build_demo_prospects_for_tenant(tenant_id: str) -> list[Prospect]:
    """Create realistic multi-sector sample prospects for a showcase tenant."""
    prefix = tenant_id[:12]
    if "inmobiliaria" in tenant_id:
        return [
            Prospect(
                id=f"lead_{prefix}_pend_01",
                tenant_id=tenant_id,
                name="Constructora Capital & Proyectos Andinos",
                url="https://constructoracapital.co",
                score=89,
                research_summary="Proyectos sobre planos en Montería, Bogotá y la Costa Caribe. Sin agendamiento online a sala de ventas ni pre-calificación por WhatsApp.",
                draft_message="Estimada Dirección Comercial de Constructora Capital,\n\nObservamos su portafolio de proyectos sobre planos e inversión fiduciaria, pero notamos que los compradores interesados no cuentan con agendamiento directo a sala de ventas ni filtro inmediato por WhatsApp.\n\nEn constructoras con alto tráfico digital, automatizar la respuesta consultiva y el seguimiento en los días 3 y 7 eleva la asistencia a sala de ventas en un 35%.\n\n¿Les parece bien una breve llamada de 10 minutos este jueves para mostrarles el diagnóstico de su portal?\n\n---\nComunicación comercial B2B conforme a la Ley 1581 de 2012 (Habeas Data Colombia). Responda BAJA para excluir su contacto.",
                state=ProspectState.PENDING_APPROVAL,
            ),
            Prospect(
                id=f"lead_{prefix}_pend_02",
                tenant_id=tenant_id,
                name="Grupo Inmobiliario Parque Lleras & Sabana",
                url="https://inmobiliariasabana.co",
                score=82,
                research_summary="Comercialización de lotes campestres y suites de rentas cortas. Formulario estático sin respuesta inmediata.",
                draft_message="Hola equipo de Grupo Inmobiliario,\n\nRevisando sus proyectos de lotes campestres e inversión en rentas cortas, identificamos una brecha en la captura y seguimiento de inversionistas.\n\n¿Podemos compartirles en 10 minutos cómo nuestro motor RevOps AI califica y agenda inversionistas de forma autónoma?\n\n---\nComunicación comercial B2B conforme a la Ley 1581 de 2012. Responda BAJA para dejar de recibir mensajes.",
                state=ProspectState.PENDING_APPROVAL,
            ),
            Prospect(
                id=f"lead_{prefix}_sent_01",
                tenant_id=tenant_id,
                name="Desarrollos Urbanos El Poblado S.A.S.",
                url="https://desarrollospoblado.co",
                score=91,
                research_summary="Alto encaje comercial. Propuesta inicial despachada a Gerencia de Ventas; en cadencia día 3.",
                draft_message="Propuesta enviada para automatización de sala de ventas digital y seguimiento de leads inmobiliarios.",
                state=ProspectState.SENT,
            ),
            Prospect(
                id=f"lead_{prefix}_int_01",
                tenant_id=tenant_id,
                name="Inversiones & Fiducias del Oriente",
                url="https://fiduciasoriente.co",
                score=94,
                research_summary="Respuesta recibida del Director Comercial solicitando demostración en vivo para 3 proyectos activos.",
                draft_message="Demo técnica agendada para revisión de pipeline inmobiliario.",
                state=ProspectState.INTERESTED,
            ),
        ]
    if "abogados" in tenant_id:
        return [
            Prospect(
                id=f"lead_{prefix}_pend_01",
                tenant_id=tenant_id,
                name="Brigard & Asociados Derecho Corporativo",
                url="https://brigardcorporativo.co",
                score=87,
                research_summary="Especialistas en derecho societario, planeación tributaria y litigios. Sin agenda diagnóstica online ni filtro de admisión B2B.",
                draft_message="Estimados Socios de Brigard & Asociados,\n\nAnalizando su práctica en derecho corporativo y planeación tributaria, notamos que su portal web no cuenta con un flujo estructurado para agendar consultas diagnósticas ni pre-calificar casos empresariales.\n\nAyudamos a firmas legales en Colombia a sistematizar la admisión y seguimiento de clientes corporativos bajo estricto cumplimiento de la Ley 1581.\n\n¿Tienen 10 minutos esta semana para revisar el diagnóstico puntual de su firma?\n\n---\nComunicación informativa B2B conforme a la Ley 1581 de 2012. Responda BAJA para excluir su contacto.",
                state=ProspectState.PENDING_APPROVAL,
            ),
            Prospect(
                id=f"lead_{prefix}_sent_01",
                tenant_id=tenant_id,
                name="Firma Tributaria & Aduanera Andina",
                url="https://tributariaandina.co",
                score=85,
                research_summary="Propuesta despachada al socio director. Seguimiento #1 programado.",
                draft_message="Propuesta de automatización de admisión de consultas corporativas.",
                state=ProspectState.SENT,
            ),
            Prospect(
                id=f"lead_{prefix}_int_01",
                tenant_id=tenant_id,
                name="Consorcio Jurídico Propiedad Intelectual",
                url="https://consorciopi.co",
                score=93,
                research_summary="Socio principal solicitó reunión para automatizar seguimiento de registros de marca y litigios.",
                draft_message="Reunión confirmada con socios.",
                state=ProspectState.INTERESTED,
            ),
        ]
    return [
        Prospect(
            id=f"lead_{prefix}_pend_01",
            tenant_id=tenant_id,
            name="Clínica Odontológica & Implantes El Poblado",
            url="https://dentalelpoblado.co",
            score=90,
            research_summary="Especialistas en implantes dentales, diseño de sonrisa y rehabilitación oral. Sin cita online ni botón directo de WhatsApp.",
            draft_message="Estimado Director Médico de Clínica El Poblado,\n\nRevisando su sitio web vimos su enfoque en implantes dentales y diseño de sonrisa, pero notamos que los pacientes no cuentan con agendamiento online ni canal directo de valoración por WhatsApp.\n\nEn clínicas especializadas en Colombia, implementar calificación y seguimiento automatizado en los días 3 y 7 recupera entre 8 y 15 tratamientos de alto ticket al mes sin cambiar su software actual.\n\n¿Les hace sentido una llamada de 10 minutos este jueves para mostrarles el diagnóstico de su web?\n\n---\nComunicación comercial B2B conforme a la Ley 1581 de 2012 (Habeas Data Colombia). Responda BAJA para excluir su contacto.",
            state=ProspectState.PENDING_APPROVAL,
        ),
        Prospect(
            id=f"lead_{prefix}_pend_02",
            tenant_id=tenant_id,
            name="Instituto de Ortodoncia Invisible & Estética",
            url="https://ortodonciainvisible.co",
            score=83,
            research_summary="Formulario web estático con fuga de pacientes en presupuestos de alineadores transparentes y armonización facial.",
            draft_message="Hola equipo del Instituto de Ortodoncia,\n\nIdentificamos una oportunidad inmediata en su web para automatizar el seguimiento de pacientes que consultan por ortodoncia invisible y estética dental.\n\n¿Podemos mostrarles en 10 minutos cómo opera nuestro motor RevOps AI?\n\n---\nComunicación comercial B2B conforme a la Ley 1581 de 2012. Responda BAJA para no recibir más mensajes.",
            state=ProspectState.PENDING_APPROVAL,
        ),
        Prospect(
            id=f"lead_{prefix}_sent_01",
            tenant_id=tenant_id,
            name="Centro Médico & Cirugía Plástica Country",
            url="https://cirugiacountry.co",
            score=92,
            research_summary="Excelente encaje comercial (Turismo Médico y Cirugía). Mensaje inicial despachado; cadencia activa.",
            draft_message="Propuesta comercial enviada para automatización de valoración virtual y seguimiento de presupuestos quirúrgicos.",
            state=ProspectState.SENT,
        ),
        Prospect(
            id=f"lead_{prefix}_int_01",
            tenant_id=tenant_id,
            name="Policlínica Dental & Maxilofacial Laureles",
            url="https://policlinicalaureles.co",
            score=95,
            research_summary="Respuesta positiva recibida de Gerencia General solicitando demostración en vivo de RevOps AI.",
            draft_message="Reunión de demostración agendada para este jueves a las 11:00 AM.",
            state=ProspectState.INTERESTED,
        ),
        Prospect(
            id=f"lead_{prefix}_disc_01",
            tenant_id=tenant_id,
            name="Consultorio General Barrio San Blas",
            url="https://consultoriosanblas.local",
            score=42,
            research_summary="Puntuación insuficiente (42/100). Consulta básica sin tratamientos de alto ticket.",
            draft_message="",
            state=ProspectState.DISCARDED,
        ),
    ]


@router.post("/dashboard/seed", response_model=dict[str, Any])
def seed_tenant_demo_data(
    tenant_id: str = Query("tenant_clinicas_madrid", description="Tenant a poblar con datos de demostración"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Populate a tenant with realistic multi-sector prospects across all Kanban states."""
    samples = _build_demo_prospects_for_tenant(tenant_id)
    for p in samples:
        repo.save_prospect(p)
        if p.state == ProspectState.PENDING_APPROVAL:
            shared_store.add(p)
        repo.log_audit(
            lead_id=p.id,
            actor="system_seeder",
            action="SEED_PROSPECT",
            reason=f"Prospecto de demostración cargado ({p.state.value}, Score: {p.score}/100)",
        )
    return {
        "tenant_id": tenant_id,
        "seeded_count": len(samples),
        "stats": repo.get_stats(),
    }


@router.post("/dashboard/clear", response_model=dict[str, Any])
def clear_tenant_demo_data(
    tenant_id: str = Query(..., description="Tenant a limpiar"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Clear all demo and active prospects for this tenant (resets to empty state)."""
    # Remove from showcase auto-seed set so it stays empty until user requests seed
    _SHOWCASE_TENANTS.discard(tenant_id)
    deleted_prospects = repo.clear_all_prospects()
    purged_store = shared_store.clear_for_tenant(tenant_id)
    return {
        "tenant_id": tenant_id,
        "deleted_count": deleted_prospects,
        "purged_approval_count": purged_store,
        "status": "cleared",
        "stats": repo.get_stats(),
    }


@router.get("/dashboard/stats", response_model=dict[str, Any])
def get_dashboard_stats(
    tenant_id: str = Query(..., description="ID del tenant a filtrar"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Retrieve aggregated RevOps KPI statistics for the tenant."""
    stats = repo.get_stats()
    if stats.get("total_leads", 0) == 0 and tenant_id in _SHOWCASE_TENANTS:
        samples = _build_demo_prospects_for_tenant(tenant_id)
        for p in samples:
            repo.save_prospect(p)
            if p.state == ProspectState.PENDING_APPROVAL:
                shared_store.add(p)
        stats = repo.get_stats()
    return stats


@router.get("/dashboard/leads", response_model=list[dict[str, Any]])
def get_dashboard_leads(
    tenant_id: str = Query(..., description="ID del tenant a filtrar"),
    state: str | None = Query(None, description="Filtro opcional por estado de ciclo de vida"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    """Retrieve prospects strictly isolated by tenant, optionally filtered by state."""
    leads = repo.list_prospects(state=state)
    if not leads and state is None and tenant_id in _SHOWCASE_TENANTS:
        samples = _build_demo_prospects_for_tenant(tenant_id)
        for p in samples:
            repo.save_prospect(p)
            if p.state == ProspectState.PENDING_APPROVAL:
                shared_store.add(p)
        leads = repo.list_prospects(state=state)
    return [lead.model_dump() for lead in leads]


@router.get("/audit/logs", response_model=list[dict[str, Any]])
def get_audit_logs(
    tenant_id: str = Query(..., description="ID del tenant a filtrar"),
    lead_id: str | None = Query(None, description="Filtro opcional por ID de prospecto"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    """Retrieve historical audit trails strictly scoped to the tenant."""
    return repo.list_audit_logs(lead_id=lead_id)


@router.post("/cron/followups", response_model=dict[str, Any])
def process_cron_followups(
    tenant_id: str = Query(..., description="ID del tenant a evaluar"),
    days_elapsed: int = Query(3, description="Días transcurridos desde el último contacto"),
    cron_token: str | None = Query(None, description="Token secreto para ejecución de cron"),
    repo: TenantScopedRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Execute scheduled daily follow-up evaluation and bump generation across sent prospects."""
    expected_token = os.getenv("CRON_SECRET_TOKEN")
    if expected_token and (not cron_token or not secrets.compare_digest(cron_token, expected_token)):
        raise HTTPException(status_code=403, detail="Token de cron inválido o ausente")

    agent = FollowUpAgent()
    sent_leads = repo.list_prospects(state=ProspectState.SENT)

    results = []
    for lead in sent_leads:
        current_attempt = 1  # Base attempt
        res = agent.evaluate_and_generate(lead, days_since_last_contact=days_elapsed, current_attempt=current_attempt)
        if res.should_send:
            lead.draft_message = res.message
            repo.save_prospect(lead)
            repo.log_audit(
                lead_id=lead.id,
                actor="followup_agent",
                action="FOLLOWUP_DRAFTED",
                reason=f"Generado seguimiento #{res.attempt_number} tras {days_elapsed} días",
            )
        elif res.is_exhausted:
            repo.save_prospect(lead)
            repo.log_audit(
                lead_id=lead.id,
                actor="followup_agent",
                action="FOLLOWUP_EXHAUSTED",
                reason="Límite máximo de 2 intentos alcanzado. Prospecto descartado.",
            )

        results.append({
            "lead_id": lead.id,
            "name": lead.name,
            "should_send": res.should_send,
            "is_exhausted": res.is_exhausted,
            "reason": res.reason,
            "message_snippet": res.message[:60] if res.message else "",
        })

    return {
        "tenant_id": tenant_id,
        "processed_count": len(sent_leads),
        "results": results,
    }

