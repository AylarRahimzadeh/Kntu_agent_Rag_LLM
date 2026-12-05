"""Project-wide constants shared across multiple modules.

Centralising constants here eliminates the risk of silent drift when the same
value is duplicated in several files.  Import from here instead of redefining.
"""
from __future__ import annotations

# Separator injected between ancestor titles when building breadcrumb paths.
# Format: "root_title > parent_title > node_title"
# Must stay in sync between hierarchy_extractor and persian_normalizer — which
# is why it lives here rather than in either of those modules.
BREADCRUMB_SEP: str = " > "
