# ami-factory

[![quality](https://github.com/gcjk768/ami-factory/actions/workflows/quality.yml/badge.svg)](https://github.com/gcjk768/ami-factory/actions/workflows/quality.yml)

A GitHub Actions pipeline that builds, gates, tests and releases hardened Amazon Machine Images (AMIs). The pipeline is the product. The scripts that install software on the images are small on purpose.

I built this project in my own time, in a personal AWS sandbox account. It uses the design of an AMI pipeline that I built and operated at work.

## Status

| Milestone | Content | State |
| --- | --- | --- |
| 1 | Terraform infrastructure, keyless login from GitHub to AWS | Code done, not applied yet |
| 2 | One image end to end: approve, upload, bake, terminate | Planned |
| 3 | One lane for each image, sized to the EC2 capacity | Planned |
| 4 | Tests on the new AMI through SSM Run Command | Planned |
| 5 | Gates: CVE gate, test-coverage gate, capacity cap, sync check | Planned |
| 6 | Test mode for a feature branch, with S3 restore | Planned |
| 7 | Verdict, release, share, scheduled cleanup | Planned |
| 8 | Documentation and diagrams | Planned |

## Design (target)

```mermaid
flowchart LR
  subgraph gh["GitHub Actions"]
    quality["quality<br/>lint, scans, gate"] --> precheck["precheck<br/>sync check, preview"]
    precheck --> approve["approve<br/>(environment: release)"]
    approve --> upload["upload scripts"]
    upload --> plan["bake plan<br/>capacity lanes, CVE report"]
    plan --> lanes["one lane per image<br/>CVE gate, bake, test"]
    lanes --> verdict["verdict<br/>tag, share, release record"]
  end
  subgraph aws["AWS sandbox account"]
    oidc["IAM role<br/>GitHub OIDC"]
    s3["S3 (versioned)<br/>userdata, state"]
    ssm["SSM Automation<br/>builder, create image"]
    ec2["EC2 builder and test<br/>no inbound rule"]
  end
  gh -- "short-lived token" --> oidc
  upload --> s3
  lanes --> ssm --> ec2
```

## Ground rules

- **No AWS access keys.** GitHub Actions logs in with an OIDC token (`AssumeRoleWithWebIdentity`). The role trusts this repository only, from `main` or from the protected `release` environment.
- **Cost first.** `t3.micro` and `t3.small`, one region, no NAT gateway, each pipeline instance terminated, and a budget alarm.
- **Least privilege.** The pipeline role gets only the actions that the current milestone uses.
- **Each script runs on a computer and in the pipeline.** Each script that calls AWS has `--dry-run`.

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

## Workflows

| Workflow | Trigger | Does |
| --- | --- | --- |
| `quality.yml` | push | `terraform fmt` and `validate`, Trivy configuration scan, and secret detection, SAST, dependency scan and the hard gate from [ci-templates](https://github.com/gcjk768/ci-templates) |
| `release.yml` | Run workflow | Milestone 1: the keyless login check |

## Licence

MIT. See `LICENSE`.
