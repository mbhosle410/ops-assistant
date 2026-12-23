# 5xx error spike after a deploy

Use this when the error rate jumps within minutes of a release.

## Decide quickly: roll back or fix forward

1. Compare the error-rate graph with the deploy time. If they line up, roll back first
   and investigate after. Rolling back is almost always faster than a hotfix.
2. Roll back by redeploying the previous image tag, or with your platform's rollback
   command, for example `kubectl rollout undo deployment/<name>`.
3. Confirm the error rate returns to normal within 5 to 10 minutes.

## Find the cause

- Read the error logs for the new version: group by message and look at the top three.
- Check config changes in the same release: environment variables, feature flags, secrets.
- Check whether one route or one region carries most of the errors.

## Before the next deploy

- Add a test that reproduces the failure.
- Consider a canary release: send 5 percent of traffic to the new version first and
  watch errors before going to 100 percent.
