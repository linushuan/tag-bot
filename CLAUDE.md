# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Bot Does

DC Tag-Bot solves a specific Discord limitation: mentioning multiple roles natively produces **OR** semantics (`@A @B` pings members in either role). This bot implements **AND / intersection** semantics — ping only members who hold *all* selected roles simultaneously, via a `/tag-intersection` slash command backed by a native `RoleSelect` multi-select.

## Stack & Layout

Single-file Python implementation:

- `bot.py` — entry point, slash command registration, intersection view, and the two-stage send/delete flow. Imports `discord.py` (2.4+) and `python-dotenv`.
- `spec.md` — authoritative functional spec. Read it before changing semantics.
- `.env` (gitignored) holds `DISCORD_TOKEN`; `.env.example` is the template.

Run with `python bot.py` after `pip install -r requirements.txt` and populating `.env`.

## Architecture: The Two-Stage Ghost-Ping Flow

The core non-obvious design — read `spec.md` §3 and `RoleIntersectionView._perform_intersection_tag` together before changing message-sending code:

1. **Stage 1 — Ghost Ping:** `chunk_mentions()` packs `<@uid>` tokens into messages capped at `MAX_CHUNK_CHARS = 1900` (safety margin under Discord's 2000-char limit; lands in the spec's "~70–80 mentions per message" ballpark). Each chunk is sent, then deleted after `GHOST_DELETE_DELAY_SECONDS = 0.5`. Best-effort cleanup runs if any send fails midway.
2. **Stage 2 — Clean Notification:** A single Embed posts the initiator, the `RoleA ∩ RoleB` criteria, the notified count, and a plaintext name list. Embeds do not trigger pings, so the names there are safe to include un-escaped.

Both stages target the same channel. Per spec §4, targets who lack `View Channel` won't receive a notification, so the code filters to `viewable` *before* sending and reports the skipped count back in the ephemeral followup.

## Intersection Semantics

`Target = { m ∈ guild.members | ¬m.bot ∧ ∀ r ∈ selectedRoles, r ∈ m.roles }`

Bots are excluded from the result set. Empty result → ephemeral error `"No users found matching all selected roles."` (the exact phrasing from the spec; not public).

## Authorization

Gated in two layers — keep both:

1. `@app_commands.default_permissions(manage_roles=True)` hides the command from users without Manage Roles in Discord's UI.
2. A runtime check inside the handler re-validates **Manage Roles OR Mention Everyone**, because the UI layer can only express AND across permissions and the spec calls for OR.

`@app_commands.guild_only()` ensures the command can't be invoked in DMs (where there are no roles or guild members to intersect).

## Required Discord intents & bot permissions

- **`Intents.members` is privileged** and must be toggled on both in the code *and* the Developer Portal. Without it, `guild.members` will be empty and every intersection will look like "no matches".
- Bot needs `Send Messages`, **`Manage Messages`** (to delete the ghost pings — without it Stage 1 leaks visibly), `Embed Links`, and `Mention Everyone` in the target channel.

## Slash command propagation

`tree.sync()` runs in `on_ready` and registers commands globally — global propagation can take up to an hour. For faster iteration when developing, switch to `tree.sync(guild=discord.Object(id=GUILD_ID))` temporarily; revert before shipping.
