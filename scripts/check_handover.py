"""Offline cross-checks for the handover snapshot. No OpenCode or network needed."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def table(file):
    for line in file.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\| [A-Z]+(?:-[A-Z]+)?-\d{3} \|", line):
            yield [item.strip() for item in line.split("|")[1:-1]]


def check_ui(review, instructions):
    """Catch stale checkout pins and mismatched archive versions before handoff."""
    version = review["candidate"]
    require(re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version), "UI version")
    path = f"ui-design/{version}/Lineament_UI_{version}.zip"
    for field in ("audit_commit", "design_commit", "original_commit"):
        pin = review[field]
        require(re.fullmatch(r"[a-f0-9]{40}", pin) and pin in instructions, field)
    require(f"blob/{review['original_commit']}/{path}" in instructions, "UI original")
    for field in ("archive_sha256", "catalog_sha256"):
        require(re.fullmatch(r"[a-f0-9]{64}", review[field]), field)
    require(f'$expected = "{review["archive_sha256"]}"' in instructions, "UI digest")
    require(
        review["status"] == "REVIEW" and f"{version} · REVIEW" in instructions,
        "UI status",
    )
    require(review["approved_groups"] == [f"UI-{g}" for g in "ABCDEF"], "shell scope")
    require(review["shell_ids"] == 35 and "35 ID" in instructions, "shell IDs")
    require(
        review["freeze_tag"] == f"ui-design/v{version}-shell.1"
        and review["freeze_tag"] in instructions,
        "shell tag",
    )
    for field, length in (("freeze_commit", 40), ("freeze_sha256", 64)):
        pin = review[field]
        require(
            re.fullmatch(f"[a-f0-9]{{{length}}}", pin) and pin in instructions, field
        )


def check_agent(name, header):
    """Require the exact portable primary permission blocks, including QA read-only."""
    actions = ["subagent", "edit", "shell"] if name == "ls-qa" else ["subagent"]
    expected = "".join(
        f'  - action: {action}\n    resource: "*"\n    effect: deny\n'
        for action in actions
    )
    require(
        header.splitlines()[2:]
        == ["mode: primary", "permissions:", *expected.splitlines()],
        name,
    )


def check_baseline(manifest, status, start):
    """Keep the current snapshot separate from links in historical notes."""
    baseline = manifest["baseline"]
    require(re.fullmatch(r"[a-f0-9]{40}", baseline), "integration SHA")
    runs = "https://github.com/NickBurk/Lineament-Studio/actions/runs/"
    for page in (status, start):
        require(baseline in page, "stale integration SHA")
        require(f"({runs}{manifest['core_ci']})" in page, "stale Core CI")
    require(f"({runs}{manifest['junit']})" in status, "stale JUnit")


def check(root=ROOT):
    data = root / "docs/handover"
    manifest = json.loads((data / "HANDOVER_MANIFEST.json").read_bytes())
    check_baseline(
        manifest,
        (data / "CURRENT_STATUS.md").read_text(encoding="utf-8").split("\n\n")[1],
        (data / "START_HERE.md").read_text(encoding="utf-8").split("\n\n")[2],
    )
    check_ui(manifest["ui_review"], (data / "UI_STATUS.md").read_text(encoding="utf-8"))
    for name in manifest["documents"]:
        require((data / name).is_file(), name)
    for page in [*data.glob("*.md"), root / "OPENCODE_MIGRATION_READY.md"]:
        for target in re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8")):
            if "://" not in target:
                require((page.parent / target).exists(), f"{page.name}: {target}")
    rules = json.loads((root / "opencode.json").read_bytes())
    deny = {"action": "subagent", "resource": "*", "effect": "deny"}
    require(rules["permissions"][-1] == deny, "delegation guard")
    require(rules["default_agent"] in manifest["agents"], "primary agent")
    for folder in ("agents", "commands"):
        files = list((root / ".opencode" / folder).glob("ls-*.md"))
        require(sorted(f.stem for f in files) == manifest[folder], folder)
        for file in files:
            meta = file.read_text(encoding="utf-8").split("---", 2)
            require(
                len(meta) == 3 and "description:" in meta[1] and meta[2].strip(),
                file.name,
            )
            if folder == "agents":
                check_agent(file.stem, meta[1])
            elif file.stem == "ls-ui-audit":
                for key in ("candidate", "freeze_tag"):
                    require(manifest["ui_review"][key] in meta[2], key)
    skills = set()
    for folder in (".agents", ".opencode"):
        for skill in (root / folder).glob("skills/*/SKILL.md"):
            key = skill.parent.name
            header = skill.read_text(encoding="utf-8").split("---", 2)[1]
            require(
                key not in skills
                and f"name: {key}\n" in header
                and "description:" in header,
                key,
            )
            skills.add(key)
    require(sorted(skills) == manifest["skills"], "skills")
    reference = {}
    for file in ("FUNCTIONAL_REQUIREMENTS.md", "NON_FUNCTIONAL_REQUIREMENTS.md"):
        for row in table(root / "01_REQUIREMENTS" / file):
            require(row[0] not in reference, row[0])
            reference[row[0]] = row
    states = {}
    for row in table(root / "12_PROJECT_CONTROL/REQUIREMENTS_TRACEABILITY.md"):
        states.setdefault(row[0], row[-1].strip("`"))
    observed = list(table(data / "REQUIREMENTS_STATUS.md"))
    require(
        len(observed) == len(reference) == 78
        and {r[0] for r in observed} == reference.keys(),
        "requirement coverage",
    )
    for row in observed:
        key = row[0]
        require(
            len(row) == 12 and row[1] == reference[key][1] and row[3] == states[key],
            key,
        )
        if not key.startswith("NFR-"):
            require(row[2] == reference[key][2], key)
        for test in row[7].split():
            require(test == "—" or (root / test).is_file(), test)
    catalog = json.loads((data / "ALGORITHM_CATALOG.json").read_bytes())
    require(catalog["baseline"] == manifest["baseline"], "algorithm baseline")
    names = set()
    for method in catalog["algorithms"]:
        key = method["inventory_id"]
        require(key not in names and method["tests"] and method["modules"], key)
        names.add(key)
        for path in method["modules"] + method["tests"]:
            require((root / path).is_file(), path)
        require(set(method["worker_profiles"]) <= catalog["profiles"].keys(), key)
    require(sorted(names) == manifest["algorithms"], "algorithm coverage")
    print(
        f"{len(reference)} requirements, {len(names)} method profiles, {len(skills)} skills checked"
    )


if __name__ == "__main__":
    check()
