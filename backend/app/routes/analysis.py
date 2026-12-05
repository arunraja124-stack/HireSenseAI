
import logging
import uuid
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    HTTPException,
)

from app.routes.resume import (
    read_and_validate,
    extract_text,
)

from app.services.ats_engine import (
    SKILL_ALIASES,
    calculate_general_ats,
    calculate_job_match,
    generate_suggestions,
)

from app.services.evidence_engine import (
    apply_evidence_to_job_match,
)
from app.services.history_store import history_store


router = APIRouter(
    prefix="/api/analysis",
    tags=["Resume Analysis"],
)
logger = logging.getLogger(__name__)


def _history_id_or_404(analysis_id: str) -> str:
    try:
        return str(uuid.UUID(analysis_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Analysis not found")


@router.get("/history")
def get_analysis_history():
    try:
        return {"success": True, "items": history_store.list()}
    except Exception:
        logger.exception("Unable to read analysis history")
        raise HTTPException(
            status_code=503,
            detail="Analysis history is temporarily unavailable.",
        )


@router.get("/history/{analysis_id}")
def get_analysis_history_item(analysis_id: str):
    normalized_id = _history_id_or_404(analysis_id)
    try:
        record = history_store.get(normalized_id)
    except Exception:
        logger.exception("Unable to read analysis history item")
        raise HTTPException(
            status_code=503,
            detail="Analysis history is temporarily unavailable.",
        )

    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")

    response = dict(record["response"])
    response.update({
        "analysis_id": record["analysis_id"],
        "created_at": record["created_at"],
        "job_description": record["job_description"],
        "history_saved": True,
    })
    return response


@router.delete("/history/{analysis_id}")
def delete_analysis_history_item(analysis_id: str):
    normalized_id = _history_id_or_404(analysis_id)
    try:
        deleted = history_store.delete(normalized_id)
    except Exception:
        logger.exception("Unable to delete analysis history item")
        raise HTTPException(
            status_code=503,
            detail="Analysis history is temporarily unavailable.",
        )

    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {"success": True, "analysis_id": normalized_id}


@router.post("/analyze")
async def analyze_resume(
    file: UploadFile = File(...),
    job_description: str = Form(default=""),
):
    try:
        # -----------------------------------
        # 1. Validate and extract resume
        # -----------------------------------

        data, extension = await read_and_validate(file)

        resume_text = extract_text(data, extension)

        if not resume_text or not resume_text.strip():
            raise HTTPException(
                status_code=422,
                detail="Could not extract readable text from the resume.",
            )

        # -----------------------------------
        # 2. General ATS analysis
        # -----------------------------------

        general_result = calculate_general_ats(
            resume_text
        )

        # -----------------------------------
        # 3. Job description analysis
        # -----------------------------------

        job_result = None

        if job_description.strip():

            if len(job_description) > 20_000:
                raise HTTPException(
                    status_code=413,
                    detail="Job description cannot exceed 20,000 characters.",
                )

            # Original keyword-based matching
            job_result = calculate_job_match(
                resume_text,
                job_description,
            )

            # -----------------------------------
            # 4. Evidence-based skill analysis
            # -----------------------------------

            job_result = apply_evidence_to_job_match(
                job_match=job_result,
                resume_text=resume_text,
                skill_aliases=SKILL_ALIASES,
            )

        # -----------------------------------
        # 5. Generate resume suggestions
        # -----------------------------------

        suggestions = generate_suggestions(
            general_result,
            job_result,
        )

        if job_result:
            suggestions.extend(job_result.get("evidence_suggestions", []))

        # Suggestions are consolidated here so section, skill and evidence
        # guidance is presented once in priority order.
        suggestions = list(dict.fromkeys(suggestions))

        # -----------------------------------
        # 6. API response
        # -----------------------------------

        analysis_id = str(uuid.uuid4())
        analyzed_at = datetime.now(timezone.utc).isoformat()
        response = {
            "success": True,

            "candidate": {
                "filename": file.filename,
                "file_type": extension,
                "text_length": len(resume_text),
            },

            "general_ats": general_result,

            "job_match": job_result,

            "suggestions": suggestions,

            "scoring_note": (
                "General ATS estimates resume structure, contact details, "
                "content depth, skill breadth and extracted-text readability. "
                "Evidence coverage is evidence points divided by all required "
                "logical requirements. Evidence quality is evidence points "
                "divided by required requirements with any evidence. "
                "Experience and project examples receive full evidence weight; "
                "skills-list mentions receive partial weight. Text evidence "
                "does not independently verify proficiency, and these are "
                "not scores from an actual employer ATS."
            ),
            "analysis_id": analysis_id,
            "created_at": analyzed_at,
            "history_saved": True,
        }

        try:
            history_store.save(
                analysis_id=analysis_id,
                filename=file.filename or "Untitled resume",
                job_description=job_description,
                created_at=analyzed_at,
                response=response,
            )
        except Exception:
            # The analysis remains usable even if persistence is temporarily unavailable.
            logger.exception("Unable to save completed analysis to history")
            response["history_saved"] = False
            response["history_warning"] = (
                "Analysis completed, but it could not be saved to history."
            )

        return response

    except HTTPException:
        raise

    except Exception:
        logger.exception("Resume analysis failed unexpectedly")
        raise HTTPException(
            status_code=500,
            detail="Resume analysis failed unexpectedly. Please retry.",
        )

    finally:
        await file.close()
