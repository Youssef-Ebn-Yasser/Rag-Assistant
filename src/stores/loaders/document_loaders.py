import csv
import io
import os
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional

from pypdf import PdfReader

from models.enums.ProcessingEnum import ProcessingEnum


@dataclass
class DocumentSegment:
    page_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class _TextHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip_depth = 0
        self._parts: List[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style", "noscript"):
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag.lower() in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"):
            self._parts.append("\n")

    def handle_data(self, data):
        if self._skip_depth == 0 and data:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [line.strip() for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


class DocumentLoaderFactory:
    """Modular document loader supporting PDF, TXT, Markdown, DOCX, HTML, and CSV."""

    @staticmethod
    def _read_text_with_fallback(file_path: str) -> str:
        for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    @classmethod
    def load(cls, file_path: str, base_metadata: Optional[Dict[str, Any]] = None) -> List[DocumentSegment]:
        if not os.path.exists(file_path):
            return []

        ext = os.path.splitext(file_path)[1].lower()
        meta_base = dict(base_metadata or {})
        meta_base.setdefault("source", os.path.basename(file_path))

        if ext in (ProcessingEnum.TXT.value, ProcessingEnum.MD.value):
            content = cls._read_text_with_fallback(file_path)
            return [DocumentSegment(page_content=content, metadata=meta_base)] if content.strip() else []

        if ext == ProcessingEnum.PDF.value:
            segments: List[DocumentSegment] = []
            reader = PdfReader(file_path)
            total_pages = len(reader.pages)
            for idx, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                if text.strip():
                    segments.append(
                        DocumentSegment(
                            page_content=text,
                            metadata={**meta_base, "page_number": idx + 1, "total_pages": total_pages},
                        )
                    )
            return segments

        if ext in (ProcessingEnum.HTML.value, ProcessingEnum.HTM.value):
            raw_html = cls._read_text_with_fallback(file_path)
            parser = _TextHTMLParser()
            parser.feed(raw_html)
            text = parser.get_text()
            return [DocumentSegment(page_content=text, metadata=meta_base)] if text.strip() else []

        if ext == ProcessingEnum.CSV.value:
            raw_csv = cls._read_text_with_fallback(file_path)
            reader = csv.reader(io.StringIO(raw_csv))
            rows = list(reader)
            if not rows:
                return []
            headers = rows[0]
            lines = []
            for row in rows[1:] if len(rows) > 1 else rows:
                if len(rows) > 1 and len(headers) == len(row):
                    lines.append(", ".join(f"{h}: {v}" for h, v in zip(headers, row)))
                else:
                    lines.append(", ".join(row))
            text = "\n".join(lines)
            return [DocumentSegment(page_content=text, metadata=meta_base)] if text.strip() else []

        if ext == ProcessingEnum.DOCX.value:
            text = cls._load_docx(file_path)
            return [DocumentSegment(page_content=text, metadata=meta_base)] if text.strip() else []

        return []

    @staticmethod
    def _load_docx(file_path: str) -> str:
        try:
            import docx  # type: ignore

            document = docx.Document(file_path)
            paragraphs = [p.text for p in document.paragraphs if p.text and p.text.strip()]
            return "\n".join(paragraphs)
        except ImportError:
            # Zero-dependency fallback reading OOXML word/document.xml
            with zipfile.ZipFile(file_path) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paragraphs = []
            for elem in root.iter():
                if elem.tag.endswith("}p"):
                    texts = [t.text for t in elem.iter() if t.tag.endswith("}t") and t.text]
                    if texts:
                        paragraphs.append("".join(texts))
            return "\n".join(paragraphs)
