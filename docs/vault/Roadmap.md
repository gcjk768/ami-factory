---
tags: [active]
updated: 2026-12-10
---
# Roadmap

1. Terraform infrastructure and OIDC login. Code done; apply needs an AWS login with admin rights.
2. One image end to end: approve, upload, bake, terminate. Code done; first AWS run is open.
3. One lane for each image (matrix of a reusable workflow), sized to the EC2 capacity. Lanes done; fixed at 2 until milestone 5 reads the quota.
4. Terratest through SSM Run Command, JSON results, PDF report.
5. Gates: CVE gate, test-coverage gate, capacity cap, sync check.
6. Test mode for a feature branch: S3 upload, mutex, restore.
7. Verdict, release, share, close, scheduled cleanup.
8. Documentation and diagram.

GitLab to GitHub mapping: child pipeline per image becomes a reusable workflow in a matrix; `resource_group` becomes `concurrency`; manual jobs become the `release` environment with a required reviewer; Run-pipeline dropdowns become `workflow_dispatch` choice inputs.
