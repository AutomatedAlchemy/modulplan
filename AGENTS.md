# modulplan: notes for coding agents

Draws a semester-column module plan as SVG from a Markdown file. Python standard library only.

## Using the tool

Run `python3 modulplan.py --help`, or `modulplan --help` when it is installed. The commands and the
file format are in `SKILL_MD_CONTENT` at the top of `modulplan.py`, which is the text of the skill.

- Change a plan with `set`, `add`, `move` and `remove`. They touch only the affected line.
- Strips have no commands. Edit their table rows in the file.
- Run `validate` after a manual edit. Run `render --png` and look at the image after any change to the layout.

## Working on the code

- `modulplan.py`: CLI, skill text, installer protocol. Nothing outside the standard library may be
  imported at module level, and `--advertise` must answer before the other imports.
- `modulplan_format.py`: parser and line editors. The frontmatter parser reads a small subset of YAML on
  purpose and reports anything else with its line number.
- `modulplan_svg.py`: layout and SVG. `text_width` uses Arial's advance widths, since there is no font library.
- `examples/beispiel.md` is invented. Keep real grades and real degree data out of this repository.
- Tests: `python3 -m pytest tests/`. `test_no_text_leaves_its_box_in_a_real_browser` measures the example
  with Chrome's own metrics and skips without a browser. After a layout change, regenerate the image with
  `python3 modulplan.py render examples/beispiel.md --png --width 1800`, copy `examples/beispiel.png` to `docs/beispiel.png`,
  and look at it.
- Skill text changes go into `SKILL_MD_CONTENT`, then `--install-skill` refreshes the installed copies:
  `~/.claude/skills/modulplan/` for Claude Code and `~/.agents/skills/modulplan/` for Codex. opencode reads either.
- `_skill_status()` reads only the `~/.claude/skills` copy, because the installer's answer cache watches that
  directory. The `~/.agents/skills` copy for Codex is written and removed with it.
- Installer protocol: [cli-tools-kit's protocol document](https://github.com/Probst1nator/cli-tools-kit/blob/main/PROTOCOL.md).
