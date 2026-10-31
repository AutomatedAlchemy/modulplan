# modulplan

Keep your study plan in a Markdown file and draw it as one picture: a column per semester, a box per
module, box height by ECTS, colours by subject, a line for today. It needs only Python 3.
Any degree works.

![Example plan](docs/beispiel.png)

The degree and grades in the picture are invented: [`examples/beispiel.md`](examples/beispiel.md).

## Quick start

```bash
git clone https://github.com/AutomatedAlchemy/modulplan
cd modulplan
python3 modulplan.py new plan.md                     # a small plan to edit
python3 modulplan.py set plan.md "Statistik I" --status ok --grade 1,7
python3 modulplan.py render plan.md --png            # writes plan.svg and plan.png
```

The SVG fits the browser window unless you pass `--width`. The PNG is 2400 pixels wide by default.

`--png` needs Chrome or Chromium. Without one you still get the SVG, and the command says so. If the
browser is somewhere unusual, set `MODULPLAN_CHROME` to its path.

## Commands

```
modulplan new plan.md [--force]       write a plan from the template
modulplan validate plan.md            check sums, status, categories and table shape; exit 1 on a problem
modulplan show plan.md                ECTS passed, open and planned per semester, as text
modulplan set plan.md "Modul" --status ok --grade 3,3 [--stand 2026-10-31] [--schnitt 2,4]
modulplan set plan.md "Modul" [--ects N] [--category C] [--note TEXT] [--badge TEXT]
modulplan add plan.md "4. Semester" "Modul" --ects 5 --category Fach [--status plan]
modulplan move plan.md "Modul" "6. Semester"
modulplan remove plan.md "Modul"
modulplan render plan.md [-o out.svg] [--png] [--width 2400]
```

`-o` is short for `--output`, and `modulplan --version` prints the version.

A module name can be any part of the name that matches one module. An exact match wins, so "Statistik I"
finds that module even when "Statistik II" exists. These commands change only the affected line, so your
comments and formatting stay.

## File format

The keywords are German, since the tool started with German degrees. `lang: en` switches the labels in the
picture to English.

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

| Frontmatter key | Meaning |
|---|---|
| `title`, `subtitle` | Header text |
| `stand`, `quelle` | Date of the data (`2026-02-15`) and where it comes from. Both show in the header |
| `schnitt` | Average grade, shown as written |
| `total` | ECTS the degree requires. `validate` compares the modules' sum with it |
| `lang` | `de` (default) or `en` |
| `today_after` | Semester after which the "today" line is drawn |
| `footnotes` | One line of small print per item |
| `categories` | Name and colour per subject, in legend order |

This is a small subset of YAML. Any other key or form is an error with a line number.

| Table cell | Values |
|---|---|
| `Status` | `ok` passed, `offen` written and waiting for the grade, `plan` planned |
| `Note` | Grade, as written |
| `Zusatz` | A small extra line in the box |
| `Plakette` | A small label next to the ECTS, with a legend entry |
| `Streifen` | `fail`, `back` (withdrawn), `part` (partial credit, framed in the category's colour), `info` (white box) |

- `<br>` in a cell forces a line break. `Bio-<br>chemie` still counts as the name "Biochemie".
- A section marked `puffer` is a narrow column outside the sum. Its modules may leave ECTS and category
  empty, and an `info` strip in it is drawn as plain text.
- Strips have no commands. Edit their rows in the file.

The average grade is not computed, because the weighting differs between examination regulations.

## Use with coding agents

`python3 modulplan.py --install-skill` writes a skill that Claude Code, opencode and Codex can read:
`~/.claude/skills/modulplan/SKILL.md` and `~/.agents/skills/modulplan/SKILL.md`.
`--uninstall-skill` removes both, and `--remove` also removes the alias. Codex path as documented by OpenAI; it has not been tested with Codex
itself. [`AGENTS.md`](AGENTS.md) has notes for agents working on the code.

`--install` adds a `modulplan` shell alias and the skills. It needs
[cli-tools-kit](https://github.com/Probst1nator/cli-tools-kit): `pip install -r requirements.txt`.

## Text fit

There are no font metrics in the standard library, so widths come from a table of Arial's advance widths.
Helvetica and Liberation Sans have the same widths. On a system with none of these fonts, text can come out
wider than estimated.

## License

MIT
