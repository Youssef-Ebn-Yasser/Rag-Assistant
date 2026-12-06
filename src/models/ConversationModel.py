from datetime import datetime, timezone
from typing import Dict, List, Optional

from bson import ObjectId

from .BaseDataModel import BaseDataModel
from .db_schemes import Conversation
from .enums.DataBaseEnum import DataBaseEnum


class ConversationModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client=db_client)
        self.collection = self.db_client[DataBaseEnum.COLLECTION_CONVERSATION_NAME.value]

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        await instance.init_collection()
        return instance

    async def init_collection(self):
        await self._ensure_indexes(
            DataBaseEnum.COLLECTION_CONVERSATION_NAME.value,
            Conversation.get_indexes(),
        )

    async def get_conversation(
        self,
        project_id: ObjectId,
        session_id: str,
        tenant_id: str = "default",
    ) -> Optional[Conversation]:
        record = await self.collection.find_one({
            "tenant_id": tenant_id,
            "project_id": project_id,
            "session_id": session_id,
        })
        return Conversation(**record) if record else None

    async def get_or_create_conversation(
        self,
        project_id: ObjectId,
        session_id: str,
        tenant_id: str = "default",
    ) -> Conversation:
        existing = await self.get_conversation(
            project_id=project_id,
            session_id=session_id,
            tenant_id=tenant_id,
        )
        if existing:
            return existing

        convo = Conversation(
            tenant_id=tenant_id,
            project_id=project_id,
            session_id=session_id,
        )
        data = convo.model_dump(by_alias=True, exclude_unset=True, exclude={"id"})
        data.setdefault("tenant_id", tenant_id)
        data.setdefault("messages", [])
        data.setdefault("created_at", convo.created_at)
        data.setdefault("updated_at", convo.updated_at)
        result = await self.collection.insert_one(data)
        convo.id = result.inserted_id
        return convo

    async def append_turn(
        self,
        project_id: ObjectId,
        session_id: str,
        user_message: str,
        assistant_message: str,
        tenant_id: str = "default",
    ) -> None:
        now = datetime.now(timezone.utc)
        new_entries: List[Dict] = [
            {"role": "user", "content": user_message, "timestamp": now},
            {"role": "assistant", "content": assistant_message, "timestamp": now},
        ]
        await self.collection.update_one(
            {"tenant_id": tenant_id, "project_id": project_id, "session_id": session_id},
            {
                "$push": {"messages": {"$each": new_entries}},
                "$set": {"updated_at": now},
                "$setOnInsert": {
                    "tenant_id": tenant_id,
                    "project_id": project_id,
                    "session_id": session_id,
                    "created_at": now,
                },
            },
            upsert=True,
        )

    async def delete_project_conversations(self, project_id: ObjectId, tenant_id: str = "default") -> int:
        result = await self.collection.delete_many({
            "tenant_id": tenant_id,
            "project_id": project_id,
        })
        return result.deleted_count
