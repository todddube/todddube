#!/usr/bin/env python3
"""Preview the site and the profile README locally, before anything is pushed.

    python3 .github/scripts/preview.py            # rebuild the cards from projects.json, serve on :8000
    python3 .github/scripts/preview.py --fresh    # first run the real generator with `gh auth token`
                                                  # (rewrites projects.json, README.md, assets/profile in your
                                                  # working tree: `git diff` shows it, `git checkout .` undoes it)

Then open
    http://localhost:8000/                  the site
    http://localhost:8000/preview/          the profile README's cards, dark and light side by side

Nothing is committed or pushed, and the preview page is written to preview/ (gitignored).
"""
import functools
import http.server
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import profile_cards  # noqa: E402


def build():
    data = json.loads((ROOT / "projects.json").read_text())
    version = json.loads((ROOT / "versions.json").read_text()).get("current")
    out = ROOT / "preview"
    cards = out / "cards"
    profile_cards.write_cards(data, cards, version)
    names = ["top", "stats", "ticker", "hero", "score"]
    heads = ["leader-board", "most-active", "co-op", "high-score", "more-projects", "everything-else"]

    def col(theme):
        imgs = "".join(f'<img src="cards/{n}-{theme}.svg" alt="{n}">' for n in names)
        imgs += "".join(f'<img src="cards/h-{h}-{theme}.svg" alt="{h}">' for h in heads)
        return imgs

    (out / "index.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>README preview</title>"
        "<style>body{margin:0;display:flex;flex-wrap:wrap;font:14px sans-serif}"
        ".c{flex:1 1 440px;padding:24px;box-sizing:border-box}.dark{background:#0d1117}.light{background:#fff}"
        "img{display:block;width:100%;max-width:880px;margin:0 auto 12px}</style>"
        f'<div class="c dark">{col("dark")}</div><div class="c light">{col("light")}</div>'
    )
    print(f"cards written to {cards}")


def main(argv):
    if "--fresh" in argv:
        token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run([sys.executable, str(ROOT / ".github/scripts/update_projects.py")],
                       env={**os.environ, "GITHUB_TOKEN": token}, check=True)
    (ROOT / "preview").mkdir(exist_ok=True)
    build()
    port = 8000
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    print(f"Site:   http://localhost:{port}/\nREADME: http://localhost:{port}/preview/\nCtrl-C to stop")
    try:
        http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
