"""SQLite persistence for completed resume analyses."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


DEFAULT_DATABASE_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "analysis_history.sqlite3"
)


class AnalysisHistoryStore:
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
        """Create the history table if it does not already exist."""
        with self._connection() as connection:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS analysis_history (
                        analysis_id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        job_description TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        general_ats_score REAL,
                        general_ats_json TEXT NOT NULL,
                        job_match_score REAL,
                        job_match_json TEXT,
                        required_skills_json TEXT NOT NULL,
                        preferred_skills_json TEXT NOT NULL,
                        alternative_skills_json TEXT NOT NULL,
                        evidence_json TEXT NOT NULL,
                        suggestions_json TEXT NOT NULL,
                        response_json TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_analysis_history_created_at "
                    "ON analysis_history(created_at DESC)"
                )

    @staticmethod
    def _json(value) -> str:
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    @classmethod
    def _without_resume_excerpts(cls, value):
        """Keep evidence metadata while dropping copied resume context snippets."""
        if isinstance(value, dict):
            return {
                key: cls._without_resume_excerpts(item)
                for key, item in value.items()
                if key != "snippet"
            }
        if isinstance(value, list):
            return [cls._without_resume_excerpts(item) for item in value]
        return value

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict:
        response = json.loads(row["response_json"])
        return {
            "analysis_id": row["analysis_id"],
            "filename": row["filename"],
            "job_description": row["job_description"],
            "created_at": row["created_at"],
            "general_ats_score": row["general_ats_score"],
            "job_match_score": row["job_match_score"],
            "response": response,
        }

    def save(
        self,
        analysis_id: str,
        filename: str,
        job_description: str,
        created_at: str,
        response: dict,
    ) -> None:
        """Save one successful analysis atomically; resume text is not accepted."""
        self.initialize()

        general_ats = response.get("general_ats") or {}
        job_match = response.get("job_match") or {}
        skill_match = job_match.get("skill_match") or {}
        evidence = job_match.get("evidence_summary") or {}
        required = skill_match.get("required") or {}
        preferred = skill_match.get("preferred") or {}
        alternatives = {
            "required": required.get("alternative_requirements")
            or required.get("alternative_groups", []),
            "preferred": preferred.get("alternative_requirements")
            or preferred.get("alternative_groups", []),
        }

        values = (
            analysis_id,
            filename,
            job_description,
            created_at,
            general_ats.get("score"),
            self._json(general_ats),
            job_match.get("score"),
            self._json(self._without_resume_excerpts(job_match)) if job_match else None,
            self._json(self._without_resume_excerpts(required)),
            self._json(self._without_resume_excerpts(preferred)),
            self._json(self._without_resume_excerpts(alternatives)),
            self._json(self._without_resume_excerpts(evidence)),
            self._json(response.get("suggestions", [])),
            self._json(self._without_resume_excerpts(response)),
        )

        with self._connection() as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """
                    INSERT INTO analysis_history (
                        analysis_id, filename, job_description, created_at,
                        general_ats_score, general_ats_json, job_match_score,
                        job_match_json, required_skills_json,
                        preferred_skills_json, alternative_skills_json,
                        evidence_json, suggestions_json, response_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    values,
                )

    def list(self) -> list[dict]:
        self.initialize()
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT analysis_id, filename, job_description, created_at,
                       general_ats_score, job_match_score
                FROM analysis_history
                ORDER BY created_at DESC, rowid DESC
                """
            ).fetchall()
        return [
            {
                "analysis_id": row["analysis_id"],
                "filename": row["filename"],
                "job_description": row["job_description"],
                "created_at": row["created_at"],
                "general_ats_score": row["general_ats_score"],
                "job_match_score": row["job_match_score"],
            }
            for row in rows
        ]

    def get(self, analysis_id: str) -> dict | None:
        self.initialize()
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT analysis_id, filename, job_description, created_at,
                       general_ats_score, job_match_score, response_json
                FROM analysis_history
                WHERE analysis_id = ?
                """,
                (analysis_id,),
            ).fetchone()
        return self._decode(row) if row else None

    def delete(self, analysis_id: str) -> bool:
        self.initialize()
        with self._connection() as connection:
            with connection:
                cursor = connection.execute(
                    "DELETE FROM analysis_history WHERE analysis_id = ?",
                    (analysis_id,),
                )
                return cursor.rowcount > 0


history_store = AnalysisHistoryStore()
