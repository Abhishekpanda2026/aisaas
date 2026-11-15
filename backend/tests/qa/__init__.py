"""
QA package for evaluating the AI Real Estate Voice Agent across
20 English/Hindi/Hinglish multi-turn conversations, critical security checks,
and AI provider reliability metrics.
"""

from tests.qa.evaluator import (
    InstrumentedQAProvider,
    QAEnvironmentResult,
    QAScenarioEvaluation,
    evaluate_all_20_scenarios,
)
from tests.qa.scenarios_20 import SCENARIOS_20, ScenarioSpec, ScenarioTurn
from tests.qa.sunrise_fixtures import (
    FICTIONAL_TAG,
    SunriseQAEnvironment,
    seed_sunrise_developers_qa_env,
)

__all__ = [
    "FICTIONAL_TAG",
    "InstrumentedQAProvider",
    "QAEnvironmentResult",
    "QAScenarioEvaluation",
    "SCENARIOS_20",
    "ScenarioSpec",
    "ScenarioTurn",
    "SunriseQAEnvironment",
    "evaluate_all_20_scenarios",
    "seed_sunrise_developers_qa_env",
]
