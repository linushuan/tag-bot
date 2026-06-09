"""DC Tag-Bot — intersection (AND) role tagging for Discord.

See `spec.md` for the full requirements. The two-stage ghost-ping flow
(§3) is the non-obvious bit: chunk mentions under the 2000-char cap,
send them, delete within ~0.5 s, then post a clean Embed summary.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Iterable

import discord
from discord import app_commands
from dotenv import load_dotenv

log = logging.getLogger("tag-bot")

# Discord caps a single message at 2000 characters. We pack mentions
# until just under that — 1900 leaves a safety margin and lands in the
# spec's "~70–80 mentions per message" ballpark (mentions are ~22 chars).
MAX_CHUNK_CHARS = 1900

# Spec §3.1.2: delete the ghost-ping messages within ~0.5 s of sending.
GHOST_DELETE_DELAY_SECONDS = 0.5

# Discord's RoleSelect component allows up to 25 options selected.
MAX_ROLES_PER_SELECT = 25

# Show the member name list in the embed only when the count is at or below
# this threshold; larger groups just get the count to avoid wall-of-text.
MEMBER_LIST_THRESHOLD = 20


def chunk_mentions(user_ids: Iterable[int]) -> list[str]:
    """Pack `<@uid>` tokens into space-separated chunks ≤ MAX_CHUNK_CHARS."""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for uid in user_ids:
        token = f"<@{uid}>"
        # +1 accounts for the joining space between tokens.
        added = len(token) + (1 if current else 0)
        if current and current_len + added > MAX_CHUNK_CHARS:
            chunks.append(" ".join(current))
            current = [token]
            current_len = len(token)
        else:
            current.append(token)
            current_len += added
    if current:
        chunks.append(" ".join(current))
    return chunks


class RoleIntersectionView(discord.ui.View):
    """Ephemeral UI: pick roles via RoleSelect, then press Execute."""

    def __init__(self, author_id: int):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.selected_roles: list[discord.Role] = []

    async def _reject_if_not_author(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "只有指令發起人能操作此選單。", ephemeral=True
            )
            return True
        return False

    @discord.ui.select(
        cls=discord.ui.RoleSelect,
        placeholder="選擇要做交集 (AND) 的角色",
        min_values=1,
        max_values=MAX_ROLES_PER_SELECT,
    )
    async def role_select(
        self,
        interaction: discord.Interaction,
        select: discord.ui.RoleSelect,
    ) -> None:
        if await self._reject_if_not_author(interaction):
            return
        self.selected_roles = list(select.values)
        criteria = " ∩ ".join(r.mention for r in self.selected_roles)

        preview = ""
        guild = interaction.guild
        if guild is not None:
            role_ids = {r.id for r in self.selected_roles}
            count = sum(
                1
                for m in guild.members
                if not m.bot and role_ids.issubset({r.id for r in m.roles})
            )
            preview = f"\n預計將 tag **{count}** 位成員。"

        await interaction.response.send_message(
            f"目前已選: {criteria}{preview}\n按下「執行 Tag」進行通知。",
            ephemeral=True,
        )

    @discord.ui.button(label="執行 Tag", style=discord.ButtonStyle.primary)
    async def execute(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if await self._reject_if_not_author(interaction):
            return
        if not self.selected_roles:
            await interaction.response.send_message(
                "請先在上方選單中選擇至少一個角色。", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        await self._perform_intersection_tag(interaction)
        # Disable the view once executed to prevent double-tagging.
        for child in self.children:
            child.disabled = True  # type: ignore[attr-defined]
        self.stop()

    async def _perform_intersection_tag(
        self, interaction: discord.Interaction
    ) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if guild is None or channel is None:
            await interaction.followup.send(
                "此指令必須在伺服器頻道中使用。", ephemeral=True
            )
            return
        # Narrow to a sendable channel type.
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.followup.send(
                "此指令只能在文字頻道或討論串中使用。", ephemeral=True
            )
            return

        role_ids = {r.id for r in self.selected_roles}

        # Intersection per spec §2.2: members holding ALL selected roles.
        # Bots are excluded to avoid pinging integrations.
        matched: list[discord.Member] = [
            m
            for m in guild.members
            if not m.bot and role_ids.issubset({r.id for r in m.roles})
        ]

        # Spec §4: a notification only fires for members who can view
        # the channel — drop the rest silently and report the count.
        viewable: list[discord.Member] = [
            m for m in matched if channel.permissions_for(m).view_channel
        ]

        if not viewable:
            await interaction.followup.send(
                "No users found matching all selected roles.", ephemeral=True
            )
            return

        # Stage 1: ghost ping — send chunked mentions, then delete.
        chunks = chunk_mentions(m.id for m in viewable)
        sent: list[discord.Message] = []
        try:
            for content in chunks:
                sent.append(await channel.send(content))
        except discord.Forbidden:
            await interaction.followup.send(
                "Bot 缺少在此頻道發送訊息的權限。", ephemeral=True
            )
            # Best-effort cleanup of any already-sent chunks.
            for msg in sent:
                try:
                    await msg.delete()
                except discord.HTTPException:
                    pass
            return

        await asyncio.sleep(GHOST_DELETE_DELAY_SECONDS)
        for msg in sent:
            try:
                await msg.delete()
            except discord.NotFound:
                pass
            except discord.Forbidden:
                # Without Manage Messages we can't delete; surface it.
                log.warning("Cannot delete ghost ping in #%s — missing perms.", channel)

        # Stage 2: clean Embed summary (no pings — embeds don't trigger them).
        criteria = " ∩ ".join(r.mention for r in self.selected_roles)
        embed = discord.Embed(
            title="🔔 Intersection Tag",
            description=(
                f"**Tagged by** {interaction.user.mention}\n"
                f"**Targets** {criteria}\n\n"
                f"已通知同時持有以上所有角色的 **{len(viewable)}** 位成員。"
                "為避免洗版,mention 訊息已自動清除。"
            ),
            color=discord.Color.blurple(),
        )
        if len(viewable) <= MEMBER_LIST_THRESHOLD:
            names_text = ", ".join(m.display_name for m in viewable)
            if len(names_text) > 1024:
                names_text = names_text[:1021] + "…"
            embed.add_field(name="成員清單", value=names_text or "—", inline=False)
        await channel.send(embed=embed)

        skipped = len(matched) - len(viewable)
        msg = f"完成,已通知 {len(viewable)} 位成員。"
        if skipped:
            msg += f" (略過 {skipped} 位無法查看此頻道的成員)"
        await interaction.followup.send(msg, ephemeral=True)


def build_client() -> tuple[discord.Client, app_commands.CommandTree]:
    intents = discord.Intents.default()
    # Privileged: required to enumerate guild members and read their roles.
    # Must also be toggled on in the Discord Developer Portal.
    intents.members = True

    client = discord.Client(intents=intents)
    tree = app_commands.CommandTree(client)

    @client.event
    async def on_ready() -> None:
        await tree.sync()
        log.info("Logged in as %s (id=%s)", client.user, getattr(client.user, "id", "?"))

    # Spec §4: gate the command. `default_permissions` hides it in the UI
    # for users without Manage Roles; we still re-check inside to enforce
    # the spec's "Manage Roles OR Mention Everyone" rule.
    @tree.command(
        name="tag-intersection",
        description="Ping only members who hold ALL of the selected roles.",
    )
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def tag_intersection(interaction: discord.Interaction) -> None:
        perms = interaction.user.guild_permissions  # type: ignore[union-attr]
        if not (perms.manage_roles or perms.mention_everyone):
            await interaction.response.send_message(
                "需要 **Manage Roles** 或 **Mention Everyone** 權限才能使用此指令。",
                ephemeral=True,
            )
            return
        view = RoleIntersectionView(author_id=interaction.user.id)
        await interaction.response.send_message(
            "請選擇要做交集 (AND) 的角色,然後按下「執行 Tag」。",
            view=view,
            ephemeral=True,
        )

    return client, tree


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )
    load_dotenv()
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise SystemExit(
            "DISCORD_TOKEN not set. Copy .env.example to .env and fill it in."
        )
    client, _tree = build_client()
    client.run(token, log_handler=None)  # use our root logger config


if __name__ == "__main__":
    main()
