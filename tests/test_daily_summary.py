
import unittest
from unittest.mock import MagicMock, patch
from src.core.agent import Agent
from src.core.memory_manager import MemoryManager

class TestDailySummary(unittest.TestCase):
    def setUp(self):
        # Mock dependencies
        self.mock_memory_manager = MagicMock(spec=MemoryManager)
        self.mock_llm = MagicMock()
        
        # Patch get_memory_manager to return our mock
        patcher = patch('src.core.agent.get_memory_manager', return_value=self.mock_memory_manager)
        self.addCleanup(patcher.stop)
        patcher.start()
        
        # Initialize Agent
        # Note: Agent.__init__ calls reload() which initializes real clients. 
        # We need to be careful or mock config_manager too.
        with patch('src.core.agent.config_manager') as mock_config:
            # Setup minimal config to avoid real client init errors
            mock_config.get_config.return_value.llm_type = "ollama"
            mock_config.get_config.return_value.ollama.base_url = "http://mock"
            mock_config.get_config.return_value.ollama.model = "mock-model"
            mock_config.get_config.return_value.mcp_servers = []
            
            self.agent = Agent()
            # Replace llm with mock
            self.agent.llm = self.mock_llm

    def test_summarize_no_dialogue(self):
        self.agent.history = [{"role": "system", "content": "prompt"}]
        result = self.agent.summarize_and_save_memories()
        self.assertEqual(result, "")
        self.mock_memory_manager.add_memory.assert_not_called()

    def test_summarize_with_dialogue(self):
        # Setup history
        self.agent.history = [
            {"role": "system", "content": "prompt"},
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好呀"},
            {"role": "user", "content": "今天天气不错"},
        ]
        
        # Mock LLM response (generator)
        def mock_chat_gen(messages):
            yield "今天"
            yield "和主人"
            yield "聊天了"
        
        self.mock_llm.chat.side_effect = mock_chat_gen
        
        # Execute
        result = self.agent.summarize_and_save_memories()
        
        # Verify
        self.assertEqual(result, "今天和主人聊天了")
        
        # Verify memory saved
        self.mock_memory_manager.add_memory.assert_called_once()
        args = self.mock_memory_manager.add_memory.call_args
        self.assertEqual(args[1]['content'], "今天和主人聊天了")
        self.assertEqual(args[1]['memory_type'], "diary")
        self.assertEqual(args[1]['subject'], "self")
        
        # Verify prompt contained dialogue
        call_args = self.mock_llm.chat.call_args
        prompt_msg = call_args[0][0][0] # first arg -> messages list -> first msg
        self.assertIn("user: 你好", prompt_msg['content'])
        self.assertIn("assistant: 你好呀", prompt_msg['content'])

if __name__ == '__main__':
    unittest.main()
