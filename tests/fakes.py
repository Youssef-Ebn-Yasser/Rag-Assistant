import hashlib
from copy import deepcopy
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional

from bson import ObjectId

from stores.llms.LLMEnums import OpenAIEnums
from stores.llms.LLMInterface import LLMInterface


def _match_query(doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_match_query(doc, branch) for branch in expected):
                return False
            continue
        actual = doc.get(key)
        if isinstance(expected, dict):
            if "$exists" in expected:
                exists = key in doc
                if exists != expected["$exists"]:
                    return False
                continue
        if actual != expected:
            return False
    return True


class FakeCursor:
    def __init__(self, docs: List[Dict[str, Any]]):
        self._docs = docs
        self._skip = 0
        self._limit: Optional[int] = None

    def skip(self, count: int):
        self._skip = count
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    async def to_list(self, length=None):
        sliced = self._docs[self._skip :]
        if self._limit is not None:
            sliced = sliced[: self._limit]
        elif length is not None:
            sliced = sliced[:length]
        return [deepcopy(d) for d in sliced]

    def __aiter__(self):
        self._iter_items = iter(
            self._docs[self._skip : (self._skip + self._limit) if self._limit is not None else None]
        )
        return self

    async def __anext__(self):
        try:
            return deepcopy(next(self._iter_items))
        except StopIteration:
            raise StopAsyncIteration


class FakeCollection:
    def __init__(self):
        self.docs: List[Dict[str, Any]] = []
        self.indexes: List[str] = []

    async def create_index(self, keys, name=None, unique=False):
        if name and name not in self.indexes:
            self.indexes.append(name)

    async def find_one(self, query: Dict[str, Any]):
        for doc in self.docs:
            if _match_query(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query: Optional[Dict[str, Any]] = None):
        query = query or {}
        matched = [deepcopy(doc) for doc in self.docs if _match_query(doc, query)]
        return FakeCursor(matched)

    async def count_documents(self, query: Dict[str, Any]) -> int:
        return sum(1 for doc in self.docs if _match_query(doc, query))

    async def insert_one(self, doc: Dict[str, Any]):
        record = deepcopy(doc)
        record.setdefault("_id", ObjectId())
        self.docs.append(record)
        return SimpleNamespace(inserted_id=record["_id"])

    async def bulk_write(self, operations):
        for op in operations:
            doc = deepcopy(getattr(op, "_doc", op))
            doc.setdefault("_id", ObjectId())
            self.docs.append(doc)
        return SimpleNamespace(inserted_count=len(operations))

    async def update_one(self, query: Dict[str, Any], update: Dict[str, Any], upsert: bool = False):
        target = None
        for doc in self.docs:
            if _match_query(doc, query):
                target = doc
                break

        if target is None:
            if not upsert:
                return SimpleNamespace(matched_count=0, modified_count=0)
            target = deepcopy(update.get("$setOnInsert", {}))
            target.setdefault("_id", ObjectId())
            for k, v in query.items():
                if not k.startswith("$"):
                    target.setdefault(k, v)
            self.docs.append(target)

        if "$set" in update:
            for k, v in update["$set"].items():
                target[k] = deepcopy(v)

        if "$push" in update:
            for k, push_val in update["$push"].items():
                arr = target.setdefault(k, [])
                if isinstance(push_val, dict) and "$each" in push_val:
                    arr.extend(deepcopy(push_val["$each"]))
                else:
                    arr.append(deepcopy(push_val))

        return SimpleNamespace(matched_count=1, modified_count=1)

    async def delete_one(self, query: Dict[str, Any]):
        for idx, doc in enumerate(self.docs):
            if _match_query(doc, query):
                self.docs.pop(idx)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def delete_many(self, query: Dict[str, Any]):
        before = len(self.docs)
        self.docs = [doc for doc in self.docs if not _match_query(doc, query)]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class FakeDatabase:
    def __init__(self):
        self._collections: Dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection()
        return self._collections[name]

    async def list_collection_names(self) -> List[str]:
        return list(self._collections.keys())


class FakeMongoClient:
    def __init__(self):
        self._dbs: Dict[str, FakeDatabase] = {}
        self.admin = self

    def __getitem__(self, name: str) -> FakeDatabase:
        if name not in self._dbs:
            self._dbs[name] = FakeDatabase()
        return self._dbs[name]

    async def command(self, cmd: str):
        return {"ok": 1.0}

    def close(self):
        pass


class FakeLLMClient(LLMInterface):
    """Deterministic local fake LLM & embedding client for isolated testing."""

    def __init__(self, embedding_size: int = 8, fail_generation: bool = False, fail_embedding: bool = False):
        self.generation_model_id = "fake-chat-model"
        self.embedding_model_id = "fake-embed-model"
        self.embedding_size = embedding_size
        self.fail_generation = fail_generation
        self.fail_embedding = fail_embedding
        self.enums = OpenAIEnums
        self.calls: List[Dict[str, Any]] = []

    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    def _deterministic_vector(self, text: str) -> List[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(self.embedding_size)]
        norm = sum(x * x for x in raw) ** 0.5 or 1.0
        return [x / norm for x in raw]

    def embed_text(self, text: str, document_type: Optional[str] = None) -> Optional[List[float]]:
        if self.fail_embedding:
            return None
        return self._deterministic_vector(text)

    def embed_batch(self, texts: List[str], document_type: Optional[str] = None) -> Optional[List[List[float]]]:
        if self.fail_embedding:
            return None
        return [self._deterministic_vector(t) for t in texts]

    def generate_text(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        self.calls.append({"prompt": prompt, "chat_history": deepcopy(chat_history)})
        if self.fail_generation:
            return None
        return f"Mocked answer based on {len(chat_history or [])} history messages."

    def generate_text_stream(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Iterator[str]:
        if self.fail_generation:
            return
        for part in ["Mocked ", "streamed ", "answer."]:
            yield part

    def construct_prompt(self, prompt: str, role: str) -> dict:
        return {"role": role, "content": prompt}
