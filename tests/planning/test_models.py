"""Tests for planning.models data structures."""

import time
import pytest
from planning.models import (
    PlanningPhase,
    PlanningParticipant,
    UserInput,
    PlanningSessionState,
)


class TestPlanningPhase:
    def test_enum_values(self):
        assert PlanningPhase.IDLE.value == "idle"
        assert PlanningPhase.COLLECTING.value == "collecting"
        assert PlanningPhase.SYNTHESIZING.value == "synthesizing"
        assert PlanningPhase.REVIEWING.value == "reviewing"
        assert PlanningPhase.REVISING.value == "revising"
        assert PlanningPhase.FINALIZED.value == "finalized"
        assert PlanningPhase.CANCELLED.value == "cancelled"

    def test_from_string(self):
        assert PlanningPhase("collecting") == PlanningPhase.COLLECTING


class TestPlanningParticipant:
    def test_create(self):
        p = PlanningParticipant(user_id="123", user_name="Alice")
        assert p.user_id == "123"
        assert p.user_name == "Alice"
        assert p.role == "contributor"

    def test_roundtrip(self):
        p = PlanningParticipant(user_id="123", user_name="Alice", role="owner")
        d = p.to_dict()
        p2 = PlanningParticipant.from_dict(d)
        assert p2.user_id == p.user_id
        assert p2.user_name == p.user_name
        assert p2.role == p.role


class TestUserInput:
    def test_create(self):
        inp = UserInput(user_id="1", user_name="Bob", content="Build the API")
        assert inp.content == "Build the API"
        assert inp.input_type == "goal"

    def test_roundtrip(self):
        inp = UserInput(user_id="1", user_name="Bob", content="fast", input_type="constraint")
        d = inp.to_dict()
        inp2 = UserInput.from_dict(d)
        assert inp2.content == inp.content
        assert inp2.input_type == "constraint"


class TestPlanningSessionState:
    def test_create_default(self):
        state = PlanningSessionState()
        assert state.phase == PlanningPhase.IDLE
        assert state.participants == []
        assert state.inputs == []

    def test_add_participant(self):
        state = PlanningSessionState()
        p = state.add_participant("1", "Alice", role="owner")
        assert p.role == "owner"
        assert state.is_participant("1")
        # Adding again returns existing
        p2 = state.add_participant("1", "Alice")
        assert p2 is p

    def test_add_input_auto_joins(self):
        state = PlanningSessionState(phase=PlanningPhase.COLLECTING)
        state.add_input("1", "Alice", "Build frontend")
        assert state.is_participant("1")
        assert len(state.inputs) == 1
        assert state.inputs[0].content == "Build frontend"

    def test_add_feedback(self):
        state = PlanningSessionState(phase=PlanningPhase.REVIEWING)
        state.add_feedback("1", "Alice", "Needs more detail on API")
        assert len(state.feedback) == 1

    def test_get_owner(self):
        state = PlanningSessionState()
        state.add_participant("1", "Alice", role="owner")
        state.add_participant("2", "Bob")
        owner = state.get_owner()
        assert owner is not None
        assert owner.user_name == "Alice"

    def test_roundtrip(self):
        state = PlanningSessionState(
            channel_id="ch1",
            title="Test Plan",
            phase=PlanningPhase.COLLECTING,
        )
        state.add_participant("1", "Alice", role="owner")
        state.add_input("2", "Bob", "Build API")
        d = state.to_dict()

        state2 = PlanningSessionState.from_dict(d)
        assert state2.channel_id == "ch1"
        assert state2.title == "Test Plan"
        assert state2.phase == PlanningPhase.COLLECTING
        assert len(state2.participants) == 2
        assert len(state2.inputs) == 1
