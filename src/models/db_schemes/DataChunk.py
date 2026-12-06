from typing import Optional

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field


class DataChunk(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[ObjectId] = Field(None, alias="_id")
    tenant_id: str = Field(default="default", min_length=1)
    chunk_text: str = Field(..., min_length=1)
    chunk_metadata: Optional[dict] = Field(default=None)
    chunk_order: Optional[int] = Field(default=None)
    chunk_project_id: ObjectId
    chunk_asset_id: Optional[ObjectId] = Field(default=None)

    @classmethod
    def get_indexes(cls):
        return [
            {
                "key": [("tenant_id", 1), ("chunk_project_id", 1)],
                "name": "tenant_chunk_project_id_index_1",
                "unique": False,
            },
            {
                "key": [("chunk_asset_id", 1)],
                "name": "chunk_asset_id_index_1",
                "unique": False,
            },
        ]
