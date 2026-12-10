#!/usr/bin/env python3
"""EC2 capacity cap: size the bake and test lanes to the vCPU room in the account.

The cap is a percentage of the On-Demand vCPU quota. Running instances of
other workloads count as used. One lane needs one builder and one test instance.

Exit codes: 0 lanes sized, 3 no room for one builder and one test instance
(the release stops before it uploads or starts anything).

Milestone 5 adds --from-aws (Service Quotas and EC2). This version takes the
numbers as arguments, so the sizing rule has unit tests.
"""

from __future__ import annotations

import argparse
import json
import sys

from common import EXIT_CANNOT_CHECK, EXIT_PASS, CannotCheck, github_output

MAX_LANES = 20


def lanes(quota: int, used: int, cap_percent: int, builder_vcpus: int, test_vcpus: int, wanted: int) -> dict:
    """Return the number of lanes that fit below the cap."""
    if quota <= 0 or not 0 < cap_percent <= 100 or builder_vcpus <= 0 or test_vcpus <= 0:
        raise CannotCheck("quota, cap percent and vCPU sizes must be positive numbers")
    allowed = quota * cap_percent // 100
    room = allowed - used
    per_lane = builder_vcpus + test_vcpus
    fit = room // per_lane
    if fit < 1:
        raise CannotCheck(
            f"no room for one builder and one test instance: quota {quota} vCPU, cap {cap_percent}% = {allowed}, "
            f"in use {used}, one lane needs {per_lane}"
        )
    count = max(1, min(fit, wanted, MAX_LANES))
    return {"lanes": count, "quota": quota, "allowed": allowed, "used": used, "room": room, "per_lane": per_lane}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["lanes"])
    parser.add_argument("--quota", type=int, required=True, help="On-Demand vCPU quota of the account")
    parser.add_argument("--used", type=int, required=True, help="vCPUs of all running instances")
    parser.add_argument("--cap-percent", type=int, default=70)
    parser.add_argument("--builder-vcpus", type=int, default=2)
    parser.add_argument("--test-vcpus", type=int, default=2)
    parser.add_argument("--wanted", type=int, required=True, help="number of images in the plan")
    args = parser.parse_args(argv)

    try:
        result = lanes(args.quota, args.used, args.cap_percent, args.builder_vcpus, args.test_vcpus, max(args.wanted, 1))
    except CannotCheck as exc:
        print(f"CAPACITY CANNOT CONTINUE: {exc}")
        return EXIT_CANNOT_CHECK
    print(json.dumps(result))
    github_output(lanes=str(result["lanes"]))
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
