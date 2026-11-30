"""Deterministic presentation rules, independent of providers and Qt."""
from .models import LearnerProfile, LookupResult, Presentation


class AdaptiveLearningEngine:
    def level(self, profile: LearnerProfile, feedback: str | None = None) -> tuple[int, str]:
        base = max(0, min(3, profile.explanation_level))
        if not profile.automatic:
            return base, "手动选择"
        if feedback == "difficult":
            return 0, "你将此词标记为 Difficult"
        if feedback == "learning":
            return min(base, 1), "你将此词标记为 Learning"
        if feedback == "known":
            return max(base, 2), "根据你的 Known 自评；未视为回忆测试通过"
        return base, "当前级别；查询次数不会自动提升掌握度"


class ResultComposer:
    def __init__(self):
        self.engine = AdaptiveLearningEngine()

    def compose(self, result: LookupResult, profile: LearnerProfile,
                entry_index: int = 0, sense_index: int = 0,
                feedback: str | None = None) -> Presentation | None:
        if not result.entries:
            return None
        entry = result.entries[entry_index]
        sense = entry.senses[sense_index]
        level, reason = self.engine.level(profile, feedback)
        return Presentation(entry, sense, sense.examples[0] if sense.examples else None,
                            profile.explanation_language == profile.native_language or level <= 1, level, reason)

