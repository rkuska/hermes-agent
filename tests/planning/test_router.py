"""Tests for planning.router.PlanningRouter."""

import pytest
import asyncio
from planning.models import PlanningPhase
from planning.session import PlanningSessionManager
from planning.engine import PlanningEngine
from planning.router import PlanningRouter


@pytest.fixture
def router():
    mgr = PlanningSessionManager(session_db=None)
    engine = PlanningEngine(mgr)
    return PlanningRouter(mgr, engine)


class TestShouldIntercept:
    def test_plan_command_always_intercepted(self, router):
        assert router.should_intercept("/plan help", "ch1", "u1", "Alice")
        assert router.should_intercept("/plan start Build API", "ch1", "u1", "Alice")

    def test_no_active_session_not_intercepted(self, router):
        assert not router.should_intercept("hello", "ch1", "u1", "Alice")

    def test_active_collecting_intercepts_text(self, router):
        router.session_manager.start_session("ch1", "Plan", "u1", "Alice")
        assert router.should_intercept("Build the frontend", "ch1", "u2", "Bob")

    def test_other_commands_not_intercepted(self, router):
        router.session_manager.start_session("ch1", "Plan", "u1", "Alice")
        assert not router.should_intercept("/reset", "ch1", "u1", "Alice")


class TestCommandHandling:
    @pytest.mark.asyncio
    async def test_start(self, router):
        sent = []

        async def send(text):
            sent.append(text)

        result = await router.handle(
            "/plan start Build API", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=send,
        )
        assert "Planning session started" in result
        assert router.session_manager.has_active_session("ch1")

    @pytest.mark.asyncio
    async def test_start_no_title(self, router):
        result = await router.handle(
            "/plan start", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_cancel(self, router):
        router.session_manager.start_session("ch1", "Plan", "u1", "Alice")
        result = await router.handle(
            "/plan cancel", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "cancelled" in result.lower()

    @pytest.mark.asyncio
    async def test_status(self, router):
        router.session_manager.start_session("ch1", "My Plan", "u1", "Alice")
        result = await router.handle(
            "/plan status", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "My Plan" in result

    @pytest.mark.asyncio
    async def test_help(self, router):
        result = await router.handle(
            "/plan help", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "Planning Commands" in result

    @pytest.mark.asyncio
    async def test_free_form_input_during_collecting(self, router):
        router.session_manager.start_session("ch1", "Plan", "u1", "Alice")
        result = await router.handle(
            "Build the REST API with JWT auth", "ch1", "u2", "Bob",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "Noted input" in result
        state = router.session_manager.get_session("ch1")
        assert len(state.inputs) == 1

    @pytest.mark.asyncio
    async def test_unknown_subcommand(self, router):
        result = await router.handle(
            "/plan foobar", "ch1", "u1", "Alice",
            run_agent_fn=None, send_fn=lambda t: None,
        )
        assert "Unknown subcommand" in result
