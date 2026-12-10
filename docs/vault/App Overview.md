---
tags: [active]
updated: 2026-12-10
---
# App Overview

A GitHub Actions pipeline that bakes, gates, tests and releases hardened AMIs in a personal AWS sandbox account.

- Infrastructure: `infra/terraform/` (OIDC role, bucket, VPC, instance profile, SSM parameters, budget)
- Keyless login: `.github/actions/aws-login/action.yml`
- Workflows: `.github/workflows/quality.yml`, `.github/workflows/release.yml`
- Decisions: `docs/decisions/`

The build prompt is `ami-factory-prompt.md` in the parent project folder. It was written for GitLab CI; this repository uses GitHub Actions (decision of 2026-12-10). See [[Roadmap]].
