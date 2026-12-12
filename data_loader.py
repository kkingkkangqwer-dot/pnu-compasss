from pathlib import Path
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "국가자격_통합_613_v1.csv"

REQUIRED_COLUMNS = [
    "자격ID", "자격구분", "자격번호", "자격명", "분류번호", "대분류",
    "세부분야", "분류키워드", "직접관련전공", "연관전공", "관련직무",
    "추천대상", "응시자격확인",
]

@st.cache_data
def load_qualifications_df(csv_path: str = str(CSV_PATH)) -> pd.DataFrame:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(
            f"CSV 파일을 찾을 수 없습니다: {path}\n"
            "국가자격_통합_613_v1.csv 파일을 app.py와 같은 폴더에 넣어 주세요."
        )
    df = pd.read_csv(path, encoding="utf-8-sig")
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"CSV 필수 열이 누락되었습니다: {', '.join(missing)}")

    for col in REQUIRED_COLUMNS:
        if col not in {"분류번호"}:
            df[col] = df[col].fillna("").astype(str).str.strip()

    for col in ["분류키워드", "직접관련전공", "연관전공", "관련직무"]:
        df[f"{col}_목록"] = df[col].apply(
            lambda value: [x.strip() for x in str(value).split(",") if x.strip()]
        )
    return df
