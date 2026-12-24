"""Full-stack integration test against real web(Nginx+SPA) + api(Java) + ai(FastAPI) + MySQL + Redis + Mailpit.

Verifies every non-Cloudflare deployment & integration AC in docs/05-delivery/deployment-requirements.md
and docs/frontend-web/ac-opus.md ("待联调"):
  1. SPA HTML, external theme-init.js, hashed /static/* immutable cache, /persona/* cache, CSP & security headers
  2. Case-insensitive 404 blocking of /internal, /actuator, /swagger-ui, /v3/api-docs, /doc.html, /mockServiceWorker.js
  3. Public catalog queries + ETag / 304 Not Modified conditional GET through Nginx
  4. Real Mailpit 6-digit email verification code -> register -> login -> refresh Origin check & 15s REFRESH_RETRY
     -> logout immediate Access Token invalidation -> Redis outage MySQL fail-closed fallback -> password reset
  5. Real SSE streaming through Nginx (no buffering, monotonic seq), idempotency replay & 409 conflict,
     GET /recommendations/{id} recovery, empty candidate 0-quota completion, 413 REQUEST_TOO_LARGE (Java + Nginx)
  6. Nginx structured JSON log redaction (zero secrets, passwords, OTP codes, bearer tokens, or raw IP fields)
"""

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


def extract_cookie(set_cookies, name="llm_refresh"):
    for header in set_cookies:
        m = re.search(rf"(?:^|;\s*){re.escape(name)}=([^;]*)", header)
        if m:
            return m.group(1), header
    return None, None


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
                    # Delete fetched message so subsequent codes for same email read fresh.
                    http_req(MAILPIT_PORT, "DELETE", "/api/v1/messages", body={"IDs": [mid]})
                    return m.group(1)
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for Mailpit verification code for {email}")


def test_spa_headers_and_404s():
    s, h, _, body = http_req(WEB_PORT, "GET", "/healthz")
    check(s == 200 and body.decode().strip() == "ok", f"/healthz failed: {s} {body!r}")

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
    check(s == 200 and "immutable" in h.get("cache-control", ""), f"Static asset cache failed: {s} {h}")
    check("content-security-policy" in h, "Static asset missing CSP")

    s, h, _, body = http_req(WEB_PORT, "GET", "/theme-init.js")
    check(s == 200 and "llm-theme" in body.decode("utf-8"), "/theme-init.js failed")
    check("no-cache" in h.get("cache-control", ""), "/theme-init.js should be no-cache")

    s, h, _, _ = http_req(WEB_PORT, "GET", "/persona/gpt/idle.webp")
    check(s == 200 and "max-age=86400" in h.get("cache-control", ""), f"Persona asset failed: {s} {h}")

    for blocked in (
        "/internal/v1/agents",
        "/INTERNAL/v1/agents",
        "/actuator/health",
        "/Actuator/health",
        "/swagger-ui/index.html",
        "/Swagger-UI/index.html",
        "/v3/api-docs",
        "/V3/API-DOCS",
        "/doc.html",
        "/mockServiceWorker.js",
    ):
        s, _, _, _ = http_req(WEB_PORT, "GET", blocked)
        check(s == 404, f"Blocked path {blocked} returned HTTP {s} instead of 404")

    print("PASS [1/6]: SPA routes, CSP/security headers, cache rules, and case-insensitive 404 blocks.")


def test_public_catalog_and_conditional_get():
    for path in (
        "/api/v1/taxonomy",
        "/api/v1/restaurants",
        "/api/v1/menu-items/search?mode=DINE_IN&maxPrice=15.00",
        "/api/v1/agents",
    ):
        s, h, _, raw = http_req(WEB_PORT, "GET", path)
        check(s == 200, f"{path} HTTP {s}: {raw[:200]}")
        data = json.loads(raw.decode("utf-8"))
        check(data.get("code") == "OK", f"{path} code={data.get('code')}")

    s1, h1, _, _ = http_req(WEB_PORT, "GET", "/api/v1/restaurants")
    etag = h1.get("etag")
    check(s1 == 200 and bool(etag), f"Expected ETag on /api/v1/restaurants, got headers={h1}")
    s2, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/restaurants", headers={"If-None-Match": etag})
    check(s2 == 304, f"Expected 304 Not Modified on conditional GET, got HTTP {s2}")

    print(f"PASS [2/6]: Public catalog endpoints + ETag conditional GET (304 with {etag}).")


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
    )
    check(s == 200, f"email-codes REGISTER HTTP {s}: {raw}")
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
    check(s == 200, f"register HTTP {s}: {raw}")
    reg = json.loads(raw.decode("utf-8"))["data"]
    access1 = reg["accessToken"]
    refresh1, raw_cookie1 = extract_cookie(cookies)
    check(bool(access1) and bool(refresh1), "Missing tokens from register")
    check("httponly" in raw_cookie1.lower() and "samesite=lax" in raw_cookie1.lower(), f"Bad cookie attrs: {raw_cookie1}")
    check("path=/api/v1/auth" in raw_cookie1.lower(), f"Bad cookie path: {raw_cookie1}")

    # 2. /me and admin RBAC denial for ROLE_USER
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access1}"})
    check(s == 200 and json.loads(raw)["data"]["emailVerified"] is True, f"/me failed: {s} {raw}")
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
    check(s == 200, f"Refresh HTTP {s}: {raw}")
    access2 = json.loads(raw)["data"]["accessToken"]
    refresh2, _ = extract_cookie(cookies2)
    check(refresh2 and refresh2 != refresh1, "Refresh token did not rotate")

    # Old refresh within 15s grace window -> 401 REFRESH_RETRY (must NOT revoke new family)
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/refresh",
        body={},
        headers={"Cookie": f"llm_refresh={refresh1}", "Origin": ORIGIN},
    )
    check(s == 401 and json.loads(raw).get("code") == "REFRESH_RETRY", f"Expected 401 REFRESH_RETRY, got {s} {raw}")
    # New access token must still work!
    s, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"})
    check(s == 200, f"New access token broken after grace retry: {s}")

    # 4. Logout + immediate Access Token revocation + Redis outage MySQL fallback
    s, _, cookies_out, _ = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/auth/logout",
        body={},
        headers={"Cookie": f"llm_refresh={refresh2}", "Origin": ORIGIN},
    )
    check(s == 200, f"Logout HTTP {s}")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"})
    check(s == 401, f"Logged-out token expected 401, got {s} {raw}")

    # Stop Redis and confirm revoked token STILL fails closed via MySQL auth_session check!
    compose("stop", "redis")
    try:
        s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access2}"})
        check(s == 401, f"Revoked token during Redis outage expected 401 via MySQL fallback, got {s} {raw}")
    finally:
        compose("start", "redis")
        for _ in range(30):
            if "healthy" in compose("ps", "redis"):
                break
            time.sleep(0.5)

    # 5. Login + password reset invalidates existing session
    s, _, _, raw = http_req(
        WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": password}
    )
    check(s == 200, f"Login HTTP {s}: {raw}")
    access_before_reset = json.loads(raw)["data"]["accessToken"]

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
    check(s == 200, f"email-codes RESET_PASSWORD HTTP {s}: {raw}")
    reset_code = fetch_mailpit_code(email)

    s, _, _, raw = http_req(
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
    check(s == 200, f"password reset HTTP {s}: {raw}")
    s, _, _, _ = http_req(WEB_PORT, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {access_before_reset}"})
    check(s == 401, f"Pre-reset token must be revoked immediately, got {s}")

    s, _, _, raw = http_req(
        WEB_PORT, "POST", "/api/v1/auth/login", body={"email": email, "password": new_password}
    )
    check(s == 200, f"Login with new password HTTP {s}: {raw}")
    token = json.loads(raw)["data"]["accessToken"]
    print("PASS [3/6]: Real Mailpit register/login, Origin guard, REFRESH_RETRY, logout, Redis-outage MySQL fallback, password reset.")
    return token, password, new_password, code, reset_code


def parse_sse(raw_bytes):
    events = []
    event_name = None
    for line in raw_bytes.decode("utf-8").splitlines():
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            events.append((event_name, json.loads(line[5:])))
    return events


def test_sse_idempotency_limits_and_recovery(token):
    # 1. Anonymous AI stream rejected
    s, _, _, raw = http_req(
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
    check(s == 200, f"Create conversation HTTP {s}: {raw}")
    conv_id = json.loads(raw)["data"]["id"]

    # 3. Body size limits: 35 KiB (Java 413 JSON) and 50 KiB (Nginx 413 JSON)
    for size_kb, label in ((35, "Java"), (50, "Nginx")):
        big_body = ('{"conversationId":"' + conv_id + '","padding":"' + ("a" * (size_kb * 1024)) + '"}').encode()
        s, _, _, raw = http_req(
            WEB_PORT,
            "POST",
            "/api/v1/recommendations/stream",
            raw_bytes=big_body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Idempotency-Key": str(uuid.uuid4()),
            },
        )
        parsed = json.loads(raw.decode("utf-8"))
        check(s == 413 and parsed.get("code") == "REQUEST_TOO_LARGE", f"{label} 413 mismatch: {s} {parsed}")

    # 4. Real SSE stream through Nginx -> Java -> FastAPI
    idem_key = f"fs-{uuid.uuid4().hex}"
    turn_body = {
        "conversationId": conv_id,
        "expectedConversationVersion": 0,
        "message": "我想吃咖喱",
        "budget": {"amount": "25.00", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
        "filters": {"mode": "DINE_IN"},
        "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
    }
    s, h, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        body=turn_body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": idem_key,
        },
    )
    check(s == 200, f"SSE stream HTTP {s}: {raw[:300]}")
    check("text/event-stream" in h.get("content-type", ""), f"Expected text/event-stream, got {h}")
    check(h.get("x-accel-buffering") == "no", f"Missing X-Accel-Buffering: no, got {h}")
    events = parse_sse(raw)
    names = [n for n, _ in events]
    check(names[0] == "status" and "result" in names and names[-1] == "done", f"Unexpected SSE sequence: {names}")
    seqs = [d["seq"] for _, d in events]
    check(seqs == sorted(set(seqs)), f"Non-monotonic SSE seq: {seqs}")
    req_ids = {d["request_id"] for _, d in events}
    check(len(req_ids) == 1, f"Inconsistent request_id in SSE: {req_ids}")
    req_id = next(iter(req_ids))

    # 5. Usage after 1 paid call
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    usage_after_1 = json.loads(raw)["data"]["requests"]
    check(usage_after_1 == 1, f"Expected 1 used request, got {usage_after_1}")

    # 6. Idempotent replay (same key, same payload) -> does NOT consume quota
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        body={**turn_body, "turnstileToken": "ignored-on-replay"},
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream, application/json",
            "Idempotency-Key": idem_key,
        },
    )
    check(s == 200, f"Idempotent replay HTTP {s}: {raw[:200]}")
    replay_events = parse_sse(raw)
    check(replay_events[0][0] == "status" and replay_events[0][1]["data"].get("replay") is True, f"Replay status missing: {replay_events}")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    check(json.loads(raw)["data"]["requests"] == 1, "Idempotent replay unexpectedly charged quota")

    # 7. Idempotency conflict (same key, different message) -> 409 IDEMPOTENCY_CONFLICT
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
        "/api/v1/recommendations/stream",
        body={**turn_body, "message": "换一道菜"},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
    )
    check(s == 409 and json.loads(raw).get("code") == "IDEMPOTENCY_CONFLICT", f"Expected 409 conflict, got {s} {raw}")

    # 8. Disconnect recovery via GET /api/v1/recommendations/{id}
    s, _, _, raw = http_req(
        WEB_PORT, "GET", f"/api/v1/recommendations/{req_id}", headers={"Authorization": f"Bearer {token}"}
    )
    rec = json.loads(raw)["data"]
    check(s == 200 and rec["state"] == "COMPLETED" and rec["reconciliationRequired"] is False, f"Recovery GET failed: {rec}")

    # 9. Empty candidate pool (budget=0.01) -> COMPLETED, 0 quota charged
    s, _, _, raw = http_req(
        WEB_PORT,
        "POST",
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
    check(s == 200, f"Empty candidate stream HTTP {s}: {raw[:200]}")
    s, _, _, raw = http_req(WEB_PORT, "GET", "/api/v1/me/ai-usage", headers={"Authorization": f"Bearer {token}"})
    check(json.loads(raw)["data"]["requests"] == 1, "Empty candidate pool unexpectedly consumed daily quota")

    print("PASS [4/6]: Real SSE streaming, 413 limits (Java+Nginx), idempotency replay/conflict, GET recovery, empty 0-quota.")


def test_nginx_log_redaction(secrets):
    logs = compose("logs", "--no-color", "--no-log-prefix", "web")
    json_lines = []
    for line in logs.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            parsed = json.loads(line)
            json_lines.append(parsed)
            check("remote_addr" not in parsed and "ip" not in parsed, f"Raw IP field found in Nginx JSON log: {parsed}")
            check("?" not in parsed.get("uri", ""), f"Query string leaked in Nginx JSON log: {parsed}")
    check(len(json_lines) >= 10, f"Expected >= 10 structured JSON access logs, found {len(json_lines)}")
    for secret in secrets:
        check(secret not in logs, f"Sensitive secret leaked into web logs!")
    check("Bearer " not in logs and "llm_refresh=" not in logs, "Auth header or refresh cookie leaked into web logs!")
    print(f"PASS [5/6]: Nginx structured JSON access logs verified ({len(json_lines)} lines, zero secret/IP leaks).")


def main():
    test_spa_headers_and_404s()
    test_public_catalog_and_conditional_get()
    token, pw1, pw2, code1, code2 = test_real_auth_mailpit_and_redis_fallback()
    test_sse_idempotency_limits_and_recovery(token)
    test_nginx_log_redaction([token, pw1, pw2, code1, code2])
    print("PASS [6/6]: All full-stack integration assertions succeeded.")


if __name__ == "__main__":
    main()
