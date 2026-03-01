"""
Planning workflow engine.

Bridges the PlanningSessionManager state with the AIAgent. Handles
the synthesize, revise, and finalize flows by building structured
prompts and extracting JSON plan output from the agent's response.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

from planning.config import load_planning_config
from planning.models import PlanningPhase, PlanningSessionState
from planning.output import PlanFormatter, parse_structured_plan
from planning.session import PlanningSessionManager

logger = logging.getLogger(__name__)

# JSON schema description for the plan structure the agent should output
PLAN_OUTPUT_SCHEMA = """\
Output a JSON object with this structure:
{
  "title": "Plan title",
  "summary": "Executive summary (2-3 sentences)",
  "milestones": [
    {
      "title": "Milestone name",
      "description": "What this achieves",
      "tasks": [
        {
          "title": "Task title",
          "description": "Task details",
          "assignee": "username of responsible person",
          "priority": "low|medium|high|critical",
          "dependencies": ["other task titles this depends on"]
        }
      ]
    }
  ],
  "risks": [
    {
      "description": "Risk description",
      "impact": "low|medium|high",
      "mitigation": "How to address"
    }
  ],
  "user_plans": [
    {
      "user_name": "participant username",
      "user_id": "participant id",
      "tasks": [... tasks assigned to this user ...],
      "summary": "Personalized summary for this user"
    }
  ],
  "notes": "Additional assumptions or notes"
}
"""


class PlanningEngine:
    """Orchestrates planning phases by calling the AIAgent."""

    def __init__(self, session_manager: PlanningSessionManager):
        self.session_manager = session_manager
        self._config = load_planning_config()

    async def synthesize(
        self,
        channel_id: str,
        run_agent_fn,
    ) -> Dict[str, Any]:
        """Synthesize all collected inputs into a structured plan.

        Args:
            channel_id: The Discord channel ID.
            run_agent_fn: Async callable that runs the agent with a message
                         and returns the response text. Signature:
                         async def run_agent_fn(message: str) -> str

        Returns:
            Dict with "plan" (parsed plan dict) and "formatted" (list of
            Discord messages), or "error" key on failure.
        """
        state = self.session_manager.get_session(channel_id)
        if not state:
            return {"error": "No active planning session."}

        if not state.inputs:
            return {"error": "No inputs collected yet. Ask participants to share their goals first."}

        # Transition to SYNTHESIZING
        try:
            self.session_manager.transition_to(channel_id, PlanningPhase.SYNTHESIZING)
        except ValueError as e:
            return {"error": str(e)}

        # Build the synthesis prompt
        context = self.session_manager.build_agent_context(channel_id)
        prompt = self._build_synthesis_prompt(state, context)

        # Run the agent
        try:
            response_text = await run_agent_fn(prompt)
        except Exception as e:
            logger.error("Agent synthesis failed: %s", e)
            # Roll back to COLLECTING on failure
            try:
                state.phase = PlanningPhase.COLLECTING
                state = self.session_manager._sessions[channel_id]
                state.phase = PlanningPhase.COLLECTING
            except Exception:
                pass
            return {"error": f"Synthesis failed: {e}"}

        # Extract JSON plan from agent response
        plan_data = self._extract_plan_json(response_text)
        if not plan_data:
            # Try treating the whole response as the plan
            plan_data = {
                "title": state.title,
                "summary": response_text[:500],
                "milestones": [],
                "risks": [],
                "user_plans": [],
                "notes": "Plan could not be parsed into structured format. Raw output above.",
            }

        # Store draft and transition to REVIEWING
        self.session_manager.set_draft_plan(channel_id, plan_data)
        self.session_manager.transition_to(channel_id, PlanningPhase.REVIEWING)

        formatted = PlanFormatter.format_full_plan(plan_data)
        return {"plan": plan_data, "formatted": formatted}

    async def revise(
        self,
        channel_id: str,
        run_agent_fn,
    ) -> Dict[str, Any]:
        """Revise the plan based on collected feedback.

        Returns same structure as synthesize().
        """
        state = self.session_manager.get_session(channel_id)
        if not state:
            return {"error": "No active planning session."}

        max_revisions = self._config.get("max_revisions", 3)
        if state.revision_count >= max_revisions:
            return {
                "error": f"Maximum revisions ({max_revisions}) reached. "
                         f"Use `/plan approve` to finalize or `/plan cancel` to abort."
            }

        if not state.feedback:
            return {"error": "No feedback to incorporate. Participants should share feedback first."}

        # Transition to REVISING
        try:
            self.session_manager.transition_to(channel_id, PlanningPhase.REVISING)
        except ValueError as e:
            return {"error": str(e)}

        # Build revision prompt
        context = self.session_manager.build_agent_context(channel_id)
        prompt = self._build_revision_prompt(state, context)

        try:
            response_text = await run_agent_fn(prompt)
        except Exception as e:
            logger.error("Agent revision failed: %s", e)
            return {"error": f"Revision failed: {e}"}

        # Extract updated plan
        plan_data = self._extract_plan_json(response_text)
        if not plan_data:
            plan_data = state.draft_plan or {}
            plan_data["notes"] = (plan_data.get("notes", "") +
                                  f"\n\nRevision {state.revision_count} response: {response_text[:500]}")

        # Store updated draft, clear feedback, return to REVIEWING
        self.session_manager.set_draft_plan(channel_id, plan_data)
        state.feedback.clear()
        self.session_manager.transition_to(channel_id, PlanningPhase.REVIEWING)

        formatted = PlanFormatter.format_full_plan(plan_data)
        return {"plan": plan_data, "formatted": formatted}

    def finalize(self, channel_id: str) -> Dict[str, Any]:
        """Finalize the plan. Returns formatted plan + per-user summaries."""
        state = self.session_manager.get_session(channel_id)
        if not state:
            return {"error": "No active planning session."}

        if not state.draft_plan:
            return {"error": "No draft plan to finalize. Run `/plan synthesize` first."}

        try:
            self.session_manager.transition_to(channel_id, PlanningPhase.FINALIZED)
        except ValueError as e:
            return {"error": str(e)}

        plan_data = state.draft_plan
        formatted = PlanFormatter.format_full_plan(plan_data)

        # Build per-user summaries
        user_summaries = {}
        for up in plan_data.get("user_plans", []):
            uid = up.get("user_id", "")
            if uid:
                user_summaries[uid] = PlanFormatter.format_user_summary(up)

        return {
            "plan": plan_data,
            "formatted": formatted,
            "user_summaries": user_summaries,
        }

    # ------------------------------------------------------------------
    # Prompt builders
    # ------------------------------------------------------------------

    def _build_synthesis_prompt(self, state: PlanningSessionState, context: str) -> str:
        """Build the prompt for plan synthesis."""
        participant_list = ", ".join(
            f"{p.user_name} ({p.role})" for p in state.participants
        )
        return (
            f"You are a collaborative planning facilitator. Multiple users have "
            f"contributed goals and constraints for a shared plan.\n\n"
            f"**Plan Title:** {state.title}\n"
            f"**Participants:** {participant_list}\n\n"
            f"{context}\n\n"
            f"**Your task:** Synthesize all participant inputs into a single, "
            f"coherent, actionable plan. Assign tasks to specific participants "
            f"based on their stated goals and expertise. Identify risks and "
            f"dependencies between tasks.\n\n"
            f"IMPORTANT: You must respond with ONLY a valid JSON object. "
            f"Do not include markdown code fences or any other text.\n\n"
            f"{PLAN_OUTPUT_SCHEMA}"
        )

    def _build_revision_prompt(self, state: PlanningSessionState, context: str) -> str:
        """Build the prompt for plan revision based on feedback."""
        feedback_lines = "\n".join(
            f"- **{fb.user_name}:** {fb.content}" for fb in state.feedback
        )
        return (
            f"You are revising a collaborative plan based on participant feedback.\n\n"
            f"**Plan Title:** {state.title}\n"
            f"**Revision #{state.revision_count + 1}**\n\n"
            f"### Current Plan\n"
            f"```json\n{json.dumps(state.draft_plan, indent=2)}\n```\n\n"
            f"### Feedback to Incorporate\n"
            f"{feedback_lines}\n\n"
            f"**Your task:** Update the plan to address the feedback while "
            f"maintaining coherence. Keep changes focused on the feedback items.\n\n"
            f"IMPORTANT: You must respond with ONLY a valid JSON object. "
            f"Do not include markdown code fences or any other text.\n\n"
            f"{PLAN_OUTPUT_SCHEMA}"
        )

    # ------------------------------------------------------------------
    # JSON extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_plan_json(text: str) -> Optional[Dict[str, Any]]:
        """Extract a JSON plan from the agent's response text.

        Handles responses with or without markdown code fences.
        """
        if not text:
            return None

        # Try direct JSON parse first
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        # Try extracting from code fences
        import re
        patterns = [
            r'```json\s*\n(.*?)\n\s*```',
            r'```\s*\n(.*?)\n\s*```',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(1).strip())
                except json.JSONDecodeError:
                    continue

        # Try finding first { to last }
        first_brace = text.find('{')
        last_brace = text.rfind('}')
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            try:
                return json.loads(text[first_brace:last_brace + 1])
            except json.JSONDecodeError:
                pass

        return None
