import asyncio
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.routes.chat import ChatMessageRequest, send_chat_message
from app.services.chat_store import ChatStore
from app.services.gemini_service import (
    GeminiServiceError,
    _make_contents,
    generate_reply,
)


class ChatStoreTests(unittest.TestCase):
    def test_conversations_persist_are_isolated_and_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "chat.sqlite3"
            store = ChatStore(database)
            conversation_a = str(uuid4())
            conversation_b = str(uuid4())

            first = store.append_message(conversation_a, "user", "Hello")
            store.append_message(conversation_a, "assistant", "Hi there")
            store.append_message(conversation_b, "user", "Private thread")

            restarted_store = ChatStore(database)
            history_a = restarted_store.list_messages(conversation_a)
            history_b = restarted_store.list_messages(conversation_b)
            self.assertEqual([message["content"] for message in history_a], ["Hello", "Hi there"])
            self.assertEqual([message["content"] for message in history_b], ["Private thread"])
            self.assertEqual(history_a[0]["message_id"], first["message_id"])
            self.assertEqual(restarted_store.clear(conversation_a), 2)
            self.assertEqual(restarted_store.list_messages(conversation_a), [])
            self.assertEqual(len(restarted_store.list_messages(conversation_b)), 1)

    def test_history_memory_is_limited_to_recent_messages(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "chat.sqlite3")
            conversation = str(uuid4())
            for index in range(25):
                store.append_message(conversation, "user", f"Message {index}")
            recent = store.list_messages(conversation, limit=20)
            self.assertEqual(len(recent), 20)
            self.assertEqual(recent[0]["content"], "Message 5")
            self.assertEqual(recent[-1]["content"], "Message 24")

    def test_latest_resume_analysis_context_is_compact_and_structured(self):
        with patch("app.services.chat_store.history_store.list", return_value=[{"analysis_id": "id-1"}]), patch(
            "app.services.chat_store.history_store.get",
            return_value={
                "filename": "candidate.pdf",
                "created_at": "2026-12-05T12:00:00+00:00",
                "job_description": "Python backend developer",
                "response": {
                    "general_ats": {"score": 82, "score_breakdown": {"structure": 40}},
                    "job_match": {
                        "score": 61,
                        "skill_match": {
                            "required": {
                                "total": 2,
                                "matched": 1,
                                "matched_skills": ["python"],
                                "missing_skills": ["sql"],
                                "required_evidence": {
                                    "python": {"status": "strong", "evidence_sections": ["projects"]}
                                },
                            },
                            "preferred": {"matched_skills": ["docker"], "missing_skills": []},
                        },
                        "evidence_summary": {"evidence_percentage": 50, "evidence_quality": 100},
                    },
                    "suggestions": ["Add SQL only if you have used it."],
                },
            },
        ):
            context = ChatStore().latest_analysis_context()

        self.assertEqual(context["resume_filename"], "candidate.pdf")
        self.assertEqual(context["general_ats"]["score"], 82)
        self.assertEqual(context["required_skills"]["missing_skills"], ["sql"])
        self.assertEqual(context["evidence"]["details"][0]["evidence_sections"], ["projects"])
        self.assertEqual(context["job_description"], "Python backend developer")


class GeminiServiceTests(unittest.TestCase):
    def test_missing_api_key_fails_without_network_access(self):
        with patch.object(settings, "GEMINI_API_KEY", ""):
            with self.assertRaises(GeminiServiceError) as error:
                generate_reply([], None)
        self.assertEqual(error.exception.status_code, 503)

    def test_gemini_http_and_network_failures_are_safe(self):
        message = {"role": "user", "content": "Hello"}
        with patch.object(settings, "GEMINI_API_KEY", "test-key"), patch(
            "app.services.gemini_service.urlopen",
            side_effect=HTTPError(
                "https://example.invalid", 429, "limited", {},
                io.BytesIO(b'{"error":{"status":"RESOURCE_EXHAUSTED","message":"quota exceeded"}}'),
            ),
        ):
            with self.assertRaises(GeminiServiceError) as limited:
                generate_reply([message], None)
        self.assertEqual(limited.exception.status_code, 429)
        self.assertEqual(limited.exception.upstream_status, 429)
        self.assertIn("RESOURCE_EXHAUSTED", limited.exception.sanitized_error_body)
        self.assertNotIn("test-key", limited.exception.message)

        with patch.object(settings, "GEMINI_API_KEY", "test-key"), patch(
            "app.services.gemini_service.urlopen",
            side_effect=URLError("offline"),
        ):
            with self.assertRaises(GeminiServiceError) as offline:
                generate_reply([message], None)
        self.assertEqual(offline.exception.status_code, 503)

    def test_gemini_http_errors_have_specific_status_and_sanitized_body(self):
        message = {"role": "user", "content": "Hello"}
        cases = [
            (401, 502, "rejected the API key"),
            (403, 502, "denied access"),
            (404, 502, "unavailable"),
        ]
        for upstream_status, expected_status, expected_text in cases:
            with self.subTest(upstream_status=upstream_status):
                body = json.dumps({"error": {
                    "status": "UPSTREAM_ERROR",
                    "message": f"failure includes test-secret-key",
                }}).encode()
                with patch.object(settings, "GEMINI_API_KEY", "test-secret-key"), patch(
                    "app.services.gemini_service.urlopen",
                    side_effect=HTTPError(
                        "https://example.invalid", upstream_status, "error", {}, io.BytesIO(body)
                    ),
                ):
                    with self.assertRaises(GeminiServiceError) as error:
                        generate_reply([message], None)
                self.assertEqual(error.exception.status_code, expected_status)
                self.assertEqual(error.exception.upstream_status, upstream_status)
                self.assertIn(expected_text, error.exception.message)
                self.assertNotIn("test-secret-key", error.exception.sanitized_error_body)

    def test_gemini_timeout_is_reported_as_gateway_timeout(self):
        with patch.object(settings, "GEMINI_API_KEY", "test-key"), patch(
            "app.services.gemini_service.urlopen", side_effect=TimeoutError()
        ):
            with self.assertRaises(GeminiServiceError) as error:
                generate_reply([{"role": "user", "content": "Hello"}], None)
        self.assertEqual(error.exception.status_code, 504)
        self.assertIn("timed out", error.exception.message)

    def test_successful_gemini_request_uses_server_key_and_analysis_context(self):
        response = io.BytesIO(json.dumps({
            "candidates": [{"content": {"parts": [{"text": "Your saved analysis shows an ATS score of 82."}]}}]
        }).encode())
        messages = [
            {"role": "user", "content": "What is my ATS score?"},
        ]
        context = {"general_ats": {"score": 82}, "resume_filename": "candidate.pdf"}

        with patch.object(settings, "GEMINI_API_KEY", "secret-test-key"), patch.object(
            settings, "GEMINI_MODEL", "gemini-test"
        ), patch("app.services.gemini_service.urlopen", return_value=response) as request_mock:
            answer = generate_reply(messages, context)

        self.assertIn("82", answer)
        request = request_mock.call_args.args[0]
        self.assertEqual(request.full_url, "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("X-goog-api-key"), "secret-test-key")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        request_body = json.loads(request.data)
        self.assertIn("systemInstruction", request_body)
        self.assertIn("generationConfig", request_body)
        prompt = request_body["contents"][-1]["parts"][0]["text"]
        self.assertIn("candidate.pdf", prompt)
        self.assertIn("What is my ATS score?", prompt)
        self.assertNotIn("secret-test-key", request.data.decode())

    def test_no_analysis_is_explicitly_marked_as_general_career_context(self):
        contents = _make_contents(
            [{"role": "user", "content": "Suggest a project."}],
            None,
        )
        self.assertIn("No saved resume analysis", contents[-1]["parts"][0]["text"])


class ChatRouteTests(unittest.TestCase):
    def test_missing_key_returns_503_without_saving_a_user_turn(self):
        conversation_id = uuid4()
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "chat.sqlite3")
            with patch.object(settings, "GEMINI_API_KEY", ""), patch(
                "app.routes.chat.chat_store", store
            ):
                with self.assertRaises(HTTPException) as error:
                    asyncio.run(send_chat_message(ChatMessageRequest(
                        conversation_id=conversation_id,
                        message="Hello",
                    )))
            self.assertEqual(error.exception.status_code, 503)
            self.assertEqual(store.list_messages(str(conversation_id)), [])

    def test_message_route_uses_latest_analysis_and_persists_both_turns(self):
        conversation_id = uuid4()
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "chat.sqlite3")
            with patch.object(settings, "GEMINI_API_KEY", "test-key"), patch(
                "app.routes.chat.chat_store", store
            ), patch(
                "app.routes.chat.chat_store.latest_analysis_context",
                return_value=None,
            ), patch(
                "app.routes.chat.generate_reply",
                return_value="Based on your latest analysis, SQL is missing.",
            ) as reply_mock:
                result = asyncio.run(send_chat_message(ChatMessageRequest(
                    conversation_id=conversation_id,
                    message="What skill am I missing?",
                )))

            self.assertEqual(result["assistant_message"]["role"], "assistant")
            self.assertEqual(len(store.list_messages(str(conversation_id))), 2)
            reply_mock.assert_called_once()
            self.assertIsNone(reply_mock.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
