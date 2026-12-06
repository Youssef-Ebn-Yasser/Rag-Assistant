from typing import Optional

from bson import ObjectId

from .BaseDataModel import BaseDataModel
from .db_schemes import Asset
from .enums.DataBaseEnum import DataBaseEnum


class AssetModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client=db_client)
        self.collection = self.db_client[DataBaseEnum.COLLECTION_ASSET_NAME.value]

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        await instance.init_collection()
        return instance

    async def init_collection(self):
        await self._ensure_indexes(
            DataBaseEnum.COLLECTION_ASSET_NAME.value,
            Asset.get_indexes(),
        )

    async def create_asset(self, asset: Asset) -> Asset:
        data = asset.model_dump(by_alias=True, exclude_unset=True, exclude={"id"})
        data.setdefault("tenant_id", asset.tenant_id)
        data.setdefault("asset_pushed_at", asset.asset_pushed_at)
        result = await self.collection.insert_one(data)
        asset.id = result.inserted_id
        return asset

    async def get_all_project_assets(
        self,
        asset_project_id,
        asset_type: Optional[str] = None,
        tenant_id: str = "default",
    ):
        proj_oid = ObjectId(asset_project_id) if isinstance(asset_project_id, str) else asset_project_id
        query = {
            "asset_project_id": proj_oid,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        }
        if asset_type:
            query["asset_type"] = asset_type

        records = await self.collection.find(query).to_list(length=None)
        return [Asset(**record) for record in records]

    async def get_asset_record(
        self,
        asset_project_id,
        asset_identifier: str,
        tenant_id: str = "default",
    ) -> Optional[Asset]:
        """Look up an asset by MongoDB ObjectId string OR by asset_name."""
        proj_oid = ObjectId(asset_project_id) if isinstance(asset_project_id, str) else asset_project_id
        base_filter = {
            "asset_project_id": proj_oid,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        }

        if ObjectId.is_valid(asset_identifier):
            record = await self.collection.find_one({
                **base_filter,
                "_id": ObjectId(asset_identifier),
            })
            if record:
                return Asset(**record)

        record = await self.collection.find_one({
            **base_filter,
            "asset_name": asset_identifier,
        })
        return Asset(**record) if record else None

    async def delete_asset(self, asset_id: ObjectId, asset_project_id: ObjectId, tenant_id: str = "default") -> int:
        result = await self.collection.delete_one({
            "_id": asset_id,
            "asset_project_id": asset_project_id,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        })
        return result.deleted_count

    async def delete_assets_by_project_id(self, asset_project_id: ObjectId, tenant_id: str = "default") -> int:
        result = await self.collection.delete_many({
            "asset_project_id": asset_project_id,
            "$or": [{"tenant_id": tenant_id}, {"tenant_id": {"$exists": False}}],
        })
        return result.deleted_count
