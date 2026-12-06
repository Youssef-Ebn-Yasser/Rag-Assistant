import os
from typing import Any, Dict, List, Optional

from stores.loaders import ChunkingFactory, DocumentLoaderFactory, DocumentSegment

from .BaseController import BaseController
from .ProjectController import ProjectController


class ProcessController(BaseController):
    def __init__(self, project_id: str, tenant_id: str = "default"):
        super().__init__()
        self.project_id = project_id
        self.tenant_id = tenant_id
        self.project_path = ProjectController().get_project_path(
            project_id=project_id,
            tenant_id=tenant_id,
        )

    def get_file_extension(self, file_id: str) -> str:
        return os.path.splitext(file_id)[-1].lower()

    def get_file_path(self, file_id: str) -> str:
        return os.path.join(self.project_path, os.path.basename(file_id))

    def get_file_content(
        self,
        file_id: str,
        base_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[List[DocumentSegment]]:
        file_path = self.get_file_path(file_id=file_id)
        if not os.path.exists(file_path):
            return None
        return DocumentLoaderFactory.load(file_path=file_path, base_metadata=base_metadata)

    def process_file_content(
        self,
        file_content: List[DocumentSegment],
        file_id: str,
        chunk_size: int = 500,
        overlap_size: int = 50,
        chunking_strategy: str = "recursive",
    ) -> List[DocumentSegment]:
        return ChunkingFactory.split(
            segments=file_content,
            strategy=chunking_strategy,
            chunk_size=chunk_size,
            overlap_size=overlap_size,
        )
