
import unittest
import os
import shutil
import json
import time
from unittest.mock import MagicMock, patch
from src.core.memory_manager import MemoryManager
from src.core.agent import Agent

class TestConsolidationSystem(unittest.TestCase):
    def setUp(self):
        self.test_dir = "./tests/data_consolidation"
        os.makedirs(self.test_dir, exist_ok=True)
        
        # Mock Config
        self.config_mock = MagicMock()
        self.config_mock.memory.persist_directory = os.path.join(self.test_dir, "chroma")
        self.config_mock.llm_type = "ollama"
        self.config_mock.ollama.system_prompt = "Test"
        self.config_mock.mcp_servers = []
        self.config_mock.ollama.stop = []
        self.config_mock.online_llm.stop = []
        
        # Patch Config
        patcher = patch('src.config.config_manager.get_config', return_value=self.config_mock)
        self.mock_get_config = patcher.start()
        self.addCleanup(patcher.stop)
        
        # Mock ChromaDB
        self.mock_db_patcher = patch('src.core.memory_manager.chromadb')
        self.mock_chromadb = self.mock_db_patcher.start()
        self.addCleanup(self.mock_db_patcher.stop)
        
        # Setup Mock Collection
        self.mock_collection = MagicMock()
        self.mock_chromadb.PersistentClient.return_value.get_or_create_collection.return_value = self.mock_collection

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_memory_upsert(self):
        """Test if adding duplicate memory triggers update (upsert) instead of insert"""
        mm = MemoryManager()
        
        # Mock query result: found existing memory
        self.mock_collection.query.return_value = {
            "ids": [["existing_id_123"]],
            "distances": [[0.1]], # Very close
            "metadatas": [[{"access_count": 1, "importance": 1}]]
        }
        
        mm.add_memory("I like apples", "fact", "user", importance=1)
        
        # Verify update called
        self.mock_collection.update.assert_called_once()
        # Verify add NOT called
        self.mock_collection.add.assert_not_called()
        
        # Verify metadata update logic
        args, kwargs = self.mock_collection.update.call_args
        updated_meta = kwargs['metadatas'][0]
        self.assertEqual(updated_meta['access_count'], 2)
        self.assertEqual(updated_meta['importance'], 1.5) # 1 + 1*0.5

    def test_consolidation_flow(self):
        """Test extract facts -> save to memory"""
        mm = MemoryManager()
        
        # Mock LLM Client
        mock_llm = MagicMock()
        # Mock LLM response with facts
        mock_llm.chat_non_stream.return_value = {
            "content": "用户喜欢吃苹果\n用户讨厌下雨"
        }
        
        history = [
            {"role": "user", "content": "I like apples and hate rain."},
            {"role": "assistant", "content": "OK."}
        ]
        
        # Reset mocks to clear previous calls
        self.mock_collection.reset_mock()
        # Mock query to return empty (no duplicates)
        self.mock_collection.query.return_value = {"ids": [[]], "distances": [[]]}
        
        # NOTE: Since we don't have a real LLM connected, we mock the call
        # The method under test is MemoryManager.consolidate_memories
        
        # Verify that MemoryManager class has the method
        self.assertTrue(hasattr(mm, 'consolidate_memories'))
        
        report = mm.consolidate_memories(history, mock_llm)
        
        print(f"Consolidation Report: {report}")
        
        # Should call add_memory 2 times
        # add_memory calls collection.query then collection.add (if no dup)
        self.assertEqual(self.mock_collection.add.call_count, 2)
        
    def test_agent_storage_separation(self):
        """Test that _post_process does NOT write to ChromaDB anymore"""
        agent = Agent()
        agent.memory_manager = MagicMock()
        agent.save_session = MagicMock() # We don't want real file IO here
        
        agent._post_process_interaction("hi", "hello")
        
        # Ensure record_interaction is NOT called
        agent.memory_manager.record_interaction.assert_not_called()
        # Ensure save_session IS called
        agent.save_session.assert_called_once()

if __name__ == '__main__':
    unittest.main()
