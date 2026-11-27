from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.core.embeddings import get_embedder
from app.core.vectorstore import get_vectorstore
from app.db.database import execute, executemany, get_conn, query_all, query_one
from app.utils import (
    keyword_overlap,
    logger,
    now_iso,
    split_sentences,
    truncate,
)

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf", ".docx"}

_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)

SYNONYMS: dict[str, str] = {
    "报销": "报销 费用 发票 差旅 审批 时限",
    "年假": "年假 带薪休假 司龄 休假 天数 调休",
    "病假": "病假 医疗期 证明 工资 请假",
    "事假": "事假 请假 无薪 审批",
    "加班": "加班 调休 加班费 工作日 周末",
    "采购": "采购 招标 比价 供应商 合同 金额",
    "密码": "密码 账号 重置 复杂度 定期更换",
    "vpn": "VPN 远程 办公 网络 接入",
    "设备": "设备 电脑 笔记本 申领 归还 领用",
    "离职": "离职 交接 账号 回收 手续",
    "社保": "社保 公积金 五险一金 缴纳 基数",
    "绩效": "绩效 考核 目标 评级 周期",
    "工单": "工单 报修 处理 SLA 响应 升级",
    "门禁": "门禁 工牌 补办 权限 访客",
    "会议室": "会议室 预订 预约 行政",
    "发票": "发票 抬头 税号 报销 电子发票",
    "差旅": "差旅 出差 交通 住宿 补贴 标准",
}

_spitter = RecursiveCharacterTextSplitter(
    chunk_size=settings.chunk_size,
    chunk_overlap=settings.chunk_overlap,
    separators=["\n## ", "\n### ", "\n\n", "\n", "。", "；", "，", " ", ""],
    length_function=len,
)


def _doc_id(title: str, content: str) -> str:
    digest = hashlib.sha1(f"{title}::{content}".encode("utf-8")).hexdigest()
    return f"doc_{digest[:12]}"


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, text[match.end() :]


def _extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown", ".txt"}:
        for encoding in ("utf-8", "utf-8-sig", "gb18030"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    if suffix == ".docx":
        from docx import Document

        document = Document(str(path))
        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)
    raise ValueError(f"暂不支持的文件类型: {suffix}")


def _split_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title = "正文"
    buffer: list[str] = []
    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            if "".join(buffer).strip():
                sections.append((current_title, "\n".join(buffer).strip()))
            current_title = match.group(2).strip()
            buffer = []
        else:
            buffer.append(line)
    if "".join(buffer).strip():
        sections.append((current_title, "\n".join(buffer).strip()))
    return sections or [("正文", text.strip())]


def _build_chunks(title: str, content: str) -> list[dict[str, str]]:
    chunks: list[dict[str, str]] = []
    for section, body in _split_sections(content):
        if not body:
            continue
        for piece in _spitter.split_text(body):
            piece = piece.strip()
            if len(piece) < 10:
                continue
            chunks.append({"section": section, "content": piece})
    return chunks


def ingest_text(
    title: str,
    content: str,
    category: str = "未分类",
    source: str = "manual",
    version: str = "v1.0",
    owner: str = "",
    doc_id: str | None = None,
) -> dict[str, Any]:
    title = (title or "").strip() or "未命名文档"
    content = (content or "").strip()
    if len(content) < 20:
        raise ValueError("文档内容过短，至少需要 20 个字符")

    meta, body = _parse_frontmatter(content)
    title = meta.get("title", title)
    category = meta.get("category", category)
    version = meta.get("version", version)
    owner = meta.get("owner", owner)

    doc_id = doc_id or _doc_id(title, body)
    chunks = _build_chunks(title, body)
    if not chunks:
        raise ValueError("文档解析后没有有效内容")

    store = get_vectorstore()
    store.delete_by_doc(doc_id)

    chunk_ids = [f"{doc_id}_c{i}" for i in range(len(chunks))]
    embed_inputs = [f"《{title}》 {c['section']}\n{c['content']}" for c in chunks]
    embeddings = get_embedder().embed_documents(embed_inputs)
    metadatas = [
        {
            "doc_id": doc_id,
            "title": title[:120],
            "section": chunk["section"][:120],
            "source": source[:200],
            "category": category[:40],
            "ord": idx,
        }
        for idx, chunk in enumerate(chunks)
    ]
    store.add(chunk_ids, [c["content"] for c in chunks], metadatas, embeddings)

    timestamp = now_iso()
    with get_conn() as conn:
        conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
        conn.execute(
            """
            INSERT INTO documents(id, title, category, source, version, owner, chunk_count, status, created_at, updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              title=excluded.title, category=excluded.category, source=excluded.source,
              version=excluded.version, owner=excluded.owner, chunk_count=excluded.chunk_count,
              status='ready', updated_at=excluded.updated_at
            """,
            (doc_id, title, category, source, version, owner, len(chunks), "ready", timestamp, timestamp),
        )
    executemany(
        "INSERT INTO chunks(id, doc_id, ord, section, content, created_at) VALUES(?,?,?,?,?,?)",
        [(chunk_ids[i], doc_id, i, c["section"], c["content"], timestamp) for i, c in enumerate(chunks)],
    )
    logger.info("已索引文档 %s（%s 个分块）", title, len(chunks))
    return {
        "doc_id": doc_id,
        "title": title,
        "category": category,
        "chunks": len(chunks),
        "source": source,
        "updated_at": timestamp,
    }


def ingest_file(path: Path, original_name: str | None = None) -> dict[str, Any]:
    path = Path(path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"暂不支持的文件类型: {path.suffix}")
    raw = _extract_text(path)
    if not raw.strip():
        raise ValueError("文档为空或无法提取文本（扫描件请先 OCR）")
    title = original_name or path.name
    title = Path(title).stem
    source = f"upload://{original_name or path.name}"
    return ingest_text(title=title, content=raw, source=source, category="上传文档")


def ingest_docs_dir(force: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for path in sorted(settings.docs_dir.glob("*")):
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS or not path.is_file():
            continue
        try:
            content = _extract_text(path)
            title = path.stem
            doc_id = _doc_id(title, content)
            existing = query_one("SELECT id FROM documents WHERE id = ?", (doc_id,))
            if existing and not force:
                continue
            result = ingest_text(
                title=title,
                content=content,
                source=f"builtin://{path.name}",
                category=_guess_category(path.stem),
            )
            results.append(result)
        except Exception as exc:  # noqa: BLE001
            logger.warning("索引内置文档失败 %s: %s", path.name, exc)
    return results


def _guess_category(name: str) -> str:
    mapping = {
        "考勤": "人力资源",
        "休假": "人力资源",
        "员工": "人力资源",
        "薪酬": "人力资源",
        "绩效": "人力资源",
        "报销": "财务",
        "差旅": "财务",
        "采购": "采购",
        "IT": "信息技术",
        "账号": "信息技术",
        "信息安全": "信息技术",
        "工单": "服务运维",
        "行政": "行政",
    }
    for key, value in mapping.items():
        if key.lower() in name.lower():
            return value
    return "综合制度"


def delete_document(doc_id: str) -> bool:
    doc = query_one("SELECT id FROM documents WHERE id = ?", (doc_id,))
    if not doc:
        return False
    get_vectorstore().delete_by_doc(doc_id)
    execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
    execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return True


def list_documents() -> list[dict[str, Any]]:
    return query_all(
        "SELECT id, title, category, source, version, owner, chunk_count, status, created_at, updated_at "
        "FROM documents ORDER BY updated_at DESC"
    )


_NUM_UNIT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(万|千)")


def _expand_numbers(text: str) -> str:
    extras: list[str] = []
    for match in _NUM_UNIT_RE.finditer(text):
        raw = match.group(1).replace(",", "")
        factor = 10000 if match.group(2) == "万" else 1000
        value = int(float(raw) * factor)
        extras.extend([str(value), f"{value:,}"])
    return " ".join(extras)


def rewrite_query(query: str, history: list[dict[str, str]] | None = None) -> str:
    query = (query or "").strip()
    expanded = query
    lowered = query.lower()
    for key, extra in SYNONYMS.items():
        if key in lowered:
            expanded = f"{expanded} {extra}"
    numeric = _expand_numbers(query)
    if numeric:
        expanded = f"{expanded} {numeric}"
    prior_user = ""
    for message in reversed(history or []):
        if message.get("role") == "user":
            prior_user = message.get("content", "")
            break
    followup_markers = ("那", "这", "它", "还有", "呢", "那么", "具体", "然后")
    is_short = len(query) <= 10
    if prior_user and (is_short or any(query.startswith(m) for m in followup_markers)):
        expanded = f"{prior_user} {expanded}"
    return expanded.strip()


def retrieve(
    query: str,
    top_k: int | None = None,
    history: list[dict[str, str]] | None = None,
    expanded: bool = False,
) -> dict[str, Any]:
    top_k = top_k or settings.top_k
    search_query = rewrite_query(query, history)
    if expanded:
        search_query = f"{search_query} 规定 标准 流程 要求 条件"
    embedder = get_embedder()
    store = get_vectorstore()
    query_vec = embedder.embed_query(search_query)
    candidates = store.query(query_vec, top_k=max(settings.candidate_k, top_k * 3))

    reranked: list[dict[str, Any]] = []
    for item in candidates:
        metadata = item.get("metadata") or {}
        text = item.get("document") or ""
        kw = keyword_overlap(search_query, f"{metadata.get('title', '')} {metadata.get('section', '')} {text}")
        sentence_kw = max(
            (keyword_overlap(search_query, sentence) for sentence in split_sentences(text)),
            default=0.0,
        )
        title_bonus = 0.03 if keyword_overlap(search_query, str(metadata.get("title", ""))) > 0 else 0.0
        combined = min(
            1.0,
            0.52 * float(item.get("score", 0)) + 0.22 * kw + 0.34 * sentence_kw + title_bonus,
        )
        reranked.append({**item, "combined": combined, "keyword": kw, "sentence_keyword": sentence_kw})
    reranked.sort(key=lambda x: x["combined"], reverse=True)
    selected = reranked[:top_k]

    citations: list[dict[str, Any]] = []
    for idx, item in enumerate(selected):
        metadata = item.get("metadata") or {}
        content = item.get("document") or ""
        citations.append(
            {
                "index": idx + 1,
                "chunk_id": item["id"],
                "doc_id": metadata.get("doc_id", ""),
                "doc_title": metadata.get("title", "未知文档"),
                "section": metadata.get("section", "正文"),
                "category": metadata.get("category", ""),
                "source": metadata.get("source", ""),
                "snippet": truncate(content, 240),
                "content": truncate(content, 900),
                "score": round(float(item.get("combined", item.get("score", 0))), 4),
            }
        )

    confidence = round(max((c["score"] for c in citations), default=0.0), 4)
    return {
        "query": query,
        "search_query": search_query,
        "citations": citations,
        "confidence": confidence,
        "low_confidence": confidence < settings.min_relevance,
        "candidate_count": len(candidates),
    }


def search_knowledge(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    return retrieve(query, top_k=top_k)["citations"]


def knowledge_stats() -> dict[str, Any]:
    docs = query_one("SELECT COUNT(*) AS docs, COALESCE(SUM(chunk_count), 0) AS chunks FROM documents")
    return {
        "documents": int((docs or {}).get("docs", 0)),
        "chunks": int((docs or {}).get("chunks", 0)),
        "vector_backend": get_vectorstore().backend,
        "vectors": get_vectorstore().count(),
        "embedder": get_embedder().name,
    }


def answer_sentences(text: str) -> list[str]:
    return split_sentences(text)
