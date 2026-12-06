from helpers.config import get_settings


class BaseDataModel:
    _initialized_collections = set()

    def __init__(self, db_client: object):
        self.db_client = db_client
        self.app_settings = get_settings()

    async def _ensure_indexes(self, collection_name: str, indexes: list):
        db_key = (id(self.db_client), collection_name)
        if db_key in BaseDataModel._initialized_collections:
            return
        collection = self.db_client[collection_name]
        for index in indexes:
            try:
                await collection.create_index(
                    index["key"],
                    name=index["name"],
                    unique=index["unique"],
                )
            except Exception:
                # Ignore index conflicts with pre-existing collections
                pass
        BaseDataModel._initialized_collections.add(db_key)
