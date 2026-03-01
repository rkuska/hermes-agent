"""
Planning-specific configuration schema.

Provides defaults and loading for planning session settings.
Integrates with the existing hermes config system in hermes_cli/config.py.
"""

from typing import Any, Dict

# Default planning configuration. Merged under the "planning" key
# in ~/.hermes/config.yaml via the standard config system.
PLANNING_DEFAULTS: Dict[str, Any] = {
    # Maximum number of revision rounds before forcing finalization
    "max_revisions": 3,

    # Seconds to wait for additional inputs before auto-prompting synthesize
    # (0 = disabled, manual /plan synthesize required)
    "collection_timeout": 0,

    # Auto-join contributors when they send messages in active sessions
    "auto_join": True,

    # Whether to DM per-user task summaries on finalization
    "dm_task_summaries": True,

    # Post the full plan to the channel on finalization
    "post_full_plan": True,

    # Model override for planning synthesis (None = use default model)
    "synthesis_model": None,

    # Maximum number of concurrent planning sessions across all channels
    "max_concurrent_sessions": 5,
}


def load_planning_config() -> Dict[str, Any]:
    """Load planning config from ~/.hermes/config.yaml, merged with defaults."""
    import copy
    config = copy.deepcopy(PLANNING_DEFAULTS)

    try:
        from hermes_cli.config import load_config
        full_config = load_config()
        user_planning = full_config.get("planning", {})
        if isinstance(user_planning, dict):
            config.update(user_planning)
    except Exception:
        pass

    return config
