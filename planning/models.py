"""
Planning data models.

Defines the state machine phases, participant tracking, user input attribution,
and the full planning session state. All models are plain dataclasses to avoid
extra dependencies.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class PlanningPhase(str, Enum):
    """State machine phases for a planning session."""
    IDLE = "idle"
    COLLECTING = "collecting"
    SYNTHESIZING = "synthesizing"
    REVIEWING = "reviewing"
    REVISING = "revising"
    FINALIZED = "finalized"
    CANCELLED = "cancelled"


@dataclass
class PlanningParticipant:
    """A user participating in a planning session."""
    user_id: str
    user_name: str
    role: str = "contributor"  # "owner" or "contributor"
    joined_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "user_name": self.user_name,
            "role": self.role,
            "joined_at": self.joined_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PlanningParticipant:
        return cls(
            user_id=data["user_id"],
            user_name=data["user_name"],
            role=data.get("role", "contributor"),
            joined_at=data.get("joined_at", time.time()),
        )


@dataclass
class UserInput:
    """A single input from a participant (goal, constraint, feedback)."""
    user_id: str
    user_name: str
    content: str
    input_type: str = "goal"  # "goal", "constraint", "feedback"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "user_name": self.user_name,
            "content": self.content,
            "input_type": self.input_type,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> UserInput:
        return cls(
            user_id=data["user_id"],
            user_name=data["user_name"],
            content=data["content"],
            input_type=data.get("input_type", "goal"),
            timestamp=data.get("timestamp", time.time()),
        )


@dataclass
class PlanningSessionState:
    """Full state for a collaborative planning session."""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    channel_id: str = ""
    title: str = ""
    phase: PlanningPhase = PlanningPhase.IDLE
    participants: List[PlanningParticipant] = field(default_factory=list)
    inputs: List[UserInput] = field(default_factory=list)
    feedback: List[UserInput] = field(default_factory=list)
    draft_plan: Optional[Dict[str, Any]] = None
    revision_count: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def get_owner(self) -> Optional[PlanningParticipant]:
        """Return the session owner."""
        for p in self.participants:
            if p.role == "owner":
                return p
        return None

    def get_participant(self, user_id: str) -> Optional[PlanningParticipant]:
        """Find a participant by user_id."""
        for p in self.participants:
            if p.user_id == user_id:
                return p
        return None

    def is_participant(self, user_id: str) -> bool:
        """Check if a user is already a participant."""
        return any(p.user_id == user_id for p in self.participants)

    def add_participant(self, user_id: str, user_name: str, role: str = "contributor") -> PlanningParticipant:
        """Add a participant if not already present."""
        existing = self.get_participant(user_id)
        if existing:
            return existing
        p = PlanningParticipant(user_id=user_id, user_name=user_name, role=role)
        self.participants.append(p)
        self.updated_at = time.time()
        return p

    def add_input(self, user_id: str, user_name: str, content: str, input_type: str = "goal") -> UserInput:
        """Record a user input and auto-join contributor."""
        self.add_participant(user_id, user_name)
        inp = UserInput(user_id=user_id, user_name=user_name, content=content, input_type=input_type)
        self.inputs.append(inp)
        self.updated_at = time.time()
        return inp

    def add_feedback(self, user_id: str, user_name: str, content: str) -> UserInput:
        """Record feedback during the REVIEWING phase."""
        fb = UserInput(user_id=user_id, user_name=user_name, content=content, input_type="feedback")
        self.feedback.append(fb)
        self.updated_at = time.time()
        return fb

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "channel_id": self.channel_id,
            "title": self.title,
            "phase": self.phase.value,
            "participants": [p.to_dict() for p in self.participants],
            "inputs": [i.to_dict() for i in self.inputs],
            "feedback": [f.to_dict() for f in self.feedback],
            "draft_plan": self.draft_plan,
            "revision_count": self.revision_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PlanningSessionState:
        return cls(
            session_id=data.get("session_id", str(uuid.uuid4())),
            channel_id=data.get("channel_id", ""),
            title=data.get("title", ""),
            phase=PlanningPhase(data.get("phase", "idle")),
            participants=[PlanningParticipant.from_dict(p) for p in data.get("participants", [])],
            inputs=[UserInput.from_dict(i) for i in data.get("inputs", [])],
            feedback=[UserInput.from_dict(f) for f in data.get("feedback", [])],
            draft_plan=data.get("draft_plan"),
            revision_count=data.get("revision_count", 0),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
        )
