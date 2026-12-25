"""Full-stack integration test against real web(Nginx+SPA) + api(Java) + ai(FastAPI) + MySQL + Redis + Mailpit.

Verifies every non-Cloudflare deployment & integration AC in docs/05-delivery/deployment-requirements.md
and docs/frontend-web/ac-opus.md ("待联调"):
  1. SPA HTML, external theme-init.js, hashed /static/* immutable cache, /persona/* cache, CSP & security headers
  2. Case-insensitive 404 blocking of /internal, /actuator, /swagger-ui*, /v3/api-docs*, /doc.html, /mockServiceWorker.js
  3. Public catalog queries + ETag / 304 Not Modified conditional GET AND caller X-Request-Id private no-store check
  4. Real Mailpit 6-digit email verification code -> register -> login -> refresh Origin check & 15s REFRESH_RETRY
     -> logout immediate Access Token invalidation -> Redis outage MySQL fallback (valid=200 AND revoked=401 SESSION_REVOKED)
     -> multi-session password reset revocation -> two active sessions retained for restore-drill replay verification
  5. Incremental unbuffered SSE streaming through Nginx (status arrives before AI delay finishes),
     real mid-stream disconnect handling, 413 exact envelope/biz_code/timestamp/X-Request-Id/CORS (Java 33 KiB + Nginx 45 KiB),
     idempotency replay & 409 conflict, empty candidate SSE result/emptyReason/0-quota
  6. Nginx full stdout+stderr log redaction (zero secrets, passwords, OTP codes, bearer tokens, canary body, or raw IP fields)
"""

import datetime
import http.client
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = os.environ["LLM_FULLSTACK_PROJECT"]
COMPOSE = ["docker", "compose", "-p", PROJECT, "-f", "compose.yaml", "-f", "compose.fullstack.local.yaml"]
WEB_PORT = int(os.environ.get("LLM_FULLSTACK_WEB_PORT", "18088"))
MAILPIT_PORT = int(os.environ.get("LLM_FULLSTACK_MAILPIT_PORT", "18026"))
ORIGIN = f"http://127.0.0.1:{WEB_PORT}"


def check(cond, msg):
    if not cond:
        raise RuntimeError(f"FAIL: {msg}")


def compose(*args):
    return subprocess.run(
        [*COMPOSE, *args],
        cwd=ROOT,
        text=True,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
    ).stdout


def http_req(port, method, path, body=None, headers=None, raw_bytes=None):
    hdrs = dict(headers or {})
    payload = raw_bytes
    if body is not None:
        hdrs.setdefault("Content-Type", "application/json")
        payload = json.dumps(body).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=45)
    try:
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        set_cookies = resp.headers.get_all("Set-Cookie") or []
        return resp.status, resp_headers, set_cookies, raw
    finally:
        conn.close()


def http_stream_sse(port, path, body, headers, disconnect_after_first=False, raw_bytes=None):
    """Read SSE incrementally via HTTPResponse.readline() (proper chunked decoding), framed by blank lines,
    stopping immediately on terminal 'done' event rather than waiting for EOF."""
    hdrs = dict(headers or {})
    hdrs.setdefault("Content-Type", "application/json")
    payload = raw_bytes if raw_bytes is not None else json.dumps(body).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=45)
    t0 = time.monotonic()
    first_status_elapsed = None
    terminal_elapsed = None
    events = []

    def dispatch_event(ev_name, data_lines):
        nonlocal first_status_elapsed, terminal_elapsed
        if not data_lines:
            return False
        parsed = json.loads("\n".join(data_lines))
        now_elapsed = time.monotonic() - t0
        if ev_name == "status" and first_status_elapsed is None:
            first_status_elapsed = now_elapsed
        events.append((ev_name, parsed))
        if disconnect_after_first:
            terminal_elapsed = now_elapsed
            return True
        if ev_name == "done":
            terminal_elapsed = now_elapsed
            return True
        return False

    try:
        conn.request("POST", path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        if resp.status != 200:
            raw = resp.read()
            return resp.status, resp_headers, [], first_status_elapsed, time.monotonic() - t0, raw
        event_name = None
        data_lines = []
        while True:
            raw_line = resp.readline()
            if not raw_line:
                dispatch_event(event_name, data_lines)
                break
            line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            if line == "":
                stop = dispatch_event(event_name, data_lines)
                event_name = None
                data_lines = []
                if stop:
                    break
            elif line.startswith(":"):
                continue
            elif line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
        if terminal_elapsed is None:
            terminal_elapsed = time.monotonic() - t0
        return resp.status, resp_headers, events, first_status_elapsed, terminal_elapsed, b""
    finally:
        conn.close()


def extract_cookie(set_cookies, name="llm_refresh"):
    for header in set_cookies:
        m = re.search(rf"(?:^|;\s*){re.escape(name)}=([^;]*)", header)
        if m:
            attrs = [part.strip().lower() for part in header.split(";")[1:] if part.strip()]
            return m.group(1), attrs
    return None, []


def fetch_mailpit_code(email, timeout_sec=15):
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        status, _, _, raw = http_req(MAILPIT_PORT, "GET", "/api/v1/messages")
        check(status == 200, f"Mailpit messages HTTP {status}")
        msgs = json.loads(raw.decode("utf-8")).get("messages", [])
        for msg in msgs:
            to_list = [t.get("Address", "").lower() for t in msg.get("To", [])]
            if email.lower() in to_list:
                mid = msg["ID"]
                s2, _, _, r2 = http_req(MAILPIT_PORT, "GET", f"/api/v1/message/{mid}")
                check(s2 == 200, f"Mailpit message {mid} HTTP {s2}")
                text = json.loads(r2.decode("utf-8")).get("Text", "")
                m = re.search(r"\b(\d{6})\b", text)
                if m:
                    http_req(MAILPIT_PORT, "DELETE", "/api/v1/messages", body={"IDs": [mid]})
                    return m.group(1)
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for Mailpit verification code for {email}")


def test_spa_headers_and_404s():
    s, h, _, body = http_req(WEB_PORT, "GET", "/healthz")
    check(s == 200 and body.decode().strip() == "ok", f"/healthz failed: {s}")

    static_path = None
    for route in ("/", "/search", "/chat"):
        s, h, _, body = http_req(WEB_PORT, "GET", route)
        text = body.decode("utf-8")
        check(s == 200 and '<div id="root"></div>' in text, f"SPA {route} HTTP {s}")
        check("no-cache" in h.get("cache-control", ""), f"{route} Cache-Control={h.get('cache-control')}")
        csp = h.get("content-security-policy", "")
        check("script-src 'self' https://challenges.cloudflare.com" in csp, f"CSP mismatch: {csp}")
        check("frame-ancestors 'none'" in csp, f"CSP missing frame-ancestors: {csp}")
        check(h.get("x-content-type-options") == "nosniff", "Missing nosniff")
        check(h.get("x-frame-options") == "DENY", "Missing X-Frame-Options DENY")
        check(h.get("referrer-policy") == "strict-origin-when-cross-origin", "Missing Referrer-Policy")
        check("nginx/" not in h.get("server", "").lower(), f"Server version leaked: {h.get('server')}")
        if route == "/":
            m = re.search(r'src="(/static/js/[^"]+\.js)"', text)
            check(m is not None, "Could not locate hashed /static/js asset in index.html")
            static_path = m.group(1)

    s, h, _, _ = http_req(WEB_PORT, "GET", static_path)
    check(s == 200 and "immutable" in h.get("cache-control", ""), f"Static asset cache failed: {s}")
    check("content-security-policy" in h, "Static asset missing CSP")

    s, h, _, body = http_req(WEB_PORT, "GET", "/theme-init.js")
    check(s == 200 and "llm-theme" in body.decode("utf-8"), "/theme-init.js failed")
    check("no-cache" in h.get("cache-control", ""), "/theme-init.js should be no-cache")

    s, h, _, _ = http_req(WEB_PORT, "GET", "/persona/gpt/idle.webp")
    check(s == 200 and "max-age=86400" in h.get("cache-control", ""), f"Persona asset failed: {s}")

    for blocked in (
        "/internal/v1/agents",
        "/INTERNAL/v1/agents",
        "/actuator/health",
        "/Actuator/health",
        "/swagger-ui/index.html",
        "/Swagger-UI/index.html",
        "/swagger-ui.html",
        "/Swagger-UI.html",
        "/v3/api-docs",
        "/V3/API-DOCS",
        "/v3/api-docs.yaml",
        "/V3/API-DOCS.YAML",
        "/v3/api-docs.json",
        "/doc.html",
        "/mockServiceWorker.js",
    ):
        s, _, _, _ = http_req(WEB_PORT, "GET", blocked)
        check(s == 404, f"Blocked path {blocked} returned HTTP {s} instead of 404")

    print("PASS [1/6]: SPA routes, CSP/security headers, cache rules, and expanded case-insensitive 404 blocks.")


def test_public_catalog_and_conditional_get():
    for path in (
        "/api/v1/taxonomy",
        "/api/v1/restaurants",
        "/api/v1/menu-items/search?mode=DINE_IN&maxPrice=15.00",
        "/api/v1/agents",
    ):
        s, _, _, raw = http_req(WEB_PORT, "GET", path)
        check(s == 200, f"{path} HTTP {s}")
        data = json.loads(raw.decode("utf-8"))
        check(data.get("code") == "OK", f"{path} code={data.get('code')}")

    # Positive: anonymous GET without X-Request-Id gets weak ETag + 304 Not Modified
    s1, h1, _, _ = http_req(WEB_PORT, "GET", "/api/v1/restaurants")
    etag = h1.get("etag")
    check(s1 == 200 and bool(etag), f"Expected ETag on /api/v1/restaurants, got status={s1}")
    s2, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/restaurants", headers={"If-None-Match": etag})
    check(s2 == 304, f"Expected 304 Not Modified on conditional GET, got HTTP {s2}")

    # Negative (CatalogCacheAdvice): caller-supplied X-Request-Id MUST be preserved -> private, no-store (no ETag/304)
    caller_rid = "caller-trace-e2e-001"
    s3, h3, _, raw3 = http_req(WEB_PORT, "GET", "/api/v1/restaurants", headers={"X-Request-Id": caller_rid})
    check(s3 == 200, f"Caller X-Request-Id catalog GET HTTP {s3}")
    check(h3.get("x-request-id") == caller_rid, f"Caller X-Request-Id was stripped/altered: {h3.get('x-request-id')}")
    check("private" in h3.get("cache-control", "") and "no-store" in h3.get("cache-control", ""),
          f"Expected private, no-store when caller sends X-Request-Id, got {h3.get('cache-control')}")
    check("etag" not in h3, "Caller X-Request-Id response must not emit public ETag")

    # Negative (astra-R2-P2-8): invalid non-empty caller X-Request-Id must STILL keep private, no-store (no ETag)
    s4, h4, _, _ = http_req(WEB_PORT, "GET", "/api/v1/restaurants", headers={"X-Request-Id": "invalid id with spaces!"})
    check(s4 == 200, f"Invalid caller X-Request-Id catalog GET HTTP {s4}")
    check(bool(h4.get("x-request-id")) and h4.get("x-request-id") != "invalid id with spaces!",
          f"Invalid caller X-Request-Id should be replaced with safe generated ID, got {h4.get('x-request-id')!r}")
    check("private" in h4.get("cache-control", "") and "no-store" in h4.get("cache-control", ""),
          f"Expected private, no-store when caller sends invalid non-empty X-Request-Id, got {h4.get('cache-control')}")
    check("etag" not in h4, "Invalid non-empty caller X-Request-Id response must not emit public ETag")

    print(f"PASS [2/6]: Public catalog + ETag 304 ({etag}) + valid & invalid caller X-Request-Id private no-store checks.")


def test_real_auth_mailpit_and_redis_fallback():
    email = f"fs-{uuid.uuid4().hex[:8]}@example.test"
    password = "FullStackPass123"
    new_password = "NewFullStackPass456"

    # 1. Send REGISTER code -> read from Mailpit -> register
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/email-codes",
        body={
            "email": email,
            "purpose": "REGISTER",
            "turnstileToken": f"mock:auth_email_code:{uuid.uuid4()}",
        },
        headers={"CF-Connecting-IP": "203.0.113.99"},
    )
    check(s == 200, f"email-codes REGISTER HTTP {s}")
    code = fetch_mailpit_code(email)

    s, _, cookies, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/register",
        body={
            "email": email,
            "password": password,
            "code": code,
            "turnstileToken": f"mock:auth_register:{uuid.uuid4()}",
        },
    )
    check(s == 200, f"register HTTP {s}")
    reg = json.loads(raw.decode("utf-8"))["data"]
    access1 = reg["accessToken"]
    refresh1, cookie_attrs = extract_cookie(cookies)
    check(bool(access1) and bool(refresh1), "Missing tokens from register")
    # Never print raw Set-Cookie value on failure; only report parsed attribute names.
    check("httponly" in cookie_attrs and "samesite=lax" in cookie_attrs, f"Missing cookie flags: attrs={cookie_attrs}")
    check("path=/api/v1/auth" in cookie_attrs, f"Unexpected cookie path: attrs={cookie_attrs}")

    # 2. /me and admin RBAC denial for ROLE_USER
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access1}"})
    check(s == 200 and json.loads(raw)["data"]["emailVerified"] is True, f"/me failed: HTTP {s}")
    s, _, _, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/admin/users/1/disable",
        body={},
        headers={"Authorization": f"Bearer {access1}"},
    )
    check(s == 403, f"Ordinary user admin call expected 403, got {s}")

    # 3. Refresh Origin guard + rotation + 15s REFRESH_RETRY grace
    s, _, _, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/refresh",
        body={},
        headers={"Cookie": f"llm_refresh={refresh1}", "Origin": "https://evil.example.com"},
    )
    check(s == 403, f"Refresh with untrusted Origin expected 403, got {s}")

    s, _, cookies2, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/refresh",
        body={},
        headers={"Cookie": f"llm_refresh={refresh1}", "Origin": ORIGIN},
    )
    check(s == 200, f"Refresh HTTP {s}")
    access2 = json.loads(raw)["data"]["accessToken"]
    refresh2, _ = extract_cookie(cookies2)
    check(refresh2 and refresh2 != refresh1, "Refresh token did not rotate")

    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/refresh",
        body={},
        headers={"Cookie": f"llm_refresh={refresh1}", "Origin": ORIGIN},
    )
    check(s == 401 and json.loads(raw).get("code") == "REFRESH_RETRY", f"Expected 401 REFRESH_RETRY, got {s}")
    s, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"})
    check(s == 200, f"New access token broken after grace retry: {s}")

    # 4. Create a second active session before stopping Redis so we test BOTH valid=200 and revoked=401 SESSION_REVOKED
    s, _, _, raw = http_req(
        WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": password}
    )
    check(s == 200, f"Second session login HTTP {s}")
    access_active_during_outage = json.loads(raw)["data"]["accessToken"]

    s, _, _, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/logout",
        body={},
        headers={"Cookie": f"llm_refresh={refresh2}", "Origin": ORIGIN},
    )
    check(s == 200, f"Logout HTTP {s}")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"})
    check(s == 401 and json.loads(raw).get("code") == "SESSION_REVOKED", f"Logged-out token expected 401 SESSION_REVOKED, got {s}")

    # Stop Redis: confirm active session STILL returns 200 AND revoked session returns 401 SESSION_REVOKED via MySQL fallback!
    compose("stop", "redis")
    try:
        s_ok, _, _, _ = http_req(
            WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access_active_during_outage}"}
        )
        check(s_ok == 200, f"Valid session during Redis outage expected 200 via MySQL fallback, got {s_ok}")
        s_rev, _, _, raw_rev = http_req(
            WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"}
        )
        check(
            s_rev == 401 and json.loads(raw_rev).get("code") == "SESSION_REVOKED",
            f"Revoked token during Redis outage expected 401 SESSION_REVOKED, got {s_rev}",
        )
    finally:
        compose("start", "redis")
        redis_cid = compose("ps", "-q", "redis").strip()
        check(bool(redis_cid), "Redis container ID missing after restart")
        redis_healthy = False
        for _ in range(30):
            health = subprocess.run(
                ["docker", "inspect", "--format", "{{.State.Health.Status}}", redis_cid],
                cwd=ROOT,
                text=True,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=10,
            ).stdout.strip()
            if health == "healthy":
                redis_healthy = True
                break
            time.sleep(0.5)
        check(redis_healthy, "Redis did not reach exact 'healthy' state within timeout after restart")

    # 5. Multi-device password reset: create two separate session families and confirm BOTH revoke immediately
    s, _, _, raw = http_req(WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": password})
    check(s == 200, f"Device 1 login HTTP {s}")
    access_dev1 = json.loads(raw)["data"]["accessToken"]
    s, _, _, raw = http_req(WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": password})
    check(s == 200, f"Device 2 login HTTP {s}")
    access_dev2 = json.loads(raw)["data"]["accessToken"]

    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/email-codes",
        body={
            "email": email,
            "purpose": "RESET_PASSWORD",
            "turnstileToken": f"mock:auth_email_code:{uuid.uuid4()}",
        },
    )
    check(s == 200, f"email-codes RESET_PASSWORD HTTP {s}")
    reset_code = fetch_mailpit_code(email)

    s, _, _, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/password/reset",
        body={
            "email": email,
            "password": new_password,
            "code": reset_code,
            "turnstileToken": f"mock:auth_password_reset:{uuid.uuid4()}",
        },
    )
    check(s == 200, f"password reset HTTP {s}")
    for idx, old_tok in enumerate((access_active_during_outage, access_dev1, access_dev2), start=1):
        s, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {old_tok}"})
        check(s == 401, f"Pre-reset session #{idx} must be revoked immediately, got {s}")

    # Leave two active sessions post-reset so verify-fullstack.sh restore drill can verify selective replay revocation!
    s, _, _, raw = http_req(WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": new_password})
    check(s == 200, f"Post-reset login 1 HTTP {s}")
    token = json.loads(raw)["data"]["accessToken"]
    s, _, _, _ = http_req(WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": new_password})
    check(s == 200, f"Post-reset login 2 HTTP {s}")

    print("PASS [3/6]: Mailpit auth, Origin guard, REFRESH_RETRY, Redis-outage valid=200 & revoked=401, multi-session reset.")
    return token, password, new_password, code, reset_code


def test_sse_idempotency_limits_and_recovery(token):
    canary_secret = f"CANARY-BODY-SECRET-{uuid.uuid4().hex[:12]}"
    query_canary = f"CANARY-QUERY-SECRET-{uuid.uuid4().hex[:12]}"

    # 1. Anonymous AI stream rejected
    s, _, _, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        body={},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    check(s == 401, f"Anonymous AI stream expected 401, got {s}")

    # 2. Create conversation
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/conversations",
        body={"title": "Fullstack lunch"},
        headers={"Authorization": f"Bearer {token}"},
    )
    check(s == 200, f"Create conversation HTTP {s}")
    conv_id = json.loads(raw)["data"]["id"]

    def pad_valid_json_bytes(obj, target_bytes):
        base = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        check(len(base) <= target_bytes, f"Base JSON ({len(base)} B) exceeds target boundary {target_bytes} B")
        padded = base + (b" " * (target_bytes - len(base)))
        check(len(padded) == target_bytes, f"Padded JSON length {len(padded)} != {target_bytes}")
        return padded

    # 3. Exact byte-boundary 413 verification (astra-R2-P2-11):
    #    - 32,769 B (32 KiB + 1 B): rejected by Java RequestTraceFilter ("32 KiB limit")
    #    - 40,960 B (exact Nginx 40k ceiling): accepted by Nginx and reaches Java ("32 KiB limit")
    #    - 40,961 B (40 KiB + 1 B): rejected by Nginx ("Request body too large")
    #    (Exact 32,768 B acceptance is verified in step 9b below with a valid padded empty-candidate turn.)
    boundary_base = {
        "conversationId": conv_id,
        "expectedConversationVersion": 0,
        "message": f"boundary-check {canary_secret}",
        "budget": {"amount": "0.01", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
        "filters": {"mode": "DINE_IN"},
        "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
    }
    for target_bytes, expected_msg, label in (
        (32769, "32 KiB limit", "Java-32769B"),
        (40960, "32 KiB limit", "Nginx-40960B-passes-to-Java"),
        (40961, "Request body too large", "Nginx-40961B"),
    ):
        caller_413_rid = f"caller-413-{label.lower()}-{uuid.uuid4().hex[:8]}"
        big_body = pad_valid_json_bytes(boundary_base, target_bytes)
        s, h, _, raw = http_req(
            WEB_PORT,
            "POST",
            f"/api/v1/recommendations/stream?canary={query_canary}",
            raw_bytes=big_body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Origin": ORIGIN,
                "X-Request-Id": caller_413_rid,
                "Idempotency-Key": str(uuid.uuid4()),
            },
        )
        parsed = json.loads(raw.decode("utf-8"))
        check(s == 413, f"{label} expected HTTP 413, got {s}")
        check(parsed.get("code") == "REQUEST_TOO_LARGE", f"{label} code mismatch: {parsed.get('code')}")
        check(parsed.get("biz_code") == "A0100", f"{label} biz_code expected A0100, got {parsed.get('biz_code')}")
        check(parsed.get("message") == expected_msg, f"{label} layer message mismatch: {parsed.get('message')}")
        check("data" in parsed and parsed["data"] is None, f"{label} expected explicit data=null")
        check(parsed.get("retryable") is False, f"{label} retryable mismatch")
        ts = str(parsed.get("timestamp", ""))
        check(ts.endswith("Z") or ts.endswith("+00:00"), f"{label} timestamp expected UTC ISO-8601, got {ts!r}")
        parsed_ts = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        check(parsed_ts.utcoffset() == datetime.timedelta(0), f"{label} timestamp not UTC: {ts!r}")
        check(h.get("x-request-id") == caller_413_rid and parsed.get("request_id") == caller_413_rid,
              f"{label} X-Request-Id mismatch (expected={caller_413_rid}, header={h.get('x-request-id')}, body={parsed.get('request_id')})")
        check(h.get("access-control-allow-origin") == ORIGIN, f"{label} missing CORS allow-origin for allowed Origin")

    # Nginx 413 without X-Request-Id and with untrusted Origin: generates non-empty matching request_id, omits ACAO
    evil_big = pad_valid_json_bytes(boundary_base, 40961)
    s_evil, h_evil, _, raw_evil = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        raw_bytes=evil_big,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Origin": "https://evil.example.com",
            "Idempotency-Key": str(uuid.uuid4()),
        },
    )
    parsed_evil = json.loads(raw_evil.decode("utf-8"))
    check(s_evil == 413 and "access-control-allow-origin" not in h_evil,
          f"Untrusted origin 413 must not emit ACAO header (status={s_evil})")
    check(bool(h_evil.get("x-request-id")) and h_evil.get("x-request-id") == parsed_evil.get("request_id"),
          "Nginx 413 without caller X-Request-Id must emit matching generated request_id")

    # 4. Incremental unbuffered SSE stream (AI_MOCK_DELAY_MS=1500 -> first status event arrives BEFORE total completion)
    idem_key = f"fs-{uuid.uuid4().hex}"
    turn_body = {
        "conversationId": conv_id,
        "expectedConversationVersion": 0,
        "message": "我想吃咖喱",
        "budget": {"amount": "25.00", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
        "filters": {"mode": "DINE_IN"},
        "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
    }
    s, h, events, first_elapsed, total_elapsed, _ = http_stream_sse(
        WEB_PORT,
        "/api/v1/recommendations/stream",
        body=turn_body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": idem_key,
        },
    )
    check(s == 200, f"SSE stream HTTP {s}")
    check("text/event-stream" in h.get("content-type", ""), f"Expected text/event-stream, got {h.get('content-type')}")
    check(h.get("x-accel-buffering") == "no", f"Missing X-Accel-Buffering: no")
    names = [n for n, _ in events]
    check(names[0] == "status" and "result" in names and names[-1] == "done", f"Unexpected SSE sequence: {names}")
    check(first_elapsed is not None and total_elapsed - first_elapsed >= 0.5,
          f"SSE appeared buffered (first={first_elapsed:.2f}s, total={total_elapsed:.2f}s)")
    seqs = [d["seq"] for _, d in events]
    check(seqs == sorted(set(seqs)), f"Non-monotonic SSE seq: {seqs}")
    req_ids = {d["request_id"] for _, d in events}
    check(len(req_ids) == 1, f"Inconsistent request_id in SSE: {req_ids}")
    req_id = next(iter(req_ids))

    # 5. Usage after 1 paid call
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    check(json.loads(raw)["data"]["requests"] == 1, "Expected 1 used request")

    # 6. Idempotent replay (same key, same payload) -> does NOT consume quota
    s, _, replay_events, _, _, _ = http_stream_sse(
        WEB_PORT,
        "/api/v1/recommendations/stream",
        body={**turn_body, "turnstileToken": "ignored-on-replay"},
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": idem_key,
        },
    )
    check(s == 200 and replay_events[0][0] == "status" and replay_events[0][1]["data"].get("replay") is True,
          "Idempotent replay status missing")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    check(json.loads(raw)["data"]["requests"] == 1, "Idempotent replay unexpectedly charged quota")

    # 7. Idempotency conflict -> 409 IDEMPOTENCY_CONFLICT
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        body={**turn_body, "message": "换一道菜"},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
    )
    check(s == 409 and json.loads(raw).get("code") == "IDEMPOTENCY_CONFLICT", f"Expected 409 conflict, got {s}")

    # 8. Recovery GET on completed request
    s, _, _, raw = http_req(
        WEB_PORT, "GET", f"/api/v1/recommendations/{req_id}", headers={"Authorization": f"Bearer {token}"}
    )
    rec = json.loads(raw)["data"]
    check(s == 200 and rec["state"] == "COMPLETED" and rec["reconciliationRequired"] is False, f"Recovery GET failed")

    # 9. Empty candidate pool (budget=0.01) -> verify SSE result.items=[], emptyReason=NO_CANDIDATES, done.state=COMPLETED, 0 dispatch
    s, _, empty_events, _, _, _ = http_stream_sse(
        WEB_PORT,
        "/api/v1/recommendations/stream",
        body={
            "conversationId": conv_id,
            "expectedConversationVersion": 1,
            "message": "一分钱午饭",
            "budget": {"amount": "0.01", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
            "filters": {"mode": "DINE_IN"},
            "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
        },
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": f"fs-empty-{uuid.uuid4().hex}",
        },
    )
    check(s == 200, f"Empty candidate stream HTTP {s}")
    result_ev = [d for n, d in empty_events if n == "result"]
    done_ev = [d for n, d in empty_events if n == "done"]
    check(len(result_ev) == 1 and result_ev[0]["data"].get("items") == [], f"Empty candidate items mismatch: {result_ev}")
    check(result_ev[0]["data"].get("emptyReason") == "NO_CANDIDATES", f"Empty candidate emptyReason mismatch: {result_ev}")
    check(len(done_ev) == 1 and done_ev[0]["data"].get("state") == "COMPLETED", f"Empty candidate done state mismatch: {done_ev}")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    check(json.loads(raw)["data"]["requests"] == 1, "Empty candidate pool unexpectedly consumed daily quota")

    # 9b. Exact 32,768-byte Java ceiling accepted (valid JSON padded with trailing ASCII spaces -> HTTP 200, NOT 413)
    exact_32k_body = pad_valid_json_bytes(
        {
            "conversationId": conv_id,
            "expectedConversationVersion": 2,
            "message": "精确32KiB边界",
            "budget": {"amount": "0.01", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
            "filters": {"mode": "DINE_IN"},
            "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
        },
        32768,
    )
    s, _, exact_32k_events, _, _, _ = http_stream_sse(
        WEB_PORT,
        "/api/v1/recommendations/stream",
        body=None,
        raw_bytes=exact_32k_body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": f"fs-exact32k-{uuid.uuid4().hex}",
        },
    )
    check(s == 200, f"Exact 32,768 B request expected HTTP 200 (accepted at ceiling), got {s}")
    exact_done = [d for n, d in exact_32k_events if n == "done"]
    check(len(exact_done) == 1 and exact_done[0]["data"].get("state") == "COMPLETED",
          f"Exact 32,768 B stream did not complete cleanly: {exact_32k_events}")

    # 10. Real mid-stream disconnect before terminal state + GET recovery verification
    s, _, first_ev, _, _, _ = http_stream_sse(
        WEB_PORT,
        "/api/v1/recommendations/stream",
        body={
            "conversationId": conv_id,
            "expectedConversationVersion": 3,
            "message": "断线取消测试",
            "budget": {"amount": "25.00", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
            "filters": {"mode": "DINE_IN"},
            "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
        },
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": f"fs-disc-{uuid.uuid4().hex}",
        },
        disconnect_after_first=True,
    )
    check(s == 200 and len(first_ev) == 1 and first_ev[0][0] == "status", "Mid-stream disconnect did not receive initial status")
    disc_req_id = first_ev[0][1]["request_id"]
    final_state = None
    for _ in range(25):
        s, _, _, raw = http_req(
            WEB_PORT, "GET", f"/api/v1/recommendations/{disc_req_id}", headers={"Authorization": f"Bearer {token}"}
        )
        check(s == 200, f"Disconnect recovery GET HTTP {s}")
        state = json.loads(raw)["data"]["state"]
        if state in ("CANCELLED", "COMPLETED", "FAILED"):
            final_state = state
            break
        time.sleep(0.2)
    check(final_state in ("CANCELLED", "COMPLETED"), f"Disconnected request stuck in state={final_state}")

    print("PASS [4/6]: Unbuffered SSE, mid-stream disconnect recovery, Java+Nginx 413/CORS, replay/409, empty 0-quota.")
    return canary_secret, query_canary


def test_nginx_log_redaction(secrets):
    logs = compose("logs", "--no-color", "--no-log-prefix", "web")
    json_lines = []
    for line in logs.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            parsed = json.loads(line)
            json_lines.append(parsed)
            check("remote_addr" not in parsed and "ip" not in parsed, f"Raw IP field found in Nginx JSON log")
            check("?" not in parsed.get("uri", ""), f"Query string leaked in Nginx JSON log")
    check(len(json_lines) >= 10, f"Expected >= 10 structured JSON access logs, found {len(json_lines)}")
    # Inspect ENTIRE stdout + stderr log stream (including any error_log lines) for secret / canary / token leakage
    for idx, secret in enumerate(secrets, start=1):
        check(secret not in logs, f"Sensitive secret #{idx} leaked into web stdout/stderr logs!")
    check("Bearer " not in logs and "llm_refresh=" not in logs, "Auth header or refresh cookie leaked into web logs!")
    check("client:" not in logs, "Native Nginx error_log client peer IP line leaked into web stderr!")
    print(f"PASS [5/6]: Nginx stdout+stderr log redaction verified ({len(json_lines)} JSON access lines, zero leaks).")


def main():
    test_spa_headers_and_404s()
    test_public_catalog_and_conditional_get()
    token, pw1, pw2, code1, code2 = test_real_auth_mailpit_and_redis_fallback()
    canary, query_canary = test_sse_idempotency_limits_and_recovery(token)
    test_nginx_log_redaction([token, pw1, pw2, code1, code2, canary, query_canary])
    print("PASS [6/6]: All full-stack integration assertions succeeded.")


if __name__ == "__main__":
    main()
