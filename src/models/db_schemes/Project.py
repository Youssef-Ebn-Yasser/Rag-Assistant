from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field


class Project(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[ObjectId] = Field(None, alias="_id")
    tenant_id: str = Field(default="default", min_length=1)
    project_id: str = Field(..., min_length=1)
    name: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def get_indexes(cls):
        return [
            {
                "key": [("tenant_id", 1), ("project_id", 1)],
                "name": "tenant_project_id_index_1",
                "unique": True,
            }
        ]
