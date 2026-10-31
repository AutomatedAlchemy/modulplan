#!/usr/bin/env python3
"""modulplan: draw a semester-column module plan from a Markdown file.

Standard library only. `--install` and `--remove` load cli-tools-kit, nothing else does.
Speaks the cli-tools-kit installer protocol (--advertise, --install, --remove,
--install-skill, --uninstall-skill).
"""

import json
import os
import sys

__version__ = "0.1.0"

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

SKILL_NAME = "modulplan"
HOME = os.path.expanduser("~")
SKILL_FILE = os.path.join(HOME, ".claude", "skills", SKILL_NAME, "SKILL.md")
# Codex reads personal skills from here (and so does opencode).
CODEX_SKILL_FILE = os.path.join(HOME, ".agents", "skills", SKILL_NAME, "SKILL.md")

SKILL_MD_CONTENT = '''---
name: modulplan
description: Keep a study plan in a Markdown file and draw it as a semester-column graphic (SVG or PNG) with the modulplan CLI. Records grades, moves and adds modules, sums ECTS per semester, checks that the plan adds up. Works for any degree. Use when the user wants a module plan, Studienplan or ECTS overview drawn or updated, or says "trag die Note ein", "Note eintragen", "Modul verschieben", "wie viele ECTS habe ich", "render my module plan". NOT for fetching grades from a university system.
---

# modulplan

A plan lives in one Markdown file, usually `plan.md`. Change it with the commands below,
then render. The commands change only the affected line, so manual edits and comments stay.

## Commands

| Task | Command |
|---|---|
| New plan from the template | `modulplan new plan.md` |
| Check the plan | `modulplan validate plan.md` |
| ECTS per semester as text | `modulplan show plan.md` |
| Record a grade | `modulplan set plan.md "Modul" --status ok --grade 2,3 [--stand 2026-02-15] [--schnitt 2,4]` |
| Change other cells | `modulplan set plan.md "Modul" [--ects N] [--category C] [--note TEXT] [--badge TEXT]` |
| Add a module | `modulplan add plan.md "2. Semester" "Modul" --ects 5 --category Fach [--status plan]` |
| Move a module | `modulplan move plan.md "Modul" "3. Semester"` |
| Remove a module | `modulplan remove plan.md "Modul"` |
| Draw it | `modulplan render plan.md [-o out.svg] [--png] [--width 2400]` |

A module name may be any part of the name that matches one module. An exact match wins, so
"Statistik I" still finds that module when "Statistik II" exists. Several matches are an error.
`--png` needs Chrome or Chromium. Without one the SVG is still written and the command says so.
After a change, render with `--png` and look at the image.

## File format

```markdown
---
title: Mein Modulplan
subtitle: B.Sc. Beispielfach
stand: 2026-02-15
total: 180
lang: de
today_after: 1. Semester
footnotes:
  - Boxhöhe = ECTS
categories:
  Fach: "#8DB3E8"
  Mathematik: "#F6D365"
---

## 1. Semester | WS 25/26

| Modul | ECTS | Kategorie | Status | Note | Zusatz | Plakette |
|---|---|---|---|---|---|---|
| Einführung in das Fach | 10 | Fach | ok | 2,3 | | |
| Statistik I | 5 | Mathematik | offen | | | |

| Streifen | Text | Kategorie |
|---|---|---|
| fail | Physik · 5,0 → SoSe 26 | |

## Puffer | bis SoSe 28 | puffer | bis zur Frist

| Modul | ECTS | Kategorie | Status | Note | Zusatz | Plakette |
|---|---|---|---|---|---|---|
| Wiederholungen | | | | | | |
```

- Status: `ok` passed, `offen` written and waiting for the grade, `plan` planned.
- Strip kinds: `fail`, `back` (withdrawn), `part` (partial credit), `info`. The symbol is added for you.
- Frontmatter keys: `title`, `subtitle`, `stand`, `quelle`, `total`, `lang` (`de`, `en`), `today_after`,
  `schnitt`, `footnotes`, `categories`. Any other key is an error.
- `<br>` in a cell forces a line break; `Bio-<br>chemie` counts as the name "Biochemie".
- A section marked `puffer` does not count towards the sum. Its modules may leave ECTS and category
  empty, and an `info` strip in it is drawn as plain text.
- Strips have no edit commands: change them in the file, and delete a `fail` strip once the module
  is passed.

`schnitt` is written by hand or with `--schnitt`. The tool does not compute it, because the weighting
differs between examination regulations.

`validate` prints `file:line: message` and exits 1 on any problem. `render` draws anyway when the only
problems are a wrong sum or a grade on an unfinished module, and prints them as warnings.
'''

METADATA = {
    "name": "modulplan",
    "desktop_file": "modulplan.desktop",
    "icon": "x-office-calendar",
    "desc": "Draw a semester-column module plan as SVG or PNG from a Markdown file",
    "terminal": True,
    "args": [],
    "tags": ["CLI"],
    "alias": "modulplan",
    "skill_name": SKILL_NAME,
}


def _skill_status() -> str:
    """Looks only at the Claude copy: the installer's answer cache watches that directory."""
    try:
        with open(SKILL_FILE, encoding="utf-8") as f:
            return "current" if f.read() == SKILL_MD_CONTENT else "stale"
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "stale"


if "--advertise" in sys.argv:
    print(json.dumps([{**METADATA, "skill_status": _skill_status()}]))
    sys.exit(0)

import argparse
import shutil
import struct
import subprocess
import tempfile
from datetime import date

import modulplan_format as fmt
import modulplan_svg as svg

TEMPLATE = """---
title: Mein Modulplan
subtitle: B.Sc. Beispielfach
stand: {today}
total: 30
lang: de
today_after: 1. Semester
footnotes:
  - Boxhöhe = ECTS
categories:
  Fach: "#8DB3E8"
  Mathematik: "#F6D365"
---

## 1. Semester | WS 25/26

| Modul | ECTS | Kategorie | Status | Note | Zusatz | Plakette |
|---|---|---|---|---|---|---|
| Einführung in das Fach | 10 | Fach | ok | 2,3 | | |
| Statistik I | 5 | Mathematik | offen | | | |

## 2. Semester | SoSe 26

| Modul | ECTS | Kategorie | Status | Note | Zusatz | Plakette |
|---|---|---|---|---|---|---|
| Vertiefung im Fach | 10 | Fach | plan | | | |
| Statistik II | 5 | Mathematik | plan | | | |
"""

CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge")
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)


class ToolError(Exception):
    pass


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except OSError as exc:
        raise ToolError(f"cannot read {path}: {exc.strerror}") from exc


def _write(path: str, text: str) -> None:
    """Replace the file in one step, so a sync never sees half of it."""
    directory = os.path.dirname(os.path.abspath(path))
    handle, tmp = tempfile.mkstemp(prefix=".modulplan-", dir=directory)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        else:
            os.chmod(tmp, 0o666 & ~_umask())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _umask() -> int:
    current = os.umask(0)
    os.umask(current)
    return current


def _print_problems(path: str, problems, label: str = "") -> None:
    for problem in problems:
        print(f"{path}:{problem.line}: {label}{problem.message}", file=sys.stderr)


def _save_edit(path: str, text: str) -> int:
    _write(path, text)
    _print_problems(path, fmt.parse(text).problems, "warning: ")
    return 0


# --- commands ---------------------------------------------------------------------

def cmd_new(args: argparse.Namespace) -> int:
    if os.path.exists(args.file) and not args.force:
        raise ToolError(f"{args.file} exists (use --force to overwrite)")
    _write(args.file, TEMPLATE.format(today=date.today().isoformat()))
    print(f"wrote {args.file}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    plan = fmt.parse(_read(args.file))
    _print_problems(args.file, plan.problems)
    count = len(plan.problems)
    print(f"{args.file}: {count} problem{'' if count == 1 else 's'}")
    return 1 if count else 0


def cmd_show(args: argparse.Namespace) -> int:
    plan = fmt.parse(_read(args.file))
    _print_problems(args.file, plan.problems, "warning: ")
    rows = [("Semester", "Term", "ok", "offen", "plan", "sum")]
    running = 0.0
    for section in plan.counted():
        running += sum(section.ects(status) for status in fmt.STATUSES)
        rows.append((section.title, section.term, *(f"{section.ects(st):g}" for st in fmt.STATUSES), f"{running:g}"))
    rows.append(("Total", "", *(f"{plan.ects(st):g}" for st in fmt.STATUSES), f"{plan.planned_total():g}"))
    widths = [max(len(row[i]) for row in rows) for i in range(6)]
    print(plan.title + (f" ({plan.subtitle})" if plan.subtitle else ""))
    if plan.stand:
        print(f"Stand {plan.stand}")
    for row in rows:
        print("  ".join(cell.ljust(w) if i < 2 else cell.rjust(w) for i, (cell, w) in enumerate(zip(row, widths))))
    print(f"Passed {plan.ects('ok'):g} of {plan.total:g} ECTS")
    for section in plan.sections:
        if section.puffer:
            names = ", ".join(m.name for m in section.modules) or "empty"
            print(f"{section.title} (not counted): {names}")
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    text = _read(args.file)
    fields = {"status": args.status, "note": args.grade, "zusatz": args.note, "plakette": args.badge,
              "ects": args.ects, "kategorie": args.category}
    if any(value is not None for value in fields.values()):
        if not args.module:
            raise ToolError("name the module to change")
        if args.ects is not None and fmt.parse_number(args.ects) is None:
            raise ToolError(f"ECTS must be a number, got {args.ects!r}")
        text = fmt.set_module(text, args.module, **fields)
    elif args.module:
        raise ToolError("nothing to change: pass --status, --grade, --note, --badge, --ects or --category")
    if args.stand is not None:
        if not fmt._is_iso_date(args.stand):
            raise ToolError(f"--stand must be a date like 2026-10-31, got {args.stand!r}")
        text = fmt.set_meta(text, "stand", args.stand)
    if args.schnitt is not None:
        text = fmt.set_meta(text, "schnitt", args.schnitt)
    if not args.module and args.stand is None and args.schnitt is None:
        raise ToolError("nothing to change")
    return _save_edit(args.file, text)


def cmd_add(args: argparse.Namespace) -> int:
    text = fmt.add_module(_read(args.file), args.section, args.module, args.ects, args.category,
                          args.status, args.grade, args.note, args.badge)
    return _save_edit(args.file, text)


def cmd_move(args: argparse.Namespace) -> int:
    return _save_edit(args.file, fmt.move_module(_read(args.file), args.module, args.section))


def cmd_remove(args: argparse.Namespace) -> int:
    return _save_edit(args.file, fmt.remove_module(_read(args.file), args.module))


def find_chrome() -> str:
    configured = os.environ.get("MODULPLAN_CHROME")
    if configured:
        return configured
    for name in CHROME_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return next((path for path in CHROME_PATHS if os.path.isfile(path)), "")


DEFAULT_PNG_WIDTH = 2400


def png_size(path: str) -> tuple:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ToolError(f"{path} is not a PNG")
    return struct.unpack(">II", head[16:24])


def svg_to_png(svg_text: str, out_path: str, width: int, height: int) -> None:
    chrome = find_chrome()
    if not chrome:
        raise ToolError("no Chrome or Chromium found, so no PNG was written. "
                        "The SVG is there; set MODULPLAN_CHROME to the browser's path if it is installed elsewhere.")
    # A snap browser sees neither the system temp directory nor hidden folders.
    work_base = os.path.dirname(os.path.abspath(out_path)) if "/snap/" in chrome else None
    work = tempfile.mkdtemp(prefix="modulplan-tmp-", dir=work_base)
    try:
        page = os.path.join(work, "page.html")
        shot = os.path.join(work, "shot.png")
        with open(page, "w", encoding="utf-8") as f:
            f.write('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;overflow:hidden}'
                    f"svg{{display:block}}</style>{svg_text}")
        command = [chrome, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={work}/profile",
                   f"--window-size={width},{height}", f"--screenshot={shot}", "file://" + page]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ToolError(f"{chrome} failed: {exc}. The SVG is there, no PNG was written.") from exc
        if not os.path.isfile(shot):
            tail = "\n".join(result.stderr.strip().splitlines()[-3:])
            raise ToolError(f"{chrome} wrote no screenshot. The SVG is there. {tail}")
        size = png_size(shot)
        if size != (width, height):
            raise ToolError(f"the browser wrote {size[0]}x{size[1]}, expected {width}x{height}. The SVG is there.")
        shutil.move(shot, out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cmd_render(args: argparse.Namespace) -> int:
    plan = fmt.parse(_read(args.file))
    blocking = [p for p in plan.problems if not p.renderable]
    if blocking:
        _print_problems(args.file, blocking)
        raise ToolError(f"{len(blocking)} problem(s), nothing drawn")
    _print_problems(args.file, plan.problems, "warning: ")
    out = args.output or os.path.splitext(args.file)[0] + ".svg"
    _write(out, svg.render(plan, args.width))
    print(out)
    if args.png:
        png = os.path.splitext(out)[0] + ".png"
        width = args.width or DEFAULT_PNG_WIDTH
        svg_to_png(svg.render(plan, width), png, width, round(width * svg.ASPECT))
        print(png)
    return 0


# --- installer protocol -----------------------------------------------------------

def _install_skill() -> None:
    for path in (SKILL_FILE, CODEX_SKILL_FILE):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(SKILL_MD_CONTENT)
        print(f"wrote {path}")


def _uninstall_skill() -> None:
    for path in (SKILL_FILE, CODEX_SKILL_FILE):
        if os.path.exists(path):
            os.remove(path)
            print(f"removed {path}")
        try:
            os.rmdir(os.path.dirname(path))
        except OSError:
            pass


def _tool_installer():
    try:
        from cli_tools_kit import ToolInstaller, ToolMetadata  # only --install and --remove need it
    except ImportError as exc:
        raise ToolError("cli-tools-kit is not importable by this interpreter. Run: pip install -r requirements.txt") from exc
    import dataclasses
    known = {f.name for f in dataclasses.fields(ToolMetadata)}
    meta = ToolMetadata(**{k: v for k, v in METADATA.items() if k in known})
    return ToolInstaller(script_path=os.path.abspath(__file__), metadata=meta)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="modulplan", description="Draw a semester-column module plan from a Markdown file.")
    p.add_argument("--version", action="version", version=f"modulplan {__version__}", help="print the version")
    p.add_argument("--advertise", action="store_true", help="print the installer metadata as JSON")
    p.add_argument("--install", action="store_true", help="install the shell alias and the skills")
    p.add_argument("--remove", action="store_true", help="remove the shell alias and the skills")
    p.add_argument("--install-skill", action="store_true", help="write the Claude Code and Codex skill files")
    p.add_argument("--uninstall-skill", action="store_true", help="remove the skill files")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("new", help="write a plan from the template")
    s.add_argument("file")
    s.add_argument("--force", action="store_true", help="overwrite an existing file")
    s.set_defaults(func=cmd_new)

    s = sub.add_parser("validate", help="check the plan; exit 1 on any problem")
    s.add_argument("file")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("show", help="ECTS per semester as text")
    s.add_argument("file")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("set", help="change one module's cells, or the stand and schnitt lines")
    s.add_argument("file")
    s.add_argument("module", nargs="?", help="any part of the name that matches one module")
    s.add_argument("--status", choices=fmt.STATUSES, help="the Status cell")
    s.add_argument("--grade", help="the Note cell")
    s.add_argument("--note", help="the Zusatz cell")
    s.add_argument("--badge", help="the Plakette cell")
    s.add_argument("--ects", help="the ECTS cell")
    s.add_argument("--category", help="the Kategorie cell")
    s.add_argument("--stand", help="date for the frontmatter, like 2026-10-31")
    s.add_argument("--schnitt", help="average grade for the frontmatter")
    s.set_defaults(func=cmd_set)

    s = sub.add_parser("add", help="add a module to a section")
    s.add_argument("file")
    s.add_argument("section")
    s.add_argument("module")
    s.add_argument("--ects", required=True, help="the ECTS cell")
    s.add_argument("--category", required=True, help="the Kategorie cell")
    s.add_argument("--status", choices=fmt.STATUSES, default="plan", help="the Status cell (default plan)")
    s.add_argument("--grade", default="", help="the Note cell")
    s.add_argument("--note", default="", help="the Zusatz cell")
    s.add_argument("--badge", default="", help="the Plakette cell")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("move", help="move a module to another section")
    s.add_argument("file")
    s.add_argument("module")
    s.add_argument("section")
    s.set_defaults(func=cmd_move)

    s = sub.add_parser("remove", help="delete a module's row")
    s.add_argument("file")
    s.add_argument("module")
    s.set_defaults(func=cmd_remove)

    s = sub.add_parser("render", help="write the SVG, and the PNG with --png")
    s.add_argument("file")
    s.add_argument("-o", "--output", help="SVG path; default is the plan's name with .svg")
    s.add_argument("--png", action="store_true", help="also write a PNG with headless Chrome or Chromium")
    s.add_argument("--width", type=int, help=f"width in pixels; PNG default {DEFAULT_PNG_WIDTH}, without it the SVG fits the window")
    s.set_defaults(func=cmd_render)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.install:
            _tool_installer().install()
            _install_skill()
            return 0
        if args.remove:
            _tool_installer().remove()
            _uninstall_skill()
            return 0
        if args.install_skill:
            _install_skill()
            return 0
        if args.uninstall_skill:
            _uninstall_skill()
            return 0
        if not args.cmd:
            parser.print_help()
            return 0
        return args.func(args)
    except (ToolError, fmt.PlanError) as exc:
        print(f"modulplan: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
