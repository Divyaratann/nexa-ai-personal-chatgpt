import ast
import csv
import io
import math
import operator
from pathlib import Path
import statistics
from typing import Any, Optional

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app import models
from app.services.llm_service import complete_llm_text


SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": math.factorial,
    "pow": pow,
}

SAFE_CONSTANTS = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in SAFE_CONSTANTS:
        return SAFE_CONSTANTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BIN_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return float(SAFE_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UNARY_OPS:
        return float(SAFE_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAFE_FUNCS:
        args = [_eval_ast_node(arg) for arg in node.args]
        return float(SAFE_FUNCS[node.func.id](*args))
    raise ValueError("Unsupported or unsafe mathematical expression")


def safe_calculate(expression: str) -> dict[str, Any]:
    normalized = expression.strip().replace("^", "**")
    tree = ast.parse(normalized, mode="eval")
    result = _eval_ast_node(tree)
    formatted = int(result) if result.is_integer() else round(result, 10)
    return {"expression": expression, "result": formatted}


def _load_tabular_rows(file_path: Optional[Path] = None, csv_text: Optional[str] = None) -> tuple[list[str], list[list[Any]]]:
    if csv_text:
        rows = list(csv.reader(io.StringIO(csv_text.strip())))
        if not rows:
            return [], []
        return rows[0], rows[1:]

    if not file_path or not file_path.exists():
        raise ValueError("Provide a valid CSV/Excel document or inline CSV data")

    ext = file_path.suffix.lower()
    if ext == ".csv":
        rows = list(csv.reader(io.StringIO(file_path.read_text(encoding="utf-8", errors="replace"))))
        return (rows[0], rows[1:]) if rows else ([], [])
    if ext in {".xlsx", ".xls"}:
        wb = load_workbook(filename=str(file_path), data_only=True, read_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        if not rows:
            return [], []
        headers = [str(c) if c is not None else f"Col{i+1}" for i, c in enumerate(rows[0])]
        return headers, rows[1:]
    raise ValueError("Data analyzer supports CSV and Excel (.xlsx) files")


def analyze_tabular_data(
    db: Session,
    user_id: str,
    document_id: Optional[str] = None,
    csv_text: Optional[str] = None,
) -> dict[str, Any]:
    doc_name = "Inline CSV"
    file_path: Optional[Path] = None
    if document_id:
        doc = (
            db.query(models.Document)
            .filter(models.Document.id == document_id, models.Document.user_id == user_id)
            .first()
        )
        if not doc:
            raise ValueError("Document not found")
        doc_name = doc.filename
        file_path = Path(doc.storage_path)

    headers, rows = _load_tabular_rows(file_path=file_path, csv_text=csv_text)
    if not headers:
        return {"source": doc_name, "row_count": 0, "columns": [], "sample_rows": []}

    col_stats: list[dict[str, Any]] = []
    for col_idx, col_name in enumerate(headers):
        values = [r[col_idx] if col_idx < len(r) else None for r in rows]
        non_empty = [v for v in values if v is not None and str(v).strip() != ""]
        numeric_vals: list[float] = []
        for v in non_empty:
            try:
                numeric_vals.append(float(str(v).replace(",", "")))
            except ValueError:
                pass

        stat_entry: dict[str, Any] = {
            "name": col_name,
            "non_null": len(non_empty),
            "null_count": len(values) - len(non_empty),
            "type": "numeric" if non_empty and len(numeric_vals) == len(non_empty) else "text",
        }
        if numeric_vals:
            stat_entry["min"] = round(min(numeric_vals), 4)
            stat_entry["max"] = round(max(numeric_vals), 4)
            stat_entry["mean"] = round(statistics.mean(numeric_vals), 4)
            stat_entry["median"] = round(statistics.median(numeric_vals), 4)
            stat_entry["sum"] = round(sum(numeric_vals), 4)
        else:
            freq: dict[str, int] = {}
            for v in non_empty:
                key = str(v)
                freq[key] = freq.get(key, 0) + 1
            top = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:3]
            stat_entry["unique_count"] = len(freq)
            stat_entry["top_values"] = [{"value": k, "count": c} for k, c in top]
        col_stats.append(stat_entry)

    sample = [
        {headers[i]: (r[i] if i < len(r) else None) for i in range(len(headers))}
        for r in rows[:5]
    ]
    return {
        "source": doc_name,
        "row_count": len(rows),
        "column_count": len(headers),
        "columns": col_stats,
        "sample_rows": sample,
    }


async def summarize_text(
    db: Session,
    text: str,
    style: str = "concise",
    model_id: str = "nexa-demo-pro",
    language: str = "en",
) -> str:
    if model_id.startswith("nexa"):
        sentences = [s.strip() for s in text.replace("\n", " ").split(".") if len(s.strip()) > 15]
        if not sentences:
            return text[:400]
        if style == "bullets":
            return "\n".join(f"- {s}." for s in sentences[:6])
        if style == "detailed":
            return ". ".join(sentences[:8]) + "."
        return ". ".join(sentences[:3]) + "."

    prompt = f"Summarize the following text in a {style} style in language '{language}':\n\n{text}"
    return await complete_llm_text(
        db=db,
        model_id=model_id,
        system_prompt="You are NEXA Summarizer. Produce crisp, faithful summaries without inventing facts.",
        prompt=prompt,
        language=language,
    )


async def translate_text(
    db: Session,
    text: str,
    target_language: str,
    source_language: str = "auto",
    model_id: str = "nexa-demo-pro",
) -> str:
    if model_id.startswith("nexa"):
        return (
            f"[NEXA Translation Preview → {target_language}]\n\n"
            f"{text}\n\n"
            "*(Connect an OpenAI, Gemini, Claude, or Ollama model in Admin Panel for neural machine translation across 50+ languages.)*"
        )
    prompt = f"Translate from {source_language} to {target_language}. Preserve formatting and tone:\n\n{text}"
    return await complete_llm_text(
        db=db,
        model_id=model_id,
        system_prompt="You are NEXA Translator. Return only the accurate translation.",
        prompt=prompt,
        language=target_language,
    )
