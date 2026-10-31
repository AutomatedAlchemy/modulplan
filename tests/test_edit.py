import difflib

import pytest

import modulplan_format as fmt
from test_format import GOOD, TABLE, read_example


def changed(before, after):
    return [line for line in difflib.ndiff(before.split("\n"), after.split("\n")) if line[0] in "+-"]


def test_exact_name_beats_substring():
    plan = fmt.parse(GOOD)
    assert fmt.find_module(plan, "statistik i").name == "Statistik I"
    assert fmt.find_module(plan, "Statistik II").name == "Statistik II"


def test_ambiguous_and_unknown_names_fail():
    plan = fmt.parse(GOOD)
    with pytest.raises(fmt.PlanError, match="matches 2 modules"):
        fmt.find_module(plan, "Statistik")
    with pytest.raises(fmt.PlanError, match="no module"):
        fmt.find_module(plan, "Physik")


def test_set_changes_one_line_only():
    before = read_example()
    after = fmt.set_module(before, "Ozeanchemie", status="ok", note="1,3")
    diff = changed(before, after)
    assert len(diff) == 2
    assert "| ok | 1,3 |" in diff[1]
    assert fmt.parse(after).problems == []


def test_set_keeps_comment_and_spacing_of_other_cells():
    before = GOOD.replace("| Statistik I | 10 |", "|   Statistik I   | 10 |") + "<!-- Hand -->\n"
    after = fmt.set_module(before, "Statistik I", note="1,0")
    assert "|   Statistik I   | 10 |" in after
    assert after.endswith("<!-- Hand -->\n")


def test_edits_keep_crlf_and_missing_final_newline():
    before = GOOD.replace("\n", "\r\n").rstrip("\r\n")
    after = fmt.set_module(before, "Statistik II", status="ok")
    assert after.count("\r\n") == before.count("\r\n")
    assert not after.endswith("\n")


def test_set_meta_changes_or_adds_one_line():
    after = fmt.set_meta(GOOD, "title", "Neu")
    assert len(changed(GOOD, after)) == 2 and "title: Neu" in after
    added = fmt.set_meta(GOOD, "stand", "2026-01-01")
    assert len(changed(GOOD, added)) == 1
    assert fmt.parse(added).stand == "2026-01-01"


def test_pipe_in_a_value_is_escaped():
    after = fmt.set_module(GOOD, "Statistik I", zusatz="a|b")
    assert fmt.find_module(fmt.parse(after), "Statistik I").note == "a|b"


def test_add_appends_to_the_section_table():
    after = fmt.add_module(GOOD, "1. Semester", "Neu", "5", "A, B")
    assert len(changed(GOOD, after)) == 1
    assert [m.name for m in fmt.parse(after).sections[0].modules][-1] == "Neu"


def test_add_creates_a_table_in_an_empty_section():
    before = GOOD + "\n## 2. Semester | SoSe\n"
    after = fmt.add_module(before, "2. Semester", "Neu", "5", "A, B")
    assert fmt.parse(after).sections[1].modules[0].name == "Neu"


def test_add_rejects_unknown_category_and_bad_ects():
    with pytest.raises(fmt.PlanError, match="unknown category"):
        fmt.add_module(GOOD, "1. Semester", "Neu", "5", "Nein")
    with pytest.raises(fmt.PlanError, match="must be a number"):
        fmt.add_module(GOOD, "1. Semester", "Neu", "viel", "A, B")


def test_remove_deletes_one_line():
    after = fmt.remove_module(GOOD, "Statistik II")
    assert len(changed(GOOD, after)) == 1


def test_move_moves_the_row_unchanged():
    before = GOOD + "\n## 2. Semester | SoSe\n\n" + TABLE + "| Andere | 5 | A, B | plan | | | |\n"
    row = "| Statistik II | 5 | A, B | plan | | | |"
    after = fmt.move_module(before, "Statistik II", "2. Semester")
    plan = fmt.parse(after)
    assert [m.name for m in plan.sections[1].modules] == ["Andere", "Statistik II"]
    assert len(changed(before, after)) == 2 and after.count(row) == 1


def test_move_to_own_section_fails():
    with pytest.raises(fmt.PlanError, match="already in"):
        fmt.move_module(GOOD, "Statistik II", "1. Semester")
