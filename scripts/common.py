"""Shared helpers for the pipeline scripts.

Exit code convention for every gate:
  0 pass, 1 fail (blocks), 2 warning (continues), 3 cannot check (blocks).
A gate that cannot read its input must not pass.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_WARN = 2
EXIT_CANNOT_CHECK = 3

ROOT = Path(__file__).resolve().parents[1]
IMAGE_KEYS = {"name", "group", "base_ami", "instance_type", "scripts"}


class CannotCheck(Exception):
    """A gate cannot read an input. The caller exits with EXIT_CANNOT_CHECK."""


def load_images(images_dir: Path | None = None) -> dict[str, dict]:
    """Read every images/<image>/image.json. The folder name is the image name."""
    images_dir = images_dir or ROOT / "images"
    images: dict[str, dict] = {}
    for path in sorted(images_dir.glob("*/image.json")):
        try:
            image = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise CannotCheck(f"{path} is not valid JSON: {exc}") from None
        missing = IMAGE_KEYS - set(image)
        if missing:
            raise CannotCheck(f"{path} has no {sorted(missing)}")
        if image["name"] != path.parent.name:
            raise CannotCheck(f"{path}: the name '{image['name']}' is not the folder name")
        images[image["name"]] = image
    if not images:
        raise CannotCheck(f"no image.json found below {images_dir}")
    return images


def groups(images: dict[str, dict]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name, image in images.items():
        result.setdefault(image["group"], []).append(name)
    return result


def github_output(**values: str) -> None:
    """Give values to later steps. On a computer this prints them."""
    target = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{key}={value}" for key, value in values.items()]
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))


def github_summary(markdown: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")
