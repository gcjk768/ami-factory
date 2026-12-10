#!/usr/bin/env python3
"""CVE gate: stop an image that installs a tool version with a known vulnerability.

The gate reads the install scripts that the builder will run (a folder: the
repository, or a copy of the S3 userdata), finds the pinned versions
(NAME_VERSION="1.2.3" lines; comment lines do not count) and compares them
with data/cve_findings.csv.

There is no switch to turn the gate off. To unblock an image, change the
pinned version or the CSV row in a pull request.

Exit codes: 0 no hit, 1 hit (blocks this image), 2 hit in report-only mode,
3 cannot check (a script or the CSV is missing).
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import re
import sys
from pathlib import Path

from common import EXIT_CANNOT_CHECK, EXIT_FAIL, EXIT_PASS, EXIT_WARN, ROOT, CannotCheck, github_summary, load_images

PINNED = re.compile(r"""^\s*(?:export\s+|readonly\s+)?([A-Z][A-Z0-9_]*)_VERSION=["']?([^"'\s#]+)""")
CSV_COLUMNS = ["tool", "version_match", "affected", "cve_ids", "severity", "note"]
HIT_COLUMNS = ["image", "script", "tool", "version", "cve_ids", "severity", "affected", "note"]


def pinned_versions(text: str) -> dict[str, str]:
    """Return {tool: version} from NAME_VERSION=value lines. A comment line does not count."""
    versions = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = PINNED.match(line)
        if match:
            versions[match.group(1).lower().replace("_", "-")] = match.group(2)
    return versions


def load_findings(path: Path) -> list[dict]:
    try:
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != CSV_COLUMNS:
                raise CannotCheck(f"{path}: the columns must be {', '.join(CSV_COLUMNS)}")
            rows = list(reader)
    except OSError as exc:
        raise CannotCheck(f"cannot read {path}: {exc}") from None
    for number, row in enumerate(rows, start=2):
        if not row["tool"] or not row["version_match"] or not row["cve_ids"]:
            raise CannotCheck(f"{path} line {number}: tool, version_match and cve_ids are necessary")
    return rows


def check_image(image: dict, scripts_root: Path, findings: list[dict]) -> list[dict]:
    hits = []
    for script in image["scripts"]:
        path = scripts_root / script
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            raise CannotCheck(f"image {image['name']}: script not found: {path}") from None
        for tool, version in pinned_versions(text).items():
            for row in findings:
                if row["tool"].lower() == tool and fnmatch.fnmatchcase(version, row["version_match"]):
                    hits.append({**{k: row[k] for k in ("cve_ids", "severity", "affected", "note")},
                                 "image": image["name"], "script": script, "tool": tool, "version": version})  # fmt: skip
    return hits


def write_reports(hits: list[dict], checked: list[str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "cve-hits.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HIT_COLUMNS)
        writer.writeheader()
        writer.writerows(hits)
    lines = [f"### CVE gate: {', '.join(checked)}", ""]
    if hits:
        lines += ["| Image | Tool | Version | CVE | Severity | Note |", "| --- | --- | --- | --- | --- | --- |"]
        lines += [f"| {h['image']} | {h['tool']} | {h['version']} | {h['cve_ids']} | {h['severity']} | {h['note']} |" for h in hits]
    else:
        lines.append("No pinned tool version has a known vulnerability.")
    markdown = "\n".join(lines)
    (out_dir / "cve-hits.md").write_text(markdown + "\n", encoding="utf-8")
    github_summary(markdown)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["check"])
    parser.add_argument("--image", action="append", default=[], help="image to check; repeat for more; none: all images")
    parser.add_argument("--scripts-root", type=Path, default=ROOT / "images", help="folder with the install scripts")
    parser.add_argument("--images-dir", type=Path, help="folder with the image.json files (default: images/)")
    parser.add_argument("--csv", type=Path, default=ROOT / "data" / "cve_findings.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--report-only", action="store_true", help="a hit gives exit code 2, not 1")
    args = parser.parse_args(argv)

    try:
        images = load_images(args.images_dir)
        unknown = [name for name in args.image if name not in images]
        if unknown:
            raise CannotCheck(f"unknown image(s): {', '.join(unknown)}")
        names = args.image or sorted(images)
        findings = load_findings(args.csv)
        hits = [hit for name in names for hit in check_image(images[name], args.scripts_root, findings)]
    except CannotCheck as exc:
        print(f"CVE GATE CANNOT CHECK: {exc}")
        return EXIT_CANNOT_CHECK

    write_reports(hits, names, args.out)
    for hit in hits:
        print(f"HIT {hit['image']}: {hit['tool']} {hit['version']} in {hit['script']}: {hit['cve_ids']} ({hit['severity']})")
    if not hits:
        print(f"CVE gate passed for: {', '.join(names)}")
        return EXIT_PASS
    blocked = sorted({hit["image"] for hit in hits})
    print(f"CVE gate: {len(hits)} hit(s) in {', '.join(blocked)}")
    return EXIT_WARN if args.report_only else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
