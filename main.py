"""室內裝修問答庫的 Streamlit 聊天介面。"""

import csv
import json
import logging
import os
import re
import sys
from html import escape
from pathlib import Path

import httpx
import numpy as np
import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

ROOT = Path(__file__).resolve().parent
MODEL = "BAAI/bge-base-zh-v1.5"
REVISION = "f03589ceff5aac7111bd60cfc7d497ca17ecac65"
TABLE = "merged_qa_768"
DIMENSIONS = 768
PAGE_SIZE = 100
LOCAL_DATA = ROOT / "merged_qa_768.csv"

STYLE = ROOT / "ui" / "glass.css"
LOGGER = logging.getLogger(__name__)


@st.cache_resource(show_spinner=False)
def load_model():
    """重用與資料庫向量相同版本的模型，並沿用虛擬環境內的快取。"""
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    cache = Path(sys.prefix) / "hf-cache" / "hub"
    snapshot = cache / f"models--{MODEL.replace('/', '--')}" / "snapshots" / REVISION
    if (snapshot / "pytorch_model.bin").is_file() or (snapshot / "model.safetensors").is_file():
        return SentenceTransformer(str(snapshot), device="cpu", trust_remote_code=False)
    return SentenceTransformer(
        MODEL, revision=REVISION, device="cpu", trust_remote_code=False,
        cache_folder=str(cache),
    )


def encode_question(question: str) -> np.ndarray:
    vector = load_model().encode([question], normalize_embeddings=True)[0]
    if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all():
        raise ValueError("問句向量格式不符")
    return vector


@st.cache_data(ttl=300, show_spinner=False)
def read_qa_table(url: str, key: str) -> tuple[list[dict], np.ndarray]:
    """從 Supabase 分頁讀取問答，快取五分鐘供精確排序。"""
    headers = {"apikey": key}
    if key.count(".") == 2:
        headers["Authorization"] = f"Bearer {key}"
    params = {
        "select": "id,question,answer,embedding",
        "order": "id.asc",
        "limit": PAGE_SIZE,
    }
    records = []
    with httpx.Client(headers=headers, timeout=12) as client:
        while True:
            response = client.get(f"{url.rstrip('/')}/rest/v1/{TABLE}", params=params)
            response.raise_for_status()
            batch = response.json()
            if not batch:
                break
            records.extend(batch)
            params["id"] = f"gt.{batch[-1]['id']}"

    return prepare_records(records)


def prepare_records(records: list[dict]) -> tuple[list[dict], np.ndarray]:
    vectors = []
    for record in records:
        # PostgREST 可把 pgvector 傳成字串，先轉回數值陣列。
        raw = record.pop("embedding")
        vector = np.asarray(json.loads(raw) if isinstance(raw, str) else raw, dtype=np.float32)
        if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all():
            raise ValueError("資料表向量格式不符")
        length = np.linalg.norm(vector)
        if not np.isfinite(length) or length == 0:
            raise ValueError("資料表包含無法正規化的向量")
        vectors.append(vector / length)
    return records, np.asarray(vectors, dtype=np.float32)


@st.cache_data(show_spinner=False)
def read_local_table(path: str, modified_ns: int) -> tuple[list[dict], np.ndarray]:
    """快取匯入 Supabase 時使用的 CSV，檔案修改後重新讀取。"""
    with open(path, encoding="utf-8-sig", newline="") as source:
        return prepare_records(list(csv.DictReader(source)))


def question_terms(text: str) -> set[str]:
    terms = set()
    for token in re.findall(r"[^\W_]+", text.casefold()):
        terms.update(token[index:index + 2] for index in range(max(1, len(token) - 1)))
    return terms


def search(question: str, url: str, key: str) -> tuple[list[dict], str]:
    records = []
    source = "本機問答 CSV"
    if url and key:
        try:
            records, vectors = read_qa_table(url, key)
        except httpx.HTTPStatusError as error:
            LOGGER.warning("Supabase QA request returned HTTP %s", error.response.status_code)
        except (httpx.RequestError, httpx.InvalidURL, ValueError, KeyError, TypeError) as error:
            LOGGER.warning("Supabase QA data unavailable (%s)", type(error).__name__)
        if records:
            source = "Supabase"
    if not records:
        records, vectors = read_local_table(str(LOCAL_DATA), LOCAL_DATA.stat().st_mtime_ns)
    if not records:
        return [], source

    try:
        query = encode_question(question)
    except (ImportError, OSError, RuntimeError, ValueError, httpx.HTTPError) as error:
        LOGGER.warning("Embedding model unavailable (%s)", type(error).__name__)
        terms = question_terms(question)
        scores = []
        for record in records:
            candidate = question_terms(record["question"])
            overlap = len(terms & candidate)
            scores.append(2 * overlap / (len(terms) + len(candidate)) if overlap else 0)
        best = sorted(range(len(records)), key=scores.__getitem__, reverse=True)[:3]
        return [records[index] for index in best if scores[index] > 0], f"{source}（文字比對）"

    # 單位向量的內積即餘弦相似度。同分時保留資料表 ID 順序。
    best = np.argsort(-(vectors @ query), kind="stable")[:3]
    return [records[index] for index in best], source


def show_message(message: dict) -> None:
    role = message["role"]
    speaker = "您" if role == "user" else "AI 客服"
    alignment = "justify-end" if role == "user" else ""
    # 先跳脫問句與答案，避免文字變成 HTML。
    st.html(
        f'<div class="flex {alignment}"><div class="qa-bubble qa-bubble-{role}">'
        f'<div class="qa-speaker">{speaker}</div><p>{escape(message["text"])}</p></div></div>'
    )
    matches = message.get("matches", [])
    if matches:
        st.caption(f"對應問答 · {matches[0]['question']}｜來源 · {message['source']}")
    if len(matches) > 1:
        with st.expander("查看其他相關問答"):
            for match in matches[1:]:
                st.text(match["question"])
                st.text(match["answer"])


def show_helper() -> None:
    suggestions = (
        ("裝修預算", "室內裝修的預算要怎麼規劃？"),
        ("舊屋翻修", "舊屋翻修前要先檢查哪些地方？"),
        ("完工驗收", "室內裝修完工後要驗收哪些項目？"),
    )
    with st.container(key="qa_helper"):
        st.html(
            '<section aria-labelledby="qa-helper-title">'
            '<h2 id="qa-helper-title">裝修小幫手</h2>'
            '<p>選擇一個主題，把範例問題帶入下方輸入框。</p></section>'
        )
        with st.container(horizontal=True, gap="small"):
            for label, prompt in suggestions:
                st.button(
                    label, key=f"qa_suggestion_{label}",
                    on_click=st.session_state.__setitem__, args=("qa_question", prompt),
                )


def main() -> None:
    st.set_page_config(page_title="AI 線上客服系統", layout="centered")
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip() or os.getenv("SUPABASE_API_KEY", "").strip()
    if not (url and key):
        try:
            url = url or str(st.secrets.get("SUPABASE_URL", "")).strip()
            key = key or str(st.secrets.get("SUPABASE_KEY", "")).strip()
            key = key or str(st.secrets.get("SUPABASE_API_KEY", "")).strip()
        except StreamlitSecretNotFoundError:
            pass
    configured = bool(url and key)

    st.html(STYLE)
    st.html(
        '<header class="qa-hero"><h1>AI 線上客服系統</h1>'
        '<p>輸入室內裝修問題，查找問答庫中意思相近的問題與解答。</p></header>'
    )
    history = st.session_state.setdefault("qa_history", [])
    show_message({"role": "assistant", "text": "您好！想了解裝修費用、施工流程或驗收嗎？"})
    conversation = st.container()
    with conversation:
        for message in history:
            show_message(message)

    if not configured and LOCAL_DATA.is_file():
        st.caption("目前使用本機問答 CSV。")
    elif not configured:
        st.warning("找不到本機問答 CSV。請在 Streamlit Secrets 或本機 .env 設定 SUPABASE_URL 和 SUPABASE_KEY。")
    show_helper()
    with st.form("qa_form", clear_on_submit=True, border=False):
        question = st.text_area(
            "想查詢的問題", placeholder="例如：舊屋翻修要先檢查哪些地方？", max_chars=500,
            key="qa_question",
        )
        submitted = st.form_submit_button(
            "送出查詢", type="primary", disabled=not (configured or LOCAL_DATA.is_file()),
        )

    if submitted and not question.strip():
        st.warning("請輸入想查詢的問題。")
    elif submitted:
        user_message = {"role": "user", "text": question.strip()}
        history.append(user_message)
        with conversation:
            show_message(user_message)
            source = ""
            try:
                with st.spinner("正在搜尋相關問答…"):
                    matches, source = search(question.strip(), url, key)
                text = matches[0]["answer"] if matches else "找不到相關問答，請換個說法再試。"
            except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
                LOGGER.error("QA lookup failed (%s)", type(error).__name__)
                matches = []
                text = "目前無法讀取或搜尋問答資料，請稍後再試。"
            reply = {"role": "assistant", "text": text, "matches": matches, "source": source}
            history.append(reply)
            show_message(reply)

    st.divider()
    st.markdown("**使用提醒**")
    st.caption("此模型僅供教學展示。涉及實際施工、費用或安全的決策，請向合格專業人員確認。")


if __name__ == "__main__":
    main()
