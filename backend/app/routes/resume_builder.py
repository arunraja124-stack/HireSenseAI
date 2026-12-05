import io
from html import escape
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Literal
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, KeepTogether

from app.services.gemini_service import GeminiServiceError, generate_reply
from app.services.chat_store import chat_store

router = APIRouter(prefix="/api/chat/resume", tags=["Resume Builder"])


class ResumeDraft(BaseModel):
    template_id: Literal["classic-professional", "modern-professional", "executive-minimal"] = "classic-professional"
    name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=50)
    location: str = Field(default="", max_length=120)
    portfolio: str = Field(default="", max_length=500)
    summary: str = Field(default="", max_length=2500)
    technical_skills: list[str] = Field(default_factory=list, max_length=40)
    education: list[str] = Field(default_factory=list, max_length=20)
    experience: list[str] = Field(default_factory=list, max_length=30)
    projects: list[str] = Field(default_factory=list, max_length=30)
    certifications: list[str] = Field(default_factory=list, max_length=30)
    achievements: list[str] = Field(default_factory=list, max_length=30)
    missing_information: list[str] = Field(default_factory=list, max_length=20)


class ResumeGenerateRequest(BaseModel):
    conversation_id: str = Field(min_length=36, max_length=36)
    message: str = Field(min_length=1, max_length=2000)
    current_resume: ResumeDraft | None = None


@router.post("/generate")
def generate_resume_draft(request: ResumeGenerateRequest):
    try:
        history = chat_store.list_messages(request.conversation_id, limit=20)
        context = chat_store.latest_analysis_context()
        current = request.current_resume.model_dump() if request.current_resume else None
        prompt = (
            "Help the user build an ATS-friendly resume. Use ONLY facts stated by the user or in the saved analysis. "
            "Do not infer or invent credentials, dates, metrics, projects, or results. Ask concise follow-up questions "
            "for missing facts. Ask the user to confirm or correct extracted details before marking ready_to_preview true. "
            "Respond as one JSON object with keys: assistant_message (string), resume (object with "
            "name,email,phone,location,portfolio,summary,technical_skills,education,experience,projects,certifications,"
            "achievements,missing_information), ready_to_preview (boolean). Keep unprovided fields empty and list them "
            "in missing_information. Preserve user corrections. Current draft: " + str(current) + "\nUser request: " + request.message
        )
        messages = history + [{"role": "user", "content": prompt}]
        text = generate_reply(messages, context)
        import json, re
        matched = re.search(r"\{.*\}", text, re.S)
        if not matched:
            raise HTTPException(502, "Gemini returned an invalid resume draft. Please retry.")
        result = json.loads(matched.group(0))
        draft = ResumeDraft.model_validate(result.get("resume", {}))
        chat_store.append_message(request.conversation_id, "user", request.message)
        chat_store.append_message(request.conversation_id, "assistant", result.get("assistant_message", text))
        return {"assistant_message": result.get("assistant_message", ""), "resume": draft, "ready_to_preview": bool(result.get("ready_to_preview"))}
    except GeminiServiceError as error:
        raise HTTPException(error.status_code, error.message) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Could not validate the Gemini resume draft. Please retry.") from None


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(value).replace("\n", "<br/>"), style)


@router.post("/download")
def download_resume(request: ResumeDraft):
    styles = getSampleStyleSheet()
    templates = {
        "classic-professional": {"accent": "#111111", "name_font": "Helvetica-Bold", "heading_font": "Helvetica-Bold", "name_size": 20, "heading_size": 11, "rule": False},
        "modern-professional": {"accent": "#183153", "name_font": "Helvetica-Bold", "heading_font": "Helvetica-Bold", "name_size": 21, "heading_size": 11, "rule": True},
        "executive-minimal": {"accent": "#282828", "name_font": "Times-Bold", "heading_font": "Times-Bold", "name_size": 22, "heading_size": 12, "rule": False},
    }
    template = templates[request.template_id]
    accent = colors.HexColor(template["accent"])
    name_style = ParagraphStyle("ResumeName", parent=styles["Title"], fontName=template["name_font"], fontSize=template["name_size"], leading=template["name_size"] + 4, textColor=accent, alignment=TA_CENTER, spaceAfter=5)
    contact_style = ParagraphStyle("Contact", parent=styles["Normal"], fontSize=9, leading=12, alignment=TA_CENTER, textColor=colors.HexColor("#52596b"), spaceAfter=12)
    heading = ParagraphStyle("Section", parent=styles["Heading2"], fontName=template["heading_font"], fontSize=template["heading_size"], leading=template["heading_size"] + 3, textColor=accent, spaceBefore=11, spaceAfter=4, keepWithNext=True)
    body = ParagraphStyle("ResumeBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=colors.HexColor("#292d38"), spaceAfter=4)
    story = []
    if request.name:
        story.append(_paragraph(request.name, name_style))
    contacts = []
    if request.email:
        email = escape(request.email)
        contacts.append(f'<link href="mailto:{email}" color="{template["accent"]}">{email}</link>')
    if request.phone: contacts.append(escape(request.phone))
    if request.location: contacts.append(escape(request.location))
    if request.portfolio:
        url = request.portfolio.strip()
        if url.startswith(("https://", "http://")):
            safe_url = escape(url, quote=True)
            contacts.append(f'<link href="{safe_url}" color="{template["accent"]}">{escape(url)}</link>')
        else:
            contacts.append(escape(url))
    if contacts:
        story.append(Paragraph(" &nbsp;|&nbsp; ".join(contacts), contact_style))
    sections = [
        ("Professional Summary", [request.summary] if request.summary else []),
        ("Technical Skills", request.technical_skills),
        ("Education", request.education),
        ("Internships &amp; Work Experience", request.experience),
        ("Projects", request.projects),
        ("Certifications", request.certifications),
        ("Achievements", request.achievements),
    ]
    for title, items in sections:
        if not items: continue
        story.append(Paragraph(title, heading))
        if template["rule"]:
            story.append(HRFlowable(width="100%", thickness=.7, color=accent, spaceAfter=5))
        for item in items:
            story.append(KeepTogether([_paragraph("• " + item, body)]))
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=16*mm, bottomMargin=16*mm, title=f"{request.name or 'Resume'} - Resume")
    doc.build(story)
    output.seek(0)
    filename = f"hiresense-resume-{uuid4().hex[:12]}.pdf"
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
