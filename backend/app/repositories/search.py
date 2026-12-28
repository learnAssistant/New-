"""SQLite FTS5 search indexed by migration triggers, not post-commit callbacks."""

import re

from sqlalchemy import text
from sqlalchemy.orm import Session


class SearchRepository:
    def __init__(self, db: Session):
        self.db = db

    def search(self, query: str, limit: int = 50, offset: int = 0):
        # Quote each term and do not allow caller-supplied FTS operators.
        terms = re.findall(r"[^\W_]+", query, flags=re.UNICODE)[:20]
        if not terms:
            return []
        expression = " AND ".join(f'"{term}"' for term in terms)
        statement = text("""
            SELECT workspace_search.kind, abs(workspace_search.rowid) AS id,
                   workspace_search.title,
                   snippet(workspace_search, 2, '', '', '…', 24) AS excerpt,
                   CASE WHEN workspace_search.kind='messages' THEN d.parent_id ELSE NULL END AS conversation_id
            FROM workspace_search
            LEFT JOIN domain_records d ON workspace_search.rowid=-d.id AND workspace_search.kind='messages'
            LEFT JOIN domain_records p ON d.parent_id=p.id
            WHERE workspace_search MATCH :expression
            AND (workspace_search.kind!='messages' OR p.state!='trashed')
            ORDER BY bm25(workspace_search), workspace_search.rowid
            LIMIT :limit OFFSET :offset
        """)
        return [
            dict(row)
            for row in self.db.execute(
                statement,
                {
                    "expression": expression,
                    "limit": limit,
                    "offset": offset,
                },
            ).mappings()
        ]
