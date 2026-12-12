from collections import Counter
import html
import inspect
import re
import streamlit as st
import pandas as pd

from api import (
    get_all_qualifications,
    get_technical_exam_information,
    clear_api_cache,
    get_api_key,
)
from data_loader import load_qualifications_df
from recommend import recommend_qualifications, recommend_interest_exploration
from gemini_helper import get_gemini_api_key, generate_gemini_explanation

st.set_page_config(
    page_title="PNU 자격증 나침반",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;600;700;800;900&display=swap');
    html, body, [class*="css"] { font-family: 'Noto Sans KR', sans-serif; }
    .stApp { background: #F4F7FA; }
    [data-testid="stHeader"] { background: rgba(244,247,250,.92); }
    .block-container { max-width: 1120px; padding-top: 2rem; padding-bottom: 4rem; }
    .hero {
        background: linear-gradient(120deg, #13294B 0%, #1C4B68 62%, #237A75 100%);
        border-radius: 22px; padding: 36px 40px; color: white;
        margin-bottom: 24px; box-shadow: 0 12px 28px rgba(19,41,75,.12);
    }
    .hero-kicker { color:#B8E7DF; font-size:12px; font-weight:800; letter-spacing:1.8px; margin-bottom:10px; }
    .hero-title { color:#fff; font-size:31px; line-height:1.4; font-weight:900; margin:0 0 10px; }
    .hero-desc { color:#E2ECF2; font-size:14px; line-height:1.8; margin:0; }
    .search-panel-header {
        background: #FFFFFF; border: 1px solid #E2E9F0; border-bottom: none;
        border-radius: 18px 18px 0 0; padding: 22px 26px 8px;
    }
    .section-title { color:#172B43; font-size:20px; font-weight:850; margin:0 0 4px; }
    .section-desc { color:#768596; font-size:13px; margin:0; }
    .result-card {
        background:#FFFFFF; border:1px solid #E3EAF1; border-radius:16px;
        padding:22px 24px 18px; margin:14px 0 6px; box-shadow:0 4px 14px rgba(20,40,65,.03);
    }
    .result-card.core-match { border-left: 5px solid #16766F; }
    .card-header-row {
        display: flex; align-items: center; justify-content: space-between;
        flex-wrap: wrap; gap: 8px; margin-bottom: 8px;
    }
    .match-badge {
        display:inline-block; background:#EBF6F5; color:#126963;
        font-size:11.5px; font-weight:800; padding:4px 10px; border-radius:6px;
    }
    .match-badge.navy { background:#EDF2F8; color:#16345B; }
    .grade-pill {
        background:#F3F5F8; color:#4A5868; font-size:11.5px; font-weight:700;
        padding:4px 10px; border-radius:20px;
    }
    .result-name { color:#172B43; font-size:20px; font-weight:850; line-height:1.4; }
    .result-meta { color:#748292; font-size:12.5px; margin-top:6px; }
    .source-label {
        display:inline-block; font-size:11px; font-weight:800; color:#476078;
        background:#F2F6FA; padding:2px 8px; border-radius:5px; margin:14px 0 6px;
    }
    .reason { color:#4E5D6E; font-size:13px; line-height:1.8; margin:2px 0; }
    .tag-row { margin-top: 10px; }
    .tag { display:inline-block; background:#F0F6F6; color:#266E6A; padding:4px 9px; border-radius:16px; font-size:11px; margin:4px 4px 0 0; }
    .ai-box {
        background:#F4F9F9; border:1px solid #CBE4E2; border-left:4px solid #16766F;
        border-radius:12px; padding:14px 18px; margin:6px 0 10px;
    }
    .ai-box-title { color:#126963; font-size:12px; font-weight:800; margin-bottom:6px; }
    .ai-box-body { color:#2E4052; font-size:13.5px; line-height:1.75; }
    .ai-box-note { color:#6C7E8E; font-size:11px; margin-top:8px; }
    button[data-baseweb="tab"] { font-size: 15px !important; font-weight: 750 !important; padding: 10px 18px !important; }
    div.stButton > button[kind="primary"] {
        background:#16766F; border:1px solid #16766F; color:white;
        border-radius:11px; min-height:46px; font-weight:800;
    }
    div.stButton > button[kind="primary"]:hover { background:#105F5A; border-color:#105F5A; }
    div[data-testid="stSelectbox"] label, div[data-testid="stMultiSelect"] label { color:#34495E; font-weight:750; }
    div[data-testid="stExpander"] { background:#FAFBFD; border:1px solid #E6ECF2; border-radius:12px; margin-bottom: 10px; }
    .footer { color:#8A96A3; font-size:11.5px; line-height:1.8; border-top:1px solid #E4EAF0; padding-top:18px; margin-top:42px; }
    @media(max-width:700px) {
        .hero { padding:26px 20px; }
        .hero-title { font-size:24px; }
        .result-card { padding:18px; }
        .result-name { font-size:18px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

PNU_MAJORS = {
    "인문대학": ["국어국문학과", "중어중문학과", "일어일문학과", "영어영문학과", "불어불문학과", "독어독문학과", "노어노문학과", "한문학과", "언어정보학과", "사학과", "철학과", "고고학과"],
    "사회과학대학": ["행정학과", "정치외교학과", "사회복지학과", "사회학과", "심리학과", "문헌정보학과", "미디어커뮤니케이션학과"],
    "자연과학대학": ["수학과", "통계학과", "물리학과", "화학과", "생명과학과", "미생물학과", "분자생물학과", "지질환경과학과", "대기환경과학과", "해양학과"],
    "공과대학": ["기계공학부", "고분자공학과", "유기소재시스템공학과", "화공생명공학과", "환경공학과", "전기공학전공", "전자공학전공", "반도체공학전공", "조선해양공학과", "재료공학부", "산업공학과", "항공우주공학과", "건축공학과", "건축학과", "도시공학과", "사회기반시스템공학과", "미래도시건축환경융합전공", "첨단IT자율전공", "첨단모빌리티자율전공", "첨단소재자율전공", "스마트시티전공", "X-모빌리티융합학부", "스마트가전공학과"],
    "사범대학": ["국어교육과", "영어교육과", "독어교육과", "불어교육과", "교육학과", "유아교육과", "특수교육과", "일반사회교육과", "역사교육과", "지리교육과", "윤리교육과", "수학교육과", "물리교육과", "화학교육과", "생물교육과", "지구과학교육과", "체육교육과"],
    "경제통상대학": ["무역학부", "경제학부", "관광컨벤션학과", "국제학부", "공공정책학부"],
    "경영대학": ["경영학과"],
    "약학대학": ["약학전공", "제약학전공"],
    "생활과학대학": ["아동가족학과", "의류학과", "식품영양학과", "실내환경디자인학과", "스포츠과학과"],
    "예술대학": ["음악학과", "한국음악학과", "미술학과", "조형학과", "디자인학과", "무용학과", "예술문화영상학과"],
    "나노과학기술대학": ["나노메카트로닉스공학과", "나노에너지공학과", "광메카트로닉스공학과"],
    "생명자원과학대학": ["식물생명과학과", "원예생명과학과", "동물생명자원과학과", "식품공학과", "생명환경화학과", "바이오소재과학과", "바이오산업기계공학과", "조경학과", "식품자원경제학과", "IT응용공학과", "바이오환경에너지학과"],
    "간호대학": ["간호학과"],
    "의과대학": ["의예과", "의학과"],
    "정보의생명공학대학": ["정보컴퓨터공학부", "컴퓨터공학전공", "인공지능전공", "디자인테크놀로지전공", "의생명융합공학부"],
    "학부대학": ["자유전공학부", "첨단융합학부", "미래에너지전공", "나노소자첨단제조전공", "광메카트로닉스공학전공", "AI융합계산과학전공", "응용생명융합학부", "그린바이오과학전공", "생명자원시스템공학전공", "글로벌자유전공학부"],
}


@st.cache_data(show_spinner=False)
def get_selectable_options():
    try:
        df = load_qualifications_df()
    except Exception:
        return [], []
    interest_counter, job_counter = Counter(), Counter()
    for _, row in df.iterrows():
        for col in ("대분류", "세부분야"):
            for part in re.split(r"[·ㆍ/&＋+,]+", str(row.get(col, "") or "")):
                term = part.strip()
                if 2 <= len(term) <= 12:
                    interest_counter[term] += 2
        for part in re.split(r"[,;；|/\n]+", str(row.get("분류키워드", "") or "")):
            term = part.strip()
            if 2 <= len(term) <= 12:
                interest_counter[term] += 1
        for part in re.split(r"[,;；|/\n]+", str(row.get("관련직무", "") or "")):
            term = part.strip()
            if 2 <= len(term) <= 15:
                job_counter[term] += 1
    return [i for i, _ in interest_counter.most_common(120)], [j for j, _ in job_counter.most_common(150)]


def combo_input_box(label, options, placeholder, key):
    supports_new = "accept_new_options" in inspect.signature(st.multiselect).parameters
    if supports_new:
        selected = st.multiselect(label, options=options, placeholder=placeholder, accept_new_options=True, key=key)
        return ", ".join(item.strip() for item in selected if str(item).strip())
    extended_options = ["직접 입력하기..."] + list(options)
    selected = st.multiselect(label, options=extended_options, placeholder=placeholder, key=key)
    items = [x for x in selected if x != "직접 입력하기..."]
    if "직접 입력하기..." in selected:
        custom = st.text_input(f"{label} - 추가 키워드 입력 (쉼표 구분)", placeholder="원하는 키워드를 입력해 주세요", key=f"{key}_custom")
        for part in re.split(r"[,/|，、;；\n]+", custom or ""):
            cleaned = part.strip()
            if cleaned and cleaned not in items:
                items.append(cleaned)
    return ", ".join(items)


def format_date(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return f"{digits[:4]}.{digits[4:6]}.{digits[6:8]}" if len(digits) == 8 else ""


def value_of(item, *keys):
    for key in keys:
        value = item.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def qualification_name(item):
    return value_of(item, "jmfldnm", "qualname", "jmNm", "name")


def qualification_code(item):
    return value_of(item, "jmcd", "jmfldcd", "jmCd")


def describe_match_badge(match_type: str, reasons_str: str):
    has_direct = "직접관련전공" in match_type
    has_related = "연관전공" in match_type
    has_job = "희망직무" in reasons_str
    has_interest = "관심분야" in match_type
    if has_direct and has_job:
        return "전공 · 희망직무 핵심 일치", True
    if has_direct:
        return "직접 관련 전공 자격증", True
    if has_related and has_job:
        return "연관전공 · 희망직무 일치", False
    if has_related:
        return "연관 전공 추천 자격증", False
    if has_job:
        return "희망 직무 맞춤 자격증", False
    if has_interest:
        return "관심 분야 확장 탐색", False
    return "맞춤 추천 후보", False


def get_grade_eligibility_guide(qual_name: str, qual_type: str) -> str:
    if qual_type != "국가기술자격":
        return "국가전문자격은 종목별 개별 법령에 따라 학력·이수과목 기준이 다르므로 주관 기관 공고를 확인해 주세요."
    if qual_name.endswith("기술사") or qual_name.endswith("기능장"):
        return "고급 등급으로 실무경력 요건이 필요하므로 Q-Net 응시자격 자가진단을 꼭 확인해 주세요."
    if qual_name.endswith("산업기사"):
        return "일반적으로 관련학과 2년 이상 수료(3학년 재학) 또는 실무경력 요건이 필요하며, Q-Net에서 전공 인정 여부를 확인해야 합니다."
    if qual_name.endswith("기사"):
        return "일반적으로 관련학과 4학년(졸업예정자) 또는 실무경력 요건이 필요하며, Q-Net에서 전공 인정 여부를 확인해야 합니다."
    if qual_name.endswith("기능사"):
        return "일반적으로 학력·경력 제한 없이 응시 가능하나, 최신 기준은 Q-Net에서 확인해 주세요."
    return "응시자격은 학년·이수 학점·전공 인정 여부에 따라 달라지므로 Q-Net 응시자격 자가진단에서 최종 확인해 주세요."


def render_exam_schedule(item):
    code = qualification_code(item)
    if not code:
        st.info("공식 종목 코드가 확인되지 않아 시험일정을 조회할 수 없습니다. Q-Net 홈페이지에서 직접 조회해 주세요.")
        return
    try:
        with st.spinner("Q-Net 공식 시험일정을 조회하고 있습니다..."):
            exams = get_technical_exam_information(code)
    except Exception:
        st.warning("현재 Q-Net 시험정보 서버와 연결이 원활하지 않습니다. 잠시 후 다시 시도하거나 Q-Net 공식 홈페이지를 확인해 주세요.")
        return
    if not exams:
        st.info("현재 Q-Net에 등록된 예정 시험일정이 없습니다.")
        return
    shown = 0
    for exam in exams:
        title = value_of(exam, "implplannm", "implPlanNm") or "시험 일정"
        round_no = value_of(exam, "implseq", "implSeq")
        if round_no:
            title += f" · {round_no}회차"
        schedule_fields = [
            ("필기 원서접수", ("docregstartdt", "docRegStartDt"), ("docregenddt", "docRegEndDt")),
            ("필기 시험", ("docexamstartdt", "docExamStartDt"), ("docexamenddt", "docExamEndDt")),
            ("실기 원서접수", ("pracregstartdt", "pracRegStartDt"), ("pracregenddt", "pracRegEndDt")),
            ("실기 시험", ("pracexamstartdt", "pracExamStartDt"), ("pracexamenddt", "pracExamEndDt")),
        ]
        rows = []
        for label, start_keys, end_keys in schedule_fields:
            start, end = format_date(value_of(exam, *start_keys)), format_date(value_of(exam, *end_keys))
            if start or end:
                rows.append((label, f"{start or '미정'} ~ {end or '미정'}"))
        written_pass = format_date(value_of(exam, "docpassdt", "docPassDt"))
        practical_pass = format_date(value_of(exam, "pracpassdt", "pracPassDt"))
        if not rows and not written_pass and not practical_pass:
            continue
        shown += 1
        st.markdown(f"**{html.escape(title)}**")
        for label, value in rows:
            st.write(f"- {label}: {value}")
        if written_pass:
            st.write(f"- 필기 합격 발표: {written_pass}")
        if practical_pass:
            st.write(f"- 최종 합격 발표: {practical_pass}")
        st.divider()
    if shown == 0:
        st.info("표시할 수 있는 세부 시험 날짜 정보가 없습니다. Q-Net 공지사항을 확인해 주세요.")


for k, default in [("recommendations", None), ("interest_recommendations", None), ("result_context", None), ("favorites", []), ("card_ai_answers", {})]:
    if k not in st.session_state:
        st.session_state[k] = default


def on_college_change():
    majors = PNU_MAJORS.get(st.session_state.get("college_select", ""), [])
    st.session_state["major_select"] = majors[0] if majors else ""
    st.session_state["recommendations"] = None
    st.session_state["interest_recommendations"] = None
    st.session_state["result_context"] = None
    st.session_state["card_ai_answers"] = {}


with st.sidebar:
    st.markdown("## 🎓 PNU Compass")
    st.caption("부산대학교 국가자격증 추천 서비스")
    st.divider()
    st.markdown(f"### 관심 자격증 ({len(st.session_state['favorites'])})")
    if st.session_state["favorites"]:
        for idx, favorite in enumerate(list(st.session_state["favorites"])):
            fav_col1, fav_col2 = st.columns([4.2, 1])
            with fav_col1:
                st.write(f"★ {favorite}")
            with fav_col2:
                if st.button("✕", key=f"del_fav_{idx}", help="목록에서 제거"):
                    st.session_state["favorites"].remove(favorite)
                    st.rerun()
        csv_bytes = pd.DataFrame({"관심_자격증": st.session_state["favorites"]}).to_csv(index=False).encode("utf-8-sig")
        st.download_button("📥 관심 자격증 CSV 다운로드", data=csv_bytes, file_name="PNU_관심자격증_목록.csv", mime="text/csv", use_container_width=True)
    else:
        st.caption("아직 저장한 자격증이 없습니다.\n카드 하단의 '☆ 관심 저장'을 눌러 담아보세요.")
    st.divider()
    if st.button("자격증 데이터 새로고침", use_container_width=True):
        clear_api_cache()
        load_qualifications_df.clear()
        get_selectable_options.clear()
        st.session_state["recommendations"] = None
        st.session_state["interest_recommendations"] = None
        st.session_state["result_context"] = None
        st.session_state["card_ai_answers"] = {}
        st.rerun()
    st.caption("공식 데이터 출처 · Q-Net")


st.markdown(
    """
    <div class="hero">
      <div class="hero-kicker">PNU CERTIFICATE COMPASS</div>
      <div class="hero-title">나에게 맞는 국가자격증,<br>PNU 나침반에서 찾아보세요.</div>
      <p class="hero-desc">부산대학교 학생을 위한 전공 맞춤형 국가자격증 탐색 서비스입니다.<br>
      전공과 관심 분야, 희망 직무를 함께 고려해 자격증을 찾아보세요.</p>
    </div>
    <div class="search-panel-header">
      <div class="section-title">나에게 맞는 국가자격증 찾기</div>
      <p class="section-desc">단과대학과 학과를 선택하고, 관심 분야와 희망 직무는 목록에서 고르거나 직접 입력 후 Enter를 눌러 추가해 주세요.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.container(border=True):
    col1, col2 = st.columns(2)
    with col1:
        selected_college = st.selectbox("① 단과대학 선택", list(PNU_MAJORS.keys()), key="college_select", on_change=on_college_change)
    with col2:
        available_majors = PNU_MAJORS.get(selected_college, [])
        if "major_select" not in st.session_state or st.session_state["major_select"] not in available_majors:
            st.session_state["major_select"] = available_majors[0] if available_majors else ""
        selected_major = st.selectbox("② 소속 학과 선택", available_majors, key="major_select")

    interest_options, job_options = get_selectable_options()
    input_col1, input_col2 = st.columns(2)
    with input_col1:
        interests_input = combo_input_box("③ 관심 분야 (선택 또는 직접 입력 후 Enter)", interest_options, "목록 선택 또는 직접 입력 후 Enter (예: 데이터 분석, 환경)", "interests_combo")
    with input_col2:
        jobs_input = combo_input_box("④ 희망 직무 (선택 또는 직접 입력 후 Enter)", job_options, "목록 선택 또는 직접 입력 후 Enter (예: 개발자, 품질관리)", "jobs_combo")

    type_col, advanced_col, count_col, button_col = st.columns([1.35, 1.1, 1, 1.35])
    with type_col:
        selected_type = st.radio("⑤ 추천받을 자격증 종류", ["전체", "국가기술자격", "국가전문자격"], horizontal=False, key="qualification_type")
    with advanced_col:
        include_advanced = st.checkbox("기술사·기능장 포함", value=False)
    with count_col:
        top_n = st.selectbox("추천 개수", [5, 10, 15, 20, 25], index=2)
    with button_col:
        st.write("")
        st.write("")
        recommend_clicked = st.button("맞춤 자격증 추천받기  →", type="primary", use_container_width=True)

if recommend_clicked:
    st.session_state["recommendations"] = None
    st.session_state["interest_recommendations"] = None
    st.session_state["result_context"] = None
    st.session_state["card_ai_answers"] = {}
    if not selected_major and not interests_input.strip() and not jobs_input.strip():
        st.warning("전공, 관심 분야, 희망 직무 중 하나 이상 입력해 주세요.")
    else:
        try:
            with st.spinner("613개 자격증 데이터를 분석하고 있습니다..."):
                df = load_qualifications_df()
                rec_df = recommend_qualifications(df=df, major=selected_major, interests=interests_input, desired_jobs=jobs_input, qualification_type=selected_type, include_advanced_grades=include_advanced, top_n=top_n)
                interest_df = recommend_interest_exploration(df=df, major=selected_major, interests=interests_input, desired_jobs=jobs_input, qualification_type=selected_type, include_advanced_grades=include_advanced, top_n=top_n)
            api_status = "미연동"
            if get_api_key():
                try:
                    with st.spinner("Q-Net 공식 종목코드를 연결하고 있습니다..."):
                        master_items = get_all_qualifications()
                    code_by_name = {qualification_name(x): qualification_code(x) for x in master_items}
                    rec_df["공식종목코드(jmcd)"] = rec_df["자격명"].map(code_by_name).fillna("미확인")
                    interest_df["공식종목코드(jmcd)"] = interest_df["자격명"].map(code_by_name).fillna("미확인")
                    api_status = "연결됨"
                except Exception:
                    rec_df["공식종목코드(jmcd)"] = "미확인"
                    interest_df["공식종목코드(jmcd)"] = "미확인"
                    api_status = "일시 지연"
            else:
                rec_df["공식종목코드(jmcd)"] = "미연동"
                interest_df["공식종목코드(jmcd)"] = "미연동"
            st.session_state["recommendations"] = rec_df
            st.session_state["interest_recommendations"] = interest_df
            st.session_state["result_context"] = {
                "college": selected_college, "major": selected_major, "type": selected_type,
                "interests": interests_input, "jobs": jobs_input, "api_status": api_status,
            }
        except Exception:
            st.error("추천 결과를 불러오는 중 일시적인 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.")


recommendations = st.session_state.get("recommendations")
interest_recommendations = st.session_state.get("interest_recommendations")
context = st.session_state.get("result_context")


def render_recommendation_cards(dataframe, section_key, context_info, search_text=""):
    if dataframe is None or dataframe.empty:
        return 0
    visible = dataframe[dataframe["자격명"].astype(str).str.contains(search_text.strip(), case=False, na=False)] if search_text.strip() else dataframe
    if visible.empty:
        st.caption("검색어와 일치하는 자격증이 없습니다.")
        return 0

    for idx, (_, result) in enumerate(visible.iterrows(), start=1):
        name = str(result["자격명"])
        qual_type = str(result["자격구분"])
        code = str(result.get("공식종목코드(jmcd)", "미확인"))
        favorite_key = f"{name} ({code})"
        safe_name = html.escape(name)

        badge_label, is_core = describe_match_badge(str(result.get("매칭유형", "")), str(result.get("추천근거", "")))
        card_class = "result-card core-match" if is_core else "result-card"
        badge_class = "match-badge" if is_core else "match-badge navy"
        reason_items = [item.strip() for item in str(result["추천근거"]).split(" / ") if item.strip()]
        tags = [item.strip() for item in str(result["분류키워드"]).split(",") if item.strip()][:5]

        st.markdown(
            f"""
            <div class="{card_class}">
              <div class="card-header-row">
                <div><span class="{badge_class}">{html.escape(badge_label)}</span></div>
                <div class="grade-pill">{html.escape(qual_type)}</div>
              </div>
              <div class="result-name">{safe_name}</div>
              <div class="result-meta">{html.escape(str(result['대분류']))} · {html.escape(str(result['세부분야']))}</div>
              <div><span class="source-label">📊 분류 데이터 기반 추천 근거</span></div>
              {''.join(f'<div class="reason">• {html.escape(reason)}</div>' for reason in reason_items)}
              <div class="tag-row">{''.join(f'<span class="tag">{html.escape(tag)}</span>' for tag in tags)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        safe_id = f"{section_key}_{idx}_{re.sub(r'[^0-9A-Za-z가-힣]', '', name)}"
        action1, action2, _ = st.columns([1.15, 1.55, 3.3])
        with action1:
            saved = favorite_key in st.session_state["favorites"]
            if st.button("★ 저장됨" if saved else "☆ 관심 저장", key=f"fav_{safe_id}", use_container_width=True):
                if saved:
                    st.session_state["favorites"].remove(favorite_key)
                else:
                    st.session_state["favorites"].append(favorite_key)
                st.rerun()
        with action2:
            if st.button("🤖 AI 추천 이유", key=f"ai_btn_{safe_id}", use_container_width=True):
                with st.spinner(f"'{name}' 추천 이유를 생성하고 있습니다..."):
                    st.session_state["card_ai_answers"][safe_id] = generate_gemini_explanation(
                        rec_df=pd.DataFrame([result]), major=context_info["major"],
                        interests=context_info["interests"], desired_jobs=context_info["jobs"],
                        api_key=get_gemini_api_key(),
                    )

        ai_text = st.session_state["card_ai_answers"].get(safe_id)
        if ai_text:
            st.markdown(
                f"""
                <div class="ai-box">
                  <div class="ai-box-title">🤖 AI 추천 이유 설명 (Gemini 생성 · 참고용)</div>
                  <div class="ai-box-body">{html.escape(ai_text).replace(chr(10), '<br>')}</div>
                  <div class="ai-box-note">※ 위 설명은 입력한 조건과 분류 데이터를 바탕으로 AI가 생성한 참고 안내이며 공식 기준이 아닙니다.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with st.expander(f"상세 정보 및 공식 시험일정 · {name}"):
            st.markdown("**① 분류 데이터 정보 (CSV 기준)**")
            st.write(f"- **자격 구분:** {qual_type}")
            st.write(f"- **대분류 / 세부분야:** {result['대분류']} / {result['세부분야']}")
            st.write(f"- **직접 관련 전공:** {result['직접관련전공'] or '정보 없음'}")
            st.write(f"- **연관 전공:** {result['연관전공'] or '정보 없음'}")
            st.write(f"- **관련 직무:** {result['관련직무'] or '정보 없음'}")
            st.write(f"- **추천 대상(분류 참고):** {result['추천대상'] or '정보 없음'}")
            st.divider()
            st.markdown("**② 공식 응시자격 안내 및 Q-Net 조회**")
            st.write(f"- **응시자격 일반 기준:** {get_grade_eligibility_guide(name, qual_type)}")
            st.caption("※ 위 내용은 등급별 일반 안내이며, 개인별 학년·이수 학점·복수전공·경력 인정 여부는 반드시 Q-Net 공식 홈페이지에서 최종 확인해야 합니다.")
            is_valid_code = code not in ["", "미확인", "조회오류", "미연동"]
            if is_valid_code and qual_type == "국가기술자격":
                if st.button("📅 Q-Net 공식 시험일정 조회", key=f"exam_{safe_id}_{code}"):
                    render_exam_schedule({"jmcd": code, "jmfldnm": name})

    return len(visible)


if recommendations is not None and interest_recommendations is not None and context:
    st.divider()
    st.markdown('<div class="section-title">맞춤 자격증 추천 결과</div>', unsafe_allow_html=True)
    st.markdown(f"**{html.escape(context['college'])} · {html.escape(context['major'])}** / **{html.escape(context['type'])}**")
    st.caption(f"관심 분야: {context['interests'] or '미입력'} | 희망 직무: {context['jobs'] or '미입력'}")

    total_count = len(recommendations) + len(interest_recommendations)
    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("전체 추천 후보", f"{total_count}개")
    metric2.metric("전공·직무 관련", f"{len(recommendations)}개")
    metric3.metric("관심분야 탐색", f"{len(interest_recommendations)}개")

    search = st.text_input("결과 내 자격증 검색", placeholder="자격증 이름을 입력해 빠르게 찾아보세요.", key="result_search")

    tab_major, tab_interest = st.tabs([
        f"🎯 전공·직무 관련 추천 ({len(recommendations)}개)",
        f"🔍 관심분야 확장 탐색 ({len(interest_recommendations)}개)",
    ])

    with tab_major:
        st.caption("전공 직접·연관성과 희망 직무를 기준으로 연결된 자격증 목록입니다. 순위가 아닌 매칭 유형을 참고해 선택해 보세요.")
        if recommendations.empty:
            st.info("전공 또는 희망 직무와 직접 연결되는 자격증을 찾지 못했습니다.")
        else:
            render_recommendation_cards(recommendations, "major", context, search)

    with tab_interest:
        st.caption("전공·희망 직무 추천과 중복되지 않으며, 선택한 관심 분야 키워드와 일치하는 타 분야 유망 자격증입니다.")
        if not context["interests"].strip():
            st.info("상단에서 관심 분야를 선택하거나 입력하면 관련 자격증을 별도로 탐색할 수 있습니다.")
        elif interest_recommendations.empty:
            st.info("입력한 관심 분야와 일치하는 분류 키워드가 있는 자격증을 찾지 못했습니다. 다른 키워드도 선택해 보세요.")
        else:
            render_recommendation_cards(interest_recommendations, "interest", context, search)

st.markdown(
    """
    <div class="footer">
      <b>PNU CERTIFICATE COMPASS</b><br>
      본 서비스는 사용자가 입력한 전공·관심 분야·희망 직무와 613개 자격증 분류 데이터를 비교해 추천합니다.
      제시된 추천 목록은 진로 탐색을 돕기 위한 참고 자료이며 합격 가능성이나 응시자격 충족을 보장하지 않습니다.<br>
      종목코드, 시험정보, 응시자격 및 세부 기준은 반드시 Q-Net 공식 안내에서 최종 확인해 주세요.
    </div>
    """,
    unsafe_allow_html=True,
)
