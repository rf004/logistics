import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from app.config.settings import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

try:
    from pymongo import MongoClient, DESCENDING  # type: ignore[import-not-found]
    from pymongo.errors import PyMongoError  # type: ignore[import-not-found]
    PYMONGO_AVAILABLE = True
except ImportError:
    PYMONGO_AVAILABLE = False
    MongoClient = None
    DESCENDING = -1
    PyMongoError = Exception


class LocalCollectionFallback:
    """File-backed JSON collection fallback when MongoDB is not configured."""

    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self.file_path.write_text("[]", encoding="utf-8")

    def _read_all(self) -> List[Dict[str, Any]]:
        try:
            return json.loads(self.file_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_all(self, docs: List[Dict[str, Any]]) -> None:
        self.file_path.write_text(json.dumps(docs, default=str, indent=2), encoding="utf-8")

    def insert_one(self, doc: Dict[str, Any]) -> str:
        docs = self._read_all()
        doc_copy = dict(doc)
        if "_id" not in doc_copy:
            doc_copy["_id"] = f"local_{len(docs) + 1}_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
        docs.append(doc_copy)
        self._write_all(docs)
        return str(doc_copy["_id"])

    def insert_many(self, new_docs: List[Dict[str, Any]]) -> int:
        docs = self._read_all()
        base_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
        for idx, d in enumerate(new_docs):
            dc = dict(d)
            if "_id" not in dc:
                dc["_id"] = f"local_{len(docs) + idx + 1}_{base_ts}"
            docs.append(dc)
        self._write_all(docs)
        return len(new_docs)

    def find(self, query: Optional[Dict[str, Any]] = None, limit: int = 100) -> List[Dict[str, Any]]:
        docs = self._read_all()
        if query:
            docs = [
                d for d in docs
                if all(d.get(k) == v for k, v in query.items())
            ]
        docs = list(reversed(docs))
        return docs[:limit]

    def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        for d in reversed(self._read_all()):
            if all(d.get(k) == v for k, v in query.items()):
                return d
        return None


class MongoManager:
    def __init__(self):
        self._client = None
        self._db = None
        self._connected = False
        self._error: Optional[str] = None
        self._fallback_dir = get_settings().artifacts_dir / "local_store"

    def connect(self) -> None:
        settings = get_settings()
        uri = (settings.mongodb_uri or "").strip()
        if not uri or "<username>" in uri or not PYMONGO_AVAILABLE:
            self._connected = False
            self._error = "MONGODB_URI not configured; using local JSON store fallback"
            logger.info(self._error)
            return

        try:
            self._client = MongoClient(uri, serverSelectionTimeoutMS=4000)
            self._client.admin.command("ping")
            self._db = self._client[settings.mongodb_db_name]
            self._connected = True
            self._error = None
            logger.info("Connected to MongoDB successfully")
        except Exception as exc:
            self._connected = False
            self._error = f"MongoDB unavailable ({exc}); using local JSON store fallback"
            logger.warning(self._error)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
            self._connected = False

    def status(self) -> Dict[str, Any]:
        return {
            "mode": "mongodb" if self._connected else "local_fallback",
            "connected": self._connected,
            "note": self._error,
        }

    def insert_one(self, collection: str, doc: Dict[str, Any]) -> str:
        if self._connected and self._db is not None:
            res = self._db[collection].insert_one(dict(doc))
            return str(res.inserted_id)
        return LocalCollectionFallback(self._fallback_dir / f"{collection}.json").insert_one(doc)

    def insert_many(self, collection: str, docs: List[Dict[str, Any]]) -> int:
        if not docs:
            return 0
        if self._connected and self._db is not None:
            res = self._db[collection].insert_many([dict(d) for d in docs])
            return len(res.inserted_ids)
        return LocalCollectionFallback(self._fallback_dir / f"{collection}.json").insert_many(docs)

    def find_recent(
        self, collection: str, query: Optional[Dict[str, Any]] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        if self._connected and self._db is not None:
            cursor = (
                self._db[collection]
                .find(query or {})
                .sort("_id", DESCENDING)
                .limit(limit)
            )
            results = []
            for doc in cursor:
                doc["_id"] = str(doc["_id"])
                results.append(doc)
            return results
        return LocalCollectionFallback(self._fallback_dir / f"{collection}.json").find(query, limit)

    def find_one(self, collection: str, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if self._connected and self._db is not None:
            doc = self._db[collection].find_one(query)
            if doc:
                doc["_id"] = str(doc["_id"])
            return doc
        return LocalCollectionFallback(self._fallback_dir / f"{collection}.json").find_one(query)


mongo_manager = MongoManager()
