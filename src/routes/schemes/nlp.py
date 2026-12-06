from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class PushRequest(BaseModel):
    do_reset: int = Field(default=0, ge=0, le=1)


class SearchRequest(BaseModel):
    text: str = Field(..., min_length=1)
    limit: int = Field(default=5, ge=1, le=50)
    min_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    filters: Optional[Dict[str, Any]] = None


class AnswerRequest(SearchRequest):
    session_id: Optional[str] = Field(default=None, min_length=1, max_length=128)
    history_limit: Optional[int] = Field(default=None, ge=0, le=50)
    include_sources: bool = True
