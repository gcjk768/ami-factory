---
tags: [active]
updated: 2026-12-10
---
# App Overview

A GitHub Actions pipeline that bakes, gates, tests and releases hardened AMIs. It is a template: James has no AWS account for it (2026-12-10), so nothing is applied or baked. Proof is the GitHub dry run, the unit tests and `terraform validate`.

- Infrastructure: `infra/terraform/` (OIDC role, bucket, VPC, instance profile, SSM parameters, budget)
- Keyless login: `.github/actions/aws-login/action.yml`
- Bake runbook and its roles: `infra/terraform/runbook.tf` (SSM Automation `ami-factory-bake`)
- Images: `images/<image>/image.json` + install scripts; `images/run.sh` runs them on the builder
- Pipeline scripts: `scripts/` (`release_choice.py`, `cve_gate.py`, `bake_plan.py`, `capacity.py`, `bake.py`, `common.py`); tests in `scripts/tests/`
- CVE data: `data/cve_findings.csv`
- Workflows: `.github/workflows/quality.yml`, `.github/workflows/release.yml`, `.github/workflows/lane.yml`
- Exit codes of each gate: 0 pass, 1 fail, 2 warning, 3 cannot check
- Decisions: `docs/decisions/`
- Diagrams: `docs/diagrams/architecture.drawio.png`, `docs/diagrams/gitlab-wireframe.drawio.png`

The build prompt is `ami-factory-prompt.md` in the parent project folder. It was written for GitLab CI; this repository uses GitHub Actions (decision of 2026-12-10). See [[Roadmap]].
