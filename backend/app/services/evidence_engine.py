import re
from typing import Any

from app.services.ats_engine import SKILL_ALIASES


# --------------------------------------------------
# EVIDENCE CONFIGURATION
# --------------------------------------------------

SECTION_WEIGHTS = {
    "experience": 1.0,
    "projects": 1.0,
    "education": 0.75,
    "certifications": 0.75,
    "summary": 0.5,
    "skills": 0.25,
    "other": 0.5,
}

SECTION_STATUS = {
    "experience": "strong",
    "projects": "strong",
    "education": "moderate",
    "certifications": "moderate",
    "summary": "weak",
    "skills": "weak",
    "other": "moderate",
}

SECTION_HEADINGS = {
    "experience": {
        "experience", "work experience", "professional experience",
        "employment history", "internship experience", "internships",
    },
    "projects": {
        "projects", "academic projects", "personal projects",
        "technical projects", "project experience",
    },
    "education": {
        "education", "academic background", "educational qualification",
        "educational background",
    },
    "certifications": {
        "certifications", "certificates", "professional courses",
    },
    "summary": {
        "professional summary", "career objective", "objective",
        "profile summary", "about me", "summary", "profile",
    },
    "skills": {
        "technical skills", "skills", "skill set", "technologies",
        "technical expertise",
    },
}


# --------------------------------------------------
# TEXT AND SECTION HELPERS
# --------------------------------------------------

def clean_heading(text: str) -> str:
    """Normalize a possible resume heading."""
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def detect_section_heading(line: str) -> str | None:
    """Identify a section heading from a line of resume text."""
    line = re.sub(r"^\s{0,3}#{1,6}\s*", "", (line or "").strip())
    line = re.sub(r"^\*\*(.*?)\*\*$", r"\1", line)
    line = re.sub(r"^__(.*?)__$", r"\1", line)
    heading = clean_heading(line).rstrip()

    if not heading or len(heading) > 70:
        return None

    for section, headings in SECTION_HEADINGS.items():
        if heading in headings:
            return section

    return None


def split_resume_sections(resume_text: str) -> dict[str, str]:
    """
    Split resume text into sections.

    Text before the first recognized heading is stored as 'other'.
    """
    sections = {
        "other": [],
        "experience": [],
        "projects": [],
        "education": [],
        "certifications": [],
        "summary": [],
        "skills": [],
    }

    current_section = "other"

    for line in (resume_text or "").splitlines():
        stripped = line.strip()

        if not stripped:
            continue

        detected = detect_section_heading(stripped)

        if detected:
            current_section = detected
            continue

        sections[current_section].append(stripped)

    return {
        section: "\n".join(lines)
        for section, lines in sections.items()
    }


def get_skill_aliases(
    skill: str,
    skill_aliases: dict[str, list[str]] | None = None,
) -> list[str]:
    """Return aliases for a canonical skill."""
    skill_aliases = skill_aliases or SKILL_ALIASES
    normalized = (skill or "").lower().strip()

    # Handle display labels such as 'FastAPI or Flask'.
    if " or " in normalized:
        aliases = []

        for part in normalized.split(" or "):
            aliases.extend(
                skill_aliases.get(part.strip(), [part.strip()])
            )

        return list(dict.fromkeys(aliases))

    return skill_aliases.get(normalized, [normalized])


# --------------------------------------------------
# SKILL OCCURRENCE DETECTION
# --------------------------------------------------

def find_skill_occurrences(
    text: str,
    skill: str,
    section_name: str = "other",
    skill_aliases: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Find unique occurrences of a skill in a text section."""
    if not text or not skill:
        return []

    aliases = get_skill_aliases(skill, skill_aliases)
    occurrences = []
    seen = set()

    for alias in aliases:
        alias = alias.strip()

        if not alias:
            continue

        pattern = (
            r"(?<![a-zA-Z0-9])"
            + re.escape(alias)
            + r"(?![a-zA-Z0-9])"
        )

        for match in re.finditer(
            pattern,
            text,
            re.IGNORECASE,
        ):
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 120)

            snippet = re.sub(
                r"\s+",
                " ",
                text[start:end],
            ).strip()

            unique_key = (
                match.start(),
                match.end(),
                snippet.lower(),
            )

            if unique_key in seen:
                continue

            seen.add(unique_key)

            occurrences.append({
                "skill": skill,
                "matched_text": match.group(0),
                "section": section_name,
                "start": match.start(),
                "end": match.end(),
                "snippet": snippet,
                "weight": SECTION_WEIGHTS.get(
                    section_name,
                    SECTION_WEIGHTS["other"],
                ),
                "evidence_type": SECTION_STATUS.get(
                    section_name,
                    SECTION_STATUS["other"],
                ),
            })

    return occurrences


def analyze_one_skill(
    sections: dict[str, str],
    skill: str,
    skill_aliases: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Evaluate the strength of resume evidence for one skill."""
    all_occurrences = []

    for section_name, section_text in sections.items():
        matches = find_skill_occurrences(
            section_text,
            skill,
            section_name,
            skill_aliases,
        )

        all_occurrences.extend(matches)

    if not all_occurrences:
        return {
            "skill": skill,
            "status": "missing",
            "weight": 0.0,
            "occurrences": [],
            "evidence_sections": [],
            "best_evidence": None,
        }

    # Keep the strongest evidence occurrence.
    best_occurrence = max(
        all_occurrences,
        key=lambda item: item["weight"],
    )

    best_weight = best_occurrence["weight"]

    if best_weight >= 1.0:
        status = "strong"
    elif best_weight >= 0.5:
        status = "moderate"
    else:
        status = "weak"

    evidence_sections = sorted({
        item["section"]
        for item in all_occurrences
    })

    return {
        "skill": skill,
        "status": status,
        "weight": best_weight,
        "occurrences": all_occurrences,
        "evidence_sections": evidence_sections,
        "best_evidence": best_occurrence,
    }


# --------------------------------------------------
# ALTERNATIVE GROUP HELPERS
# --------------------------------------------------

def normalize_alternative_group(group: Any) -> tuple[str, ...]:
    """Normalize an alternative group to a tuple of skill names."""
    if isinstance(group, (list, tuple, set)):
        return tuple(
            str(skill).strip().lower()
            for skill in group
            if str(skill).strip()
        )

    if isinstance(group, str):
        return tuple(
            part.strip().lower()
            for part in re.split(r"\s+or\s+|/", group)
            if part.strip()
        )

    return ()


def is_alternative_display(value: str) -> bool:
    """Check whether a display value represents an alternative group."""
    return bool(
        re.search(r"\s+or\s+|/", str(value), re.IGNORECASE)
    )


def analyze_alternative_group(
    sections: dict[str, str],
    group: Any,
    skill_aliases: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Evaluate an alternative group as one logical requirement."""
    normalized_group = normalize_alternative_group(group)

    option_results = [
        analyze_one_skill(sections, skill, skill_aliases)
        for skill in normalized_group
    ]

    matched_options = [
        result
        for result in option_results
        if result["status"] != "missing"
    ]

    if not matched_options:
        return {
            "group": list(normalized_group),
            "display": " or ".join(normalized_group),
            "status": "missing",
            "weight": 0.0,
            "matched_options": [],
            "option_evidence": option_results,
            "evidence_sections": [],
            "best_evidence": None,
        }

    # The strongest option is enough to satisfy an OR requirement.
    best_result = max(
        matched_options,
        key=lambda item: item["weight"],
    )

    return {
        "group": list(normalized_group),
        "display": " or ".join(normalized_group),
        "status": best_result["status"],
        "weight": best_result["weight"],
        "matched_options": [
            result["skill"]
            for result in matched_options
        ],
        "option_evidence": option_results,
        "evidence_sections": sorted({
            section
            for result in matched_options
            for section in result["evidence_sections"]
        }),
        "best_evidence": best_result["best_evidence"],
    }


# --------------------------------------------------
# EVIDENCE-BASED JOB MATCH SCORING
# --------------------------------------------------

def apply_evidence_to_job_match(
    resume_text: str,
    job_match: dict,
    skill_aliases: dict[str, list[str]] | None = None,
) -> dict:
    """
    Add resume evidence analysis to the ATS job-match result.

    This function preserves the existing job_match structure and
    adds evidence fields to it.
    """
    skill_aliases = skill_aliases or SKILL_ALIASES

    if not isinstance(job_match, dict):
        return job_match

    result = dict(job_match)

    skill_match = result.get("skill_match", {})
    required_data = skill_match.get("required", {})
    preferred_data = skill_match.get("preferred", {})

    required_matched = list(
        required_data.get("matched_skills", [])
    )

    required_missing = list(
        required_data.get("missing_skills", [])
    )

    preferred_matched = list(
        preferred_data.get("matched_skills", [])
    )

    preferred_missing = list(
        preferred_data.get("missing_skills", [])
    )

    # Exclude alternative display labels from individual skill lists.
    required_matched = [
        skill for skill in required_matched
        if not is_alternative_display(skill)
    ]

    required_missing = [
        skill for skill in required_missing
        if not is_alternative_display(skill)
    ]

    preferred_matched = [
        skill for skill in preferred_matched
        if not is_alternative_display(skill)
    ]

    preferred_missing = [
        skill for skill in preferred_missing
        if not is_alternative_display(skill)
    ]

    # Keep each logical requirement to one evidence calculation.
    required_matched = list(dict.fromkeys(required_matched))
    required_missing = list(dict.fromkeys(required_missing))
    preferred_matched = list(dict.fromkeys(preferred_matched))
    preferred_missing = list(dict.fromkeys(preferred_missing))

    sections = split_resume_sections(resume_text)

    # --------------------------------------------------
    # Individual skill evidence
    # --------------------------------------------------

    individual_skills = list(dict.fromkeys(
        required_matched
        + required_missing
        + preferred_matched
        + preferred_missing
    ))

    evidence_by_skill = {
        skill: analyze_one_skill(sections, skill, skill_aliases)
        for skill in individual_skills
    }

    # --------------------------------------------------
    # Required alternative groups
    # --------------------------------------------------

    required_groups = skill_match.get(
        "required_alternative_groups",
        required_data.get("alternative_groups", []),
    )

    required_group_evidence = [
        analyze_alternative_group(sections, group, skill_aliases)
        for group in required_groups
    ]

    # --------------------------------------------------
    # Preferred alternative groups
    # --------------------------------------------------

    preferred_groups = skill_match.get(
        "preferred_alternative_groups",
        preferred_data.get("alternative_groups", []),
    )

    preferred_group_evidence = [
        analyze_alternative_group(sections, group, skill_aliases)
        for group in preferred_groups
    ]

    # --------------------------------------------------
    # Required evidence calculation
    # --------------------------------------------------

    required_total = int(
        required_data.get("total", 0) or 0
    )

    required_evidence_points = 0.0

    demonstrated_requirements = []
    mentioned_only_requirements = []
    missing_requirements = []

    required_evidence = {}

    for skill in required_matched + required_missing:
        evidence = evidence_by_skill.get(skill)

        if not evidence:
            continue

        required_evidence[skill] = evidence

        if evidence["status"] == "strong":
            required_evidence_points += 1.0
            demonstrated_requirements.append(skill)

        elif evidence["status"] in ("moderate", "weak"):
            required_evidence_points += evidence["weight"]
            mentioned_only_requirements.append(skill)

        else:
            missing_requirements.append(skill)

    for group_evidence in required_group_evidence:
        display = group_evidence["display"]

        required_evidence[display] = group_evidence

        if group_evidence["status"] == "strong":
            required_evidence_points += 1.0
            demonstrated_requirements.append(display)

        elif group_evidence["status"] in ("moderate", "weak"):
            required_evidence_points += group_evidence["weight"]
            mentioned_only_requirements.append(display)

        else:
            missing_requirements.append(display)

    # Use the actual logical requirement count, including OR groups.
    calculated_required_total = (
        len(required_matched)
        + len(required_missing)
        + len(required_group_evidence)
    )

    if required_total <= 0:
        required_total = calculated_required_total

    required_percentage = (
        round(
            required_evidence_points / required_total * 100,
            2,
        )
        if required_total
        else 100.0
    )

    required_keyword_percentage = required_data.get(
        "percentage",
        100.0 if required_total == 0 else 0.0,
    )

    # --------------------------------------------------
    # Preferred evidence calculation
    # --------------------------------------------------

    preferred_total = int(
        preferred_data.get("total", 0) or 0
    )

    preferred_evidence_points = 0.0

    preferred_evidence = {}

    for skill in preferred_matched + preferred_missing:
        evidence = evidence_by_skill.get(skill)

        if not evidence:
            continue

        preferred_evidence[skill] = evidence

        if evidence["status"] != "missing":
            preferred_evidence_points += evidence["weight"]

    for group_evidence in preferred_group_evidence:
        preferred_evidence[group_evidence["display"]] = group_evidence

        if group_evidence["status"] != "missing":
            preferred_evidence_points += group_evidence["weight"]

    calculated_preferred_total = (
        len(preferred_matched)
        + len(preferred_missing)
        + len(preferred_group_evidence)
    )

    if preferred_total <= 0:
        preferred_total = calculated_preferred_total

    preferred_evidence_percentage = (
        round(
            preferred_evidence_points / preferred_total * 100,
            2,
        )
        if preferred_total
        else 100.0
    )

    # --------------------------------------------------
    # Evidence quality
    # --------------------------------------------------

    matched_logical_requirements = (
        len(demonstrated_requirements)
        + len(mentioned_only_requirements)
    )

    if matched_logical_requirements:
        evidence_quality = round(
            required_evidence_points
            / matched_logical_requirements
            * 100,
            2,
        )
    else:
        evidence_quality = 0.0

    evidence_coverage = (
        round(required_evidence_points / required_total * 100, 2)
        if required_total
        else 100.0
    )

    # --------------------------------------------------
    # Adjust score using evidence quality
    # --------------------------------------------------

    category_scores = dict(
        result.get("category_scores", {})
    )

    # Preserve the original keyword-based skills score.
    keyword_skill_score = category_scores.get(
        "skills",
        0,
    )

    # Evidence quality adjusts the skills category.
    adjusted_skill_score = round(
        keyword_skill_score * evidence_quality / 100,
        2,
    )

    category_scores["keyword_skill_score"] = keyword_skill_score
    category_scores["skills"] = adjusted_skill_score

    result["category_scores"] = category_scores

    # Recalculate final score while retaining other category scores.
    final_score = round(sum(
        value
        for key, value in category_scores.items()
        if key != "keyword_skill_score"
        and isinstance(value, (int, float))
    ))

    final_score = max(0, min(100, final_score))

    if final_score >= 80:
        grade = "Strong Match"
    elif final_score >= 60:
        grade = "Moderate Match"
    elif final_score >= 50:
        grade = "Partial Match"
    else:
        grade = "Low Match"

    result["score"] = final_score
    result["grade"] = grade

    # --------------------------------------------------
    # Update skill-match evidence details
    # --------------------------------------------------

    required_data = dict(required_data)
    preferred_data = dict(preferred_data)

    required_data.update({
        "required_keyword_percentage": required_keyword_percentage,
        "required_percentage": required_percentage,
        "evidence_percentage": evidence_coverage,
        "evidence_coverage": evidence_coverage,
        "evidence_points": round(required_evidence_points, 2),
        "evidence_total": required_total,
        "evidence_quality": evidence_quality,
        "required_evidence": required_evidence,
        "demonstrated_requirements": demonstrated_requirements,
        "mentioned_only_requirements": mentioned_only_requirements,
        "missing_requirements": missing_requirements,
        "alternative_group_evidence": required_group_evidence,
    })

    preferred_data.update({
        "evidence_percentage": preferred_evidence_percentage,
        "evidence_points": round(preferred_evidence_points, 2),
        "evidence_total": preferred_total,
        "preferred_evidence": preferred_evidence,
        "alternative_group_evidence": preferred_group_evidence,
    })

    skill_match["required"] = required_data
    skill_match["preferred"] = preferred_data

    result["skill_match"] = skill_match

    # --------------------------------------------------
    # Evidence summary
    # --------------------------------------------------

    result["evidence_summary"] = {
        "required_total": required_total,
        "evidence_points": round(required_evidence_points, 2),
        "evidence_percentage": evidence_coverage,
        "evidence_coverage": evidence_coverage,
        "evidence_quality": evidence_quality,
        "demonstrated_requirements": demonstrated_requirements,
        "mentioned_only_requirements": mentioned_only_requirements,
        "missing_requirements": missing_requirements,
        "items": [
            {
                "requirement": skill,
                "status": evidence.get("status", "missing"),
                "evidence_sections": evidence.get("evidence_sections", []),
                "matched_options": evidence.get("matched_options", []),
            }
            for skill, evidence in required_evidence.items()
        ],
        "quality_denominator": matched_logical_requirements,
        "coverage_denominator": required_total,
        "definitions": {
            "evidence_quality": (
                "Evidence points divided by required logical requirements "
                "with any resume evidence. Experience and project evidence "
                "is strong; simple skills-list mentions receive partial weight."
            ),
            "evidence_coverage": (
                "Evidence points divided by all required logical requirements. "
                "Strong project or experience evidence is worth 1 point; "
                "simple mentions receive partial points."
            ),
        },
    }

    # --------------------------------------------------
    # Evidence-based suggestions
    # --------------------------------------------------

    suggestions = list(
        result.get("evidence_suggestions", [])
    )

    for skill in mentioned_only_requirements:
        suggestions.append(
            f"Add a project or experience example showing how you used {skill}."
        )

    result["evidence_suggestions"] = list(dict.fromkeys(suggestions))

    return result
