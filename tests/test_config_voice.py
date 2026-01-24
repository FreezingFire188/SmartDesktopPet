import unittest
import os
import json
import sys

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.config import ConfigManager, AppConfig, VoiceConfig

class TestConfigVoice(unittest.TestCase):
    def setUp(self):
        self.test_config_file = "test_config.json"
        # Backup original if needed, but ConfigManager uses a constant path.
        # We need to patch the CONFIG_FILE path in ConfigManager or just test AppConfig directly.
        pass

    def test_app_config_defaults(self):
        """Test that AppConfig initializes with default VoiceConfig"""
        config = AppConfig()
        self.assertIsNotNone(config.voice)
        self.assertFalse(config.voice.enable_asr_correction)

    def test_voice_config_serialization(self):
        """Test that VoiceConfig can be serialized and deserialized"""
        config = AppConfig()
        config.voice.enable_asr_correction = True
        
        json_str = config.model_dump_json()
        data = json.loads(json_str)
        
        self.assertIn("voice", data)
        self.assertTrue(data["voice"]["enable_asr_correction"])
        
        # Deserialize
        new_config = AppConfig(**data)
        self.assertTrue(new_config.voice.enable_asr_correction)

if __name__ == '__main__':
    unittest.main()
