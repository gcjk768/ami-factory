# ami-factory

[![quality](https://github.com/gcjk768/ami-factory/actions/workflows/quality.yml/badge.svg)](https://github.com/gcjk768/ami-factory/actions/workflows/quality.yml)

A GitHub Actions pipeline that builds, gates, tests and releases hardened Amazon Machine Images (AMIs). The pipeline is the product. The scripts that install software on the images are small on purpose.

This repository is a **template**. I built it in my own time. It uses the design of an AMI pipeline that I built and operated at work.

I did not run it in an AWS account. All that needs no AWS account is proven here: the pipeline runs green on GitHub in `release-plan` mode, the bake logic has unit tests with fake AWS clients, and the Terraform passes `terraform validate` and a Trivy scan. To bake real AMIs, apply the Terraform in your own account (see [Use this template](#use-this-template)). Expect to correct some details on your first real run.

## Status

| Milestone | Content | State |
| --- | --- | --- |
| 1 | Terraform infrastructure, keyless login from GitHub to AWS | Code done and validated. You apply it in your account |
| 2 | One image end to end: approve, upload, bake, terminate | Code and unit tests done. Dry run green on GitHub |
| 3 | One lane for each image, sized to the EC2 capacity | Lanes done (dry run green). Sizing rule has unit tests; the AWS numbers come in milestone 5 |
| 4 | Tests on the new AMI through SSM Run Command | Planned |
| 5 | Gates: CVE gate, test-coverage gate, capacity cap, sync check | CVE gate done and blocking. Others planned |
| 6 | Test mode for a feature branch, with S3 restore | Planned |
| 7 | Verdict, release, share, scheduled cleanup | Planned |
| 8 | Documentation and diagrams | Planned |

## Design

![Architecture: GitHub Actions pipeline and the AWS resources](docs/diagrams/architecture.drawio.png)

The numbers in the diagram match the steps in its legend. Dashed boxes are planned and not built yet. The diagram uses the AWS architecture icons.

### The same design in GitLab CI

The design comes from a GitLab CI pipeline. This wireframe shows how it looks there: the Run pipeline form, the stages with the manual approval job, and one child pipeline for each image. It is a wireframe, not a screenshot.

![Wireframe of the pipeline in the GitLab interface](docs/diagrams/gitlab-wireframe.drawio.png)

| GitLab CI | GitHub Actions (this repository) |
| --- | --- |
| Variables with `options:` in the Run pipeline form | `workflow_dispatch` inputs of type `choice` |
| Manual job on a protected branch | Environment `release` with a required reviewer |
| Trigger job and child pipeline for each image | Reusable workflow `lane.yml` in a matrix |
| `resource_group: release` | `concurrency: release` |

You can open the two `.drawio.png` files in [draw.io](https://app.diagrams.net) to change them. The diagram data is in the image.

## Ground rules

- **No AWS access keys.** GitHub Actions logs in with an OIDC token (`AssumeRoleWithWebIdentity`). The role trusts this repository only, from `main` or from the protected `release` environment.
- **Cost first.** `t3.micro` and `t3.small`, one region, no NAT gateway, each pipeline instance terminated, and a budget alarm.
- **Least privilege.** The pipeline role gets only the actions that the current milestone uses.
- **Each script runs on a computer and in the pipeline.** Each script that calls AWS has `--dry-run`.

## Use this template

You need an AWS account, Terraform and the GitHub CLI. Cost: one `t3.micro` builder for some minutes for each image, and the snapshots of the AMIs that you keep.

1. Make your own repository from this one (Use this template, or fork).
2. Apply the infrastructure (commands below). Set `github_repository` to your repository.
3. Make the environment `release` in your repository settings, with yourself as required reviewer.
4. Run `release` in mode `login-check`, then `release-plan`, then `release`.
5. Add your images: a folder in `images/` with an `image.json`, and its name in the lists of `release.yml`. A unit test fails when the name is not in the lists.

## Milestone 1: infrastructure

`infra/terraform/` makes:

- the GitHub OIDC provider and the pipeline role,
- a versioned S3 bucket (no public access, encryption, TLS only, old versions expire),
- a VPC with one public subnet and a security group with no inbound rule,
- an instance profile for builders (SSM, read access to the userdata),
- SSM parameters with the subnet, the security group, the instance profile and the bucket,
- a monthly budget with an email alarm.

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # set your repository and email
terraform init
terraform apply
gh variable set AWS_ROLE_ARN --body "$(terraform output -raw pipeline_role_arn)"
gh variable set AWS_REGION --body "$(terraform output -raw aws_region)"
gh workflow run release.yml                    # the job prints the assumed role
```

## What is proven, and what is not

| Part | Proof |
| --- | --- |
| Form to image list, CVE gate, bake plan, lanes | Runs on GitHub in `release-plan` mode. No AWS call |
| Bake control flow: AMI ID is the test of success, retry only on a capacity error, builder terminated after success, failure, timeout and cancel | Unit tests with fake AWS clients (`scripts/tests/`) |
| Terraform, with the SSM runbook and the IAM roles | `terraform validate` and Trivy. Not applied to an account |
| The runbook in AWS, the real bake | **Not run.** I have no AWS account for this project. A first real run can show errors that a fake client cannot |

## Bake one image

```bash
python scripts/cve_gate.py check --image al2023-base          # exit 0 pass, 1 blocked, 3 cannot check
python scripts/bake.py run --image al2023-base --run-id local-1 --dry-run
python -m pytest scripts/tests
```

In GitHub: Actions, `release`, Run workflow. `release-plan` makes no AWS call. `release` waits for approval in the `release` environment, uploads `images/` to `s3://<bucket>/userdata/<run>/`, then starts the runbook `ami-factory-bake` for each image.

## Workflows

| Workflow | Trigger | Does |
| --- | --- | --- |
| `quality.yml` | push | `terraform fmt` and `validate`, Trivy configuration scan, and secret detection, SAST, dependency scan and the hard gate from [ci-templates](https://github.com/gcjk768/ci-templates) |
| `quality.yml` (job `scripts`) | push | ShellCheck on the install scripts, Ruff and the unit tests |
| `release.yml` | Run workflow | `release-plan` (no AWS), `release` (approval, upload, bake), `login-check` |
| `lane.yml` | called by `release.yml` | One image: CVE gate, then bake. One lane for each image |

## Licence

MIT. See `LICENSE`.
