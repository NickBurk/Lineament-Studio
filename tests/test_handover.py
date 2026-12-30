"""Confirm the portable handover package can be checked without an agent."""

from scripts.check_handover import check, table


def test_handover_links_and_coverage():
    check()


def test_table_excludes_broad_or_ambiguous_mappings(tmp_path):
    source = tmp_path / "matrix.md"
    source.write_text(
        "| ID | status |\n| NFR-UX-002 | example |\n"
        "| PRE-001 / PRE-002 | grouped |\n| STR-001 | exact |\n",
        encoding="utf-8",
    )
    assert list(table(source)) == [["NFR-UX-002", "example"], ["STR-001", "exact"]]


def test_windows_setup_checks_installed_packages_without_source_injection():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    command = "uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core"
    script = (root / "scripts/setup_handover.ps1").read_text(encoding="utf-8")
    assert command in script
    assert script.index("-I -c") < script.index("if ($Smoke)")
    assert "import lineament_core, lineament_desktop" in script
    for name in ("START_HERE", "ENVIRONMENT_SETUP"):
        assert command in (root / f"docs/handover/{name}.md").read_text(
            encoding="utf-8"
        )


def test_ui_instructions_reject_stale_pins():
    import json
    from pathlib import Path

    import pytest

    from scripts.check_handover import check_ui

    root = Path(__file__).resolve().parents[1] / "docs/handover"
    review = json.loads((root / "HANDOVER_MANIFEST.json").read_bytes())["ui_review"]
    instructions = (root / "UI_STATUS.md").read_text(encoding="utf-8")
    for field in (
        "audit_commit",
        "design_commit",
        "original_commit",
        "archive_sha256",
        "freeze_tag",
        "freeze_sha256",
        "freeze_commit",
    ):
        with pytest.raises(ValueError):
            check_ui(
                review, instructions.replace(review[field], "0" * len(review[field]))
            )
    with pytest.raises(ValueError):
        check_ui(review, instructions.replace("REVIEW", "APPROVED"))
    for change in (
        {"status": "FROZEN"},
        {"approved_groups": [*review["approved_groups"], "UI-G"]},
        {"shell_ids": 145},
    ):
        with pytest.raises(ValueError):
            check_ui({**review, **change}, instructions)


def test_reviewer_permissions_are_independent():
    from pathlib import Path

    import pytest

    from scripts.check_handover import check_agent

    root = Path(__file__).resolve().parents[1]
    header = (
        (root / ".opencode/agents/ls-qa.md")
        .read_text(encoding="utf-8")
        .split("---", 2)[1]
    )
    for action in ("edit", "shell", "subagent"):
        rule = f'  - action: {action}\n    resource: "*"\n    effect: deny\n'
        for unsafe in ("", rule.replace("deny", "allow"), rule.replace("*", "*.md")):
            with pytest.raises(ValueError):
                check_agent("ls-qa", header.replace(rule, unsafe))


def test_handover_rejects_stale_integration_evidence():
    import pytest

    from scripts.check_handover import check_baseline

    sha = "a" * 40
    manifest = {"baseline": sha, "core_ci": 123, "junit": 456}
    url = "https://github.com/NickBurk/Lineament-Studio/actions/runs/"
    status = f"{sha} [CI]({url}123) [JUnit]({url}456)"
    start = f"{sha} [CI]({url}123)"
    check_baseline(manifest, status, start)
    for stale, entry in [
        (status.replace(sha, "b" * 40), start),
        (status.replace("456", "4567"), start),
        (status.replace("123", "124"), start),
        (status, start.replace(sha, "c" * 40)),
        (status, start.replace("123", "1230")),
    ]:
        with pytest.raises(ValueError):
            check_baseline(manifest, stale, entry)
