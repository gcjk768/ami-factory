---
tags: [active]
updated: 2026-12-11
---
# Changelog

## 2026-12-11

- Redrew both diagrams to presales standard: AWS architecture icons, numbered steps with a legend, GitHub and GitLab logos, GitLab status icons.

## 2026-12-10

- Added `docs/diagrams/`: architecture diagram and a wireframe of the same design in the GitLab interface (draw.io PNG with the diagram data inside). README shows both.
- The repository is now a template (no AWS account). README says what is proven and how to use it in your own account.
- Milestones 2 and 3 code: images, CVE gate, release form, bake plan, lanes, `bake.py`, SSM runbook and roles. Unit tests use fake AWS clients. Dry run on GitHub only; not run in AWS. See [[App Overview]].
- Milestone 1 code: Terraform, keyless login action, quality and release workflows. Not applied to AWS yet. See [[App Overview]].
