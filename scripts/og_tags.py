"""Post-render step: add og:url and og:type to every page.

Quarto writes og:title, og:description and og:image but not og:url, which LinkedIn's
link-preview crawler treats as required. The canonical URL is site-url plus the page path.
"""
import os, pathlib, re

SITE = "https://nathanbarber213.github.io/weighing-the-evidence"
out = pathlib.Path(os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_site"))
files = os.environ.get("QUARTO_PROJECT_OUTPUT_FILES")
paths = [pathlib.Path(p) for p in files.split("\n") if p.endswith(".html")] if files else out.rglob("*.html")
for p in paths:
    if not p.exists():
        continue
    html = p.read_text(encoding="utf-8")
    if 'property="og:url"' in html or 'property="og:title"' not in html:
        continue
    rel = p.resolve().relative_to(out.resolve()).as_posix()
    url = f"{SITE}/" + ("" if rel == "index.html" else re.sub(r"index\.html$", "", rel))
    kind = "website" if rel == "index.html" else "article"
    tags = f'<meta property="og:url" content="{url}">\n<meta property="og:type" content="{kind}">\n'
    html = html.replace('<meta property="og:title"', tags + '<meta property="og:title"', 1)
    p.write_text(html, encoding="utf-8")
