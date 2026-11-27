from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("kb_agent")

_CJK_RUN_RE = re.compile(r"[一-鿿]+")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
_SENT_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")
_PUNCT = re.compile(r"[\s，。！？；：、“”‘’（）()【】\[\]{}<>《》|\\/,.!?:;\"'`~@#$%^&*+=—_-]+")

STOPWORDS = {
    "的", "了", "是", "在", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
    "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好",
    "自己", "这", "那", "吗", "呢", "吧", "啊", "呀", "请问", "怎么", "如何", "什么",
    "哪些", "可以", "能否", "是否", "需要", "应该", "以及", "还是", "或者", "如果",
    "我们", "他们", "这个", "那个", "一下", "多少", "多久", "the", "a", "an", "is",
}


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").lower().strip()


def tokenize(text: str) -> list[str]:
    """中文单字 + 二元组 + 英文/数字词的轻量分词，兼顾召回与离线可用。"""
    text = normalize(text)
    tokens: list[str] = []
    for word in _TOKEN_RE.findall(text):
        if word not in STOPWORDS and len(word) > 1:
            tokens.append(word)
    for run in _CJK_RUN_RE.findall(text):
        for ch in run:
            if ch not in STOPWORDS:
                tokens.append(ch)
        for i in range(len(run) - 1):
            bigram = run[i : i + 2]
            if bigram not in STOPWORDS:
                tokens.append(bigram)
    return tokens


def clean_query(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = _PUNCT.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENT_SPLIT.split(text or "")]
    return [p for p in parts if len(p) >= 4]


def keyword_overlap(query: str, text: str) -> float:
    q_tokens = set(tokenize(query))
    if not q_tokens:
        return 0.0
    t_tokens = set(tokenize(text))
    if not t_tokens:
        return 0.0
    hit = len(q_tokens & t_tokens)
    return hit / (len(q_tokens) ** 0.5 * len(t_tokens) ** 0.5)


def truncate(text: str, limit: int = 220) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def safe_filename(name: str, fallback: str = "document") -> str:
    base = Path(name.replace("\\", "/")).name
    stem = _PUNCT.sub("_", Path(base).stem).strip("_") or fallback
    suffix = Path(base).suffix.lower()
    return f"{stem[:60]}{suffix}"


def contains_cjk(text: str) -> bool:
    return bool(_CJK_RUN_RE.search(text or ""))
