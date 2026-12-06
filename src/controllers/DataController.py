import os
import re
from typing import Tuple

import aiofiles
from fastapi import UploadFile

from models import ResponseSignal
from models.enums.ProcessingEnum import ProcessingEnum

from .BaseController import BaseController
from .ProjectController import ProjectController


class DataController(BaseController):
    def __init__(self, app_settings=None):
        super().__init__(app_settings=app_settings)
        self.size_scale = 1048576  # bytes per MB

    def validate_uploaded_file(self, file: UploadFile) -> Tuple[bool, str]:
        content_type = (file.content_type or "").split(";")[0].strip().lower()
        file_ext = os.path.splitext(file.filename or "")[1].lower()

        allowed_extensions = {ext.value for ext in ProcessingEnum}
        allowed_types = {t.lower() for t in self.app_settings.FILE_ALLOWED_TYPES}

        if file_ext not in allowed_extensions:
            return False, ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value

        # Allow generic application/octet-stream from language-agnostic HTTP clients when extension is valid
        if content_type and content_type != "application/octet-stream" and content_type not in allowed_types:
            return False, ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value

        if file.size is not None and file.size > self.app_settings.FILE_MAX_SIZE * self.size_scale:
            return False, ResponseSignal.FILE_SIZE_EXCEEDED.value

        return True, ResponseSignal.FILE_VALIDATED_SUCCESS.value

    def generate_unique_filepath(self, orig_file_name: str, project_id: str, tenant_id: str = "default"):
        project_path = ProjectController().get_project_path(project_id=project_id, tenant_id=tenant_id)
        cleaned_file_name = self.get_clean_file_name(orig_file_name=orig_file_name or "document.txt")

        random_key = self.generate_random_string()
        file_id = f"{random_key}_{cleaned_file_name}"
        new_file_path = os.path.join(project_path, file_id)

        while os.path.exists(new_file_path):
            random_key = self.generate_random_string()
            file_id = f"{random_key}_{cleaned_file_name}"
            new_file_path = os.path.join(project_path, file_id)

        return new_file_path, file_id

    async def save_uploaded_file(self, file: UploadFile, file_path: str) -> Tuple[bool, int, str]:
        """Stream upload to disk while enforcing FILE_MAX_SIZE."""
        max_bytes = self.app_settings.FILE_MAX_SIZE * self.size_scale
        total_bytes = 0
        try:
            async with aiofiles.open(file_path, "wb") as f:
                while chunk := await file.read(self.app_settings.FILE_DEFAULT_CHUNK_SIZE):
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        await f.close()
                        if os.path.exists(file_path):
                            os.remove(file_path)
                        return False, total_bytes, ResponseSignal.FILE_SIZE_EXCEEDED.value
                    await f.write(chunk)
            return True, total_bytes, ResponseSignal.FILE_UPLOAD_SUCCESS.value
        except Exception:
            if os.path.exists(file_path):
                os.remove(file_path)
            return False, total_bytes, ResponseSignal.FILE_UPLOAD_FAILED.value

    def get_clean_file_name(self, orig_file_name: str) -> str:
        base_name = os.path.basename(orig_file_name.strip())
        cleaned = re.sub(r"[^\w.]", "_", base_name)
        cleaned = re.sub(r"_+", "_", cleaned).strip("_")
        return cleaned or "document.txt"
