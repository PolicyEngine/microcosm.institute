#!/usr/bin/env python3
"""Write the Dynamics progress files into dynamics/progress.html.

The page loads the JSON files in dynamics/progress-data/ and falls back on a
copy of each inside its script. Run this from the repository root after one of
the files changes, set DATA_DATE and the static #asof line in the page to the
day of the new files, then run the checks:

    python3 scripts/bake-dynamics-progress.py
    python3 scripts/check-dynamics-progress.py StaticPageTest
"""

import json
import re
from pathlib import Path

DYNAMICS = Path(__file__).resolve().parents[1] / "dynamics"
PAGE = DYNAMICS / "progress.html"
FILES = {
    "BAKED": "progress.json",
    "BAKED_SCORECARD": "scorecard.json",
    "BAKED_DETAIL": "detail.json",
}


def main():
    html = PAGE.read_text(encoding="utf-8")
    for name, filename in FILES.items():
        data = json.loads(
            (DYNAMICS / "progress-data" / filename).read_text(encoding="utf-8")
        )
        # "<" is escaped so that no string can end the inline script.
        literal = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        line = f"  var {name} = {literal};"
        html, count = re.subn(
            rf"^  var {name} = .*;$", lambda _: line, html, flags=re.MULTILINE
        )
        if count != 1:
            raise SystemExit(f"expected one line for {name}, found {count}")
    PAGE.write_text(html, encoding="utf-8")
    print(f"baked {len(FILES)} files into {PAGE.name}")


if __name__ == "__main__":
    main()
