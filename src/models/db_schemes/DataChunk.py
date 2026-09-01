from bson import ObjectId
from pydantic import BaseModel, Field
from typing import Optional

class DataChunk(BaseModel):
    id: Optional[ObjectId] = Field(None, alias="_id")
    chunk_text: str = Field(..., min_length=1)
    chunk_metadata: Optional[dict] = Field(default=None)
    chunk_order: Optional[int] = Field(default=None)
    chunk_project_id: ObjectId
    chunk_asset_id: Optional[ObjectId] = Field(default=None)

    class Config:
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}

    @classmethod
    def get_indexes(cls):
        return [
            {
                "key": [
                    ("chunk_project_id", 1)
                ],
                "name": "chunk_project_id_index_1",
                "unique": False
            },
            {
                "key": [
                    ("chunk_asset_id", 1)
                ],
                "name": "chunk_asset_id_index_1",
                "unique": False
            }
        ]