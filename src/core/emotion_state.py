import json
import os
import time
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class EmotionalState:
    mood: int
    intimacy: int
    energy: int
    last_updated: float
    last_mood_reason: str
    last_diary_at: float

    def to_dict(self) -> Dict[str, object]:
        return {
            "mood": self.mood,
            "intimacy": self.intimacy,
            "energy": self.energy,
            "last_updated": self.last_updated,
            "last_mood_reason": self.last_mood_reason,
            "last_diary_at": self.last_diary_at,
        }


class EmotionStateManager:
    def __init__(self, state_path: str = "pet_state.json", decay_per_hour: int = 5):
        self.state_path = os.path.abspath(state_path)
        self.decay_per_hour = decay_per_hour
        self.state = self._load_or_default()
        self.apply_decay()

    def _default_state(self) -> EmotionalState:
        return EmotionalState(
            mood=50,
            intimacy=100,
            energy=60,
            last_updated=time.time(),
            last_mood_reason="初始状态",
            last_diary_at=0.0,
        )

    def _load_or_default(self) -> EmotionalState:
        if not os.path.exists(self.state_path):
            return self._default_state()
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return EmotionalState(
                mood=int(data.get("mood", 50)),
                intimacy=int(data.get("intimacy", 100)),
                energy=int(data.get("energy", 60)),
                last_updated=float(data.get("last_updated", time.time())),
                last_mood_reason=str(data.get("last_mood_reason", "初始状态")),
                last_diary_at=float(data.get("last_diary_at", 0.0)),
            )
        except (OSError, ValueError, TypeError):
            return self._default_state()

    def save(self) -> None:
        try:
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(self.state.to_dict(), f, ensure_ascii=False, indent=2)
        except OSError:
            return

    def get_state(self) -> EmotionalState:
        return self.state

    def apply_decay(self) -> None:
        now = time.time()
        elapsed_hours = max(0.0, (now - self.state.last_updated) / 3600.0)
        if self.state.mood < 50:
            recovery = int(min(50 - self.state.mood, elapsed_hours * self.decay_per_hour))
            if recovery > 0:
                self.state.mood += recovery
        self.state.last_updated = now
        self.save()

    def apply_delta(self, mood_delta: int, intimacy_delta: int, energy_delta: int, reason: str) -> None:
        self.state.mood = self._clamp(self.state.mood + mood_delta, 0, 100)
        self.state.intimacy = self._clamp(self.state.intimacy + intimacy_delta, 0, 1000)
        self.state.energy = self._clamp(self.state.energy + energy_delta, 0, 100)
        if reason:
            self.state.last_mood_reason = reason
        self.state.last_updated = time.time()
        self.save()

    def update_from_tag(self, tag: str, reason: Optional[str] = None) -> None:
        tag_map = {
            "Happy": (10, 5, 0, "感到开心"),
            "Sad": (-8, -2, -2, "感到难过"),
            "Angry": (-12, -5, -3, "有点生气"),
            "Surprised": (2, 0, 0, "有些惊讶"),
            "Tired": (-5, -2, -10, "感觉疲惫"),
            "Normal": (0, 0, 0, "情绪平稳"),
        }
        if tag not in tag_map:
            return
        mood_delta, intimacy_delta, energy_delta, default_reason = tag_map[tag]
        self.apply_delta(mood_delta, intimacy_delta, energy_delta, reason or default_reason)

    def mood_description(self) -> str:
        mood = self.state.mood
        if mood <= 20:
            return "低落"
        if mood <= 40:
            return "不快"
        if mood <= 60:
            return "平静"
        if mood <= 80:
            return "开心"
        return "兴奋"

    def should_generate_daily_diary(self, now_ts: float, trigger_hour: int = 23) -> bool:
        now_struct = time.localtime(now_ts)
        last_struct = time.localtime(self.state.last_diary_at) if self.state.last_diary_at > 0 else None
        if now_struct.tm_hour < trigger_hour:
            return False
        if last_struct is None:
            return True
        return (now_struct.tm_year, now_struct.tm_yday) != (last_struct.tm_year, last_struct.tm_yday)

    def mark_diary_generated(self, now_ts: float) -> None:
        self.state.last_diary_at = now_ts
        self.save()

    @staticmethod
    def _clamp(value: int, min_value: int, max_value: int) -> int:
        return max(min_value, min(max_value, value))


_emotion_state_manager: Optional[EmotionStateManager] = None


def get_emotion_state_manager() -> EmotionStateManager:
    global _emotion_state_manager
    if _emotion_state_manager is None:
        _emotion_state_manager = EmotionStateManager()
    return _emotion_state_manager
