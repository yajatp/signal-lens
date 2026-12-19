"""Build the keyless single-file atlas from the maintained web sources."""
import argparse
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected one portable atlas marker: {old}")
    return text.replace(old, new, 1)


def build() -> str:
    html = (WEB / "index.html").read_text()
    css = (WEB / "style.css").read_text()
    js = "\n;\n".join((WEB / name).read_text() for name in ("viz.js", "app.js"))
    if "</script" in js.lower():
        raise ValueError("JavaScript must not contain a raw closing script tag")
    icon = "data:image/svg+xml," + quote((WEB / "mark.svg").read_text(), safe="")
    html = html.replace('href="mark.svg"', f'href="{icon}"')
    html = html.replace('src="mark.svg"', f'src="{icon}"')
    html = replace_once(html, '<link rel="stylesheet" href="style.css">', f"<style>\n{css}\n</style>")
    embedded = []
    for name in ("atlas", "calibration"):
        # JSON is text here, not markup. Escaping '<' cannot change the decoded fixture.
        data = (WEB / "data" / f"{name}.json").read_text().replace("<", r"\u003c")
        embedded.append(f'<script id="{name}-data" type="application/json">{data}</script>')
    for name in ("viz.js", "app.js"):
        html = replace_once(html, f'<script defer src="{name}"></script>', "")
    scripts = "\n".join(embedded)
    html = replace_once(html, "</body>", f"{scripts}\n<script>\n{js}\n</script>\n</body>")
    return html


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build(), encoding="utf-8")


if __name__ == "__main__":
    main()
