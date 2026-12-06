from typing import Any, Dict, Optional

from pydantic import BaseModel


class RetrievedDocument(BaseModel):
    text: str
    score: float
    metadata: Optional[Dict[str, Any]] = None
    chunk_id: Optional[str] = None
    document_id: Optional[str] = None
    filename: Optional[str] = None
    page_number: Optional[int] = None
