# Observability and Rollback Plan

## What to monitor and alert on

| Metric | Alert threshold | Why it matters |
|---|---|---|
| p95 time-to-result (enqueue → audit done) | > SLA target for 5 min | Direct SLA breach signal |
| Queue depth | > worker throughput × 2 min of backlog | Leading indicator of an SLA breach before it happens |
| Error rate by `error_code` (from the structured error responses) | > 5% of requests in 5 min | Spikes in `upstream_timeout`/`upstream_unreachable` distinguish "our problem" from "the internet's problem" |
| Rate-limit rejection rate | > 10% of requests in 5 min | Could mean a client is misbehaving, or the limit is set too aggressively for real usage |
| Redis availability / latency | Any connection failure, or p99 > 10ms | Cache and rate limiter both depend on it — see failure_modes.md |
| Worker pool utilization | > 90% sustained for 10 min | Signals it's time to scale workers before the queue backs up |

Every log line already carries the request ID from Task A's logging setup,
so an alert on an elevated error rate can be traced straight to the specific
requests and target URLs that triggered it — no separate correlation step
needed.

## Rollback plan for a bad deploy

1. **Canary first:** new versions of the API and worker images deploy to a
   small percentage of pods before full rollout; the alert thresholds above
   are watched against the canary specifically before it takes full traffic.
2. **Automatic rollback trigger:** if error rate or p95 latency on the canary
   exceeds the thresholds above for a sustained window, the deploy is
   auto-rolled-back to the previous image without waiting for a human.
3. **Manual rollback:** for issues that don't trip an automatic threshold
   (a subtle correctness bug, say), rollback is a single command reverting
   to the last known-good image tag — both API and worker images are
   versioned and immutable, so "roll back" is never a rebuild.
4. **Data safety:** since audit results are cached and durable (Redis +
   Postgres), a rollback of application code never loses in-flight audit
   data — a rolled-back worker simply picks the next job off the queue.
