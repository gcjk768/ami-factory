#!/usr/bin/env python3
"""Bake one image: start the SSM Automation runbook, wait, and always clean up.

Rules:
- The bake is a success only when the createImage step gives an AMI ID.
  The overall status of the automation is not the test: a runbook that fails
  and then terminates its builder can still end with a "good" last step.
- A retry is done only for an EC2 capacity error, and only when no AMI was made.
- The builder is terminated in a `finally` block, found by its tags. This
  covers a failed runbook, a timeout and a cancelled job.

Exit codes: 0 AMI made (or dry run), 1 bake failed, 3 cannot check (no base AMI found).

The AWS clients are arguments of the functions, so the unit tests use fakes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from common import EXIT_CANNOT_CHECK, EXIT_FAIL, EXIT_PASS, ROOT, CannotCheck, github_output, github_summary, load_images

PROJECT = "ami-factory"
DOCUMENT = f"{PROJECT}-bake"
CAPACITY_ERRORS = ("InsufficientInstanceCapacity", "InstanceLimitExceeded", "VcpuLimitExceeded")
ENDED = {"Success", "Failed", "TimedOut", "Cancelled", "CompletedWithSuccess", "CompletedWithFailure"}
LIVE_STATES = ["pending", "running", "stopping", "stopped"]


def resolve_base(ec2, image: dict, base: str) -> str:
    """Change latest, previous, previous-N or a date (YYYY-MM-DD) into an AMI ID."""
    if base.startswith("ami-"):
        return base
    found = ec2.describe_images(
        Owners=[image["base_ami"]["owner"]],
        Filters=[
            {"Name": "name", "Values": [image["base_ami"]["name_filter"]]},
            {"Name": "state", "Values": ["available"]},
        ],
    )["Images"]
    newest_first = sorted(found, key=lambda ami: ami["CreationDate"], reverse=True)
    if base == "latest":
        index = 0
    elif base == "previous":
        index = 1
    elif base.startswith("previous-"):
        index = int(base.split("-")[1])
    else:  # a date: the newest AMI made on or before that day
        newest_first = [ami for ami in newest_first if ami["CreationDate"][:10] <= base]
        index = 0
    if index >= len(newest_first):
        raise CannotCheck(f"no base AMI for '{base}': {len(newest_first)} AMI(s) match {image['base_ami']['name_filter']}")
    return newest_first[index]["ImageId"]


def terminate_builders(ec2, image: str, run_id: str) -> list[str]:
    """Terminate each builder of this image and run. Returns the instance IDs."""
    tags = {"Project": PROJECT, "Purpose": "builder", "Image": image, "RunId": run_id}
    filters = [{"Name": f"tag:{key}", "Values": [value]} for key, value in tags.items()]
    filters.append({"Name": "instance-state-name", "Values": LIVE_STATES})
    reservations = ec2.describe_instances(Filters=filters)["Reservations"]
    ids = [instance["InstanceId"] for reservation in reservations for instance in reservation["Instances"]]
    if ids:
        ec2.terminate_instances(InstanceIds=ids)
    return ids


def wait_for_end(ssm, execution_id: str, timeout: int, poll: int, sleep) -> dict:
    waited = 0
    while True:
        execution = ssm.get_automation_execution(AutomationExecutionId=execution_id)["AutomationExecution"]
        if execution["AutomationExecutionStatus"] in ENDED:
            return execution
        if waited >= timeout:
            ssm.stop_automation_execution(AutomationExecutionId=execution_id, Type="Cancel")
            return {**execution, "AutomationExecutionStatus": "TimedOut", "FailureMessage": f"no end after {timeout} s"}
        sleep(poll)
        waited += poll


def ami_of(execution: dict) -> str:
    """AMI ID from the createImage step, or an empty string."""
    for step in execution.get("StepExecutions", []):
        if step.get("StepName") == "createImage" and step.get("StepStatus") == "Success":
            return (step.get("Outputs", {}).get("ImageId") or [""])[0]
    return ""


def failure_of(execution: dict) -> str:
    messages = [execution.get("FailureMessage", "")]
    messages += [step.get("FailureMessage", "") for step in execution.get("StepExecutions", [])]
    return " | ".join(message for message in messages if message) or execution["AutomationExecutionStatus"]


def bake(ssm, ec2, image: dict, source_ami: str, run_id: str, *, attempts=3, timeout=3600, poll=15, sleep=time.sleep) -> dict:
    """Run the runbook. Returns the bake state (also written to bake-state-<image>.json)."""
    state = {"image": image["name"], "run_id": run_id, "source_ami": source_ami, "ami": "", "attempts": 0, "terminated": []}
    for attempt in range(1, attempts + 1):
        state["attempts"] = attempt
        execution_id = ""
        try:
            deadline = datetime.now(UTC) + timedelta(seconds=timeout + 900)
            execution_id = ssm.start_automation_execution(
                DocumentName=DOCUMENT,
                Parameters={
                    "Image": [image["name"]],
                    "InstanceType": [image["instance_type"]],
                    "SourceAmiId": [source_ami],
                    "RunId": [run_id],
                    "AutoTerminateAt": [deadline.strftime("%Y-%m-%dT%H:%M:%SZ")],
                },
            )["AutomationExecutionId"]
            execution = wait_for_end(ssm, execution_id, timeout, poll, sleep)
        except BaseException:  # also a cancelled job: stop the runbook, then clean up below
            if execution_id:
                ssm.stop_automation_execution(AutomationExecutionId=execution_id, Type="Cancel")
            raise
        finally:
            state["terminated"] += terminate_builders(ec2, image["name"], run_id)
        state["execution_id"] = execution_id
        state["automation_status"] = execution["AutomationExecutionStatus"]
        state["ami"] = ami_of(execution)
        if state["ami"]:
            state["failure"] = ""
            return state
        state["failure"] = failure_of(execution)
        if not any(error in state["failure"] for error in CAPACITY_ERRORS):
            break
        sleep(poll * attempt)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--image", required=True)
    parser.add_argument("--base", default="latest")
    parser.add_argument("--run-id", required=True, help="identifier of this release; also the S3 folder of the scripts")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; no AWS call")
    parser.add_argument("--images-dir", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    args = parser.parse_args(argv)

    try:
        images = load_images(args.images_dir)
        if args.image not in images:
            raise CannotCheck(f"unknown image: {args.image}")
        image = images[args.image]
        if args.dry_run:
            print(f"DRY RUN: runbook {DOCUMENT}, image {args.image}, {image['instance_type']}, base {args.base}, run {args.run_id}")
            github_summary(f"Dry run for `{args.image}`: base `{args.base}`, {image['instance_type']}. No AWS call.")
            return EXIT_PASS
        import boto3  # only the real bake needs it

        ssm, ec2 = boto3.client("ssm"), boto3.client("ec2")
        source_ami = resolve_base(ec2, image, args.base)
    except CannotCheck as exc:
        print(f"BAKE CANNOT CHECK: {exc}")
        return EXIT_CANNOT_CHECK

    print(f"Bake {args.image} from {source_ami}")
    state = bake(ssm, ec2, image, source_ami, args.run_id)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"bake-state-{args.image}.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(state, indent=2))
    if state["ami"]:
        github_output(ami=state["ami"])
        github_summary(f"Baked `{args.image}`: `{state['ami']}` from `{source_ami}` (attempts: {state['attempts']}).")
        return EXIT_PASS
    github_summary(f"Bake of `{args.image}` failed: {state['failure']}")
    return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
