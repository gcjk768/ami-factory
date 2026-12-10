#!/usr/bin/env python3
"""Resolve the Run-workflow form to a list of images, a base AMI choice and a git ref.

The pipeline resolves the choice one time. Later jobs read the result and do
not compute it again.

Exit codes: 0 resolved, 1 unknown image, group or base value, 3 cannot read the images.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import EXIT_CANNOT_CHECK, EXIT_FAIL, EXIT_PASS, CannotCheck, github_output, groups, load_images

BASE = re.compile(r"^(latest|previous(-[2-4])?|ami-[0-9a-f]{8,17}|\d{4}-\d{2}-\d{2})$")


class BadChoice(Exception):
    """The form has a value that the pipeline does not know."""


def images_for_changed_files(changed: list[str], images: dict[str, dict]) -> list[str]:
    """An image is selected when one of its own files or one of its scripts changed."""
    selected = set()
    for path in changed:
        parts = Path(path).as_posix().split("/")
        if len(parts) < 2 or parts[0] != "images":
            continue
        relative = "/".join(parts[1:])
        if relative == "run.sh":
            selected.update(images)
        elif parts[1] in images:
            selected.add(parts[1])
        selected.update(name for name, image in images.items() if relative in image["scripts"])
    return sorted(selected)


def resolve(choice: str, picks: list[str], base: str, changed: list[str], images: dict[str, dict]) -> dict:
    picks = [p for p in picks if p and p != "none"]
    unknown = [p for p in picks if p not in images]
    if unknown:
        raise BadChoice(f"unknown image(s): {', '.join(unknown)}. Known: {', '.join(sorted(images))}")
    if not BASE.match(base):
        raise BadChoice(f"unknown base '{base}'. Use latest, previous, previous-2 to previous-4, an AMI ID or a date.")

    by_group = groups(images)
    if picks:  # one picked image replaces the group choice
        selected, reason = sorted(set(picks)), "picked images"
    elif choice == "all":
        selected, reason = sorted(images), "all images"
    elif choice == "changed-files":
        selected, reason = images_for_changed_files(changed, images), "changed files"
    elif choice in by_group:
        selected, reason = sorted(by_group[choice]), f"group {choice}"
    else:
        raise BadChoice(f"unknown choice '{choice}'. Use changed-files, all, or a group: {', '.join(sorted(by_group))}")
    return {"images": selected, "base": base, "reason": reason}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--images", default="changed-files", help="changed-files, all, or a group name")
    parser.add_argument("--image", action="append", default=[], help="one image; repeat for more; 'none' is ignored")
    parser.add_argument("--base", default="latest")
    parser.add_argument("--ref", default="", help="git ref of the scripts")
    parser.add_argument("--changed-files", type=Path, help="file with one changed path on each line")
    parser.add_argument("--images-dir", type=Path)
    args = parser.parse_args(argv)

    try:
        images = load_images(args.images_dir)
        changed = args.changed_files.read_text(encoding="utf-8").split() if args.changed_files else []
        result = resolve(args.images, args.image, args.base, changed, images)
    except (CannotCheck, OSError) as exc:
        print(f"CANNOT CHECK: {exc}")
        return EXIT_CANNOT_CHECK
    except BadChoice as exc:
        print(f"FAIL: {exc}")
        return EXIT_FAIL

    result["ref"] = args.ref
    print(f"Selected by {result['reason']}: {', '.join(result['images']) or 'no image'}. Base: {result['base']}.")
    github_output(sel_images=json.dumps(result["images"]), sel_base=result["base"], sel_ref=args.ref)
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
