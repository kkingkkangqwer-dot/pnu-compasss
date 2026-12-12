import os
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
QUALIFICATION_URL = (
    "http://openapi.q-net.or.kr/api/service/rest/"
    "InquiryListNationalQualifcationSVC/getList"
)
EXAM_URL = (
    "http://openapi.q-net.or.kr/api/service/rest/"
    "InquiryTestInformationNTQSVC/getJMList"
)
TIMEOUT = 18
API_KEY_NAMES = ("QNET_API_KEY", "SERVICE_KEY", "serviceKey", "key", "API_KEY")


def _load_env_file():
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


def _get_streamlit_secret():
    try:
        secrets = st.secrets
        for name in API_KEY_NAMES:
            value = secrets.get(name, "")
            if value:
                return str(value).strip()
        qnet_section = secrets.get("qnet", {})
        if hasattr(qnet_section, "get"):
            for name in API_KEY_NAMES:
                value = qnet_section.get(name, "")
                if value:
                    return str(value).strip()
    except Exception:
        pass
    return ""


def get_api_key():
    secret_key = _get_streamlit_secret()
    if secret_key:
        return secret_key
    _load_env_file()
    for name in API_KEY_NAMES:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def _xml_to_dict(element):
    children = list(element)
    if not children:
        return (element.text or "").strip()
    result = {}
    for child in children:
        value = _xml_to_dict(child)
        if child.tag in result:
            if not isinstance(result[child.tag], list):
                result[child.tag] = [result[child.tag]]
            result[child.tag].append(value)
        else:
            result[child.tag] = value
    return result


def _extract_items(payload):
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    if "item" in payload:
        item = payload["item"]
        if isinstance(item, list):
            return [x for x in item if isinstance(x, dict)]
        if isinstance(item, dict):
            return [item]
    for value in payload.values():
        found = _extract_items(value)
        if found:
            return found
    return []


def _request_items(url, params):
    response = requests.get(url, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    body = response.text.strip()
    if not body:
        return []
    if "json" in content_type or body.startswith("{") or body.startswith("["):
        data = response.json()
    else:
        root = ET.fromstring(response.content)
        data = _xml_to_dict(root)

    result_code = ""
    result_msg = ""
    if isinstance(data, dict):
        response_node = data.get("response", data)
        if isinstance(response_node, dict):
            header = response_node.get("header", {})
            if isinstance(header, dict):
                result_code = str(header.get("resultCode", "") or "")
                result_msg = str(header.get("resultMsg", "") or "")
    if result_code and result_code not in ("00", "0000", "NORMAL_SERVICE"):
        raise RuntimeError(
            f"Q-Net API 응답 오류 ({result_code}): "
            f"{result_msg or '응답을 확인해 주세요.'}"
        )
    return _extract_items(data)


@st.cache_data(ttl=3600, show_spinner=False)
def get_all_qualifications():
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "Q-Net 인증키를 찾을 수 없습니다. .env 또는 Streamlit Secrets를 확인해 주세요."
        )
    all_items = []
    page_no = 1
    rows_per_page = 1000
    while page_no <= 20:
        params = {"serviceKey": api_key, "pageNo": page_no, "numOfRows": rows_per_page}
        items = _request_items(QUALIFICATION_URL, params)
        if not items:
            break
        all_items.extend(items)
        if len(items) < rows_per_page:
            break
        page_no += 1

    unique = {}
    for item in all_items:
        if not isinstance(item, dict):
            continue
        code = str(item.get("jmcd") or item.get("jmfldcd") or item.get("jmCd") or "").strip()
        name = str(item.get("jmfldnm") or item.get("qualname") or "").strip()
        key = code or name
        if key:
            unique[key] = item
    return list(unique.values())


@st.cache_data(ttl=1800, show_spinner=False)
def get_technical_exam_information(jm_code):
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Q-Net 인증키를 찾을 수 없습니다. .env 또는 Streamlit Secrets를 확인해 주세요.")
    params = {"serviceKey": api_key, "jmCd": str(jm_code).strip()}
    return _request_items(EXAM_URL, params)


def clear_api_cache():
    st.cache_data.clear()
