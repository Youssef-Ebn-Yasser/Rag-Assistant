from enum import Enum


class ResponseSignal(Enum):
    # File & processing signals
    FILE_VALIDATED_SUCCESS = "file_validate_successfully"
    FILE_TYPE_NOT_SUPPORTED = "file_type_not_supported"
    FILE_SIZE_EXCEEDED = "file_size_exceeded"
    FILE_UPLOAD_SUCCESS = "file_upload_success"
    FILE_UPLOAD_FAILED = "file_upload_failed"
    FILE_ID_ERROR = "file_not_found"
    FILE_DELETED_SUCCESS = "file_deleted_success"
    NO_FILES_ERROR = "no_files_found_in_project"
    PROCESSING_SUCCESS = "processing_success"
    PROCESSING_FAILED = "processing_failed"

    # Project signals
    PROJECT_CREATED_SUCCESS = "project_created_success"
    PROJECT_UPDATED_SUCCESS = "project_updated_success"
    PROJECT_DELETED_SUCCESS = "project_deleted_success"
    PROJECT_NOT_FOUND_ERROR = "project_not_found"
    PROJECT_ALREADY_EXISTS_ERROR = "project_already_exists"

    # Vector DB & RAG signals
    INSERT_INTO_VECTORDB_ERROR = "insert_into_vectordb_error"
    INSERT_INTO_VECTORDB_SUCCESS = "insert_into_vectordb_success"
    VECTORDB_COLLECTION_RETRIEVED = "vectordb_collection_retrieved"
    VECTORDB_COLLECTION_DELETED = "vectordb_collection_deleted"
    VECTORDB_SEARCH_ERROR = "vectordb_search_error"
    VECTORDB_SEARCH_SUCCESS = "vectordb_search_success"
    RAG_ANSWER_ERROR = "rag_answer_error"
    RAG_ANSWER_SUCCESS = "rag_answer_success"
