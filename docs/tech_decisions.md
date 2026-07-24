# Technology Decision Record

## Cache: Redis
**Rejected:** in-process dict (Task A's approach), Memcached.
**Why Redis over in-process:** must be shared across autoscaled pods — an
in-process cache means each pod refetches the same popular URL, defeating
the point of caching at this scale.
**Why Redis over Memcached:** Redis's sorted sets are also what powers the
sliding-window rate limiter (§ below), so one piece of infrastructure serves
two jobs instead of running two caching systems.

## Rate limiting: Redis sorted-set sliding window
**Rejected:** fixed-window counters, in-process (Task A's approach), API
gateway-level rate limiting only.
**Why not fixed-window:** allows up to 2x the intended rate right at window
boundaries (burst at 11:59:59 + burst at 12:00:00).
**Why not gateway-only:** a gateway-level limit protects the edge but can't
express "30 requests per client" as cleanly as app-level logic tied to the
same Redis instance already in use for caching — and app-level logic remains
testable in isolation, as Task A's test suite shows.

## Queue: SQS (or Redis Streams if already all-in on Redis)
**Rejected:** synchronous fetch-in-request-handler (Task A's approach), Kafka.
**Why not synchronous:** this is the change that makes 500-concurrent bursts
survivable — see architecture.md §3.
**Why not Kafka:** Kafka is built for high-throughput ordered event streams
with multiple consumers replaying history. This is a simple job queue with
one consumer group and no replay requirement — SQS (or Redis Streams, if the
team wants one less piece of infrastructure) is less operational overhead
for the same job.

## Durable store: Postgres
**Rejected:** logging-only (no queryable store), DynamoDB.
**Why not logs-only:** the SLA report and the client-facing dashboard both
need to query "audits in the last 24h for domain X," which log aggregation
tools do poorly.
**Why not DynamoDB:** the access patterns here are relational (join audits
by client, by domain, by time range) rather than single-key lookups; Postgres
is the better fit and the team likely already runs it.

## API framework: FastAPI (unchanged from Task A)
**Rejected:** switching to Go for the worker tier.
**Why keep it:** the bottleneck at this scale is network I/O to third-party
sites, not language-level throughput — async Python handles that fine, and
splitting the stack into two languages adds team and deployment overhead
without a matching performance win.
