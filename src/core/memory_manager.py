import os
import re
import time
import uuid
from typing import Dict, List, Optional, Union, Any

# 设置 HuggingFace 镜像，解决国内连接超时问题
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
except ImportError:
    SentenceTransformerEmbeddingFunction = None

from src.config import config_manager


class MemoryManager:
    def __init__(
        self,
        persist_directory: Optional[str] = None,
        embedding_function: Optional[object] = None,
        collection_name: str = "pet_memories",
    ):
        if chromadb is None:
            raise RuntimeError("chromadb 未安装")
        config = config_manager.get_config()
        persist_dir = persist_directory or config.memory.persist_directory
        self.persist_directory = os.path.abspath(persist_dir)
        os.makedirs(self.persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_directory)
        self.embedding_function = embedding_function or self._default_embedding_function()
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.embedding_function,
        )

    def _default_embedding_function(self) -> Optional[object]:
        if SentenceTransformerEmbeddingFunction is None:
            return None
        try:
            return SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
        except Exception as e:
            print(f"Warning: 默认 Embedding 模型加载失败 (可能因网络问题): {e}")
            print("尝试使用 HF 镜像已在代码中配置 (HF_ENDPOINT=https://hf-mirror.com)")
            return None

    def add_memory(self, text: str, memory_type: str, subject: str) -> str:
        mem_id = str(uuid.uuid4())
        now = time.time()
        self.collection.add(
            documents=[text],
            ids=[mem_id],
            metadatas=[{
                "type": memory_type,
                "subject": subject,
                "created_at": now,
                "last_accessed": now,
            }],
        )
        return mem_id

    def delete_memory(self, mem_id: str) -> None:
        self.collection.delete(ids=[mem_id])

    def delete_by_filter(
        self,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> int:
        """
        按条件批量删除记忆。返回删除的数量（ChromaDB API不返回数量，此处可能只能尽力或先查询后删除）。
        注意：ChromaDB 的 delete 接受 where 参数。
        """
        where_clauses = self._build_where_clause(subject, memory_type, start_time, end_time)
        
        if not where_clauses:
            # 安全起见，不允许无条件全量删除，除非显式调用其他方法
            return 0
            
        # 先查询以获取ID（为了返回删除数量，也为了确认）
        # 但如果是海量数据，先查后删可能慢。ChromaDB delete 直接用 where 更快。
        # 这里为了返回值，我们先count一下？ChromaDB API 比较简单，直接 delete 即可。
        # 我们先只执行 delete。
        self.collection.delete(where=where_clauses)
        return -1 # 表示未知数量

    def query(
        self,
        query_text: str,
        limit: int = 5,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        where = self._build_where_clause(subject, memory_type, start_time, end_time)
        result = self.collection.query(
            query_texts=[query_text],
            n_results=limit,
            where=where,
            include=["documents", "metadatas"],
        )
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        entries = []
        now = time.time()
        for mem_id, doc, meta in zip(ids, documents, metadatas):
            entries.append({
                "id": mem_id,
                "type": meta.get("type", ""),
                "subject": meta.get("subject", ""),
                "content": doc,
            })
            meta["last_accessed"] = now
            self.collection.update(ids=[mem_id], metadatas=[meta])
        return entries

    def list_memories(
        self,
        limit: int = 200,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        where = self._build_where_clause(subject, memory_type, start_time, end_time)
        # collection.get 支持 where 参数
        result = self.collection.get(
            where=where,
            limit=limit,
            include=["documents", "metadatas"]
        )
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        entries = []
        for mem_id, doc, meta in zip(ids, documents, metadatas):
            entries.append({
                "id": mem_id,
                "type": meta.get("type", ""),
                "subject": meta.get("subject", ""),
                "content": doc,
                "created_at": meta.get("created_at", 0.0),
            })
        return entries

    def _build_where_clause(
        self,
        subject: Optional[str],
        memory_type: Optional[str],
        start_time: Optional[float],
        end_time: Optional[float]
    ) -> Optional[Dict[str, Any]]:
        conditions = []
        if subject:
            conditions.append({"subject": subject})
        if memory_type:
            conditions.append({"type": memory_type})
        if start_time is not None:
            conditions.append({"created_at": {"$gte": start_time}})
        if end_time is not None:
            conditions.append({"created_at": {"$lte": end_time}})
        
        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def build_context(self, user_input: str, mood_description: str, mood_reason: str) -> str:
        user_memories = self.query(user_input, limit=3, subject="user")
        self_memories = self.query(user_input, limit=3, subject="self")
        user_text = "\n".join([m["content"] for m in user_memories])
        self_text = "\n".join([m["content"] for m in self_memories])
        return (
            f"[Self State] 心情:{mood_description} 因为:{mood_reason}\n"
            f"[User History]\n{user_text}\n"
            f"[Self Experience]\n{self_text}\n"
        )

    def record_interaction(self, user_input: str, assistant_response: str) -> None:
        user_memories = self.extract_user_memories(user_input)
        for mem in user_memories:
            self.add_memory(mem["content"], mem["type"], "user")
        self_memories = self.extract_self_memories(assistant_response)
        for mem in self_memories:
            self.add_memory(mem["content"], mem["type"], "self")

    def build_daily_diary(self, start_ts: float, end_ts: float) -> str:
        entries = self.list_memories(limit=1000)
        day_entries = [
            e for e in entries
            if start_ts <= float(e.get("created_at", 0.0)) <= end_ts
        ]
        if not day_entries:
            return ""
        user_lines = [e["content"] for e in day_entries if e.get("subject") == "user"]
        self_lines = [e["content"] for e in day_entries if e.get("subject") == "self"]
        parts = []
        if user_lines:
            parts.append("今天主人说：" + "；".join(user_lines))
        if self_lines:
            parts.append("我今天经历：" + "；".join(self_lines))
        return "。".join(parts)

    def extract_user_memories(self, text: str) -> List[Dict[str, str]]:
        sentences = self._split_sentences(text)
        memories: List[Dict[str, str]] = []
        for sent in sentences:
            s = sent.strip()
            if not s:
                continue
            if re.search(r"我(喜欢|爱|讨厌|不喜欢)", s):
                memories.append({"type": "preference", "content": s})
            if re.search(r"我叫|我的名字是|我在(\S+?)上班", s):
                memories.append({"type": "fact", "content": s})
        return memories

    def extract_self_memories(self, text: str) -> List[Dict[str, str]]:
        sentences = self._split_sentences(text)
        memories: List[Dict[str, str]] = []
        for sent in sentences:
            s = sent.strip()
            if not s:
                continue
            if re.search(r"我(会|答应|决定|记得|提醒)", s):
                memories.append({"type": "episode", "content": s})
        return memories

    def _split_sentences(self, text: str) -> List[str]:
        normalized = re.sub(r"[\r\n]+", "。", text)
        parts = re.split(r"[。！？!?]", normalized)
        return [p.strip() for p in parts if p.strip()]


class NullMemoryManager:
    def add_memory(self, text: str, memory_type: str, subject: str) -> str:
        return ""

    def list_memories(
        self,
        limit: int = 200,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        return []

    def delete_memory(self, mem_id: str) -> None:
        return

    def delete_by_filter(
        self,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> int:
        return 0

    def query(
        self,
        query_text: str,
        limit: int = 5,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        return []

    def build_context(self, user_input: str, mood_description: str, mood_reason: str) -> str:
        return ""

    def record_interaction(self, user_input: str, assistant_response: str) -> None:
        return

    def build_daily_diary(self, start_ts: float, end_ts: float) -> str:
        return ""

    def extract_user_memories(self, text: str) -> List[Dict[str, str]]:
        return []

    def extract_self_memories(self, text: str) -> List[Dict[str, str]]:
        return []


_memory_manager: Optional[Union[MemoryManager, NullMemoryManager]] = None


def get_memory_manager() -> Union[MemoryManager, NullMemoryManager]:
    global _memory_manager
    if _memory_manager is None:
        try:
            _memory_manager = MemoryManager()
        except Exception as e:
            print(f"Error initializing MemoryManager: {e}")
            print("Falling back to NullMemoryManager")
            _memory_manager = NullMemoryManager()
    return _memory_manager
