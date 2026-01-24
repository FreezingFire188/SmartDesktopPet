
import unittest
import time
from tempfile import TemporaryDirectory
from src.core.memory_manager import MemoryManager

# Mocking SentenceTransformerEmbeddingFunction for testing without heavy dependencies
class DummyEmbeddingFunction:
    def __call__(self, input):
        return [[0.1] * 384 for _ in input]

class TestAdvancedMemory(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.manager = MemoryManager(
            persist_directory=self.temp_dir.name,
            embedding_function=DummyEmbeddingFunction(),
            collection_name="test_advanced_memories"
        )
        
        # Add some sample memories
        self.now = time.time()
        
        # Memory 1: User Preference (Now)
        self.manager.add_memory("I like coffee", "preference", "user")
        
        # Memory 2: User Fact (Now - 1000s)
        # We need to hack the created_at since add_memory uses time.time()
        # So we update metadata after adding
        mid2 = self.manager.add_memory("My name is Bob", "fact", "user")
        self.manager.collection.update(
            ids=[mid2],
            metadatas=[{"type": "fact", "subject": "user", "created_at": self.now - 1000}]
        )
        
        # Memory 3: Self Diary (Now)
        self.manager.add_memory("Today was fun", "diary", "self")

    def tearDown(self):
        # On Windows, ChromaDB might hold the file handle, causing cleanup to fail
        # We try to clean up, but ignore errors if we can't
        try:
            self.temp_dir.cleanup()
        except PermissionError:
            pass
        except Exception as e:
            print(f"Cleanup error: {e}")

    def test_filter_by_type(self):
        results = self.manager.list_memories(memory_type="preference")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["content"], "I like coffee")
        
        results = self.manager.list_memories(memory_type="diary")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["content"], "Today was fun")

    def test_filter_by_subject(self):
        results = self.manager.list_memories(subject="user")
        self.assertEqual(len(results), 2)
        
        results = self.manager.list_memories(subject="self")
        self.assertEqual(len(results), 1)

    def test_filter_by_time(self):
        # Find memories created in the last 100 seconds
        results = self.manager.list_memories(start_time=self.now - 100)
        # Should exclude "My name is Bob" (created -1000s)
        self.assertEqual(len(results), 2)
        
        # Find memories created before 500 seconds ago
        results = self.manager.list_memories(end_time=self.now - 500)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["content"], "My name is Bob")

    def test_batch_delete(self):
        # Delete all user memories
        self.manager.delete_by_filter(subject="user")
        
        results = self.manager.list_memories()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["subject"], "self")

    def test_batch_delete_complex(self):
        # Add another memory to delete
        self.manager.add_memory("Delete me too", "preference", "self")
        
        # Delete self memories of type preference
        self.manager.delete_by_filter(subject="self", memory_type="preference")
        
        results = self.manager.list_memories(subject="self")
        # Should remain only the diary
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["type"], "diary")

if __name__ == '__main__':
    unittest.main()
