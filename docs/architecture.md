# Page Pulse at Scale — Architecture Document

**Target load:** 10,000 audits/day (~7/minute average), bursting to 500
concurrent requests, with a customer-facing SLA on response time.

The current single-process build (Task A) is correct but not built for this:
its cache and rate limiter live in process memory, so they break the moment
there's more than one instance. Everything below is the change needed to go
from "correct" to "holds up under a real burst."

## 1. Components and data flow

```
                         ┌─────────────┐
        Client ─────────▶│ Load Balancer│
                         └──────┬───────┘
                                │
                   ┌────────────┼────────────┐
                   ▼            ▼            ▼
             ┌──────────┐ ┌──────────┐ ┌──────────┐
             │ API pod 1│ │ API pod 2│ │ API pod N│   (stateless, autoscaled)
             └────┬─────┘ └────┬─────┘ └────┬─────┘
                  │            │            │
        ┌─────────┼────────────┼────────────┼─────────┐
        ▼         ▼            ▼            ▼         ▼
   ┌─────────┐         ┌───────────────┐        ┌────────────┐
   │  Redis  │         │  Audit Queue  │        │  Postgres  │
   │(cache + │         │ (SQS/Redis    │        │ (audit log,│
   │ rate    │         │  streams)     │        │  metrics)  │
   │ limit)  │         └───────┬───────┘        └────────────┘
   └─────────┘                 ▼
                        ┌───────────────┐
                        │ Worker pool   │
                        │ (fetch target │
                        │  URLs, bounded│
                        │  concurrency) │
                        └───────────────┘
```

**Flow for a request:**
1. Load balancer routes to any stateless API pod (no session affinity needed).
2. Pod checks Redis for a cache hit — if hit, return immediately (this is the
   fast path and should serve the majority of traffic, since audits repeat).
3. On a miss, the pod checks Redis for the client's rate-limit counter, then
   enqueues an audit job onto the queue rather than fetching inline. The API
   response for a fresh audit becomes **202 Accepted + poll/webhook**, not a
   synchronous 200 — this is the single biggest change from Task A and is
   what makes 500 concurrent bursts survivable (see §2).
4. A worker pool (separately scaled) pulls jobs, does the actual outbound
   fetch with the same timeout/size-cap logic as Task A, writes the result to
   Redis (cache) and Postgres (durable audit log), and marks the job done.
5. Client polls `GET /audit/{job_id}` or receives a webhook callback.

## 2. Where state lives

| State | Location | Why |
|---|---|---|
| Cached audit results | Redis, TTL matching `CACHE_TTL_SECONDS` | Shared across all pods; sub-ms reads |
| Rate limit counters | Redis (sliding window via sorted sets) | Must be shared across pods or a client can bypass the limit by hitting a different pod |
| Job queue | SQS or Redis Streams | Decouples "accept the request" from "do the slow network I/O" |
| Audit history / analytics | Postgres | Durable, queryable, feeds dashboards and the SLA report |

## 3. Queueing strategy

500 concurrent requests hitting synchronous outbound fetches would need 500
simultaneous outbound connections per pod — that's how a burst turns into an
outage for everyone, including cached-hit traffic sharing the same event
loop. Queueing decouples accept-rate from fetch-rate:

- API pods accept and enqueue in milliseconds regardless of burst size.
- A separately-scaled worker pool consumes the queue at a controlled
  concurrency (e.g. 50 concurrent fetches per worker), so the *target sites
  being audited* aren't hammered either.
- Queue depth becomes the buffer that absorbs the burst; worker pool size is
  what determines how fast that buffer drains, and it can scale
  independently of the API tier.

The SLA on response time then applies to *time to enqueue* (near-instant)
plus *time to result*, which is reported and monitored separately — see §4.
