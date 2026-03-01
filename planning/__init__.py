"""
PlanBot - Multi-user collaborative planning system for Discord.

This package adds collaborative planning sessions on top of hermes-agent,
allowing multiple Discord users to contribute goals/constraints and have
the AI synthesize them into structured, actionable plans.
"""

from planning.models import PlanningPhase, PlanningParticipant, UserInput, PlanningSessionState
from planning.session import PlanningSessionManager
from planning.engine import PlanningEngine
from planning.router import PlanningRouter
from planning.output import PlanFormatter

__all__ = [
    "PlanningPhase",
    "PlanningParticipant",
    "UserInput",
    "PlanningSessionState",
    "PlanningSessionManager",
    "PlanningEngine",
    "PlanningRouter",
    "PlanFormatter",
]
