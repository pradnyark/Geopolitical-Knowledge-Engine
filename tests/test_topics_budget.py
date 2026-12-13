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



def test_choose_budget_uses_six_hour_run_budget_when_configured():
    settings = {"collection": {
        "run_budget_min": 60,
        "run_budget_max": 80,
        "randomize_budget": False,
        "daily_budget_min": 10,
        "daily_budget_max": 20,
    }}
    assert choose_budget(settings) == 80
