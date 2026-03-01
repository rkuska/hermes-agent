"""Tests for planning.session.PlanningSessionManager."""

import pytest
from planning.models import PlanningPhase
from planning.session import PlanningSessionManager


@pytest.fixture
def mgr():
    """Create a PlanningSessionManager with no DB backend."""
    return PlanningSessionManager(session_db=None)


class TestSessionLifecycle:
    def test_start_session(self, mgr):
        state = mgr.start_session("ch1", "Build API", "user1", "Alice")
        assert state.phase == PlanningPhase.COLLECTING
        assert state.title == "Build API"
        assert state.is_participant("user1")
        assert state.get_owner().user_name == "Alice"

    def test_start_duplicate_raises(self, mgr):
        mgr.start_session("ch1", "Plan A", "u1", "Alice")
        with pytest.raises(ValueError, match="already active"):
            mgr.start_session("ch1", "Plan B", "u2", "Bob")

    def test_cancel_session(self, mgr):
        mgr.start_session("ch1", "Plan A", "u1", "Alice")
        state = mgr.cancel_session("ch1")
        assert state.phase == PlanningPhase.CANCELLED

    def test_cancel_nonexistent_returns_none(self, mgr):
        assert mgr.cancel_session("ch1") is None

    def test_has_active_session(self, mgr):
        assert not mgr.has_active_session("ch1")
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        assert mgr.has_active_session("ch1")


class TestPhaseTransitions:
    def test_collecting_to_synthesizing(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        state = mgr.transition_to("ch1", PlanningPhase.SYNTHESIZING)
        assert state.phase == PlanningPhase.SYNTHESIZING

    def test_illegal_transition_raises(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        with pytest.raises(ValueError, match="Cannot transition"):
            mgr.transition_to("ch1", PlanningPhase.REVIEWING)

    def test_full_happy_path(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        mgr.transition_to("ch1", PlanningPhase.SYNTHESIZING)
        mgr.transition_to("ch1", PlanningPhase.REVIEWING)
        mgr.transition_to("ch1", PlanningPhase.FINALIZED)
        state = mgr.get_session("ch1")
        assert state.phase == PlanningPhase.FINALIZED

    def test_revision_increments_count(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        mgr.transition_to("ch1", PlanningPhase.SYNTHESIZING)
        mgr.transition_to("ch1", PlanningPhase.REVIEWING)
        mgr.transition_to("ch1", PlanningPhase.REVISING)
        state = mgr.get_session("ch1")
        assert state.revision_count == 1


class TestInputAndFeedback:
    def test_add_input(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        state = mgr.add_input("ch1", "u2", "Bob", "Build the API")
        assert len(state.inputs) == 1
        assert state.is_participant("u2")

    def test_add_input_wrong_phase_raises(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        mgr.transition_to("ch1", PlanningPhase.SYNTHESIZING)
        with pytest.raises(ValueError, match="COLLECTING"):
            mgr.add_input("ch1", "u2", "Bob", "Too late")

    def test_add_feedback(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        mgr.transition_to("ch1", PlanningPhase.SYNTHESIZING)
        mgr.transition_to("ch1", PlanningPhase.REVIEWING)
        state = mgr.add_feedback("ch1", "u1", "Alice", "Needs more detail")
        assert len(state.feedback) == 1

    def test_add_feedback_wrong_phase_raises(self, mgr):
        mgr.start_session("ch1", "Plan", "u1", "Alice")
        with pytest.raises(ValueError, match="REVIEWING"):
            mgr.add_feedback("ch1", "u1", "Alice", "Feedback")


class TestContextAssembly:
    def test_build_agent_context(self, mgr):
        mgr.start_session("ch1", "Build API", "u1", "Alice")
        mgr.add_input("ch1", "u1", "Alice", "REST API with auth")
        mgr.add_input("ch1", "u2", "Bob", "Use PostgreSQL")
        ctx = mgr.build_agent_context("ch1")
        assert "Build API" in ctx
        assert "Alice" in ctx
        assert "Bob" in ctx
        assert "REST API with auth" in ctx
        assert "Use PostgreSQL" in ctx

    def test_empty_context(self, mgr):
        assert mgr.build_agent_context("nonexistent") == ""
