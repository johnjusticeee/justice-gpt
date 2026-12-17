import logging
import re
import socket
import time
import ipaddress
import asyncio
import os
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.app.core.config import (
    MODEL_API_KEY,
    MODEL_API_URL,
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


async def get_supabase_user(access_token: str) -> dict:
    """Validate a Supabase access token against the configured Auth project."""
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    anon_key = os.getenv("SUPABASE_ANON_KEY", "")
    if not supabase_url or not anon_key:
        raise HTTPException(
            status_code=503,
            detail="Supabase authentication is not configured on the backend.",
        )

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{supabase_url}/auth/v1/user",
                headers={
                    "apikey": anon_key,
                    "Authorization": f"Bearer {access_token}",
                },
            )
    except httpx.HTTPError as exc:
        logger.warning("Supabase authentication service is unavailable: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="The authentication service is temporarily unavailable.",
        ) from exc

    if response.status_code != 200:
        raise HTTPException(
            status_code=401,
            detail="Your sign-in session is invalid or expired. Sign in again.",
        )

    try:
        user = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="The authentication service returned an invalid response.",
        ) from exc

    if not isinstance(user, dict) or not user.get("id"):
        raise HTTPException(
            status_code=503,
            detail="The authentication service returned an invalid user.",
        )

    return user


@app.middleware("http")
async def require_supabase_access(request: Request, call_next):
    """Require a Supabase session and an explicitly approved user for API routes."""
    if request.url.path.startswith("/api/"):
        allowed_user_ids = {
            user_id.strip().lower()
            for user_id in os.getenv("SUPABASE_ALLOWED_USER_IDS", "").split(",")
            if user_id.strip()
        }
        if (
            not os.getenv("SUPABASE_URL", "").strip()
            or not os.getenv("SUPABASE_ANON_KEY", "").strip()
            or not allowed_user_ids
        ):
            return JSONResponse(
                status_code=503,
                content={"detail": "Supabase authentication and approved user IDs must be configured."},
            )

        authorization = request.headers.get("Authorization", "")
        scheme, _, access_token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not access_token.strip():
            return JSONResponse(
                status_code=401,
                content={"detail": "Sign in to access the workspace."},
            )

        try:
            user = await get_supabase_user(access_token.strip())
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )

        if str(user["id"]).lower() not in allowed_user_ids:
            return JSONResponse(
                status_code=403,
                content={"detail": "Your account is not approved to use this workspace yet."},
            )

        request.state.authenticated_user = user

    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://johnjusticeee.github.io",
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


@app.get("/api/v1/auth/session")
async def auth_session(request: Request):
    user = request.state.authenticated_user
    return {
        "id": user["id"],
        "email": user.get("email"),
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
        "captured_at": datetime.now().astimezone().isoformat(),
        "status": "captured",
    }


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


def _extract_target(message: str) -> str | None:
    text = message.strip()
    target_match = re.search(
        r"(?:on|against|target|host|scan)\s+([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}|(?:\d{1,3}\.){3}\d{1,3})",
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
            "execute", "run command", "run powershell", "scan",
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
