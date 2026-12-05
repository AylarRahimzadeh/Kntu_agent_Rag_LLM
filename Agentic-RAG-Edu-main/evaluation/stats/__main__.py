# -*- coding: utf-8 -*-
"""Package entry point: `python -m evaluation.stats A.jsonl B.jsonl metric`.

Runs the paired comparison CLI (see ``compare.main``). Using this instead of
``python -m evaluation.stats.compare`` avoids the sys.modules RuntimeWarning
(the package ``__init__`` already imports the compare module).
"""

from .compare import main

if __name__ == "__main__":
    raise SystemExit(main())
