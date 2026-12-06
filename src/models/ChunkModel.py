from bson.objectid import ObjectId
from pymongo import InsertOne

from .BaseDataModel import BaseDataModel
from .db_schemes import DataChunk
from .enums.DataBaseEnum import DataBaseEnum


class ChunkModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client=db_client)
        self.collection = self.db_client[DataBaseEnum.COLLECTION_CHUNK_NAME.value]

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        await instance.init_collection()
        return instance

    async def init_collection(self):
        await self._ensure_indexes(
            DataBaseEnum.COLLECTION_CHUNK_NAME.value,
            DataChunk.get_indexes(),
        )

    async def create_chunk(self, chunk: DataChunk):
        data = chunk.model_dump(by_alias=True, exclude_unset=True, exclude={"id"})
        data.setdefault("tenant_id", chunk.tenant_id)
        result = await self.collection.insert_one(data)
        chunk.id = result.inserted_id
        return chunk

    async def get_chunk(self, chunk_id: str):
        if not ObjectId.is_valid(chunk_id):
            return None
        result = await self.collection.find_one({"_id": ObjectId(chunk_id)})
        return DataChunk(**result) if result else None

    async def insert_many_chunks(self, chunks: list, batch_size: int = 100):
        if not chunks:
            return 0
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            operations = [
                InsertOne({
                    **chunk.model_dump(by_alias=True, exclude_unset=True, exclude={"id"}),
                    "tenant_id": chunk.tenant_id,
                })
                for chunk in batch
            ]
            await self.collection.bulk_write(operations)
        return len(chunks)

    async def delete_chunks_by_project_id(self, project_id: ObjectId, tenant_id: str = "default"):
        result = await self.collection.delete_many({
            "chunk_project_id": project_id,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        })
        return result.deleted_count

    async def delete_chunks_by_asset_id(self, asset_id: ObjectId, project_id: ObjectId, tenant_id: str = "default"):
        result = await self.collection.delete_many({
            "chunk_asset_id": asset_id,
            "chunk_project_id": project_id,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        })
        return result.deleted_count

    async def count_project_chunks(self, project_id: ObjectId, tenant_id: str = "default") -> int:
        proj_oid = ObjectId(project_id) if isinstance(project_id, str) else project_id
        return await self.collection.count_documents({
            "chunk_project_id": proj_oid,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        })

    async def get_project_chunks(
        self,
        project_id: ObjectId,
        page_no: int = 1,
        page_size: int = 50,
        tenant_id: str = "default",
    ):
        proj_oid = ObjectId(project_id) if isinstance(project_id, str) else project_id
        records = (
            await self.collection.find({
                "chunk_project_id": proj_oid,
                "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
            })
            .skip((page_no - 1) * page_size)
            .limit(page_size)
            .to_list(length=None)
        )
        return [DataChunk(**record) for record in records]

    async def get_poject_chunks(self, project_id: ObjectId, page_no: int = 1, page_size: int = 50):
        return await self.get_project_chunks(project_id=project_id, page_no=page_no, page_size=page_size)
