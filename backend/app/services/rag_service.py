import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Any, Optional

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app import models


SUPPORTED_DOC_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".xls", ".json", ".py", ".ts", ".js"}
EMBED_DIMS = 128


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\u0900-\u097f]+", text.lower())


def compute_hybrid_embedding(text: str, dims: int = EMBED_DIMS) -> list[float]:
    """Deterministic L2-normalized semantic n-gram projection vector for fast offline/online RAG."""
    vec = [0.0] * dims
    tokens = _tokenize(text)
    if not tokens:
        return vec

    features: list[tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        features.append((f"w:{tok}", 1.0))
        if i + 1 < len(tokens):
            features.append((f"b:{tok}_{tokens[i+1]}", 1.25))
        if len(tok) >= 4:
            for j in range(len(tok) - 2):
                features.append((f"c:{tok[j:j+3]}", 0.35))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dims
        sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _extract_pdf_sections(file_path: Path) -> list[tuple[str, str]]:
    reader = PdfReader(str(file_path))
    sections: list[tuple[str, str]] = []
    for i, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            sections.append((f"Page {i}", txt))
    return sections or [("Page 1", "(No extractable text found in PDF)")]


def _extract_docx_sections(file_path: Path) -> list[tuple[str, str]]:
    doc = DocxDocument(str(file_path))
    sections: list[tuple[str, str]] = []
    buf: list[str] = []
    sec_idx = 1
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            buf.append(t)
            if len("\n".join(buf)) >= 1000:
                sections.append((f"Section {sec_idx}", "\n".join(buf)))
                buf = []
                sec_idx += 1
    for t_idx, table in enumerate(doc.tables, start=1):
        rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
        if rows:
            buf.append(f"[Table {t_idx}]\n" + "\n".join(rows))
    if buf:
        sections.append((f"Section {sec_idx}", "\n".join(buf)))
    return sections or [("Section 1", "(Empty DOCX document)")]


def _extract_csv_sections(file_path: Path) -> list[tuple[str, str]]:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    reader = list(csv.reader(io.StringIO(raw)))
    if not reader:
        return [("CSV", "(Empty CSV)")]
    headers = reader[0]
    sections: list[tuple[str, str]] = []
    batch_size = 25
    for start in range(1, max(2, len(reader)), batch_size):
        batch = reader[start : start + batch_size]
        lines = [f"Columns: {', '.join(headers)}"]
        for r_idx, row in enumerate(batch, start=start):
            lines.append(f"Row {r_idx}: " + " | ".join(f"{headers[i] if i < len(headers) else f'col_{i}'}={val}" for i, val in enumerate(row)))
        end_row = start + len(batch) - 1
        sections.append((f"Rows {start}-{end_row}", "\n".join(lines)))
    return sections


def _extract_excel_sections(file_path: Path) -> list[tuple[str, str]]:
    wb = load_workbook(filename=str(file_path), data_only=True, read_only=True)
    sections: list[tuple[str, str]] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [str(c) if c is not None else f"Col{idx+1}" for idx, c in enumerate(rows[0])]
        batch_size = 25
        for start in range(1, max(2, len(rows)), batch_size):
            batch = rows[start : start + batch_size]
            lines = [f"Sheet: {sheet_name} | Columns: {', '.join(headers)}"]
            for r_idx, row in enumerate(batch, start=start):
                vals = [f"{headers[i] if i < len(headers) else f'Col{i+1}'}={'' if v is None else v}" for i, v in enumerate(row)]
                lines.append(f"Row {r_idx}: " + " | ".join(vals))
            sections.append((f"Sheet {sheet_name} (Rows {start}-{start + len(batch) - 1})", "\n".join(lines)))
    wb.close()
    return sections or [("Sheet1", "(Empty Excel workbook)")]


def _extract_text_sections(file_path: Path) -> list[tuple[str, str]]:
    text = file_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return [("Line 1", "(Empty file)")]
    lines = text.splitlines()
    sections: list[tuple[str, str]] = []
    step = 40
    for i in range(0, len(lines), step):
        part = "\n".join(lines[i : i + step]).strip()
        if part:
            sections.append((f"Lines {i+1}-{min(i+step, len(lines))}", part))
    return sections


def extract_sections(file_path: Path, ext: str) -> list[tuple[str, str]]:
    ext = ext.lower()
    if ext == ".pdf":
        return _extract_pdf_sections(file_path)
    if ext == ".docx":
        return _extract_docx_sections(file_path)
    if ext == ".csv":
        return _extract_csv_sections(file_path)
    if ext in {".xlsx", ".xls"}:
        return _extract_excel_sections(file_path)
    return _extract_text_sections(file_path)


def chunk_sections(sections: list[tuple[str, str]], chunk_size: int = 900, overlap: int = 150) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    for label, text in sections:
        clean = text.strip()
        if not clean:
            continue
        if len(clean) <= chunk_size:
            chunks.append((label, clean))
            continue
        start = 0
        while start < len(clean):
            end = min(len(clean), start + chunk_size)
            chunks.append((label, clean[start:end]))
            if end >= len(clean):
                break
            start = max(start + 1, end - overlap)
    return chunks


def ingest_document(
    db: Session,
    user_id: str,
    filename: str,
    file_type: str,
    file_size: int,
    storage_path: Path,
    conversation_id: Optional[str] = None,
) -> models.Document:
    sections = extract_sections(storage_path, file_type)
    chunks = chunk_sections(sections)
    preview = "\n\n".join(f"[{lbl}] {txt[:300]}" for lbl, txt in sections[:3])[:1500]

    doc = models.Document(
        user_id=user_id,
        conversation_id=conversation_id,
        filename=filename,
        file_type=file_type.lstrip("."),
        file_size=file_size,
        storage_path=str(storage_path),
        chunk_count=len(chunks),
        page_count=len(sections),
        preview_text=preview,
        metadata_json=json.dumps({"sections": len(sections)}),
    )
    db.add(doc)
    db.flush()

    for idx, (label, content) in enumerate(chunks):
        emb = compute_hybrid_embedding(content)
        db.add(
            models.DocumentChunk(
                document_id=doc.id,
                user_id=user_id,
                chunk_index=idx,
                page_or_section=label,
                content=content,
                embedding_json=json.dumps(emb),
            )
        )

    db.commit()
    db.refresh(doc)
    return doc


def query_rag(
    db: Session,
    user_id: str,
    query: str,
    document_ids: Optional[list[str]] = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    q_vec = compute_hybrid_embedding(query)
    q_tokens = set(_tokenize(query))

    chunk_q = (
        db.query(models.DocumentChunk, models.Document)
        .join(models.Document, models.DocumentChunk.document_id == models.Document.id)
        .filter(models.Document.user_id == user_id)
    )
    if document_ids:
        chunk_q = chunk_q.filter(models.Document.id.in_(document_ids))

    rows = chunk_q.all()
    if not rows:
        return []

    scored: list[dict[str, Any]] = []
    for chunk, doc in rows:
        try:
            c_vec = json.loads(chunk.embedding_json)
        except Exception:
            c_vec = []
        vec_score = max(0.0, cosine_similarity(q_vec, c_vec))
        c_tokens = set(_tokenize(chunk.content))
        lexical_score = (len(q_tokens & c_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
        phrase_bonus = 0.25 if query.lower().strip() in chunk.content.lower() else 0.0
        total_score = 0.55 * vec_score + 0.45 * lexical_score + phrase_bonus

        scored.append(
            {
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "filename": doc.filename,
                "file_type": doc.file_type,
                "page_or_section": chunk.page_or_section,
                "content": chunk.content,
                "score": round(total_score, 4),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    if document_ids and scored and scored[0]["score"] == 0:
        return scored[:top_k]
    return [item for item in scored[:top_k] if item["score"] > 0.05 or bool(document_ids)]
