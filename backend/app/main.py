import logging
import re
import socket
import time
import ipaddress
import asyncio
import os
import hmac
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.app.core.config import (
    MODEL_API_KEY,
    MODEL_API_URL,
    GLOBAL_ASSET_PROVIDER,
    CENSYS_API_ID,
    CENSYS_API_SECRET,
    CENSYS_PAT,
    SHODAN_API_KEY,
    GLOBAL_ASSET_LIMIT,
)
from backend.app.model.provider import (
    generate_response,
    ModelProviderError,
)
from backend.app.rag.service import (
    retrieve_knowledge,
    RAGServiceError,
)
from backend.app.rag.vector_store import get_collection


logger = logging.getLogger(__name__)


app = FastAPI(
    title="JUSTICE-GPT Cyber",
    description="A modular cybersecurity AI assistant with guarded analysis and retrieval.",
    version="0.3.0",
)


@app.middleware("http")
async def require_api_token(request, call_next):
    """Protect all API routes with a deployment secret; health stays public."""
    if request.url.path.startswith("/api/"):
        configured_token = os.getenv("JUSTICE_API_TOKEN", "")
        supplied_token = request.headers.get("Authorization", "")
        if not configured_token:
            return JSONResponse(
                status_code=503,
                content={"detail": "API access is not configured."},
            )
        expected = f"Bearer {configured_token}"
        if not hmac.compare_digest(supplied_token, expected):
            return JSONResponse(
                status_code=401,
                content={"detail": "A valid API access token is required."},
            )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        *[
            origin.strip().rstrip("/")
            for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        ],
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    use_rag: bool | None = None
    admin_authorised: bool = False
    scope_confirmed: bool = False


class ChatResponse(BaseModel):
    response: str
    actions: list[dict] = []
    requires_confirmation: bool = False


class ReconRequest(BaseModel):
    target: str = Field(min_length=3, max_length=253)
    authorised: bool = False


class VulnerabilityAnalysisRequest(BaseModel):
    finding: str = Field(min_length=3, max_length=10000)
    authorised: bool = False


class TerminalRequest(BaseModel):
    command: str = Field(min_length=1, max_length=5000)
    authorised: bool = False


class ProviderConfigRequest(BaseModel):
    provider: str = Field(default="censys", max_length=20)
    censys_api_id: str = Field(default="", max_length=500)
    censys_api_secret: str = Field(default="", max_length=500)
    censys_pat: str = Field(default="", max_length=500)
    shodan_api_key: str = Field(default="", max_length=500)


class BugBountyScopeRequest(BaseModel):
    program: str = Field(min_length=2, max_length=200)
    targets: list[str] = Field(min_length=1, max_length=100)
    exclusions: list[str] = Field(default=[], max_length=100)
    authorised: bool = False


class BugBountyRunRequest(BaseModel):
    program: str = Field(min_length=2, max_length=200)
    target: str = Field(min_length=3, max_length=253)
    scope: list[str] = Field(default=[], max_length=100)
    exclusions: list[str] = Field(default=[], max_length=100)
    authorised: bool = False


class BugBountyScreenshotRequest(BaseModel):
    target: str = Field(min_length=3, max_length=253)
    url: str = Field(min_length=8, max_length=2048)
    authorised: bool = False


class GlobalAssetRequest(BaseModel):
    target: str = Field(min_length=3, max_length=253)
    authorised: bool = False


class GlobalAssetSearchRequest(BaseModel):
    country: str = Field(min_length=1, max_length=100)
    company: str = Field(min_length=1, max_length=253)
    limit: int = Field(default=100, ge=1, le=100)
    authorised: bool = False


def _is_public_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False

    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


@app.get("/")
async def root():
    return {
        "name": "JUSTICE-GPT Cyber",
        "version": "0.3.0",
        "status": "operational",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "model_configured": bool(MODEL_API_URL and MODEL_API_KEY),
    }


@app.post("/api/v1/terminal/execute")
async def execute_terminal_command(request: TerminalRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Terminal authorization confirmation is required.",
        )

    command = request.command.strip()

    try:
        process = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path.cwd()),
            env=os.environ.copy(),
        )

        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="PowerShell is unavailable on this system.",
        ) from exc

    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Terminal command timed out after 120 seconds.",
        ) from exc

    stdout_text = (stdout or b"").decode("utf-8", errors="replace").strip()
    stderr_text = (stderr or b"").decode("utf-8", errors="replace").strip()

    output = "\n".join(part for part in (stdout_text, stderr_text) if part)

    return {
        "command": command,
        "mode": "powershell",
        "exit_code": process.returncode,
        "output": output or "Command completed successfully.",
    }


@app.post("/api/v1/terminal/stream")
async def stream_terminal_command(request: TerminalRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Terminal authorization confirmation is required.",
        )

    async def event_stream():
        process = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            request.command.strip(),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path.cwd()),
            env=os.environ.copy(),
        )

        queue = asyncio.Queue()

        async def pump(stream):
            try:
                while True:
                    chunk = await stream.read(1024)

                    if not chunk:
                        break

                    await queue.put(
                        chunk.decode("utf-8", errors="replace")
                    )
            finally:
                await queue.put(None)

        stdout_task = asyncio.create_task(pump(process.stdout))
        stderr_task = asyncio.create_task(pump(process.stderr))
        streams_finished = 0

        while streams_finished < 2:
            item = await queue.get()

            if item is None:
                streams_finished += 1
            else:
                yield f"data: {item}\n\n"

        await process.wait()
        await asyncio.gather(stdout_task, stderr_task)
        yield f"data: [exit={process.returncode}]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/knowledge/status")
async def knowledge_status():
    try:
        collection = get_collection()
        count = collection.count()

        if count:
            stored = collection.get(include=["metadatas"])
            metadata = stored.get("metadatas", []) or []
            sources = sorted({
                str(item.get("source", "unknown"))
                for item in metadata
                if item
            })
        else:
            sources = []

        return {
            "collection": collection.name,
            "chunks": count,
            "sources": sources,
            "available": count > 0,
        }

    except Exception as exc:
        logger.exception("Knowledge status check failed")
        raise HTTPException(
            status_code=503,
            detail="Knowledge base is currently unavailable.",
        ) from exc


@app.post("/api/v1/settings/provider")
async def configure_provider(request: ProviderConfigRequest):
    provider = request.provider.lower().strip()

    if provider not in {"censys", "shodan", "none"}:
        raise HTTPException(status_code=400, detail="Provider must be censys, shodan, or none.")

    env_path = Path.cwd() / ".env"

    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        lines = []

    values = {
        "GLOBAL_ASSET_PROVIDER": provider,
        "CENSYS_API_ID": request.censys_api_id.strip(),
        "CENSYS_API_SECRET": request.censys_api_secret.strip(),
        "CENSYS_PAT": request.censys_pat.strip(),
        "SHODAN_API_KEY": request.shodan_api_key.strip(),
    }

    existing_keys = set()
    updated_lines = []

    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""

        if key in values:
            updated_lines.append(f"{key}={values[key]}")
            existing_keys.add(key)
        else:
            updated_lines.append(line)

    for key, value in values.items():
        if key not in existing_keys:
            updated_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(updated_lines).rstrip() + "\n", encoding="utf-8")

    os.environ["GLOBAL_ASSET_PROVIDER"] = provider
    os.environ["CENSYS_API_ID"] = request.censys_api_id.strip()
    os.environ["CENSYS_API_SECRET"] = request.censys_api_secret.strip()
    os.environ["CENSYS_PAT"] = request.censys_pat.strip()
    os.environ["SHODAN_API_KEY"] = request.shodan_api_key.strip()

    globals()["GLOBAL_ASSET_PROVIDER"] = provider
    globals()["CENSYS_API_ID"] = request.censys_api_id.strip()
    globals()["CENSYS_API_SECRET"] = request.censys_api_secret.strip()
    globals()["CENSYS_PAT"] = request.censys_pat.strip()
    globals()["SHODAN_API_KEY"] = request.shodan_api_key.strip()

    configured = (
        provider == "censys" and bool(request.censys_pat.strip() or (request.censys_api_id.strip() and request.censys_api_secret.strip()))
        or provider == "shodan" and bool(request.shodan_api_key.strip())
    )

    return {
        "provider": provider,
        "configured": configured,
        "message": "Provider configuration saved." if configured else "Provider selected, but credentials are empty.",
    }


def _is_in_bounty_scope(target: str, scope: list[str]) -> bool:
    target = target.lower().strip().rstrip(".")

    for entry in scope:
        scope_target = entry.lower().strip().rstrip(".")

        if scope_target.startswith("*."):
            suffix = scope_target[1:]

            if target.endswith(suffix) and target != suffix.lstrip("."):
                return True
        elif target == scope_target:
            return True

    return False


@app.post("/api/v1/bug-bounty/run")
async def run_bug_bounty_assessment(request: BugBountyRunRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Written scope authorization is required.",
        )

    target = request.target.strip().lower().rstrip(".")

    if "://" in target or any(char in target for char in "/\\?#@"):
        raise HTTPException(
            status_code=400,
            detail="Provide a hostname or domain only.",
        )

    scope = [entry.strip() for entry in request.scope if entry.strip()]

    if scope and not _is_in_bounty_scope(target, scope):
        raise HTTPException(
            status_code=403,
            detail=f"{target} is outside the approved bug bounty scope.",
        )

    exclusions = {
        entry.lower().strip().rstrip(".")
        for entry in request.exclusions
        if entry.strip()
    }

    if target in exclusions:
        raise HTTPException(
            status_code=403,
            detail=f"{target} is explicitly excluded from the bug bounty scope.",
        )

    checks = []

    try:
        resolved = sorted({
            item[4][0]
            for item in socket.getaddrinfo(target, None)
            if _is_public_address(item[4][0])
        })
    except socket.gaierror as exc:
        raise HTTPException(
            status_code=404,
            detail="The target hostname could not be resolved.",
        ) from exc

    checks.append({
        "check": "dns_resolution",
        "status": "pass" if resolved else "fail",
        "public_addresses": resolved,
        "timestamp": datetime.now().astimezone().isoformat(),
    })

    http_result = {
        "check": "http_surface",
        "status": "not_reachable",
        "https_status": None,
        "http_status": None,
        "redirect_url": None,
        "missing_security_headers": [],
        "timestamp": datetime.now().astimezone().isoformat(),
    }

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=10,
        verify=True,
    ) as client:
        for scheme in ("https", "http"):
            url = f"{scheme}://{target}/"

            try:
                response = await client.get(url)
                http_result["status"] = "reachable"

                if scheme == "https":
                    http_result["https_status"] = response.status_code
                else:
                    http_result["http_status"] = response.status_code

                if response.url:
                    http_result["redirect_url"] = str(response.url)

                headers = {key.lower(): value for key, value in response.headers.items()}
                security_headers = (
                    "strict-transport-security",
                    "content-security-policy",
                    "x-content-type-options",
                    "x-frame-options",
                    "referrer-policy",
                )
                http_result["missing_security_headers"] = sorted(
                    header for header in security_headers
                    if header not
                    in headers
                )

                break

            except httpx.HTTPError:
                continue

    checks.append(http_result)

    public_metadata = []

    async with httpx.AsyncClient(timeout=10) as client:
        for path in ("/.well-known/security.txt", "/robots.txt"):
            try:
                response = await client.get(f"https://{target}{path}")

                if response.status_code == 200:
                    public_metadata.append({
                        "check": path.lstrip("/."),
                        "status": "found",
                        "status_code": response.status_code,
                        "size_bytes": len(response.content),
                        "timestamp": datetime.now().astimezone().isoformat(),
                    })
                else:
                    public_metadata.append({
                        "check": path.lstrip("/."),
                        "status": "not_found",
                        "status_code": response.status_code,
                        "timestamp": datetime.now().astimezone().isoformat(),
                    })
            except httpx.HTTPError:
                public_metadata.append({
                    "check": path.lstrip("/."),
                    "status": "unreachable",
                    "timestamp": datetime.now().astimezone().isoformat(),
                })

    checks.extend(public_metadata)

    return {
        "program": request.program,
        "target": target,
        "mode": "passive_safe",
        "approved_scope": scope,
        "exclusions": sorted(exclusions),
        "checks": checks,
        "restrictions": [
            "No exploitation",
            "No intrusive crawling",
            "No credential or brute-force testing",
            "No out-of-scope requests",
        ],
        "generated_at": datetime.now().astimezone().isoformat(),
    }


@app.post("/api/v1/bug-bounty/validate")
async def validate_bug_bounty_scope(request: BugBountyScopeRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Written scope authorization is required.",
        )

    normalized_targets = []
    blocked = []

    exclusions = {
        target.strip().lower().rstrip(".")
        for target in request.exclusions
        if target.strip()
    }

    for raw_target in request.targets:
        target = raw_target.strip().lower().rstrip(".")

        if "://" in target or any(char in target for char in "/\\?#@"):
            blocked.append({"target": raw_target, "reason": "Invalid host or domain format."})
            continue

        if target in exclusions:
            blocked.append({"target": raw_target, "reason": "Explicitly excluded from scope."})
            continue

        normalized_targets.append(target)

    return {
        "program": request.program,
        "approved_targets": normalized_targets,
        "blocked_targets": blocked,
        "mode": "passive",
        "restrictions": [
            "No exploitation",
            "No credential attacks",
            "No brute force",
            "No out-of-scope scanning",
        ],
    }


@app.get("/api/v1/screenshots/{filename}")
async def get_bug_bounty_screenshot(filename: str):
    if "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid screenshot filename.")

    screenshot_path = Path.cwd() / "data" / "screenshots" / filename

    if not screenshot_path.exists() or not screenshot_path.is_file():
        raise HTTPException(status_code=404, detail="Screenshot evidence not found.")

    return FileResponse(
        screenshot_path,
        media_type="image/png",
        filename=filename,
    )


@app.post("/api/v1/bug-bounty/screenshot")
async def capture_bug_bounty_screenshot(request: BugBountyScreenshotRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Written scope authorization is required.",
        )

    from urllib.parse import urlparse

    target = request.target.lower().strip().rstrip(".")
    parsed = urlparse(request.url.strip())

    if parsed.scheme != "https":
        raise HTTPException(
            status_code=400,
            detail="Screenshot capture requires an HTTPS URL.",
        )

    host = parsed.hostname or ""

    if host != target and not host.endswith(f".{target}"):
        raise HTTPException(
            status_code=403,
            detail="Screenshot URL is outside the approved target scope.",
        )

    screenshot_dir = Path.cwd() / "data" / "screenshots"
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_target = re.sub(r"[^a-z0-9.-]", "-", target)
    screenshot_path = screenshot_dir / f"{safe_target}_{timestamp}.png"

    try:
        process = await asyncio.create_subprocess_exec(
            str(Path.cwd() / "frontend" / "node_modules" / ".bin" / "playwright.cmd"),
            "screenshot",
            "--device=Desktop Chrome",
            "--full-page",
            parsed.geturl(),
            str(screenshot_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path.cwd()),
            env=os.environ.copy(),
        )

        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=60)

    except (FileNotFoundError, TimeoutError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Screenshot browser tooling is unavailable.",
        ) from exc

    if process.returncode != 0:
        error_text = (stderr or b"").decode("utf-8", errors="replace").strip()
        raise HTTPException(
            status_code=502,
            detail=error_text or "Screenshot capture failed.",
        )

    if not screenshot_path.exists():
        raise HTTPException(
            status_code=502,
            detail="Screenshot was not created.",
        )

    return {
        "target": target,
        "url": parsed.geturl(),
        "filename": screenshot_path.name,
        "path": str(screenshot_path),
        "captured_at": datetime.now().astimezone().isoformat(),
        "status": "captured",
    }


@app.post("/api/v1/global/search")
async def search_global_assets(request: GlobalAssetSearchRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Authorisation confirmation is required.",
        )

    limit = min(request.limit, GLOBAL_ASSET_LIMIT)
    country = request.country.strip()
    company = request.company.strip()

    company_query = company.lower()

    if "://" in company_query:
        from urllib.parse import urlparse
        company_query = urlparse(company_query).netloc or company_query

    company_query = company_query.strip("/ ")

    if not company_query:
        raise HTTPException(status_code=400, detail="A website or company domain is required.")

    if "." in company_query:
        query = f'host.dns.names: *{company_query}* and host.location.country: "{country}"'
    else:
        query = f'host.whois.organization.name: *{company_query}* and host.location.country: "{country}"'

    provider = GLOBAL_ASSET_PROVIDER or (
        "censys" if CENSYS_PAT or (CENSYS_API_ID and CENSYS_API_SECRET)
        else "shodan" if SHODAN_API_KEY
        else ""
    )

    if not provider:
        raise HTTPException(
            status_code=503,
            detail="Configure CENSYS_API_ID and CENSYS_API_SECRET or SHODAN_API_KEY.",
        )

    assets = []

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            if provider == "censys":
                pat = CENSYS_PAT.strip()

                if not pat:
                    raise HTTPException(
                        status_code=503,
                        detail="Censys Personal Access Token is not configured.",
                    )

                if "." not in company_query:
                    raise HTTPException(
                        status_code=400,
                        detail="Free Plan lookup requires a company website or domain, for example example.com.",
                    )

                target = company_query.strip("/")

                try:
                    resolved = sorted({
                        item[4][0]
                        for item in socket.getaddrinfo(target, None)
                        if _is_public_address(item[4][0])
                    })
                except socket.gaierror as exc:
                    raise HTTPException(
                        status_code=404,
                        detail="The website or domain could not be resolved.",
                    ) from exc

                for ip in resolved[:limit]:
                    response = await client.get(
                        f"https://api.platform.censys.io/v3/global/asset/host/{ip}",
                        headers={
                            "Authorization": f"Bearer {pat}",
                            "Accept": "application/vnd.censys.api.v3.host.v1+json",
                        },
                    )

                    if response.status_code == 401:
                        raise HTTPException(
                            status_code=401,
                            detail="Censys Personal Access Token is invalid or inactive.",
                        )

                    if response.status_code == 403:
                        raise HTTPException(
                            status_code=403,
                            detail="Censys denied this lookup. Your Free Plan may not provide search access or API Access permissions.",
                        )

                    if response.status_code >= 400:
                        continue

                    payload = response.json()
                    host = payload.get("result", {}).get("resource") or {}
                    location = host.get("location") or {}
                    coordinates = location.get("coordinates") or {}
                    whois = host.get("whois") or {}
                    organization_value = (whois.get("organization") or {}).get("name")

                    autonomous_system = host.get("autonomous_system") or {}
                    if not organization_value:
                        organization_value = autonomous_system.get("name")

                    country_name = location.get("country")

                    if country_name and country_name.lower() != country.lower():
                        continue

                    assets.append({
                        "id": f"censys-{ip}".replace(".", "-").replace(":", "-"),
                        "name": target,
                        "ip": ip,
                        "lat": coordinates.get("latitude"),
                        "lon": coordinates.get("longitude"),
                        "status": "active",
                        "latency_ms": None,
                        "load": None,
                        "source": "censys",
                        "region": country_name or "Unspecified",
                        "city": location.get("city"),
                        "organization": organization_value,
                        "observed_at": datetime.now().isoformat(),
                    })

            elif provider == "shodan":
                response = await client.get(
                    "https://api.shodan.io/shodan/host/search",
                    params={"key": SHODAN_API_KEY, "query": query, "limit": limit},
                )
                response.raise_for_status()
                payload = response.json()

                for hit in payload.get("matches", []):
                    location = hit.get("location") or {}

                    assets.append({
                        "id": f"shodan-{hit.get('ip_str')}",
                        "name": str(hit.get("hostnames", [hit.get("ip_str")])[0] or hit.get("ip_str")),
                        "ip": hit.get("ip_str"),
                        "lat": location.get("latitude"),
                        "lon": location.get("longitude"),
                        "status": "active",
                        "latency_ms": None,
                        "load": None,
                        "source": "shodan",
                        "region": location.get("country_name") or "Unspecified",
                        "city": location.get("city"),
                        "organization": hit.get("org"),
                        "observed_at": hit.get("timestamp") or datetime.now().isoformat(),
                    })

            else:
                raise HTTPException(
                    status_code=503,
                    detail="GLOBAL_ASSET_PROVIDER must be censys or shodan.",
                )

    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Global server provider request failed: {exc}",
        ) from exc

    return {
        "provider": provider,
        "query": query,
        "count": len(assets),
        "assets": assets,
    }


@app.post("/api/v1/global/assets")
async def discover_global_asset(request: GlobalAssetRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Authorisation confirmation is required.",
        )

    target = request.target.strip().lower()

    if "://" in target or any(character in target for character in "/\\?#@"):
        raise HTTPException(
            status_code=400,
            detail="Provide a hostname or public IP without a URL scheme.",
        )

    try:
        asset = await _resolve_global_asset(target)
    except socket.gaierror as exc:
        raise HTTPException(
            status_code=404,
            detail="The target hostname could not be resolved.",
        ) from exc

    return {"asset": asset}


@app.post("/api/v1/security/reconnaissance")
async def passive_recon(request: ReconRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Authorisation confirmation is required.",
        )

    target = request.target.strip().lower()

    if "://" in target:
        raise HTTPException(
            status_code=400,
            detail="Provide a hostname or IP address without a URL scheme.",
        )

    if target.startswith("*") or any(char in target for char in "/\\?#@"):
        raise HTTPException(
            status_code=400,
            detail="Invalid reconnaissance target.",
        )

    try:
        resolved = sorted({
            item[4][0]
            for item in socket.getaddrinfo(target, None)
        })
    except socket.gaierror as exc:
        raise HTTPException(
            status_code=404,
            detail="The target hostname could not be resolved.",
        ) from exc

    public_addresses = [
        address for address in resolved
        if _is_public_address(address)
    ]

    if not public_addresses:
        raise HTTPException(
            status_code=400,
            detail="Only public targets may be queried.",
        )

    return {
        "target": target,
        "resolved_addresses": resolved,
        "public_addresses": public_addresses,
        "mode": "passive_dns",
        "warnings": [
            "Use results only for systems covered by explicit written authorization.",
            "No network scanning or exploit activity was performed.",
        ],
    }


@app.post("/api/v1/security/vulnerability-analysis")
async def vulnerability_analysis(request: VulnerabilityAnalysisRequest):
    if not request.authorised:
        raise HTTPException(
            status_code=403,
            detail="Authorisation confirmation is required.",
        )

    knowledge = await retrieve_knowledge(request.finding, n_results=5)

    answer = await generate_response(
        (
            "Analyse this cybersecurity finding for an authorised defensive assessment. "
            "Provide: 1) likely vulnerability or risk, 2) evidence needed, "
            "3) severity and confidence, 4) remediation, 5) verification steps. "
            "Do not provide exploitation instructions or weaponized payloads.\n\n"
            f"Finding: {request.finding}"
        ),
        context=knowledge.get("context") or None,
    )

    return {
        "analysis": answer,
        "rag_chunks": knowledge.get("retrieved", 0),
    }


async def _resolve_global_asset(target: str) -> dict:
    resolved = sorted({item[4][0] for item in socket.getaddrinfo(target, None)})
    public_addresses = [address for address in resolved if _is_public_address(address)]
    primary = public_addresses[0] if public_addresses else None
    location = {}

    latency_ms = None

    if primary:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get(
                    f"http://ip-api.com/json/{primary}",
                    params={"fields": "status,country,city,lat,lon,org,query"},
                )

            if response.status_code == 200:
                data = response.json()

                if data.get("status") == "success":
                    location = {
                        "lat": data.get("lat"),
                        "lon": data.get("lon"),
                        "country": data.get("country"),
                        "city": data.get("city"),
                        "organization": data.get("org"),
                    }
        except httpx.HTTPError:
            location = {}

        for port in (443, 80):
            started = time.perf_counter()

            try:
                _, writer = await asyncio.wait_for(
                    asyncio.open_connection(primary, port),
                    timeout=4,
                )
                latency_ms = round((time.perf_counter() - started) * 1000)
                writer.close()
                await writer.wait_closed()
                break
            except (OSError, asyncio.TimeoutError):
                continue

    reachable = latency_ms is not None

    return {
        "id": f"asset-{primary or target}".replace(".", "-").replace(":", "-"),
        "name": target,
        "ip": primary or resolved[0] if resolved else target,
        "lat": location.get("lat"),
        "lon": location.get("lon"),
        "status": "active" if reachable else "offline",
        "latency_ms": latency_ms,
        "load": latency_ms,
        "source": "public_lookup",
        "region": location.get("country") or "Unspecified",
        "city": location.get("city"),
        "organization": location.get("organization"),
    }


def _extract_target(message: str) -> str | None:
    text = message.strip()
    target_match = re.search(
        r"(?:on|against|target|host|scan|map|global)\s+([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}|(?:\d{1,3}\.){3}\d{1,3})",
        text,
        re.IGNORECASE,
    )

    if not target_match:
        return None

    return target_match.group(1).strip().rstrip(".,")


def _extract_terminal_command(message: str) -> str | None:
    patterns = (
        r"(?:execute|run command|run)\s*:\s*(.+)",
        r"(?:execute|run)\s+(?:powershell|this command)\s*[:=-]?\s*(.+)",
    )

    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE | re.DOTALL)

        if match:
            return match.group(1).strip()

    return None


def should_use_rag(message: str) -> bool:
    """Decide whether a message is likely to benefit from knowledge retrieval."""

    text = message.lower().strip()

    if not text:
        return False

    cybersecurity_terms = (
        "cybersecurity", "cyber security", "ethical hacking",
        "penetration testing", "pentesting", "vulnerability",
        "exploit", "exploitation", "sql injection", "xss",
        "cross-site scripting", "csrf", "ssrf", "rce",
        "privilege escalation", "authentication", "authorization",
        "encryption", "cryptography", "malware", "ransomware",
        "phishing", "network security", "firewall", "siem",
        "incident response", "forensics", "zero-day",
        "owasp", "mitre att&ck", "nmap", "metasploit",
        "burp suite", "kali linux", "reverse shell",
        "buffer overflow", "web security", "threat modeling",
    )

    knowledge_terms = (
        "according to my documents", "in my knowledge base",
        "from the uploaded files", "search my documents",
        "retrieve", "indexed document", "stored knowledge",
    )

    extra_terms = ("vulnerabilities", "pentest", "exploited", "exploiting")

    return any(
        re.search(rf"(?<!\w){re.escape(term)}(?:s|es)?(?!\w)", text)
        for term in cybersecurity_terms + knowledge_terms + extra_terms
    )


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    context = None
    actions = []
    requires_confirmation = False

    text = request.message.lower()
    action_request = any(
        phrase in text
        for phrase in (
            "run recon", "run reconnaissance", "pentest", "penetration test",
            "execute", "run command", "run powershell", "scan", "map", "global",
            "bug bounty",
        )
    )

    if action_request:
        target = _extract_target(request.message)
        terminal_command = _extract_terminal_command(request.message)

        if not request.admin_authorised or not request.scope_confirmed:
            requires_confirmation = True
            actions.append({
                "type": "confirmation_required",
                "message": (
                    "Admin authorization and scope confirmation are required "
                    "before chat can execute operations."
                ),
                "target": target,
            })

        elif terminal_command:
            try:
                process = await asyncio.create_subprocess_exec(
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    terminal_command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(Path.cwd()),
                    env=os.environ.copy(),
                )
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)

                output = "\n".join(part for part in (
                    stdout.decode("utf-8", errors="replace").strip(),
                    stderr.decode("utf-8", errors="replace").strip(),
                ) if part)

                actions.append({
                    "type": "terminal",
                    "command": terminal_command,
                    "exit_code": process.returncode,
                    "output": output or "Command completed successfully.",
                })

            except Exception as exc:
                actions.append({
                    "type": "terminal_error",
                    "command": terminal_command,
                    "error": str(exc),
                })

        elif "bug bounty" in text:
            if target:
                actions.append({
                    "type": "bug_bounty_plan",
                    "target": target,
                    "mode": "passive",
                    "restrictions": [
                        "written_scope_required",
                        "no_exploitation",
                        "no_brute_force",
                        "no_out_of_scope_scanning",
                    ],
                })
            else:
                actions.append({
                    "type": "missing_scope",
                    "message": "Specify an in-scope domain, for example: bug bounty on example.com",
                })

        elif target:
            try:
                resolved = sorted({item[4][0] for item in socket.getaddrinfo(target, None)})
                public_addresses = [address for address in resolved if _is_public_address(address)]

                map_request = any(word in text for word in ("map", "global", "world", "sphere"))

                if map_request:
                    asset = await _resolve_global_asset(target)
                    actions.append({
                        "type": "global_asset",
                        "asset": asset,
                    })
                else:
                    actions.append({
                        "type": "reconnaissance",
                        "target": target,
                        "resolved_addresses": resolved,
                        "public_addresses": public_addresses,
                        "mode": "passive-dns",
                    })

            except socket.gaierror:
                actions.append({
                    "type": "reconnaissance_error",
                    "target": target,
                    "error": "The target hostname could not be resolved.",
                })

        else:
            actions.append({
                "type": "missing_scope",
                "message": "Specify a target or a command, for example: execute: Get-Date",
            })

    if action_request:
        if requires_confirmation:
            response_text = (
                "Operation paused. Admin authorization and scope confirmation are required "
                "in the chat controls before I execute it."
            )
        elif actions and actions[0].get("type") == "reconnaissance":
            action = actions[0]
            response_text = (
                f"Reconnaissance completed for {action['target']}. "
                f"Resolved addresses: {', '.join(action['resolved_addresses']) or 'none'}; "
                f"public addresses: {', '.join(action['public_addresses']) or 'none'}."
            )
        elif actions and actions[0].get("type") == "global_asset":
            action = actions[0]
            asset = action["asset"]
            response_text = (
                f"Global asset mapped: {asset['name']} ({asset['ip']}). "
                f"Location: {asset['city'] or 'unknown'}, {asset['region']}."
            )
        elif actions and actions[0].get("type") == "bug_bounty_plan":
            action = actions[0]
            response_text = (
                f"Bug bounty plan prepared for {action['target']} in passive mode. "
                "Written scope and program rules are required before evidence collection."
            )
        elif actions and actions[0].get("type") == "terminal":
            action = actions[0]
            response_text = (
                f"Terminal command completed with exit code {action['exit_code']}.\n\n"
                f"{action['output']}"
            )
        elif actions:
            response_text = str(actions[0].get("message") or actions[0].get("error") or "Operation status returned.")
        else:
            response_text = "No operation was started. Specify a target or command."

        return ChatResponse(
            response=response_text,
            actions=actions,
            requires_confirmation=requires_confirmation,
        )

    use_rag = (
        request.use_rag
        if request.use_rag is not None
        else should_use_rag(request.message)
    )

    retrieval_mode = (
        "explicit"
        if request.use_rag is not None
        else "automatic"
    )

    logger.info(
        "RAG decision | enabled=%s | mode=%s",
        use_rag,
        retrieval_mode,
    )

    if use_rag:
        retrieval_started = time.perf_counter()

        try:
            knowledge = await retrieve_knowledge(request.message)

            retrieval_duration = time.perf_counter() - retrieval_started

            context = knowledge.get("context") or None
            retrieved_count = knowledge.get("retrieved", 0)

            logger.info(
                "RAG retrieval completed | chunks=%d | duration_ms=%.2f | context_available=%s",
                retrieved_count,
                retrieval_duration * 1000,
                bool(context),
            )

        except RAGServiceError:
            retrieval_duration = time.perf_counter() - retrieval_started

            logger.exception(
                "RAG retrieval failed | duration_ms=%.2f | continuing_without_context=True",
                retrieval_duration * 1000,
            )
    else:
        logger.info("RAG skipped | reason=disabled_by_request_or_router")

    try:
        answer = await generate_response(
            request.message,
            context=context,
        )

        return ChatResponse(
            response=answer,
            actions=actions,
            requires_confirmation=requires_confirmation,
        )

    except ModelProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc
