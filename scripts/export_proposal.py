"""Export docs/TECHNICAL_PROPOSAL.md to PDF with the mermaid diagrams rendered.

Pandoc and the mermaid CLI are not installable on this Mac (Homebrew is blocked until Xcode is updated), so:
markdown (the `markdown` package) -> HTML with mermaid.js from a CDN and print CSS -> headless Chrome/Brave
prints it to PDF after a virtual-time budget long enough for mermaid to draw.

Run:  .venv/bin/python scripts/export_proposal.py [docs/TECHNICAL_PROPOSAL.md] [TECHNICAL_PROPOSAL.pdf]
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

import markdown

REPO = Path(__file__).resolve().parents[1]
BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
MERMAID_JS = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"

CSS = """
@page { size: A4; margin: 15mm 15mm; }
body { font-family: -apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.4; color: #111; max-width: 100%; }
h1 { font-size: 20pt; margin: 0 0 6pt; } h2 { font-size: 13pt; margin: 11pt 0 4pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12pt 0 4pt; page-break-after: avoid; }
p { margin: 5pt 0; } li { margin: 1pt 0; } p, li { orphans: 3; widows: 3; } code { font-family: Menlo, monospace; font-size: 9pt; background: #f3f3f1; padding: 0 2px; }
pre { background: #f3f3f1; padding: 8px; font-size: 8.5pt; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 4pt 0; page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 3px 5px; vertical-align: top; text-align: left; }
.mermaid { page-break-inside: avoid; margin: 4pt 0; } .mermaid svg { max-width: 100%; height: auto; }
a { color: #0b5cad; text-decoration: none; }
"""

MERMAID_BLOCK = re.compile(r"```mermaid\n(.*?)```", re.S)


def to_html(md_text: str) -> str:
    # Pull mermaid blocks out before markdown touches them; put each back as <pre class="mermaid">.
    diagrams: list[str] = []

    def stash(match: re.Match) -> str:
        diagrams.append(match.group(1))
        return f"\n\nMERMAIDBLOCK{len(diagrams) - 1}\n\n"

    body = markdown.markdown(MERMAID_BLOCK.sub(stash, md_text), extensions=["tables", "fenced_code", "sane_lists"])
    for index, diagram in enumerate(diagrams):
        body = body.replace(f"<p>MERMAIDBLOCK{index}</p>", f'<pre class="mermaid">{html.escape(diagram)}</pre>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Technical proposal</title>
<style>{CSS}</style></head><body>{body}
<script src="{MERMAID_JS}"></script>
<script>mermaid.initialize({{ startOnLoad: true, theme: 'neutral', flowchart: {{ useMaxWidth: true }}, er: {{ useMaxWidth: true }} }});</script>
</body></html>"""


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if browser is None:
        raise SystemExit("no Chrome or Brave found for the PDF step")
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=15000",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()], check=True, capture_output=True, timeout=180)


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "docs" / "TECHNICAL_PROPOSAL.md"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / "TECHNICAL_PROPOSAL.pdf"
    html_path = target.with_suffix(".html")
    html_path.write_text(to_html(source.read_text(encoding="utf-8")), encoding="utf-8")
    print_pdf(html_path, target)
    print(f"wrote {target} ({target.stat().st_size // 1024} KB) and {html_path}")


if __name__ == "__main__":
    main()
