"""Lay out a plan as a semester-column SVG. Standard library only.

There are no font metrics without a font library, so `text_width` uses the
advance widths of Arial (identical to Helvetica and Liberation Sans). Coordinates
are in a 1440 x 1200 box; `width` only sets the size the file asks to be shown at.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape, quoteattr

from modulplan_format import Module, Plan, Section, Strip, label_lines, plain_label

FONT = "Arial, Helvetica, sans-serif"
INK, CARD, PAPER = "#14213D", "#1F2F55", "#FFFFFF"
SKY, MUTED, ACCENT = "#A9C4F5", "#8A93A6", "#5B8FEA"
ALERT, DARK = "#E5574A", "#2B2F36"

FRAME_W, FRAME_H = 1440, 1200
MARGIN = 40
GAP_X, GAP_Y = 14, 6
PUFFER_W = 155
COLUMNS_TOP = 255
MIN_BOX_H = 40
LINE = 1.1  # line height, in em
ASPECT = FRAME_H / FRAME_W

_ASCII = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~"
_REGULAR = (278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556,
            556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278,
            500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469,
            556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500,
            278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584)
_BOLD = (278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556,
         556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278,
         556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584,
         556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556,
         333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584)
_WIDTH = dict(zip(_ASCII, _REGULAR))
_WIDTH_BOLD = dict(zip(_ASCII, _BOLD))
_OTHER = {"ß": 556, "·": 278, "→": 1000, "–": 556, "—": 1000, "✗": 838, "✓": 838, "↩": 904, "§": 556, "€": 556,
          "°": 400, "²": 333, "…": 1000}
_OTHER_BOLD = {**_OTHER, "ß": 611}

GLYPH = {"fail": "✗ ", "part": "✓ ", "back": "↩ ", "info": ""}

STRINGS = {
    "de": {
        "stand": "Stand", "passed": "bestanden", "average": "Schnitt", "grade": "Note", "open_grade": "Note offen",
        "planned": "geplant", "open": "offen", "total": "gesamt", "with_open": "mit offenen", "today": "heute",
        "badge": "{}-Modul",
        "ok": "bestanden", "offen": "geschrieben, Note offen", "plan": "geplant", "fail": "nicht bestanden",
        "back": "Rücktritt", "part": "Teilleistung, zählt erst mit dem Modul",
    },
    "en": {
        "stand": "As of", "passed": "passed", "average": "average", "grade": "grade", "open_grade": "grade open",
        "planned": "planned", "open": "open", "total": "total", "with_open": "with open", "today": "today",
        "badge": "{} module",
        "ok": "passed", "offen": "written, grade open", "plan": "planned", "fail": "failed",
        "back": "withdrawn", "part": "partial credit, counts with the module",
    },
}


def em(size: float) -> float:
    """Font size in frame units for the size numbers used in this file."""
    return size * 100 / 72


def text_width(text: str, size_px: float, bold: bool = False) -> float:
    table, other = (_WIDTH_BOLD, _OTHER_BOLD) if bold else (_WIDTH, _OTHER)
    units = 0
    for char in text:
        base = unicodedata.normalize("NFD", char)[0]
        units += table.get(base) or other.get(char) or (1000 if unicodedata.east_asian_width(char) in "WF" else 620)
    return units * size_px / 1000


def wrap(text: str, size_px: float, bold: bool, max_width: float) -> List[str]:
    """Greedy line breaks at spaces and after hyphens inside a word."""
    rows: List[str] = []
    current = ""
    for token in re.findall(r"\s+|[^\s-]*-+(?=\S)|[^\s]+?(?=\s|$)", text):
        if token.isspace():
            continue
        glue = " " if current and not current.endswith("-") else ""
        if current and text_width(current + glue + token, size_px, bold) > max_width:
            rows.append(current)
            current = token
        else:
            current += glue + token
    if current:
        rows.append(current)
    return rows


def fmt(value: float, lang: str) -> str:
    text = f"{value:g}"
    return text.replace(".", ",") if lang == "de" else text


def _num(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _text(x: float, y: float, content: str, size_px: float, fill: str, bold: bool = False,
          anchor: str = "middle") -> str:
    weight = ' font-weight="bold"' if bold else ""
    return (f'<text x="{_num(x)}" y="{_num(y)}" font-size="{_num(size_px)}" fill="{fill}" '
            f'text-anchor="{anchor}"{weight}>{escape(content)}</text>')


def _rect(x: float, y: float, w: float, h: float, fill: str = "none", radius: float = 8, opacity: float = 1,
          stroke: str = "", stroke_width: float = 2.5, dashed: bool = False) -> str:
    parts = [f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" rx="{_num(radius)}" fill="{fill}"']
    if opacity != 1:
        parts.append(f' fill-opacity="{opacity}"')
    if stroke:
        parts.append(f' stroke="{stroke}" stroke-width="{stroke_width}"')
    if dashed:
        parts.append(' stroke-dasharray="7.7 6.3"')
    return "".join(parts) + "/>"


@dataclass
class Row:
    text: str
    size: float
    colour: str
    bold: bool = False
    pill: str = ""

    def width(self) -> float:
        width = text_width(self.text, em(self.size), self.bold)
        if self.pill:
            width += 10 + _pill_size(self.pill, 11)[0]
        return width

    def height(self) -> float:
        line = em(self.size) * LINE
        return max(line, _pill_size(self.pill, 11)[1] + 2) if self.pill else line


def _pill_size(label: str, size: float) -> Tuple[float, float]:
    px = em(size)
    return text_width(label, px, True) + 26, px * 0.72 + 16


def _pill(cx: float, cy: float, label: str, fill: str, colour: str, size: float, scale: float = 1) -> str:
    w, h = _pill_size(label, size)
    w, h = w * scale, h * scale
    px = em(size) * scale
    return (_rect(cx - w / 2, cy - h / 2, w, h, fill=fill, radius=12 * scale)
            + _text(cx, cy + px * 0.36, label, px, colour, bold=True))


def _block_scale(rows: List[Row], width: float, height: float) -> float:
    """How far a stack of rows must shrink (never grow) to fit width x height."""
    widest = max((row.width() for row in rows), default=0)
    tall = sum(row.height() for row in rows)
    return min(1.0, width / widest if widest else 1.0, height / tall if tall else 1.0)


def _draw_rows(rows: List[Row], cx: float, cy: float, scale: float) -> str:
    out = []
    y = cy - sum(row.height() for row in rows) * scale / 2
    for row in rows:
        px = em(row.size) * scale
        row_h = row.height() * scale
        baseline = y + row_h / 2 + px * 0.36
        if row.pill:
            pill_w = _pill_size(row.pill, 11)[0] * scale
            text_w = text_width(row.text, px, row.bold)
            left = cx - (text_w + 10 * scale + pill_w) / 2
            out.append(_text(left, baseline, row.text, px, row.colour, row.bold, anchor="start"))
            out.append(_pill(left + text_w + 10 * scale + pill_w / 2, y + row_h / 2, row.pill, PAPER, INK, 11, scale))
        else:
            out.append(_text(cx, baseline, row.text, px, row.colour, row.bold))
        y += row_h
    return "".join(out)


def _group(kind: str, name: str, body: str) -> str:
    return f'<g class={quoteattr(kind)} data-name={quoteattr(name)}>{body}</g>'


# --- modules ----------------------------------------------------------------------

def _title_options(label: str, width: float) -> List[List[str]]:
    """Ways to break a title. `<br>` is the author's choice, so it only competes with one single line."""
    px = em(17)
    explicit = label_lines(label)
    if len(explicit) > 1:
        return [explicit, [plain_label(label)]]
    return [wrap(label, px, True, width * factor) for factor in (1, 1.2, 1.4, 1.7, 2, 3)]


def _best_rows(options: List[List[Row]], width: float, height: float) -> Tuple[List[Row], float]:
    """The option that needs the least shrinking; among equals, the one with the fewest rows."""
    scored = [(_block_scale(rows, width, height), -len(rows), i) for i, rows in enumerate(options)]
    scale, _, index = max(scored)
    return options[index], scale


def _note_lines(note: str, width: float) -> List[str]:
    px = em(12)
    rows: List[str] = []
    for line in label_lines(note):
        rows.extend(wrap(line, px, False, width) if text_width(line, px) > width * 1.15 else [line])
    return rows


def _module_box(module: Module, plan: Plan, x: float, y: float, w: float, h: float) -> str:
    s = STRINGS[plan.lang]
    colour = plan.categories.get(module.category, MUTED)
    amount = f"{fmt(module.ects, plan.lang)} ECTS" if module.ects is not None else ""
    joined = lambda detail: f"{amount} · {detail}" if amount else detail
    if module.status == "ok":
        box = _rect(x, y, w, h, fill=colour)
        head, info_colour = INK, DARK
        info = joined(f"{s['grade']} {module.grade}" if module.grade else s["passed"])
    elif module.status == "offen":
        box = _rect(x, y, w, h, fill=colour, opacity=0.38, stroke=colour, stroke_width=3)
        head, info_colour = PAPER, PAPER
        info = joined(s["open_grade"])
    else:
        opacity = 0.12 if module.category else 0.08
        box = _rect(x, y, w, h, fill=colour, opacity=opacity, stroke=colour, dashed=True)
        head, info_colour = (colour if module.category else SKY), SKY
        info = amount
    inner = w - 16
    tail = [Row(info, 14, info_colour, pill=module.badge)] if info or module.badge else []
    tail += [Row(line, 12, info_colour) for line in _note_lines(module.note, inner)]
    options = [[Row(line, 17, head, bold=True) for line in lines] + tail for lines in _title_options(module.label, inner)]
    rows, scale = _best_rows(options, inner, h - 10)
    return _group("box", module.name, box + _draw_rows(rows, x + w / 2, y + h / 2, scale))


# --- strips -----------------------------------------------------------------------

def _strip_lines(strip: Strip, width: float) -> List[str]:
    """The strip's text as lines. A long line shrinks first and wraps only when it would get tiny."""
    px = em(13)
    rows: List[str] = []
    for line in label_lines(strip.text):
        if not rows:
            line = GLYPH.get(strip.kind, "") + line
        too_wide = text_width(line, px, True) > width / 0.55
        rows.extend(wrap(line, px, True, width) if too_wide else [line])
    return rows or [""]


def _strip_height(strip: Strip, width: float) -> float:
    return 30 + 20 * (len(_strip_lines(strip, width)) - 1)


def _strip_box(strip: Strip, plan: Plan, x: float, y: float, w: float, h: float) -> str:
    if strip.kind == "info":
        box = _rect(x, y, w, h, fill=PAPER)
        colour = INK
    else:
        stroke = {"fail": ALERT, "back": MUTED}.get(strip.kind) or plan.categories.get(strip.category, ACCENT)
        box = _rect(x, y, w, h, fill=CARD, stroke=stroke)
        colour = PAPER
    rows = [Row(line, 13, colour, bold=i == 0) for i, line in enumerate(_strip_lines(strip, w - 14))]
    scale = _block_scale(rows, w - 14, h - 6)
    return _group("box", plain_label(strip.text), box + _draw_rows(rows, x + w / 2, y + h / 2, scale))


def _puffer_text(strip: Strip, x: float, y: float, w: float) -> Tuple[str, float]:
    """An info strip in a buffer column is plain text without a box."""
    rows: List[Row] = []
    lines = label_lines(strip.text)
    for i, line in enumerate(lines):
        size, colour, bold = (15, PAPER, True) if i == 0 or (i == 1 and len(lines) > 2) else (12, MUTED, False)
        parts = wrap(line, em(size), bold, w - 10) if len(lines) == 1 else [line]
        rows.extend(Row(part, size, colour, bold) for part in parts)
    height = sum(row.height() for row in rows)
    scale = _block_scale(rows, w - 10, height)
    return _group("note", plain_label(strip.text), _draw_rows(rows, x + w / 2, y + height / 2, scale)), height


# --- columns ----------------------------------------------------------------------

def _module_height(module: Module, section: Section, scale: float) -> float:
    if section.puffer:
        return 120 if module.ects is None else max(module.ects * scale, 105)
    return max((module.ects or 0) * scale, MIN_BOX_H)


def _column_need(section: Section, width: float, scale: float) -> float:
    need = sum(_module_height(m, section, scale) + GAP_Y for m in section.modules)
    for strip in section.strips:
        if not (section.puffer and strip.kind == "info"):
            need += _strip_height(strip, width) + GAP_Y
    return need


def _fit_scale(plan: Plan, widths: List[float], available: float) -> Tuple[float, float]:
    """Height per ECTS, and the factor for all heights if minimum sizes alone do not fit."""
    scale = 20.0
    need = 0.0
    for _ in range(120):
        need = max((_column_need(s, w, scale) for s, w in zip(plan.sections, widths)), default=0)
        if need <= available:
            return scale, 1.0
        scale *= 0.98
    return scale, available / need


def _amount_line(section: Section, lang: str) -> str:
    s = STRINGS[lang]
    passed, open_, planned = section.ects("ok"), section.ects("offen"), section.ects("plan")
    if not passed and not open_:
        return f"{fmt(planned, lang)} ECTS {s['planned']}"
    parts = [f"{fmt(passed, lang)} ECTS"]
    if open_:
        parts.append(f"{fmt(open_, lang)} {s['open']}")
    if planned:
        parts.append(f"{fmt(planned, lang)} {s['planned']}")
    return " + ".join(parts)


def _column_head(section: Section, lang: str, x: float, w: float) -> str:
    third = section.note if section.puffer else _amount_line(section, lang)
    rows = [Row(section.title, 21, PAPER, bold=True)]
    if section.term:
        rows.append(Row(section.term, 16, SKY))
    if third:
        rows.append(Row(third, 15, MUTED))
    # Each line shrinks alone, so one long amount does not make this column's title smaller than its neighbours'.
    y = COLUMNS_TOP - 12 - sum(row.height() for row in rows)
    body = []
    for row in rows:
        height = row.height()
        body.append(_draw_rows([row], x + w / 2, y + height / 2, _block_scale([row], w, height)))
        y += height
    return _group("head", section.title, "".join(body))


def _column(section: Section, plan: Plan, x: float, w: float, scale: float, factor: float) -> str:
    out = []
    y = float(COLUMNS_TOP)
    for module in section.modules:
        h = _module_height(module, section, scale) * factor
        out.append(_module_box(module, plan, x, y, w, h))
        y += h + GAP_Y * factor
    for strip in section.strips:
        if section.puffer and strip.kind == "info":
            drawn, height = _puffer_text(strip, x, y + 4, w)
            out.append(drawn)
            y += height + 8
        else:
            h = _strip_height(strip, w - 14) * factor
            out.append(_strip_box(strip, plan, x, y, w, h))
            y += h + GAP_Y * factor
    return "".join(out)


# --- header and legend ------------------------------------------------------------

def _stand_text(plan: Plan) -> str:
    s = STRINGS[plan.lang]
    tally = f"{fmt(plan.ects('ok'), plan.lang)} / {fmt(plan.total, plan.lang)} ECTS {s['passed']}"
    if plan.schnitt:
        tally += f", {s['average']} {plan.schnitt}"
    if not plan.stand:
        return tally
    day = date.fromisoformat(plan.stand)
    shown = day.strftime("%d.%m.%Y") if plan.lang == "de" else plan.stand
    source = f" {plan.quelle}" if plan.quelle else ""
    return f"{s['stand']}{source} {shown}: {tally}"


def _header(plan: Plan) -> str:
    px = em(46)
    width = text_width(plan.title, px, True)
    title_scale = min(1.0, (FRAME_W * 0.55) / width) if width else 1.0
    out = [_text(50, 97, plan.title, px * title_scale, PAPER, bold=True, anchor="start"),
           _rect(52, 122, 90, 7, fill=ACCENT, radius=0)]
    room = FRAME_W - 100 - min(width, FRAME_W * 0.55) - 40
    lines = [line for line in (plan.subtitle, _stand_text(plan)) if line]
    sub_px = em(18)
    widest = max(text_width(line, sub_px) for line in lines)
    sub_px *= min(1.0, room / widest)
    y = 78 if len(lines) > 1 else 92
    for line in lines:
        out.append(_text(FRAME_W - 50, y, line, sub_px, SKY, anchor="end"))
        y += 30
    return "".join(out)


def _legend_row(items: List[Tuple[float, object, str]], cy: float) -> str:
    """Centre items (mark width, mark drawer, label) on one row; shrink the row if it is too wide."""
    px = em(16)
    gap, mark_gap = 40, 14
    total = sum(mark_w + mark_gap + text_width(label, px) for mark_w, _, label in items) + gap * (len(items) - 1)
    scale = min(1.0, (FRAME_W - 80) / total) if total else 1.0
    x = (FRAME_W - total * scale) / 2
    out = []
    for mark_w, draw, label in items:
        out.append(draw(x + mark_w * scale / 2, cy, scale))
        x += (mark_w + mark_gap) * scale
        out.append(_text(x, cy + px * scale * 0.36, label, px * scale, SKY, anchor="start"))
        x += (text_width(label, px) + gap) * scale
    return "".join(out)


def _sample(kind: str, colour: str):
    def draw(cx: float, cy: float, scale: float) -> str:
        w, h = 50 * scale, 26 * scale
        x, y = cx - w / 2, cy - h / 2
        radius = 5 * scale
        if kind == "ok":
            return _rect(x, y, w, h, fill=colour, radius=radius)
        if kind == "offen":
            return _rect(x, y, w, h, fill=colour, radius=radius, opacity=0.38, stroke=colour)
        if kind == "plan":
            return _rect(x, y, w, h, fill=colour, radius=radius, opacity=0.12, stroke=colour, dashed=True)
        stroke = {"fail": ALERT, "back": MUTED}.get(kind, colour)
        return _rect(x, y, w, h, fill=CARD, radius=radius, stroke=stroke)
    return draw


def _legend_rows(plan: Plan) -> List[List[Tuple[float, object, str]]]:
    s = STRINGS[plan.lang]
    modules = [m for section in plan.sections for m in section.modules]
    strips = [t for section in plan.sections for t in section.strips
              if not (section.puffer and t.kind == "info")]
    used = {m.category for m in modules}
    first: List[Tuple[float, object, str]] = []
    for name, colour in plan.categories.items():
        if name in used:
            first.append((20, lambda cx, cy, k, c=colour: f'<circle cx="{_num(cx)}" cy="{_num(cy)}" r="{_num(10 * k)}" fill="{c}"/>', name))
    for badge in dict.fromkeys(m.badge for m in modules if m.badge):
        mark = lambda cx, cy, k, b=badge: _pill(cx, cy, b, PAPER, INK, 11, k)
        first.append((_pill_size(badge, 11)[0], mark, s["badge"].format(badge)))
    colour = next(iter(plan.categories.values()), ACCENT)
    second = [(50, _sample(status, colour), s[status]) for status in ("ok", "offen", "plan")
              if any(m.status == status for m in modules)]
    second += [(50, _sample(kind, colour), s[kind]) for kind in ("fail", "back", "part")
               if any(t.kind == kind for t in strips)]
    return [row for row in (first, second) if row]


def render(plan: Plan, width: Optional[int] = None) -> str:
    """The SVG for a plan that has no blocking problems."""
    note_px = em(13)
    note_h = len(plan.footnotes) * note_px * 1.3
    legend = _legend_rows(plan)
    notes_top = FRAME_H - 20 - note_h
    legend_h = 44 * len(legend)
    legend_top = notes_top - 16 - legend_h
    bottom = legend_top - 58

    puffer_count = sum(s.puffer for s in plan.sections)
    regular = len(plan.sections) - puffer_count
    inner = FRAME_W - 2 * MARGIN - GAP_X * max(len(plan.sections) - 1, 0)
    column_w = (inner - PUFFER_W * puffer_count) / regular if regular else PUFFER_W
    widths = [PUFFER_W if s.puffer else column_w for s in plan.sections]
    inner_widths = [w - 14 for w in widths]
    scale, factor = _fit_scale(plan, inner_widths, bottom - COLUMNS_TOP)

    body = [f'<rect width="{FRAME_W}" height="{FRAME_H}" fill="{INK}"/>', _header(plan)]
    x = float(MARGIN)
    running = open_so_far = 0.0
    today_x: Optional[float] = None
    s = STRINGS[plan.lang]
    for section, w in zip(plan.sections, widths):
        body.append(_column_head(section, plan.lang, x, w))
        body.append(_column(section, plan, x, w, scale, factor))
        if not section.puffer:
            running += section.ects("ok") + section.ects("offen") + section.ects("plan")
            open_so_far += section.ects("offen")
            rows = [Row(f"{s['total']} {fmt(running - open_so_far if section.ects('offen') else running, plan.lang)}",
                        16, PAPER, bold=True)]
            if section.ects("offen"):
                rows.append(Row(f"{s['with_open']} {fmt(running, plan.lang)}", 13, SKY))
            body.append(_group("sum", section.title,
                               _draw_rows(rows, x + w / 2, bottom + 26, _block_scale(rows, w, 1000))))
        if section.title == plan.today_after and not section.puffer:
            today_x = x + w + GAP_X / 2
        x += w + GAP_X

    if today_x is not None:
        label_y = COLUMNS_TOP - 112
        body.append(f'<line x1="{_num(today_x)}" y1="{label_y + 17}" x2="{_num(today_x)}" y2="{_num(bottom + 5)}" '
                    f'stroke="{ACCENT}" stroke-width="3" stroke-dasharray="12 10"/>')
        body.append(_pill(today_x, label_y, s["today"], ACCENT, PAPER, 13))

    y = legend_top + 22
    for row in legend:
        body.append(_legend_row(row, y))
        y += 44
    widest = max((text_width(n, note_px) for n in plan.footnotes), default=0)
    note_scale = min(1.0, (FRAME_W - 80) / widest) if widest else 1.0
    y = notes_top + note_px
    for footnote in plan.footnotes:
        body.append(_text(FRAME_W / 2, y, footnote, note_px * note_scale, MUTED))
        y += note_px * 1.3

    # Without a fixed size a browser fits the picture to its window.
    size = f'width="{width}" height="{round(width * ASPECT)}" ' if width else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" {size}'
            f'viewBox="0 0 {FRAME_W} {FRAME_H}" font-family="{FONT}">'
            f"<title>{escape(plan.title)}</title>{''.join(body)}</svg>\n")
