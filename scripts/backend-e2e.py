"""Local-only 2×2 admission checks. Requires a fresh llm-e2e Compose stack with demo.sql."""

import http.client
import json
import os
import re
import subprocess
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = os.environ.get("LLM_TEST_PROJECT","llm-e2e")
if not re.fullmatch(r"llm-e2e(?:-[a-f0-9]+)?", PROJECT):
    raise ValueError("Unexpected Compose project")
COMPOSE = ["docker", "compose", "-p", PROJECT, "-f", "compose.yaml", "-f", "compose.test.yaml"]
API = (18080, 18081)
AI = (18000, 18001)
AI_TOKEN = "local-java-to-ai-not-for-production-0000"
CALLBACK_TOKEN = "local-ai-to-java-not-for-production-0000"
MOCK = "/internal/v1/mock"
STREAM = "/api/v1/recommendations/stream"
# Synthetic users in the dedicated Compose project only.
PASSWORD = "SyntheticLunch!5062"
HASH = "$2y$10$GklslDQ7EBlB2Wc99QIV2.J8MuwLxBfNflcgTw7Ixu9TSdv0hWbni"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def compose(*args, stdin=None):
    return subprocess.run(
        [*COMPOSE, *args],
        cwd=ROOT,
        input=stdin,
        text=True,
        check=True,
        stdout=subprocess.PIPE,
        timeout=20,
    ).stdout.strip()


def mysql(sql):
    return compose(
        "exec",
        "-T",
        "mysql",
        "sh",
        "-ec",
        'test "$MYSQL_ROOT_PASSWORD" = local_root_only && '
        'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot -NB large_lunch_local',
        stdin=sql,
    )


def request(port, path, token=None, payload=None, key=None):
    """Connect only to loopback, ignoring HTTP proxy variables and redirects."""
    headers = {
        "Accept": "text/event-stream, application/json" if path == STREAM else "application/json"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if key:
        headers["Idempotency-Key"] = key
    if payload is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(payload).encode()
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=50)
    try:
        connection.request("GET" if payload is None else "POST", path, payload, headers)
        response = connection.getresponse()
        body = response.read().decode()
        if response.getheader("Content-Type", "").startswith("text/event-stream"):
            events = []
            for line in body.splitlines():
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    events.append((name, json.loads(line[5:])))
            return response.status, events
        return response.status, json.loads(body) if body else {}
    finally:
        connection.close()


def ok(port, path, token=None, payload=None):
    status, body = request(port, path, token, payload)
    check(status == 200, f"{path} HTTP {status} {body.get('code')}")
    return body["data"] if path.startswith("/api/") else body


def barriers(action=""):
    return [ok(port, MOCK + action, AI_TOKEN, {} if action else None) for port in AI]


def seed():
    # Only the explicit project is addressed. Never drop, truncate, delete or reset existing data.
    for service, internal, port in (
        ("api", 8080, API[0]),
        ("api2", 8080, API[1]),
        ("ai", 8000, AI[0]),
        ("ai2", 8000, AI[1]),
    ):
        endpoint = compose("port", service, str(internal))
        check(endpoint == f"127.0.0.1:{port}", f"Expected loopback-only llm-e2e {service}")
    for port in AI:
        agents = ok(port, "/internal/v1/agents", AI_TOKEN)
        check(agents["provider"] == "mock", "Refusing to test a live provider")
    check(all(s["active"] == 0 for s in barriers()), "Busy mock provider")
    guard = """
        SELECT (SELECT COUNT(*) FROM users),
               (SELECT COUNT(*) FROM conversation),
               (SELECT COUNT(*) FROM ai_request),
               (SELECT COUNT(*) FROM catalog_release),
               (SELECT COUNT(*) FROM catalog_release
                  WHERE release_id='demo' AND is_synthetic=1 AND status='PUBLISHED');
    """
    check(mysql(guard) == "0\t0\t0\t1\t1", "Requires a fresh llm-e2e database and only demo.sql")
    emails = [f"person-{i}@lunch-e2e.test" for i in range(52)]
    rows = ",".join(f"('{email}','{HASH}',true)" for email in emails)
    mysql(f"""
        START TRANSACTION;
        INSERT INTO users(email,password_hash,email_verified) VALUES {rows};
        INSERT INTO user_role(user_id,role_code)
            SELECT id,'ROLE_USER' FROM users WHERE email LIKE 'person-%@lunch-e2e.test';
        COMMIT;
    """)

    def login(index):
        body = {"email": emails[index], "password": PASSWORD}
        return ok(API[index % 2], "/api/v1/auth/login", payload=body)["accessToken"]

    # Stay below the same-IP in-flight login challenge threshold.
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(login, range(52)))


def new_turn(index, token):
    conversation = ok(API[index % 2], "/api/v1/conversations", token, {"title": "Synthetic lunch"})
    payload = {
        "conversationId": conversation["id"],
        "expectedConversationVersion": 0,
        "message": "Lunch under budget",
        "budget": {"amount": "25.00", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
        "filters": {"mode": "DINE_IN"},
        "turnstileToken": f"mock:ai_chat:{uuid.uuid4()}",
    }
    return token, payload, str(uuid.uuid4())


def batch(title, turns, expected, allowed_codes):
    """Hold all admitted calls until every excess request has already returned."""
    size = len(turns)
    barriers("/reset")
    ready = threading.Barrier(size + 1, timeout=15)

    def submit(index):
        ready.wait()
        return request(API[index % 2], STREAM, *turns[index])

    with ThreadPoolExecutor(size) as pool:
        futures = [pool.submit(submit, i) for i in range(size)]
        try:
            start = time.monotonic()
            ready.wait()
            while True:
                completed = [f for f in futures if f.done()]
                for future in completed:
                    future.result()  # Fail immediately on a transport error.
                stats = barriers()
                waiting = sum(s["waiting"] for s in stats)
                check(waiting <= expected, f"{title} exceeded concurrency limit")
                if waiting == expected and len(completed) == size - expected:
                    break
                if len(completed) == size or time.monotonic() - start > 25:
                    codes = Counter(
                        (s, b.get("code") if isinstance(b, dict) else "SSE")
                        for s, b in (f.result() for f in completed)
                    )
                    raise RuntimeError(f"{title} barrier not reached, {codes}, {stats}")
                time.sleep(0.05)
            snapshot = mysql("""
                SELECT COUNT(*), COUNT(DISTINCT user_id), COUNT(claimed_at)
                FROM ai_request WHERE state IN ('ADMITTED','RUNNING');
            """)
            check(snapshot == "\t".join([str(expected)] * 3), f"Unexpected active slots {snapshot}")
        finally:
            barriers("/release")
        results = [f.result() for f in futures]

    stats = barriers()
    check(sum(s["started"] for s in stats) == expected, f"{title} duplicate dispatch")
    check(sum(s["active"] for s in stats) == 0, f"{title} leaked a provider call")
    accepted = []
    denied = Counter()
    replays = 0
    ids = set()
    for i, (status, body) in enumerate(results):
        if status != 200:
            code = body.get("code")
            check(status in (429, 503) and code in allowed_codes, f"{title} HTTP {status} {code}")
            denied[code] += 1
            continue
        names = [event for event, _ in body]
        check(names[0] == "status" and names[-1] == "done" and "error" not in names, str(names))
        seq = [data["seq"] for _, data in body]
        check(seq == sorted(set(seq)), "SSE seq must be strictly increasing")
        request_id = body[0][1]["request_id"]
        ids.add(request_id)
        if "result" in names:
            accepted.append((request_id, turns[i]))
        else:
            check(names == ["status", "done"], "Replay returned a partial generation")
            replays += 1
    check(len(accepted) == len(ids) == expected, f"{title} wrong completed request count")
    check(replays == (0 if allowed_codes else size - expected), f"{title} wrong replay count")
    for request_id, (token, _, _) in accepted:
        row = ok(API[1], f"/api/v1/recommendations/{request_id}", token)
        check(row["state"] == "COMPLETED", f"{title} not persisted")
        check(not row["reconciliationRequired"], f"{title} failed to settle")
    print(
        json.dumps(
            {
                "case": title,
                "requests": size,
                "activeByReplica": [s["peak"] for s in stats],
                "started": expected,
                "replays": replays,
                "denied": denied,
                "elapsedMs": round((time.monotonic() - start) * 1000),
            }
        ),
        flush=True,
    )
    return accepted[0]


def terminal_cases(tokens):
    # These runs use separate conversations and mock claims. No real catalog is touched.
    token = tokens[2]
    empty = new_turn(2, token)
    empty[1]["budget"]["amount"] = "0.01"
    before = ok(API[0], "/api/v1/me/ai-usage", token)["requests"]
    barriers("/reset")
    status, events = request(API[1], STREAM, *empty)
    check(status == 200, "No-candidate turn failed")
    result = next(data["data"] for name, data in events if name == "result")
    check(result.get("emptyReason") == "NO_CANDIDATES", "Relaxed a hard budget")
    check(all(s["started"] == 0 for s in barriers()), "Empty turn called the provider")
    check(ok(API[1], "/api/v1/me/ai-usage", token)["requests"] == before, "Empty turn charged")

    for index, code in [(3, "DATA_CHANGED"), (4, "CANCELLED")]:
        token = tokens[index]
        turn = new_turn(index, token)
        barriers("/reset")
        with ThreadPoolExecutor(1) as worker:
            running = worker.submit(request, API[0], STREAM, *turn)
            try:
                deadline = time.monotonic() + 10
                while barriers()[0]["waiting"] != 1:
                    check(not running.done() and time.monotonic() < deadline, f"{code} barrier")
                    time.sleep(0.05)
                uid = str(uuid.UUID(mysql("SELECT id FROM ai_request WHERE state='RUNNING'")))
                path = f"/api/v1/recommendations/{uid}"
                if code == "DATA_CHANGED":
                    mysql("""
                        UPDATE catalog_state SET catalog_revision=catalog_revision+1
                        WHERE state_id=1 AND active_release_id='demo';
                    """)
                else:
                    row = ok(API[1], path + "/cancel", token, {})
                    check(row["state"] == "CANCELLED", "Cancel not persisted")
                    check(row["reconciliationRequired"], "Unknown usage was released")
                    check(barriers()[0]["active"] == 0, "Cancel did not reach AI")
            finally:
                barriers("/release")
            status, events = running.result(timeout=10)
        check(status == 200 and "error" in dict(events), f"{code} missing terminal error")
        row = ok(API[1], path, token)
        check(row["errorCode"] == code and row["result"] is None, f"Unsafe result after {code}")
        if code == "CANCELLED":
            check(ok(API[1], "/api/v1/me/ai-usage", token)["active"] == 1, "Lost pending charge")
            # The barrier mock was cancelled before generation. Emulate a late confirmed receipt.
            receipt = {"inputTokens": 0, "outputTokens": 0}
            ok(API[1], f"/internal/v1/ai-requests/{uid}/usage", CALLBACK_TOKEN, receipt)
            check(ok(API[0], "/api/v1/me/ai-usage", token)["active"] == 0, "Leaked slot")
            check(ok(API[1], path, token)["state"] == "CANCELLED", "Receipt changed terminal state")
        else:
            check(not row["reconciliationRequired"], "Lost receipt when catalog changed")
    print("PASS no-candidate budget, catalog revision, cancellation and late receipt.")


def main():
    tokens = seed()
    with ThreadPoolExecutor(8) as pool:
        many = list(pool.map(new_turn, range(50), tokens[:50]))
        tabs = list(pool.map(new_turn, range(10), [tokens[50]] * 10))
    overview = new_turn(0, tokens[0])
    overview[1].update(task="overview", turnstileToken=f"mock:ai_overview:{uuid.uuid4()}")
    overview[1]["filters"]["restaurantId"] = "demo-cafe"
    batch("both replicas", [overview, new_turn(1, tokens[1])], 2, set())
    check([s["peak"] for s in barriers()] == [1, 1], "Both AI replicas must receive a call")
    batch("50 users", many, 5, {"AI_CAPACITY_EXHAUSTED"})
    batch("10 tabs", tabs, 1, {"USER_CONCURRENCY_LIMITED", "USER_RATE_LIMITED"})
    repeated = new_turn(51, tokens[51])
    repeated[1]["filters"].update({"excludeProteins": "pork", "allergens": "fish"})
    request_id, (token, payload, key) = batch("20 replays", [repeated] * 20, 1, set())
    status, events = request(API[1], STREAM, *repeated)
    check(status == 200 and [n for n, _ in events] == ["status", "result", "done"], "Missing completed replay")
    check(events[0][1]["data"].get("replay") is True, "Missing replay marker")
    saved = ok(API[0], f"/api/v1/recommendations/{request_id}", token)["result"]
    check(events[1][1]["data"] == saved, "Replay differs from stored result")
    check(saved["priceId"] == "demo-dine" and set(saved["warnings"]) ==
          {"PROTEIN_UNKNOWN:pork", "ALLERGEN_UNKNOWN:fish"}, "Lost dietary warnings")
    check(sum(s["started"] for s in barriers()) == 1, "Replay dispatched a second time")

    for path in (
        f"/api/v1/recommendations/{request_id}",
        f"/api/v1/conversations/{payload['conversationId']}",
    ):
        status, _ = request(API[0], path, tokens[0])
        check(status == 404, f"Cross-owner disclosure at {path}")
    status, body = request(API[0], STREAM, token, {**payload, "message": "Changed"}, key)
    check(status == 409 and body["code"] == "IDEMPOTENCY_CONFLICT", "Reused key accepted new input")
    usage = ok(API[1], "/api/v1/me/ai-usage", token)
    check(usage["requests"] == 1 and usage["active"] == 0, "Replays changed daily charges")
    request_id = str(uuid.UUID(request_id))
    counts = mysql(f"SELECT input_tokens, output_tokens FROM ai_request WHERE id='{request_id}'")
    received, generated = map(int, counts.split())
    callback = f"/internal/v1/ai-requests/{request_id}"
    status, _ = request(API[0], callback + "/claim", CALLBACK_TOKEN, {})
    check(status == 409, "Dispatch was claimed twice")
    receipt = {"inputTokens": received, "outputTokens": generated}
    status, _ = request(API[1], callback + "/usage", CALLBACK_TOKEN, receipt)
    check(200 <= status < 300, "Matching usage replay rejected")
    receipt["inputTokens"] = received - 1
    status, _ = request(API[0], callback + "/usage", CALLBACK_TOKEN, receipt)
    check(status == 409, "Conflicting usage receipt accepted")
    settled = mysql(f"SELECT input_tokens, output_tokens FROM ai_request WHERE id='{request_id}'")
    check(settled == counts, "Usage was overwritten")
    terminal_cases(tokens)
    totals = mysql("""
        SELECT COUNT(claimed_at), SUM(state='COMPLETED'),
               COUNT(input_tokens), COUNT(output_tokens), SUM(reconcile)
        FROM ai_request;
    """)
    check(totals == "11\t10\t11\t11\t0", f"Unexpected dispatch and usage totals {totals}")
    print("PASS 2 Java + 2 FastAPI. Ownership, idempotency and 11 usage settlements verified.")


if __name__ == "__main__":
    main()
