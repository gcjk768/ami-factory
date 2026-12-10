# 0002: The AMI ID is the test of a bake, and cleanup has two layers

Date: 2026-12-10

## Context

The bake is an SSM Automation runbook. When a step fails, the runbook goes to its `terminate` step, so that no builder stays on. The overall status of such a run is not a safe signal: the last step that ran was a success.

A builder that stays on costs money. A runbook can also stop before its own cleanup (a timeout, a cancelled workflow, an error in Systems Manager).

## Decision

- `scripts/bake.py` reads the `createImage` step. A bake is a success only when that step gives an AMI ID.
- A retry is done only for an EC2 capacity error, and only when no AMI was made. A script error is not tried again: the result would be the same.
- Cleanup has two layers. The runbook terminates its builder (`onFailure` and `onCancel` go to `terminate`). Then `bake.py` terminates, in a `finally` block, each instance with the tags `Project`, `Purpose=builder`, `Image` and `RunId` of this run.
- The pipeline role can terminate only instances with the tag `Project=ami-factory`.
- The runbook takes only `t3.micro` and `t3.small` (`allowedPattern`).

## Result

The control flow has unit tests with fake AWS clients: success, success status without AMI, failed status with AMI, capacity retry, no retry for other errors, timeout and cancel.

Not proven yet: the runbook in AWS. The unit tests cannot find a wrong input name of a runbook action or a missing IAM action. The first real run does that.
