"""SQLite persistence and resume context retrieval for chatbot conversations."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from app.services.history_store import DEFAULT_DATABASE_PATH, history_store


class ChatStore:
    def __init__(self, database_path: Path | str = DEFAULT_DATABASE_PATH):
        self.database_path = Path(database_path)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connection() as connection:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chat_messages (
                        message_id TEXT PRIMARY KEY,
                        conversation_id TEXT NOT NULL,
                        role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation "
                    "ON chat_messages(conversation_id, created_at)"
                )

    def append_message(self, conversation_id: str, role: str, content: str) -> dict:
        if role not in {"user", "assistant"}:
            raise ValueError("Invalid chat message role")
        self.initialize()
        message = {
            "message_id": str(uuid4()),
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._connection() as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """
                    INSERT INTO chat_messages (
                        message_id, conversation_id, role, content, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        message["message_id"],
                        message["conversation_id"],
                        message["role"],
                        message["content"],
                        message["created_at"],
                    ),
                )
        return message

    def list_messages(self, conversation_id: str, limit: int = 100) -> list[dict]:
        self.initialize()
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT message_id, conversation_id, role, content, created_at
                FROM (
                    SELECT rowid AS row_number, message_id, conversation_id,
                           role, content, created_at
                    FROM chat_messages
                    WHERE conversation_id = ?
                    ORDER BY rowid DESC
                    LIMIT ?
                )
                ORDER BY row_number ASC
                """,
                (conversation_id, max(1, min(limit, 100))),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear(self, conversation_id: str) -> int:
        self.initialize()
        with self._connection() as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                cursor = connection.execute(
                    "DELETE FROM chat_messages WHERE conversation_id = ?",
                    (conversation_id,),
                )
                return cursor.rowcount

    def latest_analysis_context(self) -> dict | None:
        """Return compact structured context from the newest saved analysis."""
        records = history_store.list()
        if not records:
            return None
        record = history_store.get(records[0]["analysis_id"])
        if not record:
            return None

        response = record.get("response") or {}
        general = response.get("general_ats") or {}
        job_match = response.get("job_match") or {}
        skill_match = job_match.get("skill_match") or {}
        required = skill_match.get("required") or {}
        preferred = skill_match.get("preferred") or {}
        evidence = job_match.get("evidence_summary") or {}

        def skill_section(section: dict) -> dict:
            return {
                "total": section.get("total", 0),
                "matched": section.get("matched", 0),
                "percentage": section.get("percentage", 0),
                "matched_skills": section.get("matched_skills", []),
                "missing_skills": section.get("missing_skills", []),
                "alternative_requirements": section.get("alternative_requirements")
                or section.get("alternative_group_evidence", [])
                or section.get("alternative_groups", []),
            }

        required_evidence = required.get("required_evidence") or {}
        evidence_details = [
            {
                "requirement": skill,
                "status": details.get("status"),
                "evidence_sections": details.get("evidence_sections", []),
                "matched_options": details.get("matched_options", []),
            }
            for skill, details in required_evidence.items()
        ]

        return {
            "resume_filename": record["filename"],
            "analysis_date": record["created_at"],
            "general_ats": {
                "score": general.get("score"),
                "grade": general.get("grade"),
                "breakdown": general.get("score_breakdown", {}),
                "sections_detected": general.get("sections_detected", {}),
            },
            "job_match": {
                "score": job_match.get("score"),
                "grade": job_match.get("grade"),
                "breakdown": job_match.get("category_scores", {}),
                "experience": job_match.get("experience_match", {}),
                "education": job_match.get("education_match", {}),
                "keyword_overlap": job_match.get("keyword_match", {}),
            } if job_match else None,
            "required_skills": skill_section(required),
            "preferred_skills": skill_section(preferred),
            "evidence": {
                "coverage": evidence.get("evidence_coverage", evidence.get("evidence_percentage")),
                "quality": evidence.get("evidence_quality"),
                "points": evidence.get("evidence_points"),
                "required_total": evidence.get("required_total"),
                "details": evidence_details,
            },
            "suggestions": response.get("suggestions", []),
            "job_description": record.get("job_description", ""),
        }


chat_store = ChatStore()
