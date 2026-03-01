"""
Discord slash command registrations for the planning system.

Registers /plan as a command group with subcommands on the Discord
command tree. These are thin wrappers that delegate to PlanningRouter.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from planning.router import PlanningRouter

logger = logging.getLogger(__name__)


def register_planning_commands(tree, adapter, planning_router: PlanningRouter):
    """Register /plan slash commands on the Discord command tree.

    Args:
        tree: The discord.app_commands.CommandTree instance.
        adapter: The DiscordAdapter instance (for send helpers).
        planning_router: The PlanningRouter instance.
    """
    try:
        import discord
    except ImportError:
        logger.debug("discord.py not available, skipping planning command registration")
        return

    @tree.command(name="plan", description="Collaborative planning commands")
    @discord.app_commands.describe(
        action="Subcommand: start, synthesize, approve, revise, cancel, status, help",
        args="Arguments (e.g., plan title for 'start')",
    )
    @discord.app_commands.choices(action=[
        discord.app_commands.Choice(name="start", value="start"),
        discord.app_commands.Choice(name="synthesize", value="synthesize"),
        discord.app_commands.Choice(name="approve", value="approve"),
        discord.app_commands.Choice(name="revise", value="revise"),
        discord.app_commands.Choice(name="cancel", value="cancel"),
        discord.app_commands.Choice(name="status", value="status"),
        discord.app_commands.Choice(name="help", value="help"),
    ])
    async def slash_plan(
        interaction: discord.Interaction,
        action: str = "help",
        args: str = "",
    ):
        await interaction.response.defer()

        channel_id = str(interaction.channel_id)
        user_id = str(interaction.user.id)
        user_name = interaction.user.display_name

        # Build the full command text for the router
        command_text = f"/plan {action}"
        if args:
            command_text += f" {args}"

        async def send_to_channel(text: str):
            try:
                await interaction.channel.send(text)
            except Exception as e:
                logger.error("Failed to send planning message: %s", e)

        async def send_dm(target_user_id: str, text: str):
            try:
                if adapter._client:
                    user = await adapter._client.fetch_user(int(target_user_id))
                    if user:
                        await user.send(text)
            except Exception as e:
                logger.warning("Failed to DM user %s: %s", target_user_id, e)

        async def run_agent(message: str) -> str:
            # Placeholder: the actual agent runner is wired in gateway/run.py
            # This gets replaced at runtime with the real agent call
            return ""

        response = await planning_router.handle(
            text=command_text,
            channel_id=channel_id,
            user_id=user_id,
            user_name=user_name,
            run_agent_fn=run_agent,
            send_fn=send_to_channel,
            send_dm_fn=send_dm,
        )

        try:
            if response:
                await interaction.followup.send(response)
            else:
                await interaction.followup.send("Done~", ephemeral=True)
        except Exception as e:
            logger.debug("Planning followup failed: %s", e)
