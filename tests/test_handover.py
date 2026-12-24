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
