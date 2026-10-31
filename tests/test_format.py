import os

import modulplan_format as fmt
from conftest import ROOT

EXAMPLE = os.path.join(ROOT, "examples", "beispiel.md")

HEAD = """---
title: T
total: 15
categories:
  Fach & Mehr: "#112233"
  A, B: "#445566"
---
"""
TABLE = "| Modul | ECTS | Kategorie | Status | Note | Zusatz | Plakette |\n|---|---|---|---|---|---|---|\n"
GOOD = HEAD + "\n## 1. Semester | WS\n\n" + TABLE + "| Statistik I | 10 | Fach & Mehr | ok | 2,3 | | |\n| Statistik II | 5 | A, B | plan | | | |\n"


def messages(text):
    return [(p.line, p.message) for p in fmt.parse(text).problems]


def read_example():
    with open(EXAMPLE, encoding="utf-8") as f:
        return f.read()


def test_example_is_valid():
    plan = fmt.parse(read_example())
    assert plan.problems == []
    assert plan.planned_total() == plan.total == 180
    assert [s.puffer for s in plan.sections] == [False] * 6 + [True]
    assert plan.ects("ok") == 77.5


def test_good_plan_reads_categories_with_punctuation():
    plan = fmt.parse(GOOD)
    assert plan.problems == []
    assert list(plan.categories) == ["Fach & Mehr", "A, B"]
    assert plan.sections[0].modules[0].ects == 10


def test_decimal_comma_and_point():
    assert fmt.parse_number("12,5") == fmt.parse_number("12.5") == 12.5
    assert fmt.parse_number("viel") is None
    assert fmt.parse_number("nan") is None


def test_wrong_sum_names_the_total_line():
    text = GOOD.replace("total: 15", "total: 180")
    assert messages(text) == [(3, "modules add up to 15 ECTS, total says 180")]
    assert fmt.parse(text).problems[0].renderable


def test_unknown_status_and_category_name_their_row():
    bad = GOOD.replace("| ok |", "| open |").replace("| A, B |", "| Nein |")
    found = messages(bad)
    assert any(line == 13 and "unknown status 'open'" in msg for line, msg in found)
    assert any(line == 14 and "unknown category 'Nein'" in msg for line, msg in found)
    assert not any(p.renderable for p in fmt.parse(bad).problems if p.line in (13, 14))


def test_frontmatter_rejects_unknown_key_with_line():
    found = messages(GOOD.replace("title: T", "title: T\ncolour: rot"))
    assert (3, "unknown frontmatter key 'colour'") in found


def test_frontmatter_rejects_bad_colour_and_unreadable_line():
    assert any("needs a colour" in m for _, m in messages(GOOD.replace('"#112233"', "blau")))
    assert any(line == 2 and "cannot read" in m for line, m in messages(GOOD.replace("title: T", "title T")))


def test_missing_frontmatter_and_total():
    assert messages("## A\n")[0] == (1, "the file must start with a '---' frontmatter block")
    assert any("needs 'total'" in m for _, m in messages(GOOD.replace("total: 15\n", "")))


def test_table_problems_have_lines():
    assert any("columns must be" in m for _, m in messages(GOOD.replace("| Plakette |", "| Badge |")))
    assert any("has 2 cells" in m for _, m in messages(GOOD + "| nur | zwei |\n"))
    assert any("outside" in m for _, m in messages(HEAD + TABLE))


def test_today_after_must_name_a_semester():
    assert any("today_after" in m for _, m in messages(GOOD.replace("title: T", "title: T\ntoday_after: 9. Semester")))


def test_puffer_is_not_counted_and_may_be_empty_cells():
    text = GOOD + "\n## Puffer | spaeter | puffer | Frist\n\n" + TABLE + "| Reserve | | | | | | |\n"
    plan = fmt.parse(text)
    assert plan.problems == []
    assert plan.sections[1].note == "Frist"
    assert plan.planned_total() == 15
    assert plan.sections[1].modules[0].status == "plan"


def test_comment_tables_are_ignored():
    assert fmt.parse(GOOD + "<!--\n| kein | Tisch |\n-->\n").problems == []


def test_br_makes_lines_and_a_plain_name():
    assert fmt.plain_label("Bio-<br>chemie I") == "Biochemie I"
    assert fmt.plain_label("Statistik<br/>I") == "Statistik I"
    assert fmt.label_lines("a<br>b") == ["a", "b"]
