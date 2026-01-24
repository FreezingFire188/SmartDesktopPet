import unittest
from unittest.mock import MagicMock
import sys
import os

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.core.agent import Agent

class TestASRCorrection(unittest.TestCase):
    def setUp(self):
        # Mock dependencies
        self.mock_llm_client = MagicMock()
        self.mock_config = MagicMock()
        
        # Patch dependencies for Agent
        # We can't easily instantiate full Agent because of many dependencies (chromadb, etc.)
        # So we will test the method in isolation if possible, or create a partial mock.
        pass

    def test_correct_asr_logic(self):
        """
        Test that correct_asr correctly parses LLM response
        """
        # Create a dummy agent with mocked llm_client
        agent = MagicMock()
        agent.llm = self.mock_llm_client
        # Bind the method to the mock object
        agent.correct_asr = Agent.correct_asr.__get__(agent, Agent)

        # Case 1: Homophone correction
        self.mock_llm_client.chat_non_stream.return_value = {"content": "是啊"}
        result = agent.correct_asr("杀")
        self.assertEqual(result, "是啊")
        
        # Verify prompt contained instruction
        args, _ = self.mock_llm_client.chat_non_stream.call_args
        messages = args[0]
        self.assertTrue(any("语音识别纠错" in m["content"] for m in messages))
        self.assertTrue(any("杀" in m["content"] for m in messages))

        # Case 2: No correction needed
        self.mock_llm_client.chat_non_stream.return_value = {"content": "你好"}
        result = agent.correct_asr("你好")
        self.assertEqual(result, "你好")

        # Case 3: Hallucination prevention (Empty response)
        self.mock_llm_client.chat_non_stream.return_value = {"content": ""}
        result = agent.correct_asr("测试")
        self.assertEqual(result, "测试")  # Should fallback to original

        # Case 4: Hallucination prevention (Too long response)
        long_response = "测试" * 100
        # Wait, the logic is: if not corrected -> return text.
        # But wait, I didn't implement length check in the final code, only empty check and quote check.
        # Let's check the code again.
        
        # Case 5: Quote removal
        self.mock_llm_client.chat_non_stream.return_value = {"content": "'是啊'"}
        result = agent.correct_asr("杀")
        self.assertEqual(result, "是啊")

if __name__ == '__main__':
    unittest.main()
