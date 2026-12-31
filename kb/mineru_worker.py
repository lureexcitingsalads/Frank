"""Reads PDF pages with MinerU, in a process of its own (started by kb/mineru.py, never imported).

MinerU brings its own packages, which Frank doesn't load: this file runs with their folder on the path.
One line per page on stdout, so a job that is stopped keeps the pages it had finished:
    @@page {"n": 12, "text": "..."}      or      @@page {"n": 12, "error": "..."}
"""

import json
import os
import sys

MARK = "@@page "


def main() -> None:
    path, tier, mode, pages = sys.argv[1:5]
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, os.environ["FRANK_MINERU_LIB"])  # the drive's own Python ignores PYTHONPATH
    from mineru import parse
    for n in json.loads(pages):
        try:
            result = parse(path, tier=tier, ocr_mode=mode, page_range=str(n))
            row = {"n": n, "text": result.markdown()}
        except Exception as exc:
            row = {"n": n, "error": f"{type(exc).__name__}: {exc}"[:300]}
        print(MARK + json.dumps(row), flush=True)


if __name__ == "__main__":  # MinerU starts helper processes, which import this file again
    main()
