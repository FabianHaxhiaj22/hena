#!/usr/bin/env python3
"""Generate realistic traffic against the local Hëna stack, so the Grafana dashboard moves.

    python scripts/loadtest.py                          # steady: 4 users for 5 minutes
    python scripts/loadtest.py --mode spike             # ramps 2 -> 24 users (saturation)
    python scripts/loadtest.py --mode db-outage         # stops Postgres ON PURPOSE -> alerts

Traffic goes through the public path (http://127.0.0.1:5173, the Vite proxy), like a
teammate's browser. Each simulated user browses like a person: searches with filters,
opens tenders, companies and institutions, now and then a missing page (404) or a request
without a session (401). It never calls the LLM ("Ma shpjego"), so it costs nothing.

`db-outage` mode: after a warm-up it runs `docker compose stop db`, keeps the traffic
going, waits until the symptom alerts (HealthProbeFailing, HighErrorRate) fire in
Prometheus, then ALWAYS runs `docker compose start db` (also on Ctrl+C) and waits for the
API to be ready again. Local development stack only.

Login: one session for all users (the app throttles repeated logins). Credentials come
from the environment or .env: HENA_LOADTEST_USER / HENA_LOADTEST_PASS, else
HENA_TEST_USER / HENA_TEST_PASS. They are never printed. Standard library only.
"""

# ruff: noqa: S310, S311  (fixed local URLs; random only shapes traffic, not secrets)
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSRF = {"X-Hena-Request": "1"}
SUBSECTORS = [
    "imazheria",
    "laboratori",
    "pediatria",
    "onkologjia",
    "kardiologjia",
    "ilacet_pergjithshme",
    "tjeter",
]
LEVELS = ["larte", "mesem", "ulet"]
SORTS = ["score_desc", "value_desc", "date_desc"]
QUERIES = ["barna", "karburant", "reagent", "pajisje", "ushqim", "spital", "mirembajtje"]


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    env.update(os.environ)
    return env


class Stats:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.status: Counter[str] = Counter()
        self.latencies: list[float] = []

    def add(self, status: str, seconds: float) -> None:
        with self.lock:
            self.status[status] += 1
            self.latencies.append(seconds)

    def drain(self) -> tuple[Counter[str], list[float]]:
        with self.lock:
            s, lat = self.status, self.latencies
            self.status, self.latencies = Counter(), []
        return s, lat


class Client:
    def __init__(self, base: str, timeout: float) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.anon = urllib.request.build_opener()

    def request(self, path: str, *, data: dict | None = None, anonymous: bool = False):
        body = json.dumps(data).encode() if data is not None else None
        headers = {**CSRF, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=body, headers=headers)
        opener = self.anon if anonymous else self.opener
        start = time.perf_counter()
        try:
            with opener.open(req, timeout=self.timeout) as r:
                payload = r.read()
                return str(r.status), time.perf_counter() - start, payload
        except urllib.error.HTTPError as e:
            return str(e.code), time.perf_counter() - start, b""
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            return "conn-error", time.perf_counter() - start, b""

    def login(self, user: str, password: str) -> None:
        status, _, _ = self.request(
            "/api/auth/login", data={"username": user, "password": password}
        )
        if status != "200":
            sys.exit(f"login failed (HTTP {status}); check HENA_LOADTEST_USER / _PASS")


def discover(client: Client) -> dict[str, list[int]]:
    """Real ids to browse, so most requests hit existing tenders / companies."""
    ids: dict[str, list[int]] = {"tenders": [], "companies": [], "institutions": []}
    for sort in SORTS:
        status, _, body = client.request(f"/api/tenders?page_size=100&sort={sort}")
        if status == "200":
            for it in json.loads(body)["items"]:
                ids["tenders"].append(it["id"])
                if it.get("winner"):
                    ids["companies"].append(it["winner"]["id"])
                if it.get("institution"):
                    ids["institutions"].append(it["institution"]["id"])
    if not ids["tenders"]:
        sys.exit("no tenders found: load the synthetic data first (see README)")
    return {k: sorted(set(v)) for k, v in ids.items()}


def search_path() -> str:
    params: list[tuple[str, str]] = [("page", str(random.choice([1, 1, 1, 2, 3])))]
    if random.random() < 0.5:
        params.append(("level", random.choice(LEVELS)))
    if random.random() < 0.4:
        params.append(("subsector", random.choice(SUBSECTORS)))
    if random.random() < 0.3:
        params.append(("q", random.choice(QUERIES)))
    if random.random() < 0.3:
        params.append(("sort", random.choice(SORTS)))
    return "/api/tenders?" + urllib.parse.urlencode(params)


def pick_request(ids: dict[str, list[int]]) -> tuple[str, bool]:
    """One request as a browsing person would make it: (path, anonymous)."""
    t, c, i = (random.choice(ids[k]) for k in ("tenders", "companies", "institutions"))
    choices = [
        (30, lambda: search_path()),
        (18, lambda: f"/api/tenders/{t}"),
        (5, lambda: f"/api/network/tenders/{t}"),
        (5, lambda: f"/api/tenders/{t}/document"),
        (10, lambda: f"/api/companies/{c}"),
        (7, lambda: f"/api/institutions/{i}"),
        (4, lambda: "/api/institutions"),
        (4, lambda: "/api/stats/dashboard"),
        (3, lambda: "/api/risk/meta"),
        (3, lambda: "/api/auth/me"),
        (2, lambda: "/api/network/summary"),
        (1, lambda: "/api/network/graph"),
        (1, lambda: "/api/tenders/export.csv?level=larte"),
        (3, lambda: f"/api/tenders/{900_000_000 + random.randint(0, 9999)}"),  # 404
    ]
    if random.random() < 0.03:
        return "/api/auth/me", True  # a visitor without a session -> 401
    weights = [w for w, _ in choices]
    return random.choices(choices, weights=weights)[0][1](), False


def user_loop(client: Client, ids, stats: Stats, stop: threading.Event, think: float) -> None:
    while not stop.is_set():
        path, anonymous = pick_request(ids)
        status, seconds, _ = client.request(path, anonymous=anonymous)
        stats.add(status, seconds)
        # A person reads the page before clicking again.
        stop.wait(random.uniform(0.3, 1.7) * think)


def alerts(prom: str) -> dict[str, str]:
    try:
        with urllib.request.urlopen(prom + "/api/v1/alerts", timeout=5) as r:  # noqa: S310
            data = json.load(r)["data"]["alerts"]
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        return {}
    out: dict[str, str] = {}
    for a in data:
        name = a["labels"]["alertname"]
        if out.get(name) != "firing":
            out[name] = a["state"]
    return out


def compose(*args: str) -> None:
    print(f"  $ docker compose {' '.join(args)}", flush=True)
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True)  # noqa: S603, S607


def report(stats: Stats, users: int, elapsed: float, extra: str = "") -> None:
    status, lat = stats.drain()
    total = sum(status.values())
    if not total:
        return
    lat.sort()
    p50 = statistics.median(lat)
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
    codes = " ".join(f"{k}:{v}" for k, v in sorted(status.items()))
    print(
        f"[{elapsed:6.0f}s] users={users:2d}  {total / REPORT_EVERY:5.1f} req/s  "
        f"p50={p50 * 1000:5.0f}ms p95={p95 * 1000:6.0f}ms  {codes}  {extra}",
        flush=True,
    )


REPORT_EVERY = 10.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mode", choices=["steady", "spike", "db-outage"], default="steady")
    ap.add_argument("--base-url", default="http://127.0.0.1:5173")
    ap.add_argument("--prometheus", default="http://127.0.0.1:9090")
    ap.add_argument("--users", type=int, default=4, help="concurrent users (steady, db-outage)")
    ap.add_argument("--max-users", type=int, default=24, help="peak users (spike)")
    ap.add_argument("--duration", type=float, default=300, help="seconds (steady, spike)")
    ap.add_argument("--think", type=float, default=1.0, help="think-time multiplier (<1 = busier)")
    ap.add_argument(
        "--warmup", type=float, default=60, help="db-outage: seconds before stopping db"
    )
    ap.add_argument(
        "--max-outage", type=float, default=420, help="db-outage: restore the db after this long"
    )
    ap.add_argument("--timeout", type=float, default=10, help="per-request timeout, seconds")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # progress shows up live, also in a log file

    env = read_env()
    user = env.get("HENA_LOADTEST_USER") or env.get("HENA_TEST_USER")
    password = env.get("HENA_LOADTEST_PASS") or env.get("HENA_TEST_PASS")
    if not user or not password:
        sys.exit("set HENA_LOADTEST_USER / HENA_LOADTEST_PASS (environment or .env)")

    client = Client(args.base_url, args.timeout)
    client.login(user, password)
    ids = discover(client)
    print(
        f"mode={args.mode}  target={args.base_url}  "
        f"{len(ids['tenders'])} tenders, {len(ids['companies'])} companies, "
        f"{len(ids['institutions'])} institutions to browse",
        flush=True,
    )

    stats = Stats()
    stop = threading.Event()
    threads: list[threading.Thread] = []

    def add_users(n: int) -> None:
        for _ in range(n):
            th = threading.Thread(
                target=user_loop, args=(client, ids, stats, stop, args.think), daemon=True
            )
            th.start()
            threads.append(th)

    start = time.monotonic()
    db_stopped = False
    try:
        if args.mode == "steady":
            add_users(args.users)
            while (elapsed := time.monotonic() - start) < args.duration:
                time.sleep(REPORT_EVERY)
                report(stats, len(threads), time.monotonic() - start)

        elif args.mode == "spike":
            add_users(2)
            while (elapsed := time.monotonic() - start) < args.duration:
                time.sleep(REPORT_EVERY)
                # Ramp up over the first 60 % of the run, then hold the peak.
                target = 2 + int((args.max_users - 2) * min(1.0, elapsed / (args.duration * 0.6)))
                if target > len(threads):
                    add_users(target - len(threads))
                report(stats, len(threads), time.monotonic() - start)

        else:  # db-outage
            add_users(args.users)
            print(f"warm-up {args.warmup:.0f}s, then the database is stopped on purpose")
            while (elapsed := time.monotonic() - start) < args.warmup:
                time.sleep(REPORT_EVERY)
                report(stats, len(threads), time.monotonic() - start)
            print("stopping Postgres (cause) -> expect symptoms: 5xx errors, failing probes")
            compose("stop", "db")
            db_stopped = True
            outage_start = time.monotonic()
            wanted = {"HealthProbeFailing", "HighErrorRate"}
            while time.monotonic() - outage_start < args.max_outage:
                time.sleep(REPORT_EVERY)
                state = alerts(args.prometheus)
                shown = ", ".join(f"{k}={v}" for k, v in sorted(state.items())) or "no alerts yet"
                report(stats, len(threads), time.monotonic() - start, f"| {shown}")
                if all(state.get(a) == "firing" for a in wanted):
                    print("both symptom alerts are FIRING; holding 30 s for screenshots")
                    time.sleep(30)
                    break
    except KeyboardInterrupt:
        print("\ninterrupted")
    finally:
        if db_stopped:
            print("restoring Postgres")
            compose("start", "db")
        stop.set()
        for th in threads:
            th.join(timeout=args.timeout + 2)
        if db_stopped:
            for _ in range(60):
                status, _, _ = client.request("/api/health/ready", anonymous=True)
                if status == "200":
                    print("API ready again; the alerts resolve within a few minutes")
                    break
                time.sleep(2)
            else:
                print("API not ready yet: check `docker compose ps`")


if __name__ == "__main__":
    main()
