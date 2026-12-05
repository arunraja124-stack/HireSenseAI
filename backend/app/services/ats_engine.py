import re
from typing import Optional


# --------------------------------------------------
# SKILL ALIASES
# --------------------------------------------------

SKILL_ALIASES = {
    "python": ["python", "python3"],
    "java": ["java", "core java"],
    "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript", "ts"],
    "c": ["c programming", " c "],
    "c++": ["c++", "cpp"],
    "sql": ["sql", "structured query language"],
    "mysql": ["mysql"],
    "postgresql": ["postgresql", "postgres"],
    "mongodb": ["mongodb", "mongo db"],
    "sqlite": ["sqlite"],
    "fastapi": ["fastapi", "fast api"],
    "flask": ["flask"],
    "django": ["django"],
    "react": ["react", "react.js", "reactjs"],
    "node.js": ["node.js", "nodejs", "node js"],
    "express": ["express.js", "expressjs", "express"],
    "html": ["html", "html5"],
    "css": ["css", "css3"],
    "rest api": ["rest api", "rest apis", "restful api", "restful services"],
    "api testing": ["api testing", "postman", "pytest"],
    "git": ["git", "version control"],
    "github": ["github"],
    "machine learning": ["machine learning", "ml"],
    "deep learning": ["deep learning"],
    "artificial intelligence": ["artificial intelligence", "ai"],
    "natural language processing": ["natural language processing", "nlp"],
    "computer vision": ["computer vision", "cv"],
    "opencv": ["opencv", "open cv"],
    "yolo": ["yolo", "yolov8", "yolov5"],
    "scikit-learn": ["scikit-learn", "sklearn"],
    "pandas": ["pandas"],
    "numpy": ["numpy"],
    "matplotlib": ["matplotlib"],
    "tensorflow": ["tensorflow"],
    "pytorch": ["pytorch"],
    "power bi": ["power bi", "powerbi"],
    "tableau": ["tableau"],
    "excel": ["excel", "microsoft excel"],
    "aws": ["aws", "amazon web services"],
    "azure": ["azure", "microsoft azure"],
    "gcp": ["gcp", "google cloud platform"],
    "docker": ["docker"],
    "kubernetes": ["kubernetes", "k8s"],
    "linux": ["linux"],
    "problem solving": [
        "problem-solving",
        "problem solving",
        "troubleshooting",
        "debugging",
    ],
    "communication": ["communication", "communication skills"],
    "teamwork": ["teamwork", "team work", "collaboration"],
    "data structures": ["data structures", "dsa"],
    "algorithms": ["algorithms"],
    "oop": ["oop", "object oriented programming"],
    "database management": [
        "database management",
        "database administration",
        "database operations",
    ],
}

# Alternative skills count as ONE logical requirement.
ALTERNATIVE_SKILL_PAIRS = [
    ("fastapi", "flask"),
    ("flask", "django"),
    ("react", "javascript"),
    ("aws", "azure"),
]


# --------------------------------------------------
# TEXT HELPERS
# --------------------------------------------------

def normalize_text(text: str) -> str:
    """Normalize text for reliable matching."""
    if not text:
        return ""

    text = text.lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"[^a-z0-9+#./\-\s]", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def contains_term(text: str, term: str) -> bool:
    """Match a term without accidentally matching inside another word."""
    text = normalize_text(text)
    term = normalize_text(term)

    if not text or not term:
        return False

    pattern = (
        r"(?<![a-z0-9])"
        + re.escape(term)
        + r"(?![a-z0-9])"
    )

    return re.search(pattern, text) is not None


def find_skill_matches(text: str) -> list[str]:
    """Return canonical skills found in the supplied text."""
    found = []

    for skill, aliases in SKILL_ALIASES.items():
        if any(contains_term(text, alias) for alias in aliases):
            found.append(skill)

    return sorted(set(found))


# --------------------------------------------------
# GENERAL ATS ANALYSIS
# --------------------------------------------------

SECTION_PATTERNS = {
    "contact": [
        r"\bemail\b",
        r"\bphone\b",
        r"\bmobile\b",
        r"\blinkedin\b",
        r"\bgithub\b",
    ],
    "summary": [
        r"\bprofessional summary\b",
        r"\bcareer objective\b",
        r"\bobjective\b",
        r"\bprofile summary\b",
        r"\babout me\b",
    ],
    "education": [
        r"\beducation\b",
        r"\bacademic background\b",
        r"\bqualification\b",
    ],
    "skills": [
        r"\btechnical skills\b",
        r"\bskills\b",
        r"\bskill set\b",
        r"\btechnologies\b",
    ],
    "experience": [
        r"\bexperience\b",
        r"\bwork experience\b",
        r"\binternship\b",
        r"\bemployment\b",
    ],
    "projects": [
        r"\bprojects\b",
        r"\bacademic projects\b",
        r"\bpersonal projects\b",
    ],
    "certifications": [
        r"\bcertifications\b",
        r"\bcertificates\b",
        r"\bcourses\b",
    ],
}

RESUME_SECTION_HEADINGS = {
    "summary": {
        "summary", "professional summary", "career objective",
        "objective", "profile summary", "about me", "profile",
    },
    "education": {
        "education", "academic background", "educational background",
        "qualifications", "academic qualifications",
    },
    "skills": {
        "skills", "technical skills", "skill set", "technologies",
        "technical expertise",
    },
    "experience": {
        "experience", "work experience", "professional experience",
        "employment history", "internship experience", "internships",
    },
    "projects": {
        "projects", "academic projects", "personal projects",
        "technical projects", "project experience",
    },
    "certifications": {
        "certifications", "certificates", "courses",
        "professional courses",
    },
}

SECTION_WEIGHTS = {
    "summary": 6,
    "education": 10,
    "skills": 10,
    "experience": 10,
    "projects": 8,
    "certifications": 3,
}


def detect_resume_sections(resume_text: str) -> dict:
    """Detect section headings and actual contact details, not keyword mentions."""
    detected = {section: False for section in RESUME_SECTION_HEADINGS}

    for line in (resume_text or "").splitlines():
        heading = line.strip()
        heading = re.sub(r"^\s{0,3}#{1,6}\s*", "", heading)
        heading = re.sub(r"^\*\*(.*?)\*\*$", r"\1", heading)
        heading = re.sub(r"^__(.*?)__$", r"\1", heading)
        heading = normalize_text(heading).strip(" :-")

        for section, headings in RESUME_SECTION_HEADINGS.items():
            if heading in headings:
                detected[section] = True

    details = {
        "email": bool(re.search(
            r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
            resume_text or "",
            re.IGNORECASE,
        )),
        "phone": bool(re.search(r"(?:\+?\d[\d\s().-]{8,}\d)", resume_text or "")),
        "profile_link": bool(re.search(
            r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/\S+",
            resume_text or "",
            re.IGNORECASE,
        )),
    }
    detected["contact"] = any(details.values())

    return detected


def calculate_general_ats(resume_text: str) -> dict:
    """Score resume structure, contact details, content depth and readability."""
    text = resume_text or ""
    sections = detect_resume_sections(text)
    section_score = sum(
        weight
        for section, weight in SECTION_WEIGHTS.items()
        if sections.get(section, False)
    )

    word_count = len(re.findall(r"\b[\w+#.-]+\b", text, re.UNICODE))
    skill_count = len(find_skill_matches(text))

    # Content depth is capped at 18 points; length alone cannot produce a high score.
    if word_count >= 400:
        content_score = 18
    elif word_count >= 250:
        content_score = 15
    elif word_count >= 150:
        content_score = 11
    elif word_count >= 80:
        content_score = 6
    else:
        content_score = 2

    if skill_count >= 10:
        skill_score = 10
    elif skill_count >= 6:
        skill_score = 8
    elif skill_count >= 3:
        skill_score = 6
    elif skill_count >= 1:
        skill_score = 3
    else:
        skill_score = 0

    email_found = sections["contact"] and bool(re.search(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text, re.IGNORECASE
    ))
    phone_found = bool(re.search(r"(?:\+?\d[\d\s().-]{8,}\d)", text))
    profile_link_found = bool(re.search(
        r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/\S+",
        text,
        re.IGNORECASE,
    ))
    contact_score = (7 if email_found else 0) + (4 if phone_found else 0) + (4 if profile_link_found else 0)

    # Reward extracted text that is readable by a parser, not simply long.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    control_chars = sum(1 for char in text if ord(char) < 32 and char not in "\n\r\t")
    control_ratio = control_chars / max(1, len(text))
    long_lines = sum(1 for line in lines if len(line) > 240)
    long_line_ratio = long_lines / max(1, len(lines))
    readability_score = 0 if not text.strip() else 4
    if text.strip():
        readability_score += 3 if control_ratio == 0 else (1 if control_ratio < 0.01 else 0)
        readability_score += 3 if long_line_ratio <= 0.1 else (1 if long_line_ratio <= 0.3 else 0)

    score = min(100, round(section_score + contact_score + content_score + skill_score + readability_score))

    if score >= 85:
        grade = "Excellent"
    elif score >= 70:
        grade = "Good"
    elif score >= 50:
        grade = "Average"
    else:
        grade = "Needs Improvement"

    return {
        "score": score,
        "grade": grade,
        "sections_detected": sections,
        "section_score": section_score,
        "word_count": word_count,
        "skill_count": skill_count,
        "email_found": email_found,
        "phone_found": phone_found,
        "profile_link_found": profile_link_found,
        "content_length_score": content_score,
        "content_score": content_score,
        "skill_score": skill_score,
        "contact_score": contact_score,
        "readability_score": readability_score,
        "score_breakdown": {
            "section_structure": {"score": section_score, "maximum": 47},
            "contact_details": {"score": contact_score, "maximum": 15},
            "content_depth": {"score": content_score, "maximum": 18},
            "skill_breadth": {"score": skill_score, "maximum": 10},
            "readability": {"score": readability_score, "maximum": 10},
        },
    }


# --------------------------------------------------
# JOB DESCRIPTION CLASSIFICATION
# --------------------------------------------------

def split_jd_segments(job_description: str) -> dict:
    """
    Split a job description into required and preferred sections.
    Supports both standalone and inline headings.
    """
    required_lines = []
    preferred_lines = []

    ignored_sections = {
        "job description",
        "responsibilities",
        "key responsibilities",
        "education",
        "key competencies",
        "competencies",
        "about the role",
        "what you will do",
        "what you ll do",
    }
    current_section = "required"

    preferred_pattern = re.compile(
        r"^\s*(?:preferred|good to have|nice to have|"
        r"optional|bonus|desired)"
        r"(?:\s+skills|\s+requirements)?\s*:\s*(.*)$",
        re.IGNORECASE,
    )

    required_pattern = re.compile(
        r"^\s*(?:required|must have|mandatory|essential)"
        r"(?:\s+skills|\s+requirements)?\s*:\s*(.*)$",
        re.IGNORECASE,
    )

    for line in (job_description or "").splitlines():
        stripped = line.strip()

        if not stripped:
            continue

        # Accept headings formatted as Markdown, including bold headings.
        normalized_line = re.sub(r"^\s{0,3}#{1,6}\s*", "", stripped)
        normalized_line = re.sub(r"^\*\*(.*?)\*\*$", r"\1", normalized_line)
        normalized_line = re.sub(r"^__(.*?)__$", r"\1", normalized_line)
        normalized_line = normalized_line.strip()

        preferred_match = preferred_pattern.match(normalized_line)
        required_match = required_pattern.match(normalized_line)

        if preferred_match:
            current_section = "preferred"
            remaining = preferred_match.group(1).strip()

            if remaining:
                preferred_lines.append(remaining)

            continue

        if required_match:
            current_section = "required"
            remaining = required_match.group(1).strip()

            if remaining:
                required_lines.append(remaining)

            continue

        # Support headings without a colon.
        if re.match(
            r"^(preferred|good to have|nice to have|optional|bonus|desired)"
            r"(?:\s+skills|\s+requirements)?\s*:?$",
            normalized_line,
            re.IGNORECASE,
        ):
            current_section = "preferred"
            continue

        if re.match(
            r"^(required|must have|mandatory|essential)"
            r"(?:\s+skills|\s+requirements)?\s*:?$",
            normalized_line,
            re.IGNORECASE,
        ):
            current_section = "required"
            continue

        normalized_heading = normalized_line.lower().rstrip(":").strip()
        if normalized_heading in ignored_sections:
            current_section = "ignore"
            continue

        if current_section == "ignore":
            continue

        if current_section == "preferred":
            preferred_lines.append(normalized_line)
        else:
            required_lines.append(normalized_line)

    return {
        "required": "\n".join(required_lines),
        "preferred": "\n".join(preferred_lines),
    }


def classify_jd_skills(job_description: str) -> dict:
    """Identify required and preferred skills in a job description."""
    segments = split_jd_segments(job_description)

    required_skills = find_skill_matches(segments["required"])
    preferred_skills = find_skill_matches(segments["preferred"])

    # Remove preferred duplicates from required classification.
    preferred_set = set(preferred_skills)
    required_skills = [
        skill
        for skill in required_skills
        if skill not in preferred_set
    ]

    return {
        "required": sorted(set(required_skills)),
        "preferred": sorted(set(preferred_skills)),
    }


def find_alternative_skill_groups(job_description: str) -> list[tuple]:
    """
    Detect supported alternatives such as:
    FastAPI or Flask
    Flask or FastAPI
    React/JavaScript
    JavaScript or React
    """
    text = normalize_text(job_description)
    groups = []

    for first, second in ALTERNATIVE_SKILL_PAIRS:
        first_aliases = SKILL_ALIASES.get(first, [first])
        second_aliases = SKILL_ALIASES.get(second, [second])

        found = False

        for first_alias in first_aliases:
            for second_alias in second_aliases:
                a = re.escape(normalize_text(first_alias))
                b = re.escape(normalize_text(second_alias))

                pattern_one = (
                    rf"(?<![a-z0-9]){a}(?![a-z0-9])"
                    rf"\s*(?:or|/)\s*"
                    rf"(?<![a-z0-9]){b}(?![a-z0-9])"
                )

                pattern_two = (
                    rf"(?<![a-z0-9]){b}(?![a-z0-9])"
                    rf"\s*(?:or|/)\s*"
                    rf"(?<![a-z0-9]){a}(?![a-z0-9])"
                )

                if (
                    re.search(pattern_one, text)
                    or re.search(pattern_two, text)
                ):
                    found = True
                    break

            if found:
                break

        if found:
            groups.append((first, second))

    return groups


# --------------------------------------------------
# JOB MATCH SCORING
# --------------------------------------------------

def calculate_job_match(
    resume_text: str,
    job_description: str,
) -> dict:
    """Calculate resume match score against a job description."""
    resume = normalize_text(resume_text)
    jd = job_description or ""

    classified = classify_jd_skills(jd)

    required_skills = classified["required"]
    preferred_skills = classified["preferred"]

    alternative_groups = find_alternative_skill_groups(jd)

    # Only treat a pair as an alternative when it belongs
    # to the same required/preferred classification.
    required_alternative_groups = [
        group for group in alternative_groups
        if set(group).issubset(set(required_skills))
    ]

    preferred_alternative_groups = [
        group for group in alternative_groups
        if set(group).issubset(set(preferred_skills))
    ]

    required_group_skills = {
        skill
        for group in required_alternative_groups
        for skill in group
    }

    preferred_group_skills = {
        skill
        for group in preferred_alternative_groups
        for skill in group
    }

    required_normal = [
        skill for skill in required_skills
        if skill not in required_group_skills
    ]

    preferred_normal = [
        skill for skill in preferred_skills
        if skill not in preferred_group_skills
    ]

    matched_required = [
        skill for skill in required_normal
        if any(
            contains_term(resume, alias)
            for alias in SKILL_ALIASES.get(skill, [skill])
        )
    ]

    missing_required = [
        skill for skill in required_normal
        if skill not in matched_required
    ]

    matched_preferred = [
        skill for skill in preferred_normal
        if any(
            contains_term(resume, alias)
            for alias in SKILL_ALIASES.get(skill, [skill])
        )
    ]

    missing_preferred = [
        skill for skill in preferred_normal
        if skill not in matched_preferred
    ]

    matched_required_groups = []
    missing_required_groups = []

    for group in required_alternative_groups:
        if any(
            any(
                contains_term(resume, alias)
                for alias in SKILL_ALIASES.get(skill, [skill])
            )
            for skill in group
        ):
            matched_required_groups.append(group)
        else:
            missing_required_groups.append(group)

    matched_preferred_groups = []
    missing_preferred_groups = []

    for group in preferred_alternative_groups:
        if any(
            any(
                contains_term(resume, alias)
                for alias in SKILL_ALIASES.get(skill, [skill])
            )
            for skill in group
        ):
            matched_preferred_groups.append(group)
        else:
            missing_preferred_groups.append(group)

    def describe_alternative_groups(groups, matched_groups):
        matched_set = {tuple(group) for group in matched_groups}
        return [
            dict(
                requirement=" or ".join(
                    skill.title() if skill not in {"aws", "gcp", "sql"} else skill.upper()
                    for skill in group
                ),
                options=list(group),
                matched=tuple(group) in matched_set,
                matched_options=[
                    skill for skill in group
                    if any(
                        contains_term(resume, alias)
                        for alias in SKILL_ALIASES.get(skill, [skill])
                    )
                ],
            )
            for group in groups
        ]

    required_alternative_details = describe_alternative_groups(
        required_alternative_groups,
        matched_required_groups,
    )
    preferred_alternative_details = describe_alternative_groups(
        preferred_alternative_groups,
        matched_preferred_groups,
    )

    required_total = (
        len(required_normal)
        + len(required_alternative_groups)
    )

    preferred_total = (
        len(preferred_normal)
        + len(preferred_alternative_groups)
    )

    required_matched_count = (
        len(matched_required)
        + len(matched_required_groups)
    )

    preferred_matched_count = (
        len(matched_preferred)
        + len(matched_preferred_groups)
    )

    required_percentage = (
        round(required_matched_count / required_total * 100, 2)
        if required_total else 100.0
    )

    preferred_percentage = (
        round(preferred_matched_count / preferred_total * 100, 2)
        if preferred_total else 100.0
    )

    # Experience estimate.
    experience_patterns = [
        r"(\d+(?:\.\d+)?)\+?\s*years?\s+(?:of\s+)?experience",
        r"experience\s+of\s+(\d+(?:\.\d+)?)\+?\s*years?",
    ]

    resume_years: Optional[float] = None

    for pattern in experience_patterns:
        match = re.search(pattern, resume, re.IGNORECASE)
        if match:
            try:
                resume_years = float(match.group(1))
                break
            except ValueError:
                pass

    jd_years = None

    for pattern in experience_patterns:
        match = re.search(pattern, normalize_text(jd), re.IGNORECASE)
        if match:
            try:
                jd_years = float(match.group(1))
                break
            except ValueError:
                pass

    if jd_years is None or jd_years <= 0:
        experience_score = 15
    elif resume_years is None:
        experience_score = 7.5
    else:
        experience_score = min(
            15,
            round(resume_years / jd_years * 15, 2),
        )

    # Education matching.
    education_terms = [
        "bachelor",
        "b.tech",
        "btech",
        "b.e",
        "be degree",
        "master",
        "m.tech",
        "mtech",
        "m.e",
        "degree",
        "computer science",
        "information technology",
        "engineering",
    ]

    jd_education_terms = [
        term for term in education_terms
        if contains_term(jd, term)
    ]

    resume_education_matches = [
        term for term in jd_education_terms
        if contains_term(resume, term)
    ]

    if not jd_education_terms:
        education_score = 10
    else:
        education_score = round(
            len(resume_education_matches)
            / len(jd_education_terms)
            * 10,
            2,
        )

    # Keyword overlap, excluding skill aliases.
    jd_words = set(
        re.findall(r"\b[a-z][a-z0-9+#.-]{2,}\b", normalize_text(jd))
    )

    resume_words = set(
        re.findall(r"\b[a-z][a-z0-9+#.-]{2,}\b", resume)
    )

    stop_words = {
        "the", "and", "for", "with", "you", "your",
        "are", "our", "will", "this", "that", "from",
        "have", "has", "into", "work", "role", "job",
        "candidate", "required", "preferred", "skills",
        "experience", "years", "good", "strong",
    }

    jd_words -= stop_words
    resume_words -= stop_words

    overlap = jd_words.intersection(resume_words)

    keyword_percentage = (
        len(overlap) / len(jd_words) * 100
        if jd_words else 0
    )

    keyword_score = round(
        min(5, keyword_percentage / 100 * 5),
        2,
    )

    # Skill score out of 70.
    required_score = (
        required_percentage / 100 * 50
    )

    preferred_score = (
        preferred_percentage / 100 * 20
    )

    skills_score = round(
        required_score + preferred_score,
        2,
    )

    category_scores = {
        "skills": skills_score,
        "experience_evidence": experience_score,
        "education_evidence": education_score,
        "keyword_overlap": keyword_score,
    }

    total_score = round(
        sum(category_scores.values())
    )

    total_score = max(0, min(100, total_score))

    if total_score >= 80:
        grade = "Strong Match"
    elif total_score >= 60:
        grade = "Moderate Match"
    elif total_score >= 50:
        grade = "Partial Match"
    else:
        grade = "Low Match"

    return {
        "score": total_score,
        "grade": grade,
        "category_scores": category_scores,
        "skill_match": {
            "required": {
                "total": required_total,
                "matched": required_matched_count,
                "percentage": required_percentage,
                "matched_skills": matched_required
                + [
                    " or ".join(group)
                    for group in matched_required_groups
                ],
                "missing_skills": missing_required
                + [
                    " or ".join(group)
                    for group in missing_required_groups
                ],
                "alternative_groups": required_alternative_groups,
                "alternative_requirements": required_alternative_details,
                "matched_alternative_groups": matched_required_groups,
                "missing_alternative_groups": missing_required_groups,
            },
            "preferred": {
                "total": preferred_total,
                "matched": preferred_matched_count,
                "percentage": preferred_percentage,
                "matched_skills": matched_preferred
                + [
                    " or ".join(group)
                    for group in matched_preferred_groups
                ],
                "missing_skills": missing_preferred
                + [
                    " or ".join(group)
                    for group in missing_preferred_groups
                ],
                "alternative_groups": preferred_alternative_groups,
                "alternative_requirements": preferred_alternative_details,
                "matched_alternative_groups": matched_preferred_groups,
                "missing_alternative_groups": missing_preferred_groups,
            },
            "required_alternative_groups": required_alternative_groups,
            "preferred_alternative_groups": preferred_alternative_groups,
            "missing_preferred_alternative_groups": missing_preferred_groups,
        },
        "experience_match": {
            "resume_years": resume_years,
            "required_years": jd_years,
            "score": experience_score,
        },
        "education_match": {
            "matched": resume_education_matches,
            "required": jd_education_terms,
            "score": education_score,
        },
        "keyword_match": {
            "matched_count": len(overlap),
            "total_keywords": len(jd_words),
            "percentage": round(keyword_percentage, 2),
            "score": keyword_score,
        },
    }


# --------------------------------------------------
# SUGGESTIONS
# --------------------------------------------------

def generate_suggestions(
    general_ats: dict,
    job_match: Optional[dict] = None,
) -> list[str]:
    """Generate improvement suggestions."""
    suggestions = []

    sections = general_ats.get("sections_detected", {})

    if job_match:
        skill_match = job_match.get("skill_match", {})
        required = skill_match.get("required", {})
        preferred = skill_match.get("preferred", {})

        missing_required = [
            skill for skill in required.get("missing_skills", [])
            if not re.search(r"\s+or\s+|/", str(skill), re.IGNORECASE)
        ]
        missing_required.extend(
            item["requirement"]
            for item in required.get("alternative_requirements", [])
            if not item.get("matched")
        )

        missing_preferred = [
            skill for skill in preferred.get("missing_skills", [])
            if not re.search(r"\s+or\s+|/", str(skill), re.IGNORECASE)
        ]
        missing_preferred.extend(
            item["requirement"]
            for item in preferred.get("alternative_requirements", [])
            if not item.get("matched")
        )

        if missing_required:
            suggestions.append(
                "Prioritize missing required requirements: "
                + ", ".join(dict.fromkeys(missing_required))
                + ". Add a project or work example only for skills you have actually used."
            )

        evidence_summary = job_match.get("evidence_summary", {})
        mentioned = evidence_summary.get("mentioned_only_requirements", [])
        if mentioned:
            suggestions.append(
                "Strengthen evidence for "
                + ", ".join(mentioned)
                + " with a specific project or work example that reflects your actual experience."
            )

        if missing_preferred:
            suggestions.append(
                "Preferred requirements that could improve alignment: "
                + ", ".join(dict.fromkeys(missing_preferred))
                + ". Include them only where you can support them with real experience."
            )

    section_suggestions = {
        "summary": "Add a short professional summary tailored to the target role.",
        "skills": "Add a clearly organized technical skills section.",
        "education": "Make your education details easy to identify.",
        "experience": "Add internship or work experience with measurable contributions.",
        "projects": "Include relevant projects with technologies and outcomes.",
        "certifications": "Add relevant certifications or completed technical courses.",
    }

    for section, suggestion in section_suggestions.items():
        if not sections.get(section, False):
            suggestions.append(suggestion)

    if general_ats.get("word_count", 0) < 250:
        suggestions.append(
            "Add more relevant details to your resume while keeping it concise."
        )

    # Keep suggestions unique and limit repetition.
    unique_suggestions = []
    seen = set()

    for suggestion in suggestions:
        key = suggestion.lower().strip()

        if key not in seen:
            seen.add(key)
            unique_suggestions.append(suggestion)

    return unique_suggestions[:10]
