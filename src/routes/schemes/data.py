from typing import Literal, Optional

from pydantic import BaseModel, Field


class ProcessRequest(BaseModel):
    file_id: Optional[str] = None
    chunk_size: int = Field(default=500, ge=50, le=10000)
    overlap_size: int = Field(default=50, ge=0, le=5000)
    chunking_strategy: Literal["recursive", "character", "token"] = "recursive"
    do_reset: int = Field(default=0, ge=0, le=1)
