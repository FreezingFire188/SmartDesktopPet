import json
import os
import sys
import time
from tempfile import TemporaryDirectory

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.emotion_state import EmotionStateManager
from src.core import memory_manager as memory_module
from src.core.memory_manager import MemoryManager


class DummyEmbeddingFunction:
    def __call__(self, input: list) -> list:
        return [[float(len(text)), 0.0, 1.0] for text in input]


def test_emotion_state_decay_and_delta() -> None:
    with TemporaryDirectory() as tmp:
        state_path = os.path.join(tmp, "pet_state.json")
        data = {
            "mood": 20,
            "intimacy": 100,
            "energy": 50,
            "last_updated": time.time() - 7200,
            "last_mood_reason": "生气",
            "last_diary_at": 0.0,
        }
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        manager = EmotionStateManager(state_path=state_path, decay_per_hour=10)
        state = manager.get_state()
        assert state.mood == 40
        manager.apply_delta(5, -5, -5, "测试")
        state = manager.get_state()
        assert state.mood == 45
        assert state.intimacy == 95
        assert state.energy == 45


def test_memory_manager_basic() -> None:
    if memory_module.chromadb is None:
        return
    with TemporaryDirectory() as tmp:
        manager = MemoryManager(
            persist_directory=tmp,
            embedding_function=DummyEmbeddingFunction(),
            collection_name="test_memories",
        )
        mem_id = manager.add_memory("我喜欢咖啡", "preference", "user")
        result = manager.query("喜欢", limit=1)
        assert result
        assert result[0]["id"] == mem_id
        entries = manager.list_memories()
        assert any(entry["id"] == mem_id for entry in entries)
        manager.delete_memory(mem_id)
        entries = manager.list_memories()
        assert all(entry["id"] != mem_id for entry in entries)


if __name__ == "__main__":
    test_emotion_state_decay_and_delta()
    test_memory_manager_basic()
