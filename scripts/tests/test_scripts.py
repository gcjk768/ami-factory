"""Unit tests of the pipeline scripts. Run: python -m pytest scripts/tests"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bake
import bake_plan
import capacity
import cve_gate
import release_choice
from common import ROOT, CannotCheck, load_images

IMAGES = load_images()
CSV_HEAD = "tool,version_match,affected,cve_ids,severity,note\n"


# --- images and the Run-workflow form ---------------------------------------


def test_each_script_of_each_image_is_a_file():
    for image in IMAGES.values():
        for script in image["scripts"]:
            assert (ROOT / "images" / script).is_file(), f"{image['name']}: {script}"


def test_each_image_and_group_is_in_the_run_workflow_form():
    form = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    for name, image in IMAGES.items():
        assert f"- {name}\n" in form, f"{name} is not in the image lists of release.yml"
        assert f"- {image['group']}\n" in form, f"group {image['group']} is not in release.yml"


def test_image_json_with_wrong_name_cannot_be_checked(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "image.json").write_text(json.dumps({**IMAGES["al2023-base"], "name": "b"}))
    with pytest.raises(CannotCheck):
        load_images(tmp_path)


def test_no_images_cannot_be_checked(tmp_path):
    with pytest.raises(CannotCheck):
        load_images(tmp_path)


# --- release_choice -----------------------------------------------------------


def test_changed_image_file_selects_that_image():
    assert release_choice.images_for_changed_files(["images/al2023-nginx/20-nginx.sh"], IMAGES) == ["al2023-nginx"]


def test_changed_common_script_selects_each_image_that_uses_it():
    assert release_choice.images_for_changed_files(["images/common/10-tools.sh"], IMAGES) == sorted(IMAGES)


def test_changed_file_out_of_images_selects_nothing():
    assert release_choice.images_for_changed_files(["README.md", "scripts/bake.py"], IMAGES) == []


def test_group_all_and_picks():
    assert release_choice.resolve("ubuntu", [], "latest", [], IMAGES)["images"] == ["ubuntu-base"]
    assert release_choice.resolve("all", [], "latest", [], IMAGES)["images"] == sorted(IMAGES)
    picked = release_choice.resolve("all", ["none", "al2023-base", ""], "previous-2", [], IMAGES)
    assert picked["images"] == ["al2023-base"]  # a picked image replaces the group choice


@pytest.mark.parametrize("base", ["latest", "previous", "previous-4", "ami-0123456789abcdef0", "2026-11-30"])
def test_good_base(base):
    assert release_choice.resolve("all", [], base, [], IMAGES)["base"] == base


@pytest.mark.parametrize(
    ("choice", "picks", "base"),
    [("all", ["no-such-image"], "latest"), ("no-such-group", [], "latest"), ("all", [], "previous-9"), ("all", [], "$(id)")],
)
def test_unknown_value_fails(choice, picks, base):
    with pytest.raises(release_choice.BadChoice):
        release_choice.resolve(choice, picks, base, [], IMAGES)


def test_release_choice_exit_codes(tmp_path, capsys):
    assert release_choice.main(["--images", "all"]) == 0
    assert '"al2023-base"' in capsys.readouterr().out
    assert release_choice.main(["--image", "no-such-image"]) == 1
    assert release_choice.main(["--images-dir", str(tmp_path)]) == 3


# --- cve_gate -----------------------------------------------------------------


def test_pinned_versions_ignores_comments():
    text = '# JQ_VERSION="1.6"\nJQ_VERSION="1.8.2"\n  export YQ_VERSION=4.54.3 # note\nOTHER=1\n'
    assert cve_gate.pinned_versions(text) == {"jq": "1.8.2", "yq": "4.54.3"}


def gate(tmp_path, script: str, csv_text: str | None, *extra: str) -> int:
    root = tmp_path / "images"
    (root / "one").mkdir(parents=True, exist_ok=True)
    (root / "one" / "image.json").write_text(json.dumps({**IMAGES["al2023-base"], "name": "one", "scripts": ["one/install.sh"]}))
    if script is not None:
        (root / "one" / "install.sh").write_text(script)
    csv_path = tmp_path / "cve.csv"
    if csv_text is not None:
        csv_path.write_text(csv_text)
    return cve_gate.main(["check", "--images-dir", str(root), "--scripts-root", str(root), "--csv", str(csv_path), "--out", str(tmp_path / "out"), *extra])  # fmt: skip


JQ_ROW = "jq,1.7,1.7,CVE-2023-50246;CVE-2023-50268,HIGH,update\n"


def test_cve_gate_passes_blocks_and_warns(tmp_path):
    assert gate(tmp_path, 'JQ_VERSION="1.8.2"\n', CSV_HEAD + JQ_ROW) == 0
    assert gate(tmp_path, 'JQ_VERSION="1.7"\n', CSV_HEAD + JQ_ROW) == 1
    assert "CVE-2023-50246" in (tmp_path / "out" / "cve-hits.csv").read_text()
    assert gate(tmp_path, 'JQ_VERSION="1.7"\n', CSV_HEAD + JQ_ROW, "--report-only") == 2


def test_cve_gate_wildcard_row(tmp_path):
    assert gate(tmp_path, "YQ_VERSION=4.12.0\n", CSV_HEAD + "yq,4.1[0-9].*,4.10-4.19,CVE-0000-0000,HIGH,sample\n") == 1


def test_cve_gate_cannot_check(tmp_path):
    assert gate(tmp_path, "JQ_VERSION=1.7\n", None) == 3  # no CSV
    assert gate(tmp_path, "JQ_VERSION=1.7\n", "tool,version\njq,1.7\n") == 3  # wrong columns
    assert gate(tmp_path, "JQ_VERSION=1.7\n", CSV_HEAD + "jq,,1.7,,HIGH,\n") == 3  # empty cells
    assert gate(tmp_path, "JQ_VERSION=1.7\n", CSV_HEAD + JQ_ROW, "--image", "no-such-image") == 3


def test_cve_gate_missing_script_cannot_check(tmp_path):
    assert gate(tmp_path, None, CSV_HEAD + JQ_ROW) == 3


def test_repository_images_pass_the_cve_gate(tmp_path):
    assert cve_gate.main(["check", "--out", str(tmp_path)]) == 0


# --- capacity and bake_plan ---------------------------------------------------


def test_lanes_fit_below_the_cap():
    assert capacity.lanes(quota=32, used=0, cap_percent=70, builder_vcpus=2, test_vcpus=2, wanted=10)["lanes"] == 5
    assert capacity.lanes(quota=32, used=16, cap_percent=70, builder_vcpus=2, test_vcpus=2, wanted=10)["lanes"] == 1
    assert capacity.lanes(quota=1000, used=0, cap_percent=70, builder_vcpus=2, test_vcpus=2, wanted=50)["lanes"] == 20
    assert capacity.lanes(quota=1000, used=0, cap_percent=70, builder_vcpus=2, test_vcpus=2, wanted=2)["lanes"] == 2


def test_no_room_stops_the_release():
    with pytest.raises(CannotCheck):
        capacity.lanes(quota=32, used=20, cap_percent=70, builder_vcpus=2, test_vcpus=2, wanted=1)
    assert capacity.main(["lanes", "--quota", "32", "--used", "20", "--wanted", "1"]) == 3


def test_bake_plan():
    result = bake_plan.plan(["ubuntu-base", "al2023-base", "al2023-base"], IMAGES, "latest", lanes=5)
    assert [entry["image"] for entry in result["include"]] == ["al2023-base", "ubuntu-base"]
    assert result["lanes"] == 2
    assert bake_plan.plan([], IMAGES, "latest", lanes=5) == {"include": [], "lanes": 1}
    with pytest.raises(CannotCheck):
        bake_plan.plan(["no-such-image"], IMAGES, "latest", lanes=1)


def test_bake_plan_output(tmp_path, capsys):
    assert bake_plan.main(["--selected", "[]", "--out", str(tmp_path)]) == 0
    assert "has_images=false" in capsys.readouterr().out
    assert bake_plan.main(["--selected", "not json", "--out", str(tmp_path)]) == 3


# --- bake: fake AWS clients ---------------------------------------------------


class FakeEc2:
    def __init__(self, images=(), builders=("i-builder",)):
        self.images, self.builders, self.terminated, self.filters = list(images), list(builders), [], None

    def describe_images(self, **kwargs):
        return {"Images": self.images}

    def describe_instances(self, Filters):
        self.filters = Filters
        return {"Reservations": [{"Instances": [{"InstanceId": i} for i in self.builders]}] if self.builders else []}

    def terminate_instances(self, InstanceIds):
        self.terminated += InstanceIds


def execution(status, ami="", failure=""):
    steps = [{"StepName": "launch", "StepStatus": "Success"}]
    if ami:
        steps.append({"StepName": "createImage", "StepStatus": "Success", "Outputs": {"ImageId": [ami]}})
    return {"AutomationExecutionStatus": status, "FailureMessage": failure, "StepExecutions": steps}


class FakeSsm:
    """Each start takes the next list of results; each poll takes the next result of that list."""

    def __init__(self, *runs):
        self.runs, self.started, self.stopped, self.current = list(runs), [], [], []

    def start_automation_execution(self, **kwargs):
        self.started.append(kwargs)
        self.current = list(self.runs.pop(0))
        return {"AutomationExecutionId": f"exec-{len(self.started)}"}

    def get_automation_execution(self, AutomationExecutionId):
        result = self.current.pop(0) if len(self.current) > 1 else self.current[0]
        if isinstance(result, BaseException):
            raise result
        return {"AutomationExecution": result}

    def stop_automation_execution(self, **kwargs):
        self.stopped.append(kwargs)


def run_bake(ssm, ec2, **kwargs):
    return bake.bake(ssm, ec2, IMAGES["al2023-base"], "ami-source", "run-1", sleep=lambda _: None, **kwargs)


def test_bake_success_gives_the_ami_and_terminates_the_builder():
    ssm, ec2 = FakeSsm([execution("InProgress"), execution("Success", ami="ami-new")]), FakeEc2()
    state = run_bake(ssm, ec2)
    assert state["ami"] == "ami-new" and state["attempts"] == 1
    assert ec2.terminated == ["i-builder"]
    assert ssm.started[0]["DocumentName"] == "ami-factory-bake"
    assert ssm.started[0]["Parameters"]["Image"] == ["al2023-base"]
    assert {"Name": "tag:RunId", "Values": ["run-1"]} in ec2.filters
    assert {"Name": "tag:Purpose", "Values": ["builder"]} in ec2.filters


def test_success_status_without_ami_is_a_failure():
    state = run_bake(FakeSsm([execution("Success")]), FakeEc2())
    assert state["ami"] == "" and state["attempts"] == 1


def test_failed_status_with_ami_keeps_the_ami():
    # The tag step failed after createImage: the AMI exists, so there is no second bake.
    state = run_bake(FakeSsm([execution("Failed", ami="ami-new", failure="tag step")]), FakeEc2())
    assert state["ami"] == "ami-new" and state["automation_status"] == "Failed"


def test_capacity_error_is_tried_again():
    ssm = FakeSsm([execution("Failed", failure="InsufficientInstanceCapacity: no t3.micro")], [execution("Success", ami="ami-new")])
    ec2 = FakeEc2()
    state = run_bake(ssm, ec2)
    assert state["ami"] == "ami-new" and state["attempts"] == 2
    assert ec2.terminated == ["i-builder", "i-builder"]  # cleanup after each attempt


def test_other_error_is_not_tried_again():
    ssm = FakeSsm([execution("Failed", failure="script exit code 1")], [execution("Success", ami="ami-new")])
    state = run_bake(ssm, FakeEc2())
    assert state["ami"] == "" and state["attempts"] == 1 and "exit code 1" in state["failure"]


def test_capacity_error_stops_after_the_last_attempt():
    ssm = FakeSsm(*[[execution("Failed", failure="InstanceLimitExceeded")]] * 3)
    assert run_bake(ssm, FakeEc2())["attempts"] == 3


def test_timeout_stops_the_runbook_and_terminates_the_builder():
    ssm, ec2 = FakeSsm([execution("InProgress")]), FakeEc2()
    state = run_bake(ssm, ec2, timeout=30, poll=15)
    assert state["automation_status"] == "TimedOut" and state["ami"] == ""
    assert ssm.stopped and ec2.terminated == ["i-builder"]


def test_cancelled_job_stops_the_runbook_and_terminates_the_builder():
    ssm, ec2 = FakeSsm([KeyboardInterrupt()]), FakeEc2()
    with pytest.raises(KeyboardInterrupt):
        run_bake(ssm, ec2)
    assert ssm.stopped[0]["AutomationExecutionId"] == "exec-1"
    assert ec2.terminated == ["i-builder"]


def test_no_builder_left_means_no_terminate_call():
    ec2 = FakeEc2(builders=())
    run_bake(FakeSsm([execution("Success", ami="ami-new")]), ec2)
    assert ec2.terminated == []


AMIS = [
    {"ImageId": "ami-3", "CreationDate": "2026-12-01T00:00:00.000Z"},
    {"ImageId": "ami-1", "CreationDate": "2026-10-01T00:00:00.000Z"},
    {"ImageId": "ami-2", "CreationDate": "2026-11-01T00:00:00.000Z"},
]


@pytest.mark.parametrize(
    ("base", "expected"),
    [("latest", "ami-3"), ("previous", "ami-2"), ("previous-2", "ami-1"), ("2026-11-15", "ami-2"), ("ami-0abc", "ami-0abc")],
)
def test_resolve_base(base, expected):
    assert bake.resolve_base(FakeEc2(images=AMIS), IMAGES["al2023-base"], base) == expected


@pytest.mark.parametrize("base", ["previous-3", "2026-01-01"])
def test_no_base_ami_cannot_be_checked(base):
    with pytest.raises(CannotCheck):
        bake.resolve_base(FakeEc2(images=AMIS), IMAGES["al2023-base"], base)


def test_dry_run_makes_no_aws_call(tmp_path):
    assert bake.main(["run", "--image", "al2023-base", "--run-id", "r1", "--dry-run", "--out", str(tmp_path)]) == 0
    assert bake.main(["run", "--image", "no-such-image", "--run-id", "r1", "--dry-run"]) == 3
