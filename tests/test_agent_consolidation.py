import unittest
from unittest.mock import MagicMock, patch
from src.core.agent import Agent

class TestAgentConsolidation(unittest.TestCase):
    def setUp(self):
        # Mock Config
        self.config_mock = MagicMock()
        self.config_mock.memory.persist_directory = None
        
        with patch('src.config.config_manager.get_config', return_value=self.config_mock):
            self.agent = Agent()
        
        # Mock components
        self.agent.memory_manager = MagicMock()
        self.agent.llm = MagicMock()
        self.agent.save_session = MagicMock()
        
    def test_consolidation_threshold_not_met(self):
        """Test that consolidation is skipped if history is short"""
        # Create 10 messages (user+assistant)
        self.agent.history = [{"role": "user", "content": f"msg {i}"} for i in range(10)]
        
        result = self.agent.consolidate_memories()
        
        self.assertIn("不足", result)
        self.agent.memory_manager.consolidate_memories.assert_not_called()
        self.agent.save_session.assert_not_called()
        
    def test_consolidation_triggered(self):
        """Test that consolidation is triggered if history is long"""
        # Create 30 messages
        # 0..29
        self.agent.history = [{"role": "user", "content": f"msg {i}"} for i in range(30)]
        
        # Mock memory manager return
        self.agent.memory_manager.consolidate_memories.return_value = "Consolidated."
        
        result = self.agent.consolidate_memories()
        
        # Should call memory_manager with first 10 messages (30 - 20 = 10)
        self.agent.memory_manager.consolidate_memories.assert_called_once()
        args, _ = self.agent.memory_manager.consolidate_memories.call_args
        to_consolidate = args[0]
        self.assertEqual(len(to_consolidate), 10)
        self.assertEqual(to_consolidate[0]['content'], "msg 0")
        self.assertEqual(to_consolidate[-1]['content'], "msg 9")
        
        # Should update history to keep last 20
        self.assertEqual(len(self.agent.history), 20)
        self.assertEqual(self.agent.history[0]['content'], "msg 10")
        self.assertEqual(self.agent.history[-1]['content'], "msg 29")
        
        # Should save session
        self.agent.save_session.assert_called_once()
        self.assertIn("Consolidated.", result)

    def test_system_prompt_preserved(self):
        """Test that system prompt is kept even after cleaning"""
        sys_msg = [{"role": "system", "content": "You are a cat."}]
        msgs = [{"role": "user", "content": f"msg {i}"} for i in range(30)]
        self.agent.history = sys_msg + msgs
        
        self.agent.memory_manager.consolidate_memories.return_value = "Done"
        
        self.agent.consolidate_memories()
        
        # Expect: System prompt + 20 kept messages = 21
        self.assertEqual(len(self.agent.history), 21)
        self.assertEqual(self.agent.history[0]['role'], "system")
        self.assertEqual(self.agent.history[1]['content'], "msg 10")

if __name__ == '__main__':
    unittest.main()
