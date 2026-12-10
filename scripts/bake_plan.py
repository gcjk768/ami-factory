#!/usr/bin/env python3
"""Build the bake plan: one entry for each selected image, as a GitHub Actions matrix.

The release workflow starts one lane (a reusable workflow) for each entry.
`max-parallel` of the matrix is the number of lanes, so the account never
runs more builders than the capacity cap permits.

A GitHub matrix must not be empty. With no image, `has_images` is false and
the workflow runs one "nothing to bake" job in place of the lanes.

Exit codes: 0 plan written, 3 cannot read the images or the selection.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common import EXIT_CANNOT_CHECK, EXIT_PASS, ROOT, CannotCheck, github_output, github_summary, load_images


def plan(selected: list[str], images: dict[str, dict], base: str, lanes: int) -> dict:
    unknown = [name for name in selected if name not in images]
    if unknown:
        raise CannotCheck(f"unknown image(s) in the selection: {', '.join(unknown)}")
    include = [
        {
            "image": name,
            "group": images[name]["group"],
            "instance_type": images[name]["instance_type"],
            "base": base,
        }
        for name in sorted(set(selected))
    ]
    return {"include": include, "lanes": max(1, min(lanes, len(include) or 1))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--selected", required=True, help="JSON list of image names")
    parser.add_argument("--base", default="latest")
    parser.add_argument("--lanes", type=int, default=3, help="number of images to bake at the same time")
    parser.add_argument("--images-dir", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    args = parser.parse_args(argv)

    try:
        selected = json.loads(args.selected)
        if not isinstance(selected, list):
            raise CannotCheck("--selected must be a JSON list")
        result = plan(selected, load_images(args.images_dir), args.base, args.lanes)
    except (CannotCheck, ValueError) as exc:
        print(f"BAKE PLAN CANNOT CONTINUE: {exc}")
        return EXIT_CANNOT_CHECK

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "bake-plan.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    names = [entry["image"] for entry in result["include"]]
    print(f"Bake plan: {', '.join(names) or 'nothing to bake'}. Lanes: {result['lanes']}.")
    github_output(
        matrix=json.dumps({"include": result["include"]}),
        lanes=str(result["lanes"]),
        has_images=str(bool(names)).lower(),
    )
    table = ["### Bake plan", "", "| Image | Group | Instance type | Base |", "| --- | --- | --- | --- |"]
    table += [f"| {e['image']} | {e['group']} | {e['instance_type']} | {e['base']} |" for e in result["include"]]
    github_summary("\n".join(table) if names else "### Bake plan\n\nNothing to bake.")
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
