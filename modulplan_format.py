"""Parser and line editor for plan.md files. Standard library only.

The parser never rewrites a file. The editors change only the lines they have
to, so comments and manual formatting stay as they were.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

STATUSES = ("ok", "offen", "plan")
STRIP_KINDS = ("fail", "back", "part", "info")
MODULE_COLUMNS = ("Modul", "ECTS", "Kategorie", "Status", "Note", "Zusatz", "Plakette")
STRIP_COLUMNS = ("Streifen", "Text", "Kategorie")
LANGS = ("de", "en")
SCALAR_KEYS = ("title", "subtitle", "stand", "quelle", "total", "lang", "today_after", "schnitt")

_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_SEPARATOR = re.compile(r"^\|?(\s*:?-+:?\s*\|)*\s*:?-+:?\s*\|?$")
_META_ITEM = re.compile(r"""^(?:"([^"]+)"|'([^']+)'|([^:]+)):\s*(.*)$""")


class PlanError(Exception):
    """An edit cannot be applied. The message says why."""


@dataclass
class Problem:
    line: int
    message: str
    renderable: bool = False  # True: `render` warns and goes on; `validate` still fails


@dataclass
class Module:
    label: str
    ects: Optional[float]
    category: str
    status: str
    grade: str
    note: str
    badge: str
    line: int

    @property
    def name(self) -> str:
        return plain_label(self.label)


@dataclass
class Strip:
    kind: str
    text: str
    category: str
    line: int


@dataclass
class Section:
    title: str
    term: str
    puffer: bool
    note: str
    line: int
    modules: List[Module] = field(default_factory=list)
    strips: List[Strip] = field(default_factory=list)
    table_end: int = 0  # line of the last row of the last module table

    def ects(self, status: str) -> float:
        return sum(m.ects or 0 for m in self.modules if m.status == status)


@dataclass
class Plan:
    title: str = ""
    subtitle: str = ""
    stand: str = ""
    quelle: str = ""
    schnitt: str = ""
    total: float = 0
    lang: str = "de"
    today_after: str = ""
    footnotes: List[str] = field(default_factory=list)
    categories: Dict[str, str] = field(default_factory=dict)
    sections: List[Section] = field(default_factory=list)
    problems: List[Problem] = field(default_factory=list)
    key_lines: Dict[str, int] = field(default_factory=dict)

    def counted(self) -> List[Section]:
        return [s for s in self.sections if not s.puffer]

    def ects(self, status: str) -> float:
        return sum(s.ects(status) for s in self.counted())

    def planned_total(self) -> float:
        return sum(self.ects(status) for status in STATUSES)


def plain_label(label: str) -> str:
    """The name without line breaks: 'Bio-<br>chemie I' becomes 'Biochemie I'."""
    return re.sub(r"\s+", " ", _BR.sub(" ", re.sub(r"-\s*<br\s*/?>\s*", "", label, flags=re.I))).strip()


def label_lines(label: str) -> List[str]:
    return [part.strip() for part in _BR.split(label) if part.strip()]


def parse_number(text: str) -> Optional[float]:
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return value if value == value and value not in (float("inf"), float("-inf")) else None


# --- table rows -------------------------------------------------------------------

def _cell_spans(row: str) -> List[Tuple[int, int]]:
    """Start and end of each cell in a row that begins with a pipe."""
    pipes = [i for i, c in enumerate(row) if c == "|" and (i == 0 or row[i - 1] != "\\")]
    if len(row.rstrip()) - 1 != pipes[-1]:
        pipes.append(len(row.rstrip()))
    return [(a + 1, b) for a, b in zip(pipes, pipes[1:])]


def split_row(row: str) -> List[str]:
    return [row[a:b].strip().replace("\\|", "|") for a, b in _cell_spans(row)]


def _replace_cell(row: str, index: int, value: str) -> str:
    start, end = _cell_spans(row)[index]
    return f"{row[:start]} {_escape_cell(value)} {row[end:]}"


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _format_row(cells) -> str:
    return "| " + " | ".join(_escape_cell(str(c)) for c in cells) + " |"


# --- parsing ----------------------------------------------------------------------

def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_frontmatter(lines: List[str], plan: Plan) -> int:
    """Read the header. Returns the index of the first line after it."""
    if not lines or lines[0].strip() != "---":
        plan.problems.append(Problem(1, "the file must start with a '---' frontmatter block"))
        return 0
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        plan.problems.append(Problem(1, "frontmatter has no closing '---'"))
        return 0
    block = None
    seen = set()
    for i in range(1, end):
        number, raw = i + 1, lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t":
            _parse_block_item(raw.strip(), block, number, plan)
            continue
        match = _META_ITEM.match(raw)
        if not match:
            plan.problems.append(Problem(number, f"cannot read frontmatter line: {raw.strip()!r}"))
            block = None
            continue
        key = match.group(3) or match.group(1) or match.group(2)
        key, value = key.strip(), _unquote(match.group(4))
        block = None
        if key in seen:
            plan.problems.append(Problem(number, f"frontmatter key {key!r} appears twice"))
        seen.add(key)
        plan.key_lines[key] = number
        if key in ("footnotes", "categories"):
            if value:
                plan.problems.append(Problem(number, f"{key} takes indented lines below it, not a value"))
            block = key
        elif key in SCALAR_KEYS:
            _set_scalar(plan, key, value, number)
        else:
            plan.problems.append(Problem(number, f"unknown frontmatter key {key!r}"))
    if "total" not in seen:
        plan.problems.append(Problem(1, "frontmatter needs 'total', the ECTS the degree requires"))
    return end + 1


def _parse_block_item(item: str, block: Optional[str], number: int, plan: Plan) -> None:
    if block == "footnotes" and item.startswith("- "):
        plan.footnotes.append(_unquote(item[2:]))
    elif block == "categories":
        match = _META_ITEM.match(item)
        name = match and (match.group(1) or match.group(2) or match.group(3)).strip()
        colour = match and _unquote(match.group(4))
        if not match:
            plan.problems.append(Problem(number, f"expected 'Name: \"#RRGGBB\"', got {item!r}"))
        elif not _COLOUR.match(colour):
            plan.problems.append(Problem(number, f"category {name!r} needs a colour like \"#8DB3E8\", got {colour!r}"))
        else:
            plan.categories[name] = colour
    else:
        plan.problems.append(Problem(number, f"cannot read frontmatter line: {item!r}"))


def _set_scalar(plan: Plan, key: str, value: str, number: int) -> None:
    if key == "total":
        total = parse_number(value)
        if total is None or total <= 0:
            plan.problems.append(Problem(number, f"total must be a positive number, got {value!r}"))
        else:
            plan.total = total
    elif key == "lang" and value not in LANGS:
        plan.problems.append(Problem(number, f"lang must be one of {', '.join(LANGS)}, got {value!r}"))
    elif key == "stand" and not _is_iso_date(value):
        plan.problems.append(Problem(number, f"stand must be a date like 2026-10-31, got {value!r}"))
    else:
        setattr(plan, key, value)


def _is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _parse_heading(text: str, number: int, plan: Plan) -> Section:
    parts = [p.strip() for p in text.split("|")]
    title, term = parts[0], parts[1] if len(parts) > 1 else ""
    flag = parts[2] if len(parts) > 2 else ""
    note = parts[3] if len(parts) > 3 else ""
    if flag not in ("", "puffer") or len(parts) > 4:
        plan.problems.append(Problem(number, "a section heading is '## Title | Term' or '## Title | Term | puffer | Note'"))
    if any(s.title == title for s in plan.sections):
        plan.problems.append(Problem(number, f"section {title!r} appears twice"))
    return Section(title=title, term=term, puffer=flag == "puffer", note=note, line=number)


def _parse_module(cells: List[str], section: Section, number: int, plan: Plan) -> None:
    label, ects_text, category, status, grade, note, badge = cells
    if not plain_label(label):
        plan.problems.append(Problem(number, "module name is empty"))
    ects = parse_number(ects_text) if ects_text else None
    if ects_text and (ects is None or ects < 0):
        plan.problems.append(Problem(number, f"ECTS must be a number, got {ects_text!r}"))
        ects = None
    if not ects_text and not section.puffer:
        plan.problems.append(Problem(number, f"{plain_label(label)!r} has no ECTS"))
    if category not in plan.categories and (category or not section.puffer):
        known = ", ".join(plan.categories) or "none defined"
        plan.problems.append(Problem(number, f"unknown category {category!r} (frontmatter has: {known})"))
    if section.puffer and not status:
        status = "plan"
    if status not in STATUSES:
        plan.problems.append(Problem(number, f"unknown status {status!r}, use {', '.join(STATUSES)}"))
    elif grade and status != "ok":
        plan.problems.append(Problem(number, f"{plain_label(label)!r} has a grade but status {status!r}", True))
    section.modules.append(Module(label, ects, category, status, grade, note, badge, number))


def _parse_strip(cells: List[str], section: Section, number: int, plan: Plan) -> None:
    kind, text, category = cells
    if kind not in STRIP_KINDS:
        plan.problems.append(Problem(number, f"unknown strip kind {kind!r}, use {', '.join(STRIP_KINDS)}"))
    if not text:
        plan.problems.append(Problem(number, "strip has no text"))
    if category and category not in plan.categories:
        plan.problems.append(Problem(number, f"unknown category {category!r} in a strip"))
    section.strips.append(Strip(kind, text, category, number))


def _parse_table(lines: List[str], start: int, section: Optional[Section], plan: Plan) -> int:
    """Read the table at index start. Returns the index of the first line after it."""
    end = start
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    number = start + 1
    if section is None:
        plan.problems.append(Problem(number, "table outside a '## ' section"))
        return end
    header = tuple(split_row(lines[start].strip()))
    if header not in (MODULE_COLUMNS, STRIP_COLUMNS):
        plan.problems.append(Problem(number, "table columns must be exactly "
                                     f"{' | '.join(MODULE_COLUMNS)} or {' | '.join(STRIP_COLUMNS)}"))
        return end
    if start + 1 >= end or not _SEPARATOR.match(lines[start + 1].strip()):
        plan.problems.append(Problem(number + 1, "the line below the table header must be |---|---|"))
        return end
    is_module = header == MODULE_COLUMNS
    for i in range(start + 2, end):
        cells = split_row(lines[i].strip())
        if len(cells) != len(header):
            plan.problems.append(Problem(i + 1, f"row has {len(cells)} cells, the table has {len(header)}"))
        elif is_module:
            _parse_module(cells, section, i + 1, plan)
        else:
            _parse_strip(cells, section, i + 1, plan)
    if is_module:
        section.table_end = end
    return end


def parse(text: str) -> Plan:
    plan = Plan()
    lines = [line.rstrip("\r") for line in text.split("\n")]
    index = _parse_frontmatter(lines, plan)
    section = None
    in_comment = False
    while index < len(lines):
        line = lines[index]
        if in_comment or line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            index += 1
        elif line.startswith("## "):
            section = _parse_heading(line[3:], index + 1, plan)
            plan.sections.append(section)
            index += 1
        elif line.lstrip().startswith("|"):
            index = _parse_table(lines, index, section, plan)
        else:
            index += 1
    _check_plan(plan)
    return plan


def _check_plan(plan: Plan) -> None:
    counted = plan.planned_total()
    if plan.total and counted != plan.total:
        plan.problems.append(Problem(plan.key_lines["total"], f"modules add up to {counted:g} ECTS, total says {plan.total:g}", True))
    if plan.today_after and plan.today_after not in {s.title for s in plan.counted()}:
        plan.problems.append(Problem(plan.key_lines["today_after"], f"today_after names no semester: {plan.today_after!r}"))
    plan.problems.sort(key=lambda p: p.line)


# --- finding things ---------------------------------------------------------------

def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _choose(query: str, candidates: List[Tuple[str, object]], what: str):
    """The one candidate that matches exactly, else the one containing the query."""
    wanted = _norm(query)
    hits = [c for c in candidates if _norm(c[0]) == wanted]
    if not hits:
        hits = [c for c in candidates if wanted in _norm(c[0])]
    if len(hits) == 1:
        return hits[0][1]
    if not hits:
        raise PlanError(f"no {what} matches {query!r}")
    names = "; ".join(c[0] for c in hits)
    raise PlanError(f"{query!r} matches {len(hits)} {what}s: {names}. Use more of the name.")


def find_module(plan: Plan, query: str) -> Module:
    return _choose(query, [(m.name, m) for s in plan.sections for m in s.modules], "module")


def find_section(plan: Plan, query: str) -> Section:
    return _choose(query, [(s.title, s) for s in plan.sections], "section")


# --- edits ------------------------------------------------------------------------

def _eol(line: str) -> str:
    return "\r" if line.endswith("\r") else ""


def set_module(text: str, query: str, **fields: Optional[str]) -> str:
    """Change cells of one module row. Keys are column names in lower case."""
    plan = parse(text)
    module = find_module(plan, query)
    lines = text.split("\n")
    raw = lines[module.line - 1]
    row = raw.rstrip("\r")
    for key, value in fields.items():
        if value is None:
            continue
        column = key.capitalize() if key != "ects" else "ECTS"
        row = _replace_cell(row, MODULE_COLUMNS.index(column), value)
    lines[module.line - 1] = row + _eol(raw)
    return "\n".join(lines)


def set_meta(text: str, key: str, value: str) -> str:
    """Change one frontmatter scalar, or add it above the closing '---'."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r").strip() != "---":
        raise PlanError("the file has no frontmatter block")
    for i in range(1, len(lines)):
        stripped = lines[i].rstrip("\r")
        if stripped.strip() == "---":
            lines.insert(i, f"{key}: {value}{_eol(lines[i])}")
            return "\n".join(lines)
        if re.match(rf"{re.escape(key)}\s*:", stripped):
            lines[i] = f"{key}: {value}{_eol(lines[i])}"
            return "\n".join(lines)
    raise PlanError("frontmatter has no closing '---'")


def _insert_row(lines: List[str], section: Section, row: str) -> None:
    eol = _eol(lines[section.line - 1])
    if section.table_end:
        lines.insert(section.table_end, row + eol)
        return
    block = ["", _format_row(MODULE_COLUMNS), "|" + "---|" * len(MODULE_COLUMNS), row]
    following = lines[section.line] if section.line < len(lines) else ""
    if following.strip():
        block.append("")
    lines[section.line:section.line] = [item + eol for item in block]


def add_module(text: str, section_query: str, name: str, ects: str, category: str, status: str = "plan",
               grade: str = "", note: str = "", badge: str = "") -> str:
    plan = parse(text)
    section = find_section(plan, section_query)
    if parse_number(ects) is None:
        raise PlanError(f"ECTS must be a number, got {ects!r}")
    if category not in plan.categories:
        raise PlanError(f"unknown category {category!r} (frontmatter has: {', '.join(plan.categories) or 'none'})")
    lines = text.split("\n")
    _insert_row(lines, section, _format_row((name, ects, category, status, grade, note, badge)))
    return "\n".join(lines)


def remove_module(text: str, query: str) -> str:
    module = find_module(parse(text), query)
    lines = text.split("\n")
    del lines[module.line - 1]
    return "\n".join(lines)


def move_module(text: str, query: str, section_query: str) -> str:
    plan = parse(text)
    module = find_module(plan, query)
    target = find_section(plan, section_query)
    if module in target.modules:
        raise PlanError(f"{module.name!r} is already in {target.title!r}")
    lines = text.split("\n")
    row = lines[module.line - 1].rstrip("\r")
    del lines[module.line - 1]
    remaining = "\n".join(lines)
    target = find_section(parse(remaining), target.title)
    _insert_row(lines, target, row)
    return "\n".join(lines)
