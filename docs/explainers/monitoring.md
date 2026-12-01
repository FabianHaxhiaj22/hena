# Monitoring: how we know Hëna is healthy

*Written for the team, in plain language. Configs: [monitoring/](../../monitoring/).
Instrumentation: [backend/app/observability.py](../../backend/app/observability.py).
Load test: [scripts/loadtest.py](../../scripts/loadtest.py).*

Monitoring answers two questions all the time: **is the app working for its users right
now**, and **if not, where should we look**. We use the standard open-source stack:
**Prometheus** collects numbers ("metrics") and checks alert rules, **Grafana** draws them,
two **exporters** translate things that don't speak Prometheus (Postgres, HTTP checks).

![Dashboard during the load test](../images/monitoring/02-during-load.png)

## 1. Architecture: what scrapes what

Prometheus works by **pulling** ("scraping"): every 15 seconds it calls an HTTP endpoint
on each target and stores the numbers it gets back as time series.

```mermaid
flowchart LR
  user([Teammate's browser<br/>LAN / Tailscale]) -->|":5173"| fe[frontend<br/>Vite]
  fe -->|"/api/*"| api[backend<br/>FastAPI :8000]
  api --> db[(Postgres)]

  subgraph mon[Monitoring, inside the Docker network]
    prom[Prometheus :9090] -->|"scrape :9464/metrics"| api
    prom -->|scrape| pgx[postgres-exporter :9187]
    pgx -->|"SQL: pg_stat_*"| db
    prom -->|"/probe?target=..."| bb[blackbox-exporter :9115]
    bb -->|"GET /api/health/ready<br/>via host :5173"| fe
    bb -->|"GET /api/health(/ready)"| api
    prom -->|scrape| graf[Grafana :3000]
    graf -->|PromQL queries| prom
  end

  you([You, on the host]) -->|"127.0.0.1:3000"| graf
  you -->|"127.0.0.1:9090"| prom
```

| Component | What it does | Reachable from |
|---|---|---|
| **backend :9464** | A tiny second HTTP server inside the API process that serves `/metrics` | Docker network only (not published) |
| **postgres-exporter** | Runs SQL against `pg_stat_*` views and turns the answers into metrics | Docker network only |
| **blackbox-exporter** | Makes HTTP requests on Prometheus' behalf and reports whether they worked | Docker network only |
| **Prometheus** | Scrapes everything every 15 s, stores 15 days, evaluates [alert rules](../../monitoring/prometheus/alerts.yml) | `127.0.0.1:9090` (this PC only) |
| **Grafana** | The dashboard. Login from `.env`, anonymous access off | `127.0.0.1:3000` (this PC only) |

### White-box and black-box

- **White-box** monitoring looks *inside*: the API counts its own requests and times them.
  It explains *why* something is wrong.
- **Black-box** monitoring looks from *outside*, like a user: "I asked for the page, did I
  get it?" These **synthetic checks** catch what white-box can't see. If the API process is
  dead, it can't report its own errors, but the probe still fails.

Our probes ([prometheus.yml](../../monitoring/prometheus/prometheus.yml), jobs `probe-*`):

| Probe | URL | What a failure means |
|---|---|---|
| `public-readiness` | `host.docker.internal:5173/api/health/ready` | The full user path is broken: host port → Vite → API → database |
| `public-frontend` | `host.docker.internal:5173/` | The web page itself doesn't load |
| `api-readiness` | `backend:8000/api/health/ready` | The API can't reach the database |
| `api-liveness` | `backend:8000/api/health` | The API process doesn't answer at all |

**Liveness vs readiness.** `/api/health` (liveness) only says "the process answers".
`/api/health/ready` (readiness, new) also runs `SELECT 1` on the database and answers
**503** if that fails. Comparing probes tells you where the problem is: liveness green and
readiness red means "API fine, database not".

### Why `/metrics` is not public

Metrics reveal internals (routes, error rates, memory) and must not be readable by anyone
on the LAN or the tailnet. So:

1. The API app has **no `/metrics` route**. The metrics live on a separate port (9464)
   in the same process.
2. docker-compose **never publishes** port 9464, so it is only reachable from containers
   on the Docker network, which is where Prometheus runs.
3. The frontend only forwards `/api/*`, and there is no `/api/metrics`.
4. Prometheus and Grafana are bound to `127.0.0.1`: they aren't reachable from other
   machines either, even though 5173 is.

Tests check this ([test_metrics.py](../../backend/tests/test_metrics.py)), and so does
the CI compose smoke test (`/metrics` via 5173 and 8000 → nothing, Grafana anonymous →
401, Prometheus scrapes the backend → `up == 1`).

## 2. What the API measures

Four metrics, written by a small middleware around every request:

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `hena_http_requests_total` | counter | `method`, `handler`, `status` | How many requests finished, per route and status code |
| `hena_http_request_duration_seconds` | histogram | `method`, `handler` | How long they took |
| `hena_http_requests_in_progress` | gauge | `method` | How many are running right now |
| `hena_http_exceptions_total` | counter | `method`, `handler`, `exception_type` | Crashes that became a 500 |

Plus `hena_db_pool_connections{state}` (connections the API borrowed from its pool) and
the standard `process_*` metrics (CPU, memory, start time).

**Three kinds of metric:**

- A **counter** only goes up (requests served). The raw number is useless; what matters is
  how fast it grows, which is what `rate()` computes.
- A **gauge** goes up and down (requests in flight, memory).
- A **histogram** counts observations into **buckets**: "how many requests took ≤ 50 ms,
  ≤ 100 ms, ≤ 250 ms, …". From the buckets Prometheus estimates percentiles.

**Labels and cardinality.** Every distinct combination of label values is a separate time
series. `handler` is the route **template** (`/api/tenders/{tender_id}`), never the real URL
(`/api/tenders/9584`), otherwise every tender would create new series and Prometheus would
run out of memory. Unknown URLs all become `handler="unmatched"`, and odd HTTP methods become
`OTHER`, so a scanner trying random URLs can't blow up the series count.

## 3. The four golden signals

Google's SRE book names four signals that, together, describe the health of any
user-facing service. The dashboard is built around them, top to bottom:

| Signal | Question | Our panels |
|---|---|---|
| **Latency** | How long do requests take? | p50 / p95 / p99, p95 by endpoint |
| **Traffic** | How much demand is there? | Requests/s by endpoint and by status class |
| **Errors** | How many requests fail? | 4xx and 5xx ratio, errors by code and endpoint |
| **Saturation** | How "full" is the system? | Requests in flight, DB pool use, Postgres connections, CPU and memory |

Below them: **availability** (is each service up, do the synthetic checks pass, uptime) and
the **alerts** table.

**Why percentiles, not averages.** If 95 requests take 20 ms and 5 take 4 s, the average is
219 ms. That looks fine, but 1 user in 20 waits 4 seconds. **p95** = "95 % of requests were
faster than this". p50 is the typical user, p99 the unlucky one.

**4xx vs 5xx.** 4xx means "the request was refused": not logged in (401), no permission
(403), not found (404), throttled (429). Some are normal: the load test asks for missing
documents and pages on purpose. 5xx means **we** failed. The error alert watches 5xx only.

## 4. RED and USE: two checklists

They are two ways to pick metrics, one for services and one for resources.

**RED** (for every *service*, from the user's side), which is what the API middleware gives us:

- **R**ate: requests per second → `rate(hena_http_requests_total[…])`
- **E**rrors: failed requests per second → the same with `status=~"5.."`
- **D**uration: how long they take → the histogram

**USE** (for every *resource*: CPU, memory, a connection pool, a disk):

- **U**tilization: how busy it is (pool: 4 of 15 connections in use = 27 %)
- **S**aturation: work waiting because it is full (requests in flight piling up)
- **E**rrors: the resource's own errors (connection refused)

RED tells you **that** users suffer; USE tells you **which resource** is the bottleneck.
The four golden signals are roughly RED plus saturation.

## 5. SLIs, SLOs, SLAs and error budgets

- An **SLI** (service level *indicator*) is a measurement of what users experience, as a
  ratio of good events to all events. For example: the share of synthetic checks that
  passed, or the share of requests answered in under 1 s.
- An **SLO** (service level *objective*) is the target for an SLI over a window, for example
  "99 % of checks pass over 30 days".
- An **SLA** (agreement) is an SLO with consequences in a contract. We have none.
- The **error budget** is what the SLO allows to fail: 99 % over 30 days = 7.2 hours of
  failed checks. While budget is left, you can ship riskier changes; when it is spent,
  you slow down and fix reliability.

SLOs we would propose for Hëna (the dashboard shows the SLIs; we don't track budgets yet):

| SLI | PromQL | SLO |
|---|---|---|
| Availability | `avg_over_time(probe_success{probe="public-readiness"}[30d])` | ≥ 99 % |
| Latency | share of API requests ≤ 1 s: `sum(rate(hena_http_request_duration_seconds_bucket{le="1.0"}[30d])) / sum(rate(hena_http_request_duration_seconds_count[30d]))` | ≥ 99 % |
| Errors | share of API requests without 5xx | ≥ 99.5 % |

The "Availability over the selected range" panel is the availability SLI for whatever time
range you pick.

## 6. Alerts: page on symptoms, not causes

An alert should mean "**a user is having a bad time, act now**". So it should watch the
things users feel (**symptoms**): errors, slowness, the app not answering. It should not
watch things that *might* cause problems (**causes**): high CPU, a full pool, a restarted
container.

Why:

- **Causes are noisy.** CPU at 90 % while every request is still fast is fine, and paging
  for it trains people to ignore alerts.
- **Causes are incomplete.** You can't list every cause in advance. A wrong config, a
  full disk or an expired certificate all show up as the same symptom: failed requests.
- **Causes belong on the dashboard.** Once a symptom alert fires, the saturation panels
  help find the cause.

Our rules ([alerts.yml](../../monitoring/prometheus/alerts.yml)):

| Alert | Fires when | For | Why this threshold |
|---|---|---|---|
| `HealthProbeFailing` | a synthetic check fails | 1 min | 4 failed checks in a row; a user would see the same |
| `HighErrorRate` | > 5 % of API requests are 5xx over 5 min (and > 0.1 req/s) | 2 min | Normal is 0 %. 1 in 20 failing is clearly broken; the traffic floor stops one failed request on an idle system from paging |
| `HighLatencyP95` | p95 > 1 s over 5 min | 5 min | Measured p95 is ~100 ms even at 55 req/s (section 9). 10× that is an interactive page that feels broken |
| `ServiceDown` | Prometheus can't scrape a target | 1 min | The only "cause" rule we keep: a dead exporter means we are blind, not that users suffer |

**`for` (pending vs firing).** When a rule's expression becomes true, the alert is
**pending**. It turns **firing** only if it stays true for the whole `for` duration. This
filters out blips. Our durations are short so they fire during a demo. A production
service would wait longer and use **multi-window burn-rate** alerts on the SLO, which
answer "at this error rate, will we spend the month's error budget too early?"

**Where alerts go.** Prometheus evaluates the rules and shows them at
<http://127.0.0.1:9090/alerts> and in the dashboard's Alerts table. Sending them somewhere
(email, Slack) is **Alertmanager**'s job: it groups, deduplicates, silences and routes. We
didn't add it, since nobody is on call for a university project. That is the next step.

### The demo: a cause, and the symptoms that fire

`python scripts/loadtest.py --mode db-outage` stops Postgres **on purpose** while traffic
runs. Nothing alerts on "Postgres stopped" directly. Instead:

1. Every request that needs the database fails → the **5xx ratio** jumps → `HighErrorRate`.
2. Readiness answers 503 → the `public-readiness` and `api-readiness` **probes fail** →
   `HealthProbeFailing`. Liveness stays green: the API process is fine.
3. Each failing request is also **slow** (about 4 s: the API waits for the stopped
   database's host name to resolve before giving up), so p95 rises and `HighLatencyP95`
   goes pending. One cause, three symptoms.
4. The dashboard then shows the cause: `postgres (database)` is red, the error panel
   names the failing routes, and requests in flight and the DB pool climb.

What happened in the recorded run (01.12.2026, 6 users):

| Time after `docker compose stop db` | Event |
|---|---|
| 20 s | `HealthProbeFailing` pending (first failed probe) |
| 46 s | `HighErrorRate` pending (5xx share over 5 min passes 5 %) |
| 80 s | **`HealthProbeFailing` firing** (failed for the whole `for: 1m`) |
| 2 min 46 s | **`HighErrorRate` firing** (true for the whole `for: 2m`); `HighLatencyP95` still pending (`for: 5m`) |
| restart | readiness is green again within seconds; the probe alert resolves on the next evaluation, the error alert once the 5-minute window no longer holds enough 5xx |

The script then starts Postgres again, and the alerts resolve by themselves.

![Alerts firing during the database outage](../images/monitoring/03-alert-firing.png)

The same alerts in Prometheus (<http://127.0.0.1:9090/alerts>), with their rules, `for`
durations, labels and current values:

![Prometheus alerts page](../images/monitoring/04-prometheus-alerts.png)

## 7. PromQL used in the dashboard

PromQL is Prometheus' query language. Five ideas cover every panel.

**1. Selecting series with labels.** `hena_http_requests_total{status=~"5.."}` means every
request-counter series whose `status` starts with 5. `=~` is a regex match, `!~` excludes:
`handler!~"/api/health.*"` drops health checks from the user-traffic panels.

**2. `rate()`, the speed of a counter.**

```promql
rate(hena_http_requests_total[1m])
```

Per-second increase over the last minute, averaged. It handles counter resets (an API
restart sets counters to 0). Use `rate()` on counters only, never on gauges. In Grafana we
write `[$__rate_interval]`: a window that is always at least 4 scrapes long, so `rate()`
has enough points.

**3. `sum by (...)`, adding series together.** One series exists per method × route ×
status. To get total traffic you add them up, keeping only the labels you want:

```promql
sum by (handler) (rate(hena_http_requests_total[$__rate_interval]))   # req/s per route
sum(rate(hena_http_requests_total[$__rate_interval]))                  # total req/s
```

**4. Ratios.** Error rate = errors / everything:

```promql
sum(rate(hena_http_requests_total{status=~"5.."}[5m]))
  / sum(rate(hena_http_requests_total[5m]))
```

(`or vector(0)` on the dashboard makes "no 5xx at all" show 0 % instead of an empty panel.)

**5. `histogram_quantile()`, percentiles from buckets.**

```promql
histogram_quantile(0.95,
  sum by (le) (rate(hena_http_request_duration_seconds_bucket[$__rate_interval])))
```

Read it inside out:

1. `…_bucket` are cumulative counters, one per bucket boundary `le` ("less or equal"):
   requests ≤ 0.05 s, ≤ 0.1 s, … ≤ +Inf.
2. `rate()` turns them into "requests per second that fell into each bucket".
3. `sum by (le)` adds all routes together **but keeps `le`**, because the quantile needs
   the buckets. Dropping `le` is the classic mistake. For p95 *per route* keep both:
   `sum by (le, handler)`.
4. `histogram_quantile(0.95, …)` finds the bucket where 95 % of requests are reached and
   interpolates inside it. The result is an **estimate**, only as precise as the buckets;
   that's why ours are dense between 50 ms and 1 s.

Other functions on the dashboard: `avg_over_time(up[$__range])` (share of successful
scrapes in the range, an availability SLI), `time() - process_start_time_seconds`
(uptime), `topk(8, …)` (the 8 slowest routes).

## 8. Running it

```sh
# .env needs GRAFANA_ADMIN_USER and GRAFANA_ADMIN_PASSWORD (see .env.example)
docker compose up -d --build
```

- Grafana: <http://127.0.0.1:3000> → dashboard **Hëna: golden signals** (the home page).
- Prometheus: <http://127.0.0.1:9090> (Status → Targets, Alerts, Graph for ad-hoc PromQL).
- The Grafana password from `.env` is applied when Grafana first creates its database.
  To change it later: `docker compose exec grafana grafana cli admin reset-admin-password <new>`.

Load test (uses `HENA_LOADTEST_USER`/`_PASS`, falling back to `HENA_TEST_USER`/`_PASS`):

```sh
python scripts/loadtest.py                          # steady: 4 users, 5 minutes
python scripts/loadtest.py --users 8 --think 0.5    # busier
python scripts/loadtest.py --mode spike             # 2 -> 24 users: watch latency and in-flight rise
python scripts/loadtest.py --mode db-outage         # stops Postgres on purpose, fires alerts, restores it
```

On Linux, the public probes need the frontend on all interfaces (`HENA_FRONTEND_BIND=0.0.0.0`,
the default), because `host.docker.internal` reaches the host through the Docker bridge.

## 9. Baseline (measured 01.12.2026, this laptop)

| Load | Throughput | p50 | p95 | p99 | 5xx |
|---|---|---|---|---|---|
| Idle (probes and healthchecks only) | ~0.3 req/s, all to /api/health* | – | – | – | 0 |
| Steady, 6 users | ~6 req/s | ~18 ms | ~53 ms | ~90 ms | 0 |
| Spike, 30 users | ~55 req/s | 25 ms | 101 ms | 225 ms | 0 |

Latencies are server-side (from the histogram, health checks excluded). About 10 % of the
load test's requests are 4xx on purpose (missing documents and pages, visitors without a
session). The slowest routes at peak were the network graph and the dashboard statistics
(p95 ~200 ms). The p95 alert threshold (1 s) is 10× the loaded baseline.

![Dashboard before the load test](../images/monitoring/01-before-load.png)

## 10. Limitations and next steps

- **No Alertmanager**: alerts are visible, not delivered.
- **No burn-rate alerts** on the SLOs yet; thresholds are fixed.
- **postgres-exporter uses the app's DB user.** A dedicated read-only role with
  `pg_monitor` would be least-privilege.
- **No container metrics** (cAdvisor) and **no logs or traces** (Loki, Tempo/OpenTelemetry).
  Metrics say *what* and *when*; logs and traces say *which request* and *why*.
- One API process: in-flight requests are labelled by method only (the route is known only
  after routing), and the metrics server would need Prometheus' multiprocess mode if we ran
  several workers.

## 11. Interview questions

**1. Walk me through your monitoring architecture.**
Prometheus scrapes every target every 15 s over the Docker network: the FastAPI backend on
an internal metrics port, postgres-exporter (which reads `pg_stat_*` views), Grafana and
itself. For black-box checks it asks the blackbox exporter to probe four URLs, including
the public path through the frontend's host port. Grafana queries Prometheus with PromQL.
Prometheus also evaluates four alert rules. Only Prometheus and Grafana are published, on
127.0.0.1; metrics and exporters aren't reachable from the LAN or Tailscale.

**2. Pull vs push: why does Prometheus scrape?**
With pull, Prometheus controls the rate and knows when a target is gone: a failed scrape
sets `up` to 0, which gives us `ServiceDown` for free. Targets stay simple (just serve
`/metrics`). Push fits short-lived batch jobs, which would end before a scrape; for those,
Prometheus offers the Pushgateway.

**3. What are the four golden signals, and how does your dashboard show them?**
Latency (p50/p95/p99 from a histogram, plus p95 per route), traffic (req/s by route and by
status class), errors (4xx and 5xx ratios, errors by code and route), saturation (requests
in flight, DB pool use, Postgres connections against `max_connections`, CPU and memory).
Below them are uptime per service and the synthetic checks.

**4. Why use percentiles, and how does `histogram_quantile` work?**
Averages hide the slow tail; p95 says what 1 user in 20 experiences. The API records each
request's duration into buckets. `rate()` makes the bucket counters per-second,
`sum by (le)` merges routes while keeping the buckets, and `histogram_quantile` finds the
bucket containing the 95th percentile and interpolates. It's an estimate, so we chose
buckets dense around 50 ms to 1 s. Histograms (unlike summaries) can be aggregated across
routes and instances.

**5. Explain RED and USE.**
RED is for services: Rate, Errors, Duration. That's exactly the three things our
middleware records per route. USE is for resources: Utilization, Saturation, Errors. For
the DB pool that's connections in use vs the limit and requests waiting. RED tells you
users are hurting; USE tells you which resource is the bottleneck.

**6. What's the difference between an SLI and an SLO? Give an example from your project.**
An SLI is a measured ratio of good events, e.g. the share of `public-readiness` probes that
succeed, `avg_over_time(probe_success[30d])`. An SLO is the target, e.g. ≥ 99 % over 30
days. That leaves an error budget of about 7 hours a month. An SLA would add contractual
consequences; we have none.

**7. Why should alerts fire on symptoms rather than causes? How did you demonstrate it?**
Users feel symptoms: errors, latency, unavailability. Cause alerts (CPU, pool size) are
noisy and can't cover every failure mode. Our load test stops Postgres on purpose. No rule
watches Postgres itself, yet `HighErrorRate` (5xx > 5 %) and `HealthProbeFailing` (readiness
503) fire within about two minutes. The dashboard then shows the cause:
`postgres (database)` red, liveness still green.

**8. How do you keep metrics safe and cheap?**
Safe: metrics are on a separate, unpublished port, so the public frontend and Tailscale
can't read them (tests and CI check this). Grafana needs a login from `.env`, with
anonymous access, sign-up and basic auth off. Cheap: labels stay low-cardinality (route
templates instead of URLs, unknown paths and methods collapsed). That keeps the number of
series fixed no matter how much or what kind of traffic arrives.
