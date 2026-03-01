"""
Planning command router.

Intercepts /plan commands and messages in active planning sessions,
dispatches to the PlanningEngine, and returns formatted responses.
Integrates with the gateway message flow via should_intercept().
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from planning.engine import PlanningEngine
from planning.models import PlanningPhase
from planning.output import PlanFormatter
from planning.session import PlanningSessionManager

logger = logging.getLogger(__name__)

# Subcommand aliases
_START_ALIASES = {"start", "new", "begin"}
_SYNTHESIZE_ALIASES = {"synthesize", "synth", "generate", "create"}
_APPROVE_ALIASES = {"approve", "finalize", "done", "accept"}
_REVISE_ALIASES = {"revise", "update", "change", "edit"}
_CANCEL_ALIASES = {"cancel", "abort", "stop"}
_STATUS_ALIASES = {"status", "info", "show"}
_HELP_ALIASES = {"help", "?"}


class PlanningRouter:
    """Routes /plan commands and active-session messages to the planning engine."""

    def __init__(
        self,
        session_manager: PlanningSessionManager,
        engine: PlanningEngine,
    ):
        self.session_manager = session_manager
        self.engine = engine

    def should_intercept(
        self,
        text: str,
        channel_id: str,
        user_id: str,
        user_name: str,
    ) -> bool:
        """Check if a message should be intercepted by the planning system.

        Returns True for:
        1. Any /plan command
        2. Non-command messages in channels with an active COLLECTING or REVIEWING session
        """
        # /plan command always intercepted
        if text.strip().lower().startswith("/plan"):
            return True

        # Check for active session that accepts free-form input
        state = self.session_manager.get_session(channel_id)
        if not state:
            return False

        # Only intercept non-command messages during input-accepting phases
        if text.strip().startswith("/"):
            return False

        return state.phase in (PlanningPhase.COLLECTING, PlanningPhase.REVIEWING)

    async def handle(
        self,
        text: str,
        channel_id: str,
        user_id: str,
        user_name: str,
        run_agent_fn: Callable,
        send_fn: Callable,
        send_dm_fn: Optional[Callable] = None,
    ) -> Optional[str]:
        """Handle a planning-related message.

        Args:
            text: The message text.
            channel_id: Discord channel ID.
            user_id: Discord user ID.
            user_name: Discord display name.
            run_agent_fn: Async callable to run the AI agent.
            send_fn: Async callable to send a message to the channel.
            send_dm_fn: Async callable to DM a user: send_dm_fn(user_id, text).

        Returns:
            Response text, or None if handled via send_fn.
        """
        stripped = text.strip()

        # Parse /plan subcommand
        if stripped.lower().startswith("/plan"):
            return await self._handle_command(
                stripped, channel_id, user_id, user_name,
                run_agent_fn, send_fn, send_dm_fn,
            )

        # Free-form input in active session
        state = self.session_manager.get_session(channel_id)
        if not state:
            return None

        if state.phase == PlanningPhase.COLLECTING:
            try:
                self.session_manager.add_input(channel_id, user_id, user_name, stripped)
                return f"Noted input from **{user_name}**. Use `/plan synthesize` when ready."
            except ValueError as e:
                return str(e)

        if state.phase == PlanningPhase.REVIEWING:
            try:
                self.session_manager.add_feedback(channel_id, user_id, user_name, stripped)
                return f"Feedback from **{user_name}** recorded. Use `/plan revise` to incorporate."
            except ValueError as e:
                return str(e)

        return None

    async def _handle_command(
        self,
        text: str,
        channel_id: str,
        user_id: str,
        user_name: str,
        run_agent_fn: Callable,
        send_fn: Callable,
        send_dm_fn: Optional[Callable],
    ) -> Optional[str]:
        """Parse and dispatch a /plan subcommand."""
        parts = text.split(maxsplit=2)
        # parts[0] = "/plan", parts[1] = subcommand, parts[2] = args
        subcommand = parts[1].lower() if len(parts) > 1 else "help"
        args = parts[2] if len(parts) > 2 else ""

        if subcommand in _START_ALIASES:
            return self._cmd_start(channel_id, user_id, user_name, args)

        if subcommand in _SYNTHESIZE_ALIASES:
            return await self._cmd_synthesize(channel_id, run_agent_fn, send_fn)

        if subcommand in _APPROVE_ALIASES:
            return await self._cmd_approve(channel_id, send_fn, send_dm_fn)

        if subcommand in _REVISE_ALIASES:
            return await self._cmd_revise(channel_id, run_agent_fn, send_fn)

        if subcommand in _CANCEL_ALIASES:
            return self._cmd_cancel(channel_id, user_id)

        if subcommand in _STATUS_ALIASES:
            return self._cmd_status(channel_id)

        if subcommand in _HELP_ALIASES:
            return self._cmd_help()

        return f"Unknown subcommand: `{subcommand}`. Use `/plan help` for available commands."

    # ------------------------------------------------------------------
    # Subcommand handlers
    # ------------------------------------------------------------------

    def _cmd_start(self, channel_id: str, user_id: str, user_name: str, title: str) -> str:
        """Start a new planning session."""
        if not title.strip():
            return "Usage: `/plan start <title>`\nExample: `/plan start Build REST API`"

        try:
            state = self.session_manager.start_session(channel_id, title.strip(), user_id, user_name)
            return (
                f"📋 **Planning session started: {state.title}**\n"
                f"Phase: `collecting`\n\n"
                f"Participants can now share their goals and constraints.\n"
                f"When ready, use `/plan synthesize` to generate the plan."
            )
        except ValueError as e:
            return f"Cannot start session: {e}"

    async def _cmd_synthesize(self, channel_id: str, run_agent_fn, send_fn) -> Optional[str]:
        """Synthesize collected inputs into a plan."""
        await send_fn("🔄 Synthesizing plan from all participant inputs...")

        result = await self.engine.synthesize(channel_id, run_agent_fn)

        if "error" in result:
            return f"Synthesis failed: {result['error']}"

        # Send formatted plan messages
        for msg in result.get("formatted", []):
            await send_fn(msg)

        return (
            "\n👀 **Plan is ready for review!**\n"
            "Share feedback, then use:\n"
            "- `/plan revise` — incorporate feedback\n"
            "- `/plan approve` — finalize the plan"
        )

    async def _cmd_approve(self, channel_id: str, send_fn, send_dm_fn) -> Optional[str]:
        """Finalize the plan."""
        result = self.engine.finalize(channel_id)

        if "error" in result:
            return f"Cannot finalize: {result['error']}"

        # Post full plan to channel
        for msg in result.get("formatted", []):
            await send_fn(msg)

        # DM per-user summaries
        if send_dm_fn and result.get("user_summaries"):
            for uid, summary in result["user_summaries"].items():
                try:
                    await send_dm_fn(uid, summary)
                except Exception as e:
                    logger.warning("Failed to DM user %s: %s", uid, e)

        return "✅ **Plan finalized!** Per-user task summaries have been sent via DM."

    async def _cmd_revise(self, channel_id: str, run_agent_fn, send_fn) -> Optional[str]:
        """Revise the plan based on feedback."""
        state = self.session_manager.get_session(channel_id)
        if not state or not state.feedback:
            return "No feedback to incorporate. Share your feedback, then use `/plan revise`."

        await send_fn("✏️ Revising plan based on feedback...")

        result = await self.engine.revise(channel_id, run_agent_fn)

        if "error" in result:
            return f"Revision failed: {result['error']}"

        for msg in result.get("formatted", []):
            await send_fn(msg)

        max_rev = self.engine._config.get("max_revisions", 3)
        remaining = max_rev - (state.revision_count if state else 0)

        return (
            f"\n👀 **Revised plan ready for review!** ({remaining} revision(s) remaining)\n"
            "Share feedback, then use:\n"
            "- `/plan revise` — incorporate more feedback\n"
            "- `/plan approve` — finalize the plan"
        )

    def _cmd_cancel(self, channel_id: str, user_id: str) -> str:
        """Cancel the planning session."""
        state = self.session_manager.cancel_session(channel_id)
        if state:
            return f"❌ Planning session **{state.title}** has been cancelled."
        return "No active planning session to cancel."

    def _cmd_status(self, channel_id: str) -> str:
        """Show planning session status."""
        state = self.session_manager.get_session(channel_id)
        if not state:
            return "No active planning session in this channel."
        return PlanFormatter.format_status(state.to_dict())

    def _cmd_help(self) -> str:
        """Show planning help text."""
        return (
            "📋 **Planning Commands**\n\n"
            "`/plan start <title>` — Start a new planning session\n"
            "`/plan synthesize` — Generate plan from collected inputs\n"
            "`/plan approve` — Finalize the current plan\n"
            "`/plan revise` — Revise plan based on feedback\n"
            "`/plan cancel` — Cancel the planning session\n"
            "`/plan status` — Show session status\n"
            "`/plan help` — Show this message\n\n"
            "**How it works:**\n"
            "1. Start a session with `/plan start`\n"
            "2. Participants type their goals and constraints\n"
            "3. Use `/plan synthesize` to generate the plan\n"
            "4. Review, provide feedback, and `/plan revise` as needed\n"
            "5. `/plan approve` to finalize and get per-user task summaries"
        )
