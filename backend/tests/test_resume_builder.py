import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf as fitz
from pydantic import ValidationError

from app.routes import resume_builder
from app.routes.resume_builder import (
    ResumeDraft,
    ResumeGenerateRequest,
    download_resume,
    generate_resume_draft,
)
from app.services.chat_store import ChatStore


class ResumeBuilderTests(unittest.TestCase):
    def test_each_supported_template_generates_readable_pdf(self):
        for template_id in (
            "classic-professional", "modern-professional", "executive-minimal"
        ):
            with self.subTest(template_id=template_id):
                response = download_resume(ResumeDraft(
                    template_id=template_id,
                    name="Template Candidate",
                    email="person@example.com",
                    portfolio="https://example.com/profile",
                    summary="Experienced software developer.",
                    technical_skills=["Python", "React"],
                ))

                async def read_body():
                    return b"".join([chunk async for chunk in response.body_iterator])

                pdf_bytes = asyncio.run(read_body())
                document = fitz.open(stream=pdf_bytes, filetype="pdf")
                self.assertEqual(document.page_count, 1)
                page = document[0]
                self.assertIn("Template Candidate", page.get_text())
                self.assertTrue(any("mailto:person@example.com" in link["uri"] for link in page.get_links()))
                self.assertTrue(any("https://example.com/profile" in link["uri"] for link in page.get_links()))

    def test_unknown_template_identifier_is_rejected(self):
        with self.assertRaises(ValidationError):
            ResumeDraft(template_id="unrecognized-template")

    def test_generate_uses_gemini_and_keeps_missing_details_blank(self):
        conversation_id = str(uuid4())
        output = {
            "assistant_message": "Please provide your education, projects, and contact details.",
            "ready_to_preview": False,
            "resume": {
                "name": "", "email": "", "phone": "", "location": "", "portfolio": "",
                "summary": "", "technical_skills": [], "education": [], "experience": [],
                "projects": [], "certifications": [], "achievements": [],
                "missing_information": ["contact details", "education", "projects"],
            },
        }
        with tempfile.TemporaryDirectory() as folder:
            store = ChatStore(Path(folder) / "chat.sqlite3")
            with patch.object(resume_builder, "chat_store", store), patch.object(
                resume_builder, "generate_reply", return_value=json.dumps(output)
            ) as gemini:
                result = generate_resume_draft(ResumeGenerateRequest(
                    conversation_id=conversation_id,
                    message="Create a Python Developer resume; I have not provided details yet.",
                ))
            self.assertEqual(result["resume"].name, "")
            self.assertFalse(result["ready_to_preview"])
            self.assertEqual(len(store.list_messages(conversation_id)), 2)
            self.assertIn("ONLY facts stated", gemini.call_args.args[0][-1]["content"])

    def test_pdf_is_valid_selectable_text_and_handles_multiple_pages(self):
        data = ResumeDraft(
            name="Test Candidate",
            email="candidate@example.com",
            portfolio="https://example.com/portfolio",
            summary="Python developer.",
            technical_skills=["Python", "FastAPI"],
            projects=[f"Project entry {i}: " + ("A long detail. " * 120) for i in range(30)],
        )
        response = download_resume(data)

        async def read_body():
            return b"".join([chunk async for chunk in response.body_iterator])

        pdf_bytes = asyncio.run(read_body())
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
        self.assertGreater(document.page_count, 1)
        text = "\n".join(page.get_text() for page in document)
        self.assertIn("Test Candidate", text)
        self.assertIn("Project entry 29", text)
        self.assertIn("candidate@example.com", text)
        self.assertTrue(response.headers["content-disposition"].endswith('.pdf"'))

    def test_pdf_escapes_user_supplied_markup(self):
        data = ResumeDraft(name="<script>alert(1)</script>", summary="Safe text")
        response = download_resume(data)

        async def read_body():
            return b"".join([chunk async for chunk in response.body_iterator])

        pdf_bytes = asyncio.run(read_body())
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
        self.assertIn("<script>alert(1)</script>", document[0].get_text())


if __name__ == "__main__":
    unittest.main()
