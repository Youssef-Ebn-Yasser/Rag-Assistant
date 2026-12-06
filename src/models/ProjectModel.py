from datetime import datetime, timezone
from typing import Optional

from .BaseDataModel import BaseDataModel
from .db_schemes import Project
from .enums.DataBaseEnum import DataBaseEnum


class ProjectModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client=db_client)
        self.collection = self.db_client[DataBaseEnum.COLLECTION_PROJECT_NAME.value]

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        await instance.init_collection()
        return instance

    async def init_collection(self):
        await self._ensure_indexes(
            DataBaseEnum.COLLECTION_PROJECT_NAME.value,
            Project.get_indexes(),
        )

    async def create_project(self, project: Project):
        data = project.model_dump(by_alias=True, exclude_unset=True, exclude={"id"})
        data.setdefault("tenant_id", project.tenant_id)
        data.setdefault("created_at", project.created_at)
        data.setdefault("updated_at", project.updated_at)
        result = await self.collection.insert_one(data)
        project.id = result.inserted_id
        return project

    async def get_project(self, project_id: str, tenant_id: str = "default") -> Optional[Project]:
        record = await self.collection.find_one({
            "tenant_id": tenant_id,
            "project_id": project_id,
        })
        if record is None and tenant_id == "default":
            # Backward compatibility for legacy records created before tenant_id existed
            record = await self.collection.find_one({
                "project_id": project_id,
                "tenant_id": {"$exists": False},
            })
        return Project(**record) if record else None

    async def get_project_or_create_one(
        self,
        project_id: str,
        tenant_id: str = "default",
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Project:
        existing = await self.get_project(project_id=project_id, tenant_id=tenant_id)
        if existing is not None:
            return existing

        project = Project(
            tenant_id=tenant_id,
            project_id=project_id,
            name=name,
            description=description,
        )
        return await self.create_project(project=project)

    async def update_project(
        self,
        project_id: str,
        tenant_id: str = "default",
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Optional[Project]:
        updates = {"updated_at": datetime.now(timezone.utc)}
        if name is not None:
            updates["name"] = name
        if description is not None:
            updates["description"] = description

        result = await self.collection.update_one(
            {"tenant_id": tenant_id, "project_id": project_id},
            {"$set": updates},
        )
        if result.matched_count == 0:
            return None
        return await self.get_project(project_id=project_id, tenant_id=tenant_id)

    async def delete_project(self, project_id: str, tenant_id: str = "default") -> int:
        result = await self.collection.delete_one({
            "tenant_id": tenant_id,
            "project_id": project_id,
        })
        return result.deleted_count

    async def get_all_projects(self, tenant_id: str = "default", page: int = 1, page_size: int = 10):
        query = {"tenant_id": tenant_id}
        total_documents = await self.collection.count_documents(query)
        total_pages = max(1, (total_documents + page_size - 1) // page_size) if total_documents else 0

        cursor = self.collection.find(query).skip((page - 1) * page_size).limit(page_size)
        projects = [Project(**doc) async for doc in cursor]
        return projects, total_pages
