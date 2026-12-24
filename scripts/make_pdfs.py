"""Render the main Markdown documents to PDF in docs/pdf/ (uses the Playwright Chromium).

Run from the repo root:  uv run python scripts/make_pdfs.py
"""

import re
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = {
    "README.md": "README.pdf",
    "SYSTEM_CARD.md": "SYSTEM_CARD.pdf",
    "docs/walkthrough.md": "walkthrough.pdf",
    "docs/project_qa.md": "project_qa.pdf",
    "docs/study_plan.md": "study_plan.pdf",
    "docs/evaluation.md": "evaluation.pdf",
}
CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 10.5pt;
       line-height: 1.45; color: #191919; max-width: 760px; margin: 0 auto; }
h1 { font-size: 20pt; border-bottom: 2px solid #257de0; padding-bottom: 4px; }
h2 { font-size: 14pt; margin-top: 1.4em; } h3 { font-size: 11.5pt; margin-top: 1.2em; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 0.6em 0; }
th, td { border: 1px solid #d0d0d0; padding: 4px 6px; vertical-align: top; text-align: left; }
th { background: #eef4fc; }
code { background: #f3f3f3; padding: 1px 3px; border-radius: 3px; font-size: 9pt; }
pre { background: #f6f6f6; padding: 8px; border-radius: 4px; overflow-x: auto; font-size: 8.5pt; }
pre code { background: none; padding: 0; }
blockquote { border-left: 3px solid #f2a600; margin: 0.8em 0; padding: 2px 10px;
             background: #fffaf0; }
img { max-width: 100%; }
.footer { color: #666; font-size: 8pt; margin-top: 2em; }
"""

JS = """
const { chromium } = require('playwright');
(async () => {
  const [html, pdf] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + html, { waitUntil: 'load' });
  await p.pdf({ path: pdf, format: 'A4', printBackground: true,
                margin: { top: '18mm', bottom: '18mm', left: '16mm', right: '16mm' } });
  await b.close();
})();
"""


def fix_lists(text: str) -> str:
    """Python-Markdown needs a blank line before a list; GitHub does not. Add one."""
    out: list[str] = []
    item = re.compile(r"^\s*(?:[-*]|\d+\.)\s")
    for line in text.splitlines():
        if (
            item.match(line)
            and out
            and out[-1].strip()
            and not item.match(out[-1])
            and not out[-1].startswith((" ", "\t"))
        ):
            out.append("")
        out.append(line)
    return "\n".join(out)


def main() -> None:
    out_dir = ROOT / "docs" / "pdf"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        js = Path(tmp) / "pdf.js"
        js.write_text(JS)
        for src, dst in DOCS.items():
            md_path = ROOT / src
            body = markdown.markdown(
                fix_lists(md_path.read_text(encoding="utf-8")),
                extensions=["tables", "fenced_code", "sane_lists"],
            )
            html = (
                f"<html><head><meta charset='utf-8'><base href='file://{md_path.parent}/'>"
                f"<style>{CSS}</style></head><body>{body}"
                "<p class='footer'>uw-doc-assistant · all data synthetic</p></body></html>"
            )
            html_path = Path(tmp) / (md_path.stem + ".html")
            html_path.write_text(html, encoding="utf-8")
            subprocess.run(
                ["node", str(js), str(html_path), str(out_dir / dst)], check=True, cwd=tmp
            )
            print("wrote", out_dir / dst)


if __name__ == "__main__":
    main()
