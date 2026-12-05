from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Document, FrequentPrompt

# Public landing statistics (roadmap 1.4).
#
# Only aggregate counts are exposed — never document names, questions or user
# data. The landing page uses these to avoid invented numbers; when a count is
# zero the UI says the knowledge base is still being prepared instead of
# pretending the corpus is bigger than it is.
#
# Keep this endpoint cheap: it runs on every landing visit and must never call
# the remote RAG engine (the ngrok tunnel may be down).


def get_public_stats(db: Session) -> Dict[str, object]:
    regulations = db.scalar(
        select(func.count(func.distinct(Document.regulation_title))).where(
            Document.is_current == True,  # noqa: E712 - SQLAlchemy expression
            Document.regulation_title.is_not(None),
            Document.regulation_title != "",
        )
    ) or 0
    documents = db.scalar(
        select(func.count(Document.id)).where(Document.is_current == True)  # noqa: E712
    ) or 0
    faqs = db.scalar(
        select(func.count(FrequentPrompt.id)).where(
            FrequentPrompt.is_active == True  # noqa: E712
        )
    ) or 0

    return {
        "regulations": int(regulations),
        "documents": int(documents),
        "faqs": int(faqs),
        "generated_at": datetime.now(timezone.utc),
    }
