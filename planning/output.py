"""
Structured plan output models and Discord markdown formatter.

Uses Pydantic for plan validation and PlanFormatter for rendering
to Discord-friendly markdown with per-user task summaries.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

try:
    from pydantic import BaseModel, Field
    PYDANTIC_AVAILABLE = True
except ImportError:
    PYDANTIC_AVAILABLE = False
    # Fallback: use simple dicts if pydantic not installed
    BaseModel = object
    Field = lambda *a, **kw: None  # noqa: E731


# =========================================================================
# Pydantic models for structured plan output
# =========================================================================

if PYDANTIC_AVAILABLE:
    class Task(BaseModel):
        """A single actionable task in the plan."""
        title: str = Field(description="Short task title")
        description: str = Field(default="", description="Task details")
        assignee: str = Field(default="", description="Username of responsible person")
        priority: str = Field(default="medium", description="low/medium/high/critical")
        dependencies: List[str] = Field(default_factory=list, description="Task titles this depends on")

    class Milestone(BaseModel):
        """A project milestone grouping related tasks."""
        title: str = Field(description="Milestone name")
        description: str = Field(default="", description="What this milestone achieves")
        tasks: List[Task] = Field(default_factory=list)

    class Risk(BaseModel):
        """An identified risk with mitigation strategy."""
        description: str = Field(description="Risk description")
        impact: str = Field(default="medium", description="low/medium/high")
        mitigation: str = Field(default="", description="How to address this risk")

    class UserPlan(BaseModel):
        """Per-user task summary for DM delivery."""
        user_name: str
        user_id: str
        tasks: List[Task] = Field(default_factory=list)
        summary: str = Field(default="", description="Personalized summary")

    class StructuredPlan(BaseModel):
        """The full structured plan output from the AI agent."""
        title: str = Field(description="Plan title")
        summary: str = Field(default="", description="Executive summary")
        milestones: List[Milestone] = Field(default_factory=list)
        risks: List[Risk] = Field(default_factory=list)
        user_plans: List[UserPlan] = Field(default_factory=list)
        notes: str = Field(default="", description="Additional notes or assumptions")
else:
    # Stubs when pydantic is unavailable
    Task = dict
    Milestone = dict
    Risk = dict
    UserPlan = dict
    StructuredPlan = dict


def parse_structured_plan(data: Dict[str, Any]) -> Optional[Any]:
    """Parse a dict into a StructuredPlan, returning None on failure."""
    if not PYDANTIC_AVAILABLE:
        return data  # Return raw dict as fallback
    try:
        return StructuredPlan.model_validate(data)
    except Exception as e:
        logger.warning("Failed to parse structured plan: %s", e)
        return None


# =========================================================================
# Discord markdown formatter
# =========================================================================

class PlanFormatter:
    """Renders a structured plan as Discord markdown."""

    MAX_MESSAGE_LENGTH = 1900  # Leave room for Discord's 2000 char limit

    @classmethod
    def format_full_plan(cls, plan_data: Dict[str, Any]) -> List[str]:
        """Format the complete plan as Discord markdown messages.

        Returns a list of messages (split if exceeding Discord limits).
        """
        lines = []

        title = plan_data.get("title", "Untitled Plan")
        lines.append(f"# {title}")
        lines.append("")

        summary = plan_data.get("summary", "")
        if summary:
            lines.append(f"> {summary}")
            lines.append("")

        # Milestones and tasks
        milestones = plan_data.get("milestones", [])
        for i, ms in enumerate(milestones, 1):
            ms_title = ms.get("title", f"Milestone {i}") if isinstance(ms, dict) else f"Milestone {i}"
            ms_desc = ms.get("description", "") if isinstance(ms, dict) else ""
            lines.append(f"## {i}. {ms_title}")
            if ms_desc:
                lines.append(f"*{ms_desc}*")
            lines.append("")

            tasks = ms.get("tasks", []) if isinstance(ms, dict) else []
            for j, task in enumerate(tasks, 1):
                task_title = task.get("title", "") if isinstance(task, dict) else str(task)
                assignee = task.get("assignee", "") if isinstance(task, dict) else ""
                priority = task.get("priority", "") if isinstance(task, dict) else ""
                desc = task.get("description", "") if isinstance(task, dict) else ""

                badge = cls._priority_badge(priority)
                assign_str = f" `@{assignee}`" if assignee else ""
                lines.append(f"  {j}. {badge} **{task_title}**{assign_str}")
                if desc:
                    lines.append(f"     {desc}")

                deps = task.get("dependencies", []) if isinstance(task, dict) else []
                if deps:
                    lines.append(f"     *Depends on: {', '.join(deps)}*")
            lines.append("")

        # Risks
        risks = plan_data.get("risks", [])
        if risks:
            lines.append("## Risks")
            for risk in risks:
                r_desc = risk.get("description", "") if isinstance(risk, dict) else str(risk)
                impact = risk.get("impact", "medium") if isinstance(risk, dict) else "medium"
                mitigation = risk.get("mitigation", "") if isinstance(risk, dict) else ""
                impact_icon = {"low": "🟡", "medium": "🟠", "high": "🔴"}.get(impact, "🟠")
                lines.append(f"- {impact_icon} **{r_desc}**")
                if mitigation:
                    lines.append(f"  *Mitigation:* {mitigation}")
            lines.append("")

        # Notes
        notes = plan_data.get("notes", "")
        if notes:
            lines.append(f"---\n*{notes}*")

        return cls._split_messages("\n".join(lines))

    @classmethod
    def format_user_summary(cls, user_plan: Dict[str, Any]) -> str:
        """Format a per-user task summary for DM delivery."""
        lines = []
        user_name = user_plan.get("user_name", "User")
        summary = user_plan.get("summary", "")
        tasks = user_plan.get("tasks", [])

        lines.append(f"**Your tasks from the planning session:**")
        lines.append("")
        if summary:
            lines.append(f"> {summary}")
            lines.append("")

        for i, task in enumerate(tasks, 1):
            task_title = task.get("title", "") if isinstance(task, dict) else str(task)
            desc = task.get("description", "") if isinstance(task, dict) else ""
            priority = task.get("priority", "") if isinstance(task, dict) else ""
            badge = cls._priority_badge(priority)
            lines.append(f"{i}. {badge} **{task_title}**")
            if desc:
                lines.append(f"   {desc}")

        return "\n".join(lines)

    @classmethod
    def format_status(cls, state_dict: Dict[str, Any]) -> str:
        """Format a brief status message for a planning session."""
        title = state_dict.get("title", "Untitled")
        phase = state_dict.get("phase", "unknown")
        participants = state_dict.get("participants", [])
        inputs = state_dict.get("inputs", [])
        revision_count = state_dict.get("revision_count", 0)

        p_names = ", ".join(p.get("user_name", "?") for p in participants)
        phase_emoji = {
            "collecting": "📝",
            "synthesizing": "🔄",
            "reviewing": "👀",
            "revising": "✏️",
            "finalized": "✅",
            "cancelled": "❌",
        }.get(phase, "❓")

        lines = [
            f"{phase_emoji} **Plan: {title}**",
            f"Phase: `{phase}`",
            f"Participants ({len(participants)}): {p_names}",
            f"Inputs collected: {len(inputs)}",
        ]
        if revision_count:
            lines.append(f"Revisions: {revision_count}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _priority_badge(priority: str) -> str:
        return {
            "critical": "🔴",
            "high": "🟠",
            "medium": "🟡",
            "low": "🟢",
        }.get(priority.lower() if priority else "", "🟡")

    @classmethod
    def _split_messages(cls, text: str) -> List[str]:
        """Split text into chunks that fit Discord's message limit."""
        if len(text) <= cls.MAX_MESSAGE_LENGTH:
            return [text]

        chunks = []
        current = ""
        for line in text.split("\n"):
            if len(current) + len(line) + 1 > cls.MAX_MESSAGE_LENGTH:
                if current:
                    chunks.append(current)
                current = line
            else:
                current = current + "\n" + line if current else line
        if current:
            chunks.append(current)
        return chunks
