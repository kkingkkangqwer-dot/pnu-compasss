import re
import pandas as pd


RESULT_COLUMNS = [
    "자격ID", "자격구분", "자격번호", "자격명", "대분류", "세부분야",
    "매칭유형", "추천점수", "추천근거", "직접관련전공", "연관전공",
    "관련직무", "분류키워드", "추천대상", "응시자격확인",
]


def _normalize_text(value: str) -> str:
    """비교용 문자열에서 공백과 일반 구분 기호를 제거한다."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return re.sub(r"[\s·ㆍ.,()\[\]{}_\-/＋+]+", "", str(value)).casefold()


def normalize_major_name(major: str) -> str:
    text = re.sub(r"\s+", "", str(major or "").strip())
    return re.sub(r"(학부|학과|전공)$", "", text)


def get_major_variants(major: str):
    base = normalize_major_name(major)
    if not base:
        return []
    variants = {base}
    if not base.endswith("학"):
        variants.add(f"{base}학")
    else:
        variants.add(base[:-1])
    return [value for value in variants if len(value) >= 2]


def parse_keywords(raw_text: str):
    """쉼표 등으로 분리하되 '데이터 분석'처럼 공백이 있는 표현은 유지한다."""
    if raw_text is None or not str(raw_text).strip():
        return []
    tokens = re.split(r"[,/|，、;；\n]+", str(raw_text).strip())
    return list(dict.fromkeys(
        token.strip() for token in tokens if len(_normalize_text(token)) >= 2
    ))


def _split_field(value):
    if value is None:
        return []
    try:
        if pd.isna(value):
            return []
    except (TypeError, ValueError):
        pass
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in re.split(r"[,;；|/\n]+", str(value)) if item.strip()]


def _row_list(row, list_column, raw_column):
    """전처리된 *_목록 컬럼과 원본 CSV 문자열 컬럼을 모두 지원한다."""
    value = row.get(list_column, None)
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return _split_field(row.get(raw_column, ""))


def _field_terms(value: str):
    return [
        _normalize_text(part)
        for part in re.split(r"[·ㆍ/&＋+]+", str(value or ""))
        if _normalize_text(part)
    ]


def _interest_matches(token: str, row, keywords) -> bool:
    """관심 분야는 분류 용어/키워드 전체와 정확히 일치할 때만 인정한다."""
    token_norm = _normalize_text(token)
    if not token_norm:
        return False

    category_terms = _field_terms(row.get("대분류", ""))
    subfield_terms = _field_terms(row.get("세부분야", ""))
    keyword_terms = [_normalize_text(item) for item in keywords]
    return token_norm in category_terms or token_norm in subfield_terms or token_norm in keyword_terms


def _job_matches(token: str, job: str) -> bool:
    token_norm = _normalize_text(token)
    job_norm = _normalize_text(job)
    if not token_norm or not job_norm:
        return False
    if token_norm == job_norm:
        return True
    # 짧은 일반 단어가 우연히 포함되는 일을 막고, 구체적인 직무 표현만 부분 일치 허용
    return len(token_norm) >= 4 and token_norm in job_norm


def _is_excluded_grade(qual_name: str, include_advanced_grades: bool) -> bool:
    return not include_advanced_grades and (
        qual_name.endswith("기술사") or qual_name.endswith("기능장")
    )


def _grade_bonus(qual_name: str, qual_type: str) -> int:
    if qual_name.endswith("기사") and not qual_name.endswith("산업기사"):
        return 5
    if qual_name.endswith("산업기사"):
        return 3
    if qual_type == "국가전문자격":
        return 4
    return 0


def _empty_result():
    return pd.DataFrame(columns=RESULT_COLUMNS)


def _make_result_row(row, qual_name, qual_type, score, match_type, reasons):
    return {
        "자격ID": row.get("자격ID", ""),
        "자격구분": qual_type,
        "자격번호": row.get("자격번호", ""),
        "자격명": qual_name,
        "대분류": row.get("대분류", ""),
        "세부분야": row.get("세부분야", ""),
        "매칭유형": match_type,
        "추천점수": score,
        "추천근거": " / ".join(reasons),
        "직접관련전공": row.get("직접관련전공", ""),
        "연관전공": row.get("연관전공", ""),
        "관련직무": row.get("관련직무", ""),
        "분류키워드": row.get("분류키워드", ""),
        "추천대상": row.get("추천대상", ""),
        "응시자격확인": row.get("응시자격확인", ""),
    }


def _sort_results(results, top_n):
    if not results:
        return _empty_result()
    result_df = pd.DataFrame(results, columns=RESULT_COLUMNS)
    return result_df.sort_values(
        by=["추천점수", "자격구분", "자격명"],
        ascending=[False, True, True],
    ).head(top_n).reset_index(drop=True)


def recommend_qualifications(
    df: pd.DataFrame,
    major: str,
    interests: str = "",
    desired_jobs: str = "",
    qualification_type: str = "전체",
    include_advanced_grades: bool = False,
    top_n: int = 15,
) -> pd.DataFrame:
    """핵심 추천: 전공 또는 희망 직무가 연관된 자격증만 반환한다.

    관심 분야는 핵심 추천 후보의 순위를 보정하는 보조 점수로만 사용한다.
    관심 분야만 일치하는 자격증은 이 함수에서 반환하지 않는다.
    """
    major_variants = {_normalize_text(item) for item in get_major_variants(major)}
    interest_tokens = parse_keywords(interests)
    job_tokens = parse_keywords(desired_jobs)

    if not major_variants and not job_tokens:
        return _empty_result()

    results = []
    for _, row in df.iterrows():
        qual_name = str(row.get("자격명", "")).strip()
        qual_type = str(row.get("자격구분", "")).strip()
        if not qual_name or (qualification_type != "전체" and qual_type != qualification_type):
            continue
        if _is_excluded_grade(qual_name, include_advanced_grades):
            continue

        direct_majors = _row_list(row, "직접관련전공_목록", "직접관련전공")
        related_majors = _row_list(row, "연관전공_목록", "연관전공")
        keywords = _row_list(row, "분류키워드_목록", "분류키워드")
        jobs = _row_list(row, "관련직무_목록", "관련직무")

        matched_direct = [m for m in direct_majors if _normalize_text(m) in major_variants]
        matched_related = [m for m in related_majors if _normalize_text(m) in major_variants]
        matched_jobs = [
            job for job in jobs
            if any(_job_matches(token, job) for token in job_tokens)
        ]

        # 핵심 필터: 전공 직접/연관 매칭 또는 희망 직무 매칭이 반드시 있어야 한다.
        # 관심 분야만 일치하는 항목은 여기서 추천하지 않는다.
        if not matched_direct and not matched_related and not matched_jobs:
            continue

        score = 0
        reasons = []
        if matched_direct:
            score += 50
            reasons.append(f"직접관련전공 일치({', '.join(matched_direct)})")
        if matched_related:
            score += 30
            reasons.append(f"연관전공 일치({', '.join(matched_related)})")
        if matched_jobs:
            job_points = min(len(matched_jobs) * 15, 30)
            score += job_points
            reasons.append(f"희망직무 연관({', '.join(matched_jobs[:3])})")

        matched_interests = [
            token for token in interest_tokens
            if _interest_matches(token, row, keywords)
        ]
        if matched_interests:
            interest_points = min(len(matched_interests) * 10, 30)
            score += interest_points
            reasons.append(f"관심분야 보조 일치({', '.join(matched_interests)})")

        score += _grade_bonus(qual_name, qual_type)
        if matched_direct:
            match_type = "직접관련전공"
        elif matched_related:
            match_type = "연관전공"
        else:
            match_type = "희망직무"
        if matched_interests:
            match_type += "+관심분야"

        results.append(_make_result_row(row, qual_name, qual_type, score, match_type, reasons))

    return _sort_results(results, top_n)


def recommend_interest_exploration(
    df: pd.DataFrame,
    major: str = "",
    interests: str = "",
    desired_jobs: str = "",
    qualification_type: str = "전체",
    include_advanced_grades: bool = False,
    top_n: int = 10,
) -> pd.DataFrame:
    """관심 분야 탐색: 관심 분야만 일치하고 전공/직무 핵심 매칭은 없는 자격증."""
    major_variants = {_normalize_text(item) for item in get_major_variants(major)}
    interest_tokens = parse_keywords(interests)
    job_tokens = parse_keywords(desired_jobs)
    if not interest_tokens:
        return _empty_result()

    results = []
    for _, row in df.iterrows():
        qual_name = str(row.get("자격명", "")).strip()
        qual_type = str(row.get("자격구분", "")).strip()
        if not qual_name or (qualification_type != "전체" and qual_type != qualification_type):
            continue
        if _is_excluded_grade(qual_name, include_advanced_grades):
            continue

        direct_majors = _row_list(row, "직접관련전공_목록", "직접관련전공")
        related_majors = _row_list(row, "연관전공_목록", "연관전공")
        keywords = _row_list(row, "분류키워드_목록", "분류키워드")
        jobs = _row_list(row, "관련직무_목록", "관련직무")

        has_major_match = any(_normalize_text(m) in major_variants for m in direct_majors + related_majors)
        has_job_match = any(_job_matches(token, job) for token in job_tokens for job in jobs)
        if has_major_match or has_job_match:
            continue  # 핵심 추천에 들어가는 항목은 탐색 목록에서 중복 제거

        matched_interests = [
            token for token in interest_tokens
            if _interest_matches(token, row, keywords)
        ]
        if not matched_interests:
            continue

        # 탐색 목록은 관심 분야 일치 정도만 표시한다. 자격 등급 가산점은 적용하지 않는다.
        score = min(len(matched_interests) * 10, 30)
        reasons = [f"관심분야 탐색 일치({', '.join(matched_interests)})"]
        results.append(_make_result_row(row, qual_name, qual_type, score, "관심분야 탐색", reasons))

    return _sort_results(results, top_n)
