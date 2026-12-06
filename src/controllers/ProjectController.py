import os
import shutil

from helpers.security import validate_identifier

from .BaseController import BaseController


class ProjectController(BaseController):
    def __init__(self):
        super().__init__()

    def get_project_path(self, project_id: str, tenant_id: str = "default", create: bool = True) -> str:
        safe_project = validate_identifier(project_id, "project_id")
        safe_tenant = validate_identifier(tenant_id, "tenant_id")

        if safe_tenant == "default":
            project_dir = os.path.join(self.files_dir, safe_project)
        else:
            project_dir = os.path.join(self.files_dir, safe_tenant, safe_project)

        resolved_base = os.path.realpath(self.files_dir)
        resolved_dir = os.path.realpath(project_dir)
        if not resolved_dir.startswith(resolved_base):
            raise ValueError("Resolved project path escapes base files directory")

        if create and not os.path.exists(project_dir):
            os.makedirs(project_dir, exist_ok=True)

        return project_dir

    def delete_project_files(self, project_id: str, tenant_id: str = "default") -> None:
        project_dir = self.get_project_path(project_id=project_id, tenant_id=tenant_id, create=False)
        if os.path.exists(project_dir):
            shutil.rmtree(project_dir, ignore_errors=True)
