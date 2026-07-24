# Failure Mode Analysis

## 1. Target-site slowness cascades into worker starvation
**Scenario:** a batch of audits targets slow or hanging sites at the same
time; workers block waiting on responses, the queue backs up, and time-to-
result blows past the SLA even though the API tier is healthy.
**Mitigation:** the per-fetch timeout from Task A (`FETCH_TIMEOUT_SECONDS`)
already bounds worst-case time per job. At scale, add a bounded worker
concurrency (§ architecture.md) so one bad batch of targets can't consume
every worker slot, plus a per-domain concurrency cap so a burst of audits
against the same slow domain doesn't starve audits of other domains.

## 2. Redis becomes a single point of failure
**Scenario:** Redis goes down or gets network-partitioned; both the cache
and the rate limiter depend on it, so every request either fails or (worse)
silently allows unlimited rate — depending on how the failure is handled.
**Mitigation:** fail closed on the rate limiter (reject requests if Redis is
unreachable, rather than silently allowing unlimited traffic that could
overwhelm downstream), fail open on the cache (treat a cache-read failure as
a cache miss and proceed to fetch — slower, but correct). Run Redis in a
managed, replicated mode (e.g. ElastiCache with automatic failover) rather
than a single node.

## 3. Queue backlog grows faster than workers can drain it
**Scenario:** a sustained burst (or a marketing push driving lots of new
audits) pushes the queue depth up faster than the worker pool can process,
and time-to-result degrades for everyone, not just the burst traffic.
**Mitigation:** autoscale the worker pool on queue depth (not just CPU), set
a maximum queue depth beyond which new audit requests get a `503` with a
clear "try again shortly" rather than accepting work that will breach the
SLA anyway, and alert on queue depth crossing a threshold well before it
becomes customer-visible (see observability.md).
