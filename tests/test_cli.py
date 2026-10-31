import json
import os
import shutil
import subprocess
import sys

import pytest

import modulplan
from conftest import ROOT

SCRIPT = os.path.join(ROOT, "modulplan.py")
EXAMPLE = os.path.join(ROOT, "examples", "beispiel.md")


def run(*args, home=None):
    env = dict(os.environ)
    if home:
        env.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / "c"), XDG_DATA_HOME=str(home / "d"))
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)


@pytest.fixture
def plan(tmp_path):
    target = tmp_path / "plan.md"
    shutil.copy(EXAMPLE, target)
    return target


def test_new_writes_a_valid_plan_and_refuses_to_overwrite(tmp_path):
    target = tmp_path / "neu.md"
    assert run("new", str(target)).returncode == 0
    assert run("validate", str(target)).returncode == 0
    assert run("new", str(target)).returncode == 1
    assert run("new", str(target), "--force").returncode == 0


def test_validate_reports_lines_for_a_broken_copy(tmp_path, plan):
    text = plan.read_text(encoding="utf-8").replace("total: 180", "total: 170").replace("| 1,3 |", "| 1,3 |", 1)
    text = text.replace("| Statistik | 5 | Mathematik & Daten | ok |", "| Statistik | 5 | Mathematik & Daten | fertig |")
    plan.write_text(text, encoding="utf-8")
    result = run("validate", str(plan))
    assert result.returncode == 1
    assert f"{plan}:7: modules add up to" in result.stderr
    assert "unknown status 'fertig'" in result.stderr


def test_set_show_move_remove(plan):
    assert run("set", str(plan), "Ozeanchemie", "--status", "ok", "--grade", "1,3", "--stand", "2026-08-01", "--schnitt", "2,3").returncode == 0
    text = plan.read_text(encoding="utf-8")
    assert "| Ozeanchemie | 7,5 | Chemie, Physik | ok | 1,3 |" in text
    assert "stand: 2026-08-01" in text and "schnitt: 2,3" in text
    assert "Passed 85 of 180" in run("show", str(plan)).stdout
    assert run("move", str(plan), "Tiefseeforschung", "4. Semester").returncode == 0
    removed = run("remove", str(plan), "Tauchpraktikum")
    assert removed.returncode == 0 and "total says 180" in removed.stderr


def test_ambiguous_name_is_an_error_and_leaves_the_file(plan):
    before = plan.read_text(encoding="utf-8")
    result = run("set", str(plan), "Wahlmodul", "--status", "ok")
    assert result.returncode == 1 and "matches 2 modules" in result.stderr
    assert plan.read_text(encoding="utf-8") == before


def test_set_without_a_change_is_an_error(plan):
    assert run("set", str(plan), "Biochemie").returncode == 1
    assert run("set", str(plan)).returncode == 1


def test_render_writes_svg_and_refuses_a_broken_plan(plan):
    assert run("render", str(plan), "--width", "1200").returncode == 0
    assert plan.with_suffix(".svg").is_file()
    text = plan.read_text(encoding="utf-8").replace("| Statistik | 5 | Mathematik & Daten | ok |", "| Statistik | 5 | Nein | ok |")
    plan.write_text(text, encoding="utf-8")
    plan.with_suffix(".svg").unlink()
    assert run("render", str(plan)).returncode == 1
    assert not plan.with_suffix(".svg").exists()


def test_render_png_without_browser_keeps_the_svg(plan, monkeypatch):
    monkeypatch.setattr(modulplan, "find_chrome", lambda: "")
    assert modulplan.main(["render", str(plan), "--png"]) == 1
    assert plan.with_suffix(".svg").is_file() and not plan.with_suffix(".png").exists()


@pytest.mark.skipif(not modulplan.find_chrome(), reason="no Chrome or Chromium")
def test_render_png_has_the_requested_size(plan):
    assert run("render", str(plan), "--png", "--width", "1200").returncode == 0
    assert modulplan.png_size(plan.with_suffix(".png")) == (1200, 1000)


def test_advertise_answers_without_imports_of_the_tool(tmp_path):
    result = run("--advertise", home=tmp_path)
    record = json.loads(result.stdout)[0]
    assert record["alias"] == record["skill_name"] == "modulplan"
    assert record["skill_status"] == "absent"


def test_skill_install_and_uninstall_in_a_temporary_home(tmp_path):
    assert run("--install-skill", home=tmp_path).returncode == 0
    claude = tmp_path / ".claude/skills/modulplan/SKILL.md"
    codex = tmp_path / ".agents/skills/modulplan/SKILL.md"
    assert claude.read_text(encoding="utf-8") == codex.read_text(encoding="utf-8") == modulplan.SKILL_MD_CONTENT
    assert json.loads(run("--advertise", home=tmp_path).stdout)[0]["skill_status"] == "current"
    claude.write_text("alt", encoding="utf-8")
    assert json.loads(run("--advertise", home=tmp_path).stdout)[0]["skill_status"] == "stale"
    assert run("--uninstall-skill", home=tmp_path).returncode == 0
    assert not claude.parent.exists() and not codex.parent.exists()


def test_skill_frontmatter_has_name_and_description():
    head = modulplan.SKILL_MD_CONTENT.split("---")[1]
    assert "name: modulplan" in head and "description:" in head
