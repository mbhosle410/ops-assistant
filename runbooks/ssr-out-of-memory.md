# Server-side rendering crashes with out of memory

Symptoms: Node.js processes restart with `JavaScript heap out of memory` or
`FATAL ERROR: Reached heap limit`, pods show `OOMKilled`, and pages return 502 or 503.

## Steps

1. Check the restart count and the memory graph: a slow climb means a leak, a sudden
   spike means one heavy request.
2. Find the requests that ran just before the crash in the logs. Very large pages
   (long galleries, huge JSON from the content API) are common causes.
3. As a stopgap, raise `--max-old-space-size` to match the container memory limit,
   leaving headroom for the rest of the process.
4. Take a heap snapshot on a staging instance (`node --inspect`, then Chrome DevTools)
   and compare two snapshots to find objects that keep growing.

## Common causes

- A module-level cache with no size limit or expiry.
- Event listeners added on every request and never removed.
- Rendering a full content tree when the page only needs part of it.

## Prevent it

Put a size limit on in-memory caches, and alert on memory above 80 percent of the limit.
