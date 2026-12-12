import json
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL_NAME = "gemini-3.5-flash-lite"


def get_gemini_api_key() -> Optional[str]:
    load_dotenv(BASE_DIR / ".env", override=False)
    return (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip() or None


def build_fallback_explanation(major, interests, desired_jobs, rec_df):
    lines = [
        f"입력 조건 — 전공: {major or '미입력'} | "
        f"관심분야: {interests or '미입력'} | "
        f"희망직무: {desired_jobs or '미입력'}"
    ]

    for i, (_, row) in enumerate(rec_df.iterrows(), start=1):
        lines.append(
            f"{i}. **{row['자격명']}** "
            f"({row['자격구분']}, 점수 {row['추천점수']}): "
            f"{row['추천근거']} / 관련직무: {row['관련직무']}"
        )

    return "\n".join(lines)


def get_gemini_error_message(exc):
    error_text = str(exc).lower()

    if any(keyword in error_text for keyword in [
        "503",
        "unavailable",
        "high demand",
        "429",
        "resource_exhausted",
        "too many requests"
    ]):
        return (
            "**Gemini 설명 생성 실패**\n\n"
            "현재 Gemini 서비스에 요청이 많아 답변을 생성하지 못했습니다.\n\n"
            "잠시 후 다시 질문해 주세요. 자격증 추천 결과는 정상적으로 표시됩니다."
        )

    return (
        "**Gemini 설명 생성 실패**\n\n"
        "Gemini 설명을 생성하는 중 일시적인 오류가 발생했습니다.\n\n"
        "잠시 후 다시 질문해 주세요. 자격증 추천 결과는 정상적으로 표시됩니다."
    )


def generate_gemini_explanation(
    rec_df,
    major,
    interests,
    desired_jobs,
    api_key=None,
    model_name=DEFAULT_MODEL_NAME,
):
    if rec_df.empty:
        return "조건에 맞는 추천 자격증이 없습니다."

    if not api_key:
        return (
            "*(Gemini API 키가 없어 분류 데이터와 추천 점수에 기반한 설명을 표시합니다.)*\n\n"
            + build_fallback_explanation(
                major, interests, desired_jobs, rec_df
            )
        )

    columns = [
        col for col in [
            "자격구분", "자격명", "대분류", "세부분야", "매칭유형",
            "추천점수", "추천근거", "직접관련전공", "연관전공", "관련직무", "추천대상"
        ] if col in rec_df.columns
    ]

    payload = rec_df[columns].to_dict(orient="records")

    system_instruction = (
        "대학생 국가자격증 추천 설명 도우미다. 제공된 데이터의 사실만 설명한다. "
        "데이터에 없는 시험일정, 합격률, 연봉, 응시 가능 여부를 만들지 않는다. "
        "응시자격 충족 여부는 확정하지 않고 Q-Net 공식 확인이 필요하다고 안내한다. "
        "제공된 추천 목록 밖의 자격증을 추가하지 않는다."
    )

    prompt = (
        f"학생 정보 — 전공: {major or '미입력'}, "
        f"관심분야: {interests or '미입력'}, "
        f"희망직무: {desired_jobs or '미입력'}\n\n"
        f"선택된 자격증 1개에 대해 다음 내용을 항목별로 간결하고 읽기 쉽게 설명해 주세요:\n"
        f"1. 학생의 전공·관심분야·희망직무와 연결되는 이유\n"
        f"2. 취득 시 활용할 수 있는 주요 직무 분야 (제공된 데이터 기준)\n"
        f"3. 응시 전 Q-Net에서 확인해야 할 유의사항\n\n"
        f"선택된 자격증 데이터:\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2,
            ),
        )

        response_text = (
            getattr(response, "text", None) or ""
        ).strip()

        if response_text:
            return response_text

        return (
            "**Gemini 설명 생성 실패**\n\n"
            "Gemini가 답변을 생성하지 못했습니다. 잠시 후 다시 질문해 주세요."
        )

    except ImportError:
        try:
            import google.generativeai as genai

            genai.configure(api_key=api_key)

            model = genai.GenerativeModel(
                model_name=model_name,
                system_instruction=system_instruction,
            )

            response = model.generate_content(
                prompt,
                generation_config={"temperature": 0.2},
            )

            response_text = (
                getattr(response, "text", None) or ""
            ).strip()

            if response_text:
                return response_text

            return (
                "**Gemini 설명 생성 실패**\n\n"
                "Gemini가 답변을 생성하지 못했습니다. 잠시 후 다시 질문해 주세요."
            )

        except Exception as exc:
            return get_gemini_error_message(exc)

    except Exception as exc:
        return get_gemini_error_message(exc)