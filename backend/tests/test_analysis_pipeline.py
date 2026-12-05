import asyncio
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

from fastapi import UploadFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routes.analysis import analyze_resume
from app.routes.resume import extract_text
from app.services.ats_engine import (
    SKILL_ALIASES,
    calculate_general_ats,
    calculate_job_match,
    classify_jd_skills,
    generate_suggestions,
)
from app.services.evidence_engine import apply_evidence_to_job_match
from app.services.history_store import AnalysisHistoryStore


RESUME = """Alex Candidate
alex@example.com | +1 555 123 4567
Professional Summary
Backend developer with Python experience.
Technical Skills
Python, FastAPI, Docker
Work Experience
Built REST APIs with Python and FastAPI.
Projects
Created a Flask migration project using Python.
Education
Bachelor of Computer Science
"""

JOB_DESCRIPTION = """Required Skills: Python, FastAPI or Flask, SQL
Preferred Skills: Docker, Kubernetes
"""

MARKDOWN_JOB_DESCRIPTION = """# Python Developer – Fresher

## Job Description
Develop backend applications with Python.

## Required Skills
- Strong fundamentals in Python programming.
- Experience with Flask or Django.
- Understanding of REST APIs and SQL.

## Preferred Skills
- FastAPI framework.
- Docker basics.
- Cloud platforms such as AWS or Azure.

## Responsibilities
- Collaborate with React developers and use MongoDB.

## Education
- B.E/B.Tech in Computer Science.

## Key Competencies
- Communication and teamwork.
"""


def make_docx(text: str) -> bytes:
    paragraphs = "".join(
        f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>"
        for line in text.splitlines()
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>'
        f"{paragraphs}</w:body></w:document>"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", document_xml)
    return output.getvalue()


def make_pdf(text: str) -> bytes:
    import pymupdf

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    output = document.tobytes()
    document.close()
    return output


class AnalysisPipelineTests(unittest.TestCase):
    def test_evidence_function_accepts_analysis_call_arguments(self):
        result = apply_evidence_to_job_match(
            job_match=calculate_job_match(RESUME, JOB_DESCRIPTION),
            resume_text=RESUME,
            skill_aliases=SKILL_ALIASES,
        )
        self.assertIn("evidence_summary", result)

    def test_resume_text_extraction_for_supported_formats(self):
        self.assertIn("Python", extract_text(RESUME.encode(), "txt"))
        self.assertIn("Python", extract_text(make_docx(RESUME), "docx"))
        self.assertIn("Python", extract_text(make_pdf(RESUME), "pdf"))

    def test_job_matching_and_evidence_keep_requirements_distinct(self):
        result = apply_evidence_to_job_match(
            RESUME,
            calculate_job_match(RESUME, JOB_DESCRIPTION),
            SKILL_ALIASES,
        )
        skill_match = result["skill_match"]
        required = skill_match["required"]
        preferred = skill_match["preferred"]

        self.assertIn("sql", required["missing_skills"])
        self.assertIn("kubernetes", preferred["missing_skills"])
        self.assertIn("docker", preferred["matched_skills"])
        self.assertEqual(required["total"], 3)
        group = required["alternative_group_evidence"][0]
        self.assertEqual(group["display"], "fastapi or flask")
        self.assertEqual(group["status"], "strong")
        self.assertEqual(required["evidence_total"], 3)
        self.assertEqual(
            required["required_evidence"]["python"]["best_evidence"]["section"],
            "experience",
        )
        group_options = required["required_evidence"]["fastapi or flask"]["option_evidence"]
        flask_evidence = next(item for item in group_options if item["skill"] == "flask")
        self.assertEqual(flask_evidence["best_evidence"]["section"], "projects")

    def test_markdown_sections_and_or_requirements_are_classified(self):
        classified = classify_jd_skills(MARKDOWN_JOB_DESCRIPTION)
        result = calculate_job_match(RESUME, MARKDOWN_JOB_DESCRIPTION)
        skill_match = result["skill_match"]

        self.assertEqual(
            classified["required"],
            ["django", "flask", "python", "rest api", "sql"],
        )
        self.assertEqual(
            classified["preferred"],
            ["aws", "azure", "docker", "fastapi"],
        )
        self.assertNotIn("react", classified["preferred"])
        self.assertNotIn("mongodb", classified["preferred"])
        self.assertEqual(skill_match["required"]["total"], 4)
        self.assertEqual(skill_match["preferred"]["total"], 3)
        self.assertEqual(
            skill_match["required"]["alternative_groups"],
            [("flask", "django")],
        )
        self.assertIn(
            ("aws", "azure"),
            skill_match["preferred"]["alternative_groups"],
        )
        self.assertEqual(
            skill_match["required"]["alternative_requirements"][0]["requirement"],
            "Flask or Django",
        )
        self.assertEqual(
            skill_match["required"]["alternative_requirements"][0]["matched_options"],
            ["flask"],
        )
        self.assertEqual(
            skill_match["preferred"]["alternative_requirements"][0]["requirement"],
            "AWS or Azure",
        )

    def test_general_ats_requires_real_headings_and_contact_details(self):
        sparse = "A short bio mentioning email, education, projects, and experience."
        result = calculate_general_ats(sparse)
        self.assertFalse(result["sections_detected"]["education"])
        self.assertFalse(result["sections_detected"]["projects"])
        self.assertFalse(result["email_found"])
        self.assertLess(result["score"], 70)
        self.assertEqual(
            sum(item["maximum"] for item in result["score_breakdown"].values()),
            100,
        )

    def test_complete_readable_resume_can_reach_full_general_score(self):
        detailed_resume = """candidate@example.com | +1 555 123 4567 | https://linkedin.com/in/candidate
Professional Summary
Python software developer focused on reliable backend systems.
Education
Bachelor of Computer Science.
Technical Skills
Python Java JavaScript TypeScript SQL MySQL FastAPI Flask React Docker AWS Git
Work Experience
""" + "\n".join(
            f"Designed and maintained a reliable software feature with documented test coverage {index}."
            for index in range(70)
        ) + """
Projects
Built and documented several software projects with measurable outcomes.
Certifications
Relevant technical training.
"""
        result = calculate_general_ats(detailed_resume)
        self.assertEqual(result["score"], 100)

    def test_evidence_metrics_separate_coverage_from_quality(self):
        resume = """Skills
Python
Summary
Interested in backend development.
Projects
Built an API with Flask.
"""
        job = "Required Skills: Python, Flask or Django, SQL"
        result = apply_evidence_to_job_match(
            resume,
            calculate_job_match(resume, job),
            SKILL_ALIASES,
        )
        summary = result["evidence_summary"]
        self.assertEqual(summary["coverage_denominator"], 3)
        self.assertEqual(summary["quality_denominator"], 2)
        self.assertLessEqual(summary["evidence_quality"], 100)
        self.assertIn("definitions", summary)
        required_evidence = result["skill_match"]["required"]["required_evidence"]
        self.assertEqual(required_evidence["python"]["status"], "weak")
        group = required_evidence["flask or django"]
        self.assertEqual(group["status"], "strong")
        self.assertEqual(group["matched_options"], ["flask"])

    def test_suggestions_are_separated_and_do_not_recommend_matched_skills(self):
        result = apply_evidence_to_job_match(
            RESUME,
            calculate_job_match(RESUME, MARKDOWN_JOB_DESCRIPTION),
            SKILL_ALIASES,
        )
        suggestions = generate_suggestions(
            calculate_general_ats(RESUME),
            result,
        )
        joined = " ".join(suggestions).lower()
        self.assertIn("required", joined)
        self.assertIn("preferred", joined)
        self.assertNotIn("add python", joined)
        self.assertEqual(len(suggestions), len(set(suggestions)))

    def test_valid_analysis_response_and_empty_job_description(self):
        async def run_analysis(job_description: str):
            upload = UploadFile(
                filename="resume.txt",
                file=io.BytesIO(RESUME.encode()),
            )
            return await analyze_resume(upload, job_description)

        with patch("app.routes.analysis.history_store.save") as save_analysis:
            response = asyncio.run(run_analysis(JOB_DESCRIPTION))
            empty_jd_response = asyncio.run(run_analysis("   "))
        self.assertEqual(save_analysis.call_count, 2)
        self.assertTrue(response["success"])
        self.assertTrue(response["history_saved"])
        self.assertIn("analysis_id", response)
        self.assertEqual(
            set(response),
            {
                "success", "candidate", "general_ats", "job_match",
                "suggestions", "scoring_note", "analysis_id", "created_at",
                "history_saved",
            },
        )
        self.assertIsNotNone(response["job_match"])
        self.assertEqual(
            response["suggestions"],
            list(dict.fromkeys(response["suggestions"])),
        )
        self.assertIsNone(empty_jd_response["job_match"])

    def test_history_store_crud_and_data_survive_store_restart(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "data" / "history.sqlite3"
            first_store = AnalysisHistoryStore(database_path)
            analysis_id = "a527b3da-e452-45c9-97ef-442394b771f0"
            response = {
                "success": True,
                "candidate": {"filename": "sample.pdf", "text_length": 123},
                "general_ats": {"score": 82, "score_breakdown": {"structure": 40}},
                "job_match": {
                    "score": 75,
                    "skill_match": {
                        "required": {
                            "matched_skills": ["python"],
                            "required_evidence": {
                                "python": {
                                    "occurrences": [{"snippet": "private resume excerpt", "section": "projects"}]
                                }
                            },
                        },
                        "preferred": {"missing_skills": ["docker"]},
                    },
                    "evidence_summary": {"evidence_quality": 90, "evidence_percentage": 60},
                },
                "suggestions": ["Add a project example."],
            }
            first_store.save(
                analysis_id=analysis_id,
                filename="sample.pdf",
                job_description="Required: Python",
                created_at="2026-12-05T12:00:00+00:00",
                response=response,
            )

            # A new store object behaves like a server restart while reusing the DB file.
            restarted_store = AnalysisHistoryStore(database_path)
            items = restarted_store.list()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["analysis_id"], analysis_id)
            self.assertEqual(items[0]["general_ats_score"], 82)
            detail = restarted_store.get(analysis_id)
            self.assertEqual(detail["response"]["job_match"]["score"], 75)
            self.assertEqual(detail["job_description"], "Required: Python")
            evidence_occurrence = detail["response"]["job_match"]["skill_match"]["required"]["required_evidence"]["python"]["occurrences"][0]
            self.assertNotIn("snippet", evidence_occurrence)
            self.assertEqual(evidence_occurrence["section"], "projects")
            self.assertTrue(restarted_store.delete(analysis_id))
            self.assertIsNone(restarted_store.get(analysis_id))


if __name__ == "__main__":
    unittest.main()
