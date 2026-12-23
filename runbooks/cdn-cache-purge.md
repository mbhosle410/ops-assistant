# Purge the CDN cache (CloudFront)

Use this when readers see an old version of a page after a publish, or a broken
asset is stuck in the cache.

## Before you start

- Confirm the origin already serves the new content: `curl -sI https://origin.example.com/path`
  and check `Last-Modified` or the build version header.
- Find the distribution ID in the AWS console or with `aws cloudfront list-distributions`.

## Steps

1. Purge only the paths you need. A wildcard purge empties the whole cache and sends
   a burst of traffic to the origin.
2. Run `aws cloudfront create-invalidation --distribution-id <ID> --paths "/article/slug*"`.
3. Wait for the invalidation status to change to `Completed` (usually 1 to 5 minutes):
   `aws cloudfront get-invalidation --distribution-id <ID> --id <INVALIDATION_ID>`.
4. Check the page again with `curl -sI` and look for `X-Cache: Miss from cloudfront`,
   then `Hit` on the next request.

## If it still shows the old page

- The browser may have cached it: check `Cache-Control` on the response.
- A second cache layer (for example a service worker or an edge function) may hold it.
- Check that the cache key doesn't include a query string you didn't purge.
