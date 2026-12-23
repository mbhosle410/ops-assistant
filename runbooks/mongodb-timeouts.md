# MongoDB connection timeouts

Symptoms: errors like `MongoServerSelectionError: connection timed out` or
`MongoNetworkTimeoutError`, rising API latency, and 5xx responses from services
that read from MongoDB.

## Check first

1. Is the cluster healthy? Look at the Atlas (or cluster) dashboard for primary
   elections, high CPU, or a node that is down.
2. Did a deploy just change the connection string or the pool size?
3. Are connections exhausted? Compare current connections with the cluster limit.

## Fixes

- Connection pool exhausted: each service instance opens `maxPoolSize` connections.
  Ten pods with a pool of 100 is 1,000 connections. Lower `maxPoolSize` or scale the cluster.
- Slow queries holding connections: find them with the profiler or `db.currentOp()`,
  then add the missing index.
- Network: check security groups or IP access lists after any infrastructure change.
- Set `serverSelectionTimeoutMS` and `socketTimeoutMS` so a request fails fast
  instead of holding a request thread.

## After it's fixed

Add an alert on connection count and on p95 query latency so this pages earlier next time.
