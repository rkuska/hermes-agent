"""
Planning session manager.

Handles CRUD for planning sessions, participant/input management,
phase transitions, and context assembly for the agent. Persists
sessions to the existing SQLite database via hermes_state.SessionDB.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional

from planning.config import load_planning_config
from planning.models import (
    PlanningPhase,
    PlanningSessionState,
)

logger = logging.getLogger(__name__)


class PlanningSessionManager:
    """
    Manages the lifecycle of collaborative planning sessions.

    One instance per GatewayRunner. Sessions are keyed by channel_id
    so multiple users in the same channel share a single planning context.
    """

    def __init__(self, session_db=None):
        # In-memory index: channel_id -> PlanningSessionState
        self._sessions: Dict[str, PlanningSessionState] = {}
        self._session_db = session_db
        self._config = load_planning_config()

        # Restore active sessions from DB on startup
        self._restore_from_db()

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def start_session(
        self,
        channel_id: str,
        title: str,
        owner_id: str,
        owner_name: str,
    ) -> PlanningSessionState:
        """Create a new planning session for a channel.

        Raises ValueError if a session is already active in the channel.
        """
        existing = self._sessions.get(channel_id)
        if existing and existing.phase not in (PlanningPhase.FINALIZED, PlanningPhase.CANCELLED):
            raise ValueError(
                f"A planning session is already active in this channel "
                f"(phase: {existing.phase.value}). Use `/plan cancel` first."
            )

        if len(self._active_count()) >= self._config.get("max_concurrent_sessions", 5):
            raise ValueError("Maximum number of concurrent planning sessions reached.")

        state = PlanningSessionState(
            channel_id=channel_id,
            title=title,
            phase=PlanningPhase.COLLECTING,
        )
        state.add_participant(owner_id, owner_name, role="owner")
        self._sessions[channel_id] = state
        self._persist(state)
        return state

    def cancel_session(self, channel_id: str) -> Optional[PlanningSessionState]:
        """Cancel the active planning session in a channel."""
        state = self._sessions.get(channel_id)
        if not state or state.phase in (PlanningPhase.FINALIZED, PlanningPhase.CANCELLED):
            return None
        state.phase = PlanningPhase.CANCELLED
        state.updated_at = time.time()
        self._persist(state)
        return state

    def get_session(self, channel_id: str) -> Optional[PlanningSessionState]:
        """Get the active session for a channel."""
        return self._sessions.get(channel_id)

    def has_active_session(self, channel_id: str) -> bool:
        """Check if a channel has a non-terminal planning session."""
        state = self._sessions.get(channel_id)
        if not state:
            return False
        return state.phase not in (PlanningPhase.IDLE, PlanningPhase.FINALIZED, PlanningPhase.CANCELLED)

    # ------------------------------------------------------------------
    # Phase transitions
    # ------------------------------------------------------------------

    def transition_to(self, channel_id: str, phase: PlanningPhase) -> PlanningSessionState:
        """Advance the session to a new phase.

        Validates legal transitions per the state machine.
        """
        state = self._sessions.get(channel_id)
        if not state:
            raise ValueError("No active planning session in this channel.")

        legal = _LEGAL_TRANSITIONS.get(state.phase, set())
        if phase not in legal:
            raise ValueError(
                f"Cannot transition from {state.phase.value} to {phase.value}."
            )

        state.phase = phase
        state.updated_at = time.time()

        if phase == PlanningPhase.REVISING:
            state.revision_count += 1

        self._persist(state)
        return state

    # ------------------------------------------------------------------
    # Input & feedback
    # ------------------------------------------------------------------

    def add_input(
        self,
        channel_id: str,
        user_id: str,
        user_name: str,
        content: str,
        input_type: str = "goal",
    ) -> PlanningSessionState:
        """Record user input during the COLLECTING phase."""
        state = self._sessions.get(channel_id)
        if not state:
            raise ValueError("No active planning session in this channel.")
        if state.phase != PlanningPhase.COLLECTING:
            raise ValueError(
                f"Cannot add input in phase {state.phase.value}. "
                f"Session must be in COLLECTING phase."
            )

        # Auto-join
        if self._config.get("auto_join", True):
            state.add_participant(user_id, user_name)

        state.add_input(user_id, user_name, content, input_type)
        self._persist(state)
        return state

    def add_feedback(
        self,
        channel_id: str,
        user_id: str,
        user_name: str,
        content: str,
    ) -> PlanningSessionState:
        """Record feedback during the REVIEWING phase."""
        state = self._sessions.get(channel_id)
        if not state:
            raise ValueError("No active planning session in this channel.")
        if state.phase != PlanningPhase.REVIEWING:
            raise ValueError(
                f"Cannot add feedback in phase {state.phase.value}. "
                f"Session must be in REVIEWING phase."
            )

        state.add_feedback(user_id, user_name, content)
        self._persist(state)
        return state

    def set_draft_plan(self, channel_id: str, plan: Dict[str, Any]) -> PlanningSessionState:
        """Store the synthesized plan draft."""
        state = self._sessions.get(channel_id)
        if not state:
            raise ValueError("No active planning session in this channel.")
        state.draft_plan = plan
        state.updated_at = time.time()
        self._persist(state)
        return state

    # ------------------------------------------------------------------
    # Context assembly (for the AIAgent)
    # ------------------------------------------------------------------

    def build_agent_context(self, channel_id: str) -> str:
        """Assemble a structured prompt for the AI agent with all session inputs."""
        state = self._sessions.get(channel_id)
        if not state:
            return ""

        lines = [
            f"## Collaborative Planning Session: {state.title}",
            f"Phase: {state.phase.value}",
            f"Participants: {len(state.participants)}",
            "",
        ]

        # Group inputs by user
        user_inputs: Dict[str, List[str]] = {}
        for inp in state.inputs:
            key = inp.user_name
            user_inputs.setdefault(key, []).append(
                f"- [{inp.input_type}] {inp.content}"
            )

        lines.append("### Inputs by Participant")
        for user_name, items in user_inputs.items():
            lines.append(f"\n**{user_name}:**")
            lines.extend(items)

        # Include feedback if in reviewing/revising
        if state.feedback and state.phase in (PlanningPhase.REVIEWING, PlanningPhase.REVISING):
            lines.append("\n### Feedback")
            for fb in state.feedback:
                lines.append(f"- **{fb.user_name}:** {fb.content}")

        # Include draft plan if exists
        if state.draft_plan:
            lines.append("\n### Current Draft Plan")
            lines.append(f"```json\n{json.dumps(state.draft_plan, indent=2)}\n```")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _persist(self, state: PlanningSessionState) -> None:
        """Save session state to the SQLite database."""
        if not self._session_db:
            return
        try:
            self._session_db.save_planning_session(state.session_id, state.to_dict())
        except Exception as e:
            logger.warning("Failed to persist planning session %s: %s", state.session_id, e)

    def _restore_from_db(self) -> None:
        """Load active planning sessions from the database on startup."""
        if not self._session_db:
            return
        try:
            rows = self._session_db.load_active_planning_sessions()
            for row in rows:
                state = PlanningSessionState.from_dict(row)
                if state.phase not in (PlanningPhase.FINALIZED, PlanningPhase.CANCELLED):
                    self._sessions[state.channel_id] = state
            if rows:
                logger.info("Restored %d active planning session(s)", len(rows))
        except Exception as e:
            logger.debug("Could not restore planning sessions: %s", e)

    def _active_count(self) -> List[PlanningSessionState]:
        """Return list of non-terminal sessions."""
        return [
            s for s in self._sessions.values()
            if s.phase not in (PlanningPhase.IDLE, PlanningPhase.FINALIZED, PlanningPhase.CANCELLED)
        ]


# Legal state transitions
_LEGAL_TRANSITIONS: Dict[PlanningPhase, set] = {
    PlanningPhase.IDLE: {PlanningPhase.COLLECTING},
    PlanningPhase.COLLECTING: {PlanningPhase.SYNTHESIZING, PlanningPhase.CANCELLED},
    PlanningPhase.SYNTHESIZING: {PlanningPhase.REVIEWING, PlanningPhase.CANCELLED},
    PlanningPhase.REVIEWING: {PlanningPhase.REVISING, PlanningPhase.FINALIZED, PlanningPhase.CANCELLED},
    PlanningPhase.REVISING: {PlanningPhase.REVIEWING, PlanningPhase.CANCELLED},
    PlanningPhase.FINALIZED: set(),
    PlanningPhase.CANCELLED: set(),
}
