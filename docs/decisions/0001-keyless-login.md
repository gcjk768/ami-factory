# ADR 0001: Keyless login from GitHub to AWS

Status: accepted, 2026-12-10

## Context

The pipeline must start EC2 instances and write to S3. An access key in a repository secret has no expiry and can leak.

## Decision

The pipeline uses the GitHub OIDC token and `AssumeRoleWithWebIdentity`. A small composite action writes the token to a file and sets `AWS_ROLE_ARN` and `AWS_WEB_IDENTITY_TOKEN_FILE`. The AWS CLI and boto3 do the rest.

## Reasons

- There is no key to rotate.
- The role trusts one repository, and only `main` or the `release` environment. A pull request from a fork cannot assume it.
- The login needs no action from a different repository.
- The same scripts run on a computer with a normal AWS profile.

## Result

- The role ARN and the region are repository variables, not secrets. They are not sensitive.
- The session is valid for one hour. boto3 reads the token file again when it renews the session.
