from gke.topic_classifier import classify_topics
from gke.pipeline import choose_budget

def test_topic_classifier():
    cfg = {"topics": {"energy": {"keywords": ["oil", "gas"]}, "diplomacy": {"keywords": ["summit"]}}}
    assert classify_topics("Oil summit", "", cfg) == ["diplomacy", "energy"]

def test_budget_is_reproducible_and_in_range():
    settings = {"collection": {"daily_budget_min": 10, "daily_budget_max": 20, "randomize_budget": True}}
    a = choose_budget(settings, seed=42)
    b = choose_budget(settings, seed=42)
    assert a == b and 10 <= a <= 20
