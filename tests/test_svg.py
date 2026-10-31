import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import pytest

import modulplan
import modulplan_format as fmt
import modulplan_svg as svg
from test_format import GOOD, read_example

NS = "{http://www.w3.org/2000/svg}"

MEASURE = """<!doctype html><meta charset="utf-8"><body style="margin:0">%s<pre id="out"></pre><script>
const bad = [];
for (const g of document.querySelectorAll('g.box')) {
  const r = g.querySelector('rect').getBBox();
  for (const t of g.querySelectorAll('text')) {
    const b = t.getBBox();
    if (b.x < r.x || b.x + b.width > r.x + r.width || b.y + b.height * 0.15 < r.y || b.y + b.height * 0.85 > r.y + r.height)
      bad.push(t.textContent + ' in ' + g.dataset.name);
  }
}
document.getElementById('out').textContent = JSON.stringify(bad);
</script>"""


def texts(svg_text):
    return " ".join(t.text or "" for t in ET.fromstring(svg_text).iter(NS + "text"))


def test_example_is_well_formed_and_has_every_module():
    plan = fmt.parse(read_example())
    out = svg.render(plan)
    root = ET.fromstring(out)
    assert root.get("width") is None and root.get("viewBox")
    sized = ET.fromstring(svg.render(plan, 2400))
    assert sized.get("width") == "2400" and sized.get("height") == "2000"
    names = {g.get("data-name") for g in root.iter(NS + "g") if g.get("class") == "box"}
    for section in plan.sections:
        assert {m.name for m in section.modules} <= names


def test_ampersand_is_escaped():
    out = svg.render(fmt.parse(GOOD))
    ET.fromstring(out)
    assert "Fach &amp; Mehr" in out


def test_sums_and_today_line():
    out = texts(svg.render(fmt.parse(read_example())))
    assert "gesamt 77,5" in out and "mit offenen 90" in out and "gesamt 180" in out and "heute" in out
    assert "77,5 / 180 ECTS bestanden, Schnitt 2,4" in out


def test_english_labels_and_decimal_point():
    out = texts(svg.render(fmt.parse(GOOD.replace("title: T", "title: T\nlang: en"))))
    assert "total 10" in out or "total 15" in out
    assert "gesamt" not in out


def test_width_table_is_arial():
    assert svg.text_width("Ä", 1000) == svg.text_width("A", 1000) == 667
    assert svg.text_width("a", 1000, bold=True) == 556


def test_wrap_breaks_at_spaces_and_hyphens():
    assert svg.wrap("ein zwei", 20, False, 1000) == ["ein zwei"]
    assert svg.wrap("ein zwei", 20, False, 40) == ["ein", "zwei"]
    assert svg.wrap("Bio-Chemie", 20, False, 60) == ["Bio-", "Chemie"]


def test_many_modules_stay_inside_the_frame():
    rows = "".join(f"| Modul {i} | 1 | A, B | plan | | | |\n" for i in range(40))
    text = GOOD.replace("total: 15", "total: 55") + rows
    root = ET.fromstring(svg.render(fmt.parse(text)))
    lowest = max(float(r.get("y")) + float(r.get("height")) for g in root.iter(NS + "g")
                 if g.get("class") == "box" for r in g.iter(NS + "rect"))
    assert lowest < 1050


@pytest.mark.skipif(not modulplan.find_chrome(), reason="no Chrome or Chromium")
def test_no_text_leaves_its_box_in_a_real_browser():
    """Measures with the browser's own font metrics, which the width table only estimates."""
    plan = fmt.parse(read_example())
    work = tempfile.mkdtemp()
    try:
        page = os.path.join(work, "page.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(MEASURE % svg.render(plan))
        result = subprocess.run([modulplan.find_chrome(), "--headless", "--disable-gpu", f"--user-data-dir={work}/p",
                                 "--dump-dom", "file://" + page], capture_output=True, text=True, timeout=120)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    marker = result.stdout.split('<pre id="out">')[1].split("</pre>")[0]
    assert json.loads(marker.replace("&amp;", "&")) == []
