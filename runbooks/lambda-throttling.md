# AWS Lambda throttling

Symptoms: `Rate exceeded` or `TooManyRequestsException`, the Throttles metric above
zero, and requests failing or retrying.

## Check

1. Look at ConcurrentExecutions against the account limit and any reserved concurrency
   on the function.
2. Check whether one function is using all of the account's concurrency and starving
   the others.
3. Check whether a downstream service got slower: longer runs hold concurrency longer.

## Fixes

- Set reserved concurrency on critical functions so others can't starve them.
- Put SQS in front of bursty work so events queue instead of failing.
- Ask AWS for a higher concurrency limit if steady traffic really needs it.
- Make retries back off with jitter, so retries don't make the spike worse.
