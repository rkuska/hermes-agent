"""
Agent-facing planning tools.

Provides tools the AI agent can use during planning synthesis:
- get_participant_info: Retrieve participant details and their inputs
- request_clarification: Ask a specific participant for clarification

These tools self-register with the tool registry at import time.
"""

import json
import logging
from typing import Any, Dict

from tools.registry import registry

logger = logging.getLogger(__name__)

# Module-level reference set by the gateway when a planning session is active
_active_planning_session = None


def _check_planning_available() -> bool:
    """Check if planning tools should be available."""
    return _active_planning_session is not None


def set_active_planning_session(session_state):
    """Set the active planning session for tool access.

    Called by the PlanningEngine before running the agent.
    """
    global _active_planning_session
    _active_planning_session = session_state


def clear_active_planning_session():
    """Clear the active planning session reference."""
    global _active_planning_session
    _active_planning_session = None


# =========================================================================
# Tool: get_participant_info
# =========================================================================

def _handle_get_participant_info(args: Dict[str, Any], **kwargs) -> str:
    """Return participant details and their inputs."""
    if not _active_planning_session:
        return json.dumps({"error": "No active planning session"})

    state = _active_planning_session
    user_id = args.get("user_id", "")

    if user_id:
        participant = state.get_participant(user_id)
        if not participant:
            return json.dumps({"error": f"Participant {user_id} not found"})
        inputs = [i.to_dict() for i in state.inputs if i.user_id == user_id]
        return json.dumps({
            "participant": participant.to_dict(),
            "inputs": inputs,
        })
    else:
        return json.dumps({
            "participants": [p.to_dict() for p in state.participants],
            "total_inputs": len(state.inputs),
            "inputs_by_user": {
                p.user_name: [i.to_dict() for i in state.inputs if i.user_id == p.user_id]
                for p in state.participants
            },
        })


registry.register(
    name="get_participant_info",
    toolset="planning",
    schema={
        "name": "get_participant_info",
        "description": (
            "Get information about planning session participants and their inputs. "
            "Call with no arguments to get all participants, or specify a user_id "
            "to get details for a specific participant."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "user_id": {
                    "type": "string",
                    "description": "Optional: specific user ID to look up",
                },
            },
            "required": [],
        },
    },
    handler=_handle_get_participant_info,
    check_fn=_check_planning_available,
    requires_env=[],
    description="Get planning session participant info and inputs",
)


# =========================================================================
# Tool: request_clarification
# =========================================================================

def _handle_request_clarification(args: Dict[str, Any], **kwargs) -> str:
    """Request clarification from a participant.

    During synthesis, the agent can flag that it needs more info from a user.
    This records the request for the router to deliver.
    """
    if not _active_planning_session:
        return json.dumps({"error": "No active planning session"})

    user_name = args.get("user_name", "")
    question = args.get("question", "")

    if not user_name or not question:
        return json.dumps({"error": "Both user_name and question are required"})

    # Find the participant
    participant = None
    for p in _active_planning_session.participants:
        if p.user_name.lower() == user_name.lower():
            participant = p
            break

    if not participant:
        return json.dumps({
            "error": f"Participant '{user_name}' not found",
            "available": [p.user_name for p in _active_planning_session.participants],
        })

    return json.dumps({
        "status": "clarification_requested",
        "user_name": participant.user_name,
        "user_id": participant.user_id,
        "question": question,
        "note": "The question will be delivered to the participant. "
                "Continue planning with available information for now.",
    })


registry.register(
    name="request_clarification",
    toolset="planning",
    schema={
        "name": "request_clarification",
        "description": (
            "Request clarification from a specific participant during plan synthesis. "
            "Use when a participant's input is ambiguous or you need more detail."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "user_name": {
                    "type": "string",
                    "description": "Display name of the participant to ask",
                },
                "question": {
                    "type": "string",
                    "description": "The clarification question",
                },
            },
            "required": ["user_name", "question"],
        },
    },
    handler=_handle_request_clarification,
    check_fn=_check_planning_available,
    requires_env=[],
    description="Request clarification from a planning participant",
)
