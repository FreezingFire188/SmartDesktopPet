
import unittest
import os
import json
import time
import shutil
from unittest.mock import MagicMock, patch
from src.core.agent import Agent
from src.core.memory_manager import MemoryManager

class TestBionicMemory(unittest.TestCase):
    def setUp(self):
        self.test_dir = "./tests/data_bionic"
        os.makedirs(self.test_dir, exist_ok=True)
        
        # Mock Config
        self.config_mock = MagicMock()
        self.config_mock.memory.persist_directory = os.path.join(self.test_dir, "chroma")
        self.config_mock.llm_type = "ollama"
        self.config_mock.ollama.system_prompt = "Test Prompt"
        self.config_mock.mcp_servers = []
        self.config_mock.ollama.stop = []
        self.config_mock.online_llm.stop = []
        
        # Mock ConfigManager
        patcher = patch('src.config.config_manager.get_config', return_value=self.config_mock)
        self.mock_get_config = patcher.start()
        self.addCleanup(patcher.stop)
        
        # Mock MemoryManager get_instance
        # We want to test real logic of MemoryManager.build_context, but mock the DB part
        self.mock_db_patcher = patch('src.core.memory_manager.chromadb')
        self.mock_chromadb = self.mock_db_patcher.start()
        self.addCleanup(self.mock_db_patcher.stop)

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_session_persistence(self):
        """Test save_session and load_session"""
        agent = Agent()
        # Disable actual LLM and MCP
        agent.llm = MagicMock()
        agent.mcp_clients = []
        
        # Add some history
        agent.history = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi"}
        ]
        
        # Save
        agent.save_session()
        
        # Check file
        session_file = os.path.join(self.test_dir, "session_history.json")
        self.assertTrue(os.path.exists(session_file))
        
        with open(session_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            self.assertEqual(len(data), 2) # System msg excluded
            self.assertEqual(data[0]['content'], "hello")
            
        # Create new agent to load
        agent2 = Agent()
        agent2.history = [{"role": "system", "content": "sys"}] # Reset
        agent2.load_session()
        
        self.assertEqual(len(agent2.history), 3) # sys + user + assistant
        self.assertEqual(agent2.history[1]['content'], "hello")

    def test_bionic_context_format(self):
        """Test the format of build_context"""
        mm = MemoryManager()
        
        # Mock retrieve_relevant_memories to return controlled data
        now = time.time()
        mock_memories = [
            {
                "id": "1",
                "content": "I love apples",
                "score": 0.9,
                "created_at": now - 10 # 10s ago -> 刚刚
            },
            {
                "id": "2",
                "content": "I hate rain",
                "score": 0.6,
                "created_at": now - 7200 # 2h ago -> 2小时前
            },
            {
                "id": "3",
                "content": "My name is Bob",
                "score": 0.3,
                "created_at": now - 1000000 # > 10 days -> 很久以前
            }
        ]
        mm.retrieve_relevant_memories = MagicMock(return_value=mock_memories)
        
        context = mm.build_context("test input", "Happy", "Reason")
        
        print(f"\nGenerated Context:\n{context}")
        
        self.assertIn("[清晰 | 刚刚] I love apples", context)
        self.assertIn("[模糊 | 2小时前] I hate rain", context)
        self.assertIn("[遥远 | 很久以前] My name is Bob", context)

if __name__ == '__main__':
    unittest.main()
