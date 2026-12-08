from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models import KnowledgeChunk

try:
    import pymupdf
except Exception:  # pragma: no cover
    pymupdf = None

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover
    PdfReader = None

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except Exception:  # pragma: no cover
    RecursiveCharacterTextSplitter = None


AUTO_TAG_KEYWORDS: list[tuple[str, str]] = [
    ("micro-oled", "Micro-OLED"),
    ("si-oled", "Si-OLED"),
    ("birdbath", "Birdbath"),
    ("201", "201英寸巨幕"),
    ("210", "210英寸规格"),
    ("120hz", "120Hz高刷"),
    ("900", "900 nits"),
    ("100000:1", "100000:1对比度"),
    ("dci-p3", "98% DCI-P3"),
    ("47°", "47° FOV"),
    ("63.5mm", "瞳距63.5mm"),
    ("14*8", "Eyebox 14×8mm"),
    ("14×8", "Eyebox 14×8mm"),
    ("62g", "62g轻量化"),
    ("67g", "67g调焦版"),
    ("0-600", "0-600°近视调节"),
    ("type-c", "Type-C"),
    ("displayport", "DisplayPort V1.4"),
    ("dp", "DP Alt Mode"),
    ("hdmi", "HDMI转接"),
    ("osd", "灵动岛OSD"),
    ("3d", "2D/3D切换"),
    ("aca 5251", "ACA 5251"),
    ("aca5251", "ACA 5251"),
    ("aca5231", "ACA 5231"),
    ("aca3274", "ACA 3274"),
    ("lpcm", "LPCM音频"),
    ("5v/0.5a", "5V/0.5A供电"),
    ("iphone", "iPhone适配"),
    ("macbook", "MacBook适配"),
    ("steam deck", "Steam Deck"),
    ("switch", "Switch适配"),
    ("保修", "一年质保"),
    ("退货", "退换货SOP"),
    ("黑屏", "黑屏排查"),
    ("办公", "移动办公"),
    ("差旅", "商务差旅"),
    ("电竞", "硬核电竞"),
]


@dataclass(frozen=True)
class ParsedDocumentReport:
    doc_name: str
    source_type: str
    page_count: int
    chunks: list[KnowledgeChunk]

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_name": self.doc_name,
            "source_type": self.source_type,
            "page_count": self.page_count,
            "chunk_count": len(self.chunks),
        }


class DocumentIngestionService:
    """Parses PDF / TXT / MD product manuals into page-attributed semantic chunks for FAISS RAG."""

    def __init__(self, chunk_size: int = 380, chunk_overlap: int = 60) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def ingest_file(self, file_path: Path, default_category: str = "spec") -> ParsedDocumentReport:
        suffix = file_path.suffix.lower()
        doc_name = file_path.name
        if suffix == ".pdf":
            pages = self._extract_pdf_pages(file_path)
            source_type = "pdf"
        elif suffix in {".txt", ".md"}:
            raw = file_path.read_text(encoding="utf-8", errors="ignore")
            pages = [(1, raw)]
            source_type = "document"
        else:
            raise ValueError(f"Unsupported document format: {suffix}. Only .pdf, .txt, .md are supported.")

        chunks: list[KnowledgeChunk] = []
        doc_hash = hashlib.md5(doc_name.encode("utf-8")).hexdigest()[:8]

        for page_num, raw_text in pages:
            cleaned = self._clean_text(raw_text)
            if len(cleaned) < 12:
                continue
            page_heading = self._extract_heading(cleaned, doc_name, page_num)
            pieces = self._split_text(cleaned)
            for idx, piece in enumerate(pieces, start=1):
                if len(piece.strip()) < 12:
                    continue
                category = self._infer_category(piece, default_category)
                tags = self._extract_tags(piece, source_type, page_num)
                chunk_title = (
                    f"{page_heading} (P.{page_num})"
                    if len(pieces) == 1
                    else f"{page_heading} (P.{page_num}-{idx})"
                )
                chunks.append(
                    KnowledgeChunk(
                        id=f"pdf-{doc_hash}-p{page_num}-c{idx}",
                        title=chunk_title[:100],
                        category=category,
                        body=piece.strip(),
                        source=f"{doc_name}#page={page_num}",
                        tags=tags,
                        source_type=source_type,
                        doc_name=doc_name,
                        page_num=page_num,
                    )
                )

        return ParsedDocumentReport(
            doc_name=doc_name,
            source_type=source_type,
            page_count=len(pages),
            chunks=chunks,
        )

    def _extract_pdf_pages(self, file_path: Path) -> list[tuple[int, str]]:
        # Prefer PyMuPDF for accurate CJK Chinese & table text extraction
        if pymupdf is not None:
            pages: list[tuple[int, str]] = []
            with pymupdf.open(file_path) as doc:
                for idx, page in enumerate(doc, start=1):
                    text = page.get_text("text") or ""
                    pages.append((idx, text))
            if any(text.strip() for _, text in pages):
                return pages

        if PdfReader is not None:
            reader = PdfReader(str(file_path))
            return [
                (idx, (page.extract_text() or ""))
                for idx, page in enumerate(reader.pages, start=1)
            ]

        raise RuntimeError("No PDF parser available (install pymupdf or pypdf).")

    def _split_text(self, text: str) -> list[str]:
        if RecursiveCharacterTextSplitter is not None:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                separators=["\n\n", "\n", "。", "；", "！", "？", ".", " ", ""],
            )
            return splitter.split_text(text)
        return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]

    @staticmethod
    def _clean_text(text: str) -> str:
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
        kept = [
            line
            for line in lines
            if line
            and not re.fullmatch(r"[-–—\s]*\d+[-–—\s]*", line)
            and not re.fullmatch(r"第\s*\d+\s*/\s*\d+\s*页", line)
            and "官方技术规格源文档" not in line
        ]
        return "\n".join(kept)

    @staticmethod
    def _extract_heading(cleaned: str, doc_name: str, page_num: int) -> str:
        lines = [ln.strip() for ln in cleaned.split("\n") if ln.strip()]
        for candidate in lines[:3]:
            if "AOC GLASSES ·" in candidate and len(lines) > 1:
                continue
            cand = re.sub(r"^[#*\d\.\、\s]+", "", candidate).strip()
            if 4 <= len(cand) <= 36:
                return cand
        stem = Path(doc_name).stem
        return f"{stem} 第{page_num}页"

    @staticmethod
    def _infer_category(text: str, default_category: str) -> str:
        lower = text.lower()
        if any(w in lower for w in ("退货", "退款", "保修", "质保", "破损", "缺件", "warranty", "return")):
            return "after_sales"
        if any(w in lower for w in ("物流", "快递", "发货", "包装清单", "配件清单", "定制颜色")):
            return "order_logistics"
        if any(w in lower for w in ("黑屏", "无画面", "排查", "故障", "osd", "灵动岛", "长按", "按键")):
            return "troubleshooting"
        if any(w in lower for w in ("type-c", "displayport", "dp", "hdmi", "转接器", "投屏盒子", "iphone", "switch", "steam deck")):
            return "connection"
        if any(w in lower for w in ("micro-oled", "si-oled", "birdbath", "900 nits", "900nits", "120hz", "47°", "63.5mm", "eyebox", "0-600", "62g", "67g", "lpcm", "5v/0.5a")):
            return "spec"
        if any(w in lower for w in ("办公", "会议", "学习", "差旅", "飞机", "游戏", "电竞", "观影", "imax", "居家")):
            return "scenario"
        return default_category

    @staticmethod
    def _extract_tags(text: str, source_type: str, page_num: int) -> list[str]:
        lower = text.lower()
        tags: list[str] = ["PDF手册" if source_type == "pdf" else "文档入库", f"P.{page_num}"]
        for needle, tag in AUTO_TAG_KEYWORDS:
            if needle in lower and tag not in tags:
                tags.append(tag)
            if len(tags) >= 7:
                break
        return tags
