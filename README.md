# DC Tag-Bot

A Discord bot that implements **AND (intersection) tagging** for roles.

Discord's native multi-role mentions are OR — `@A @B` pings anyone in either
role. This bot pings only members who hold **all** the selected roles at once,
using a slash command + a `RoleSelect` menu.

See [`spec.md`](spec.md) for the full functional spec, and [`CLAUDE.md`](CLAUDE.md)
for the architectural notes.

## Quick start

```bash
# 1. Set up a virtualenv and install deps
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure the bot token
cp .env.example .env
# Edit .env and paste in your bot's DISCORD_TOKEN

# 3. Run
python bot.py
```

## Discord Developer Portal setup

1. Create an application at <https://discord.com/developers/applications>.
2. Under **Bot**, toggle on the **Server Members Intent** (privileged). The
   bot needs this to enumerate members and read their roles.
3. Under **OAuth2 → URL Generator**, pick scopes `bot` + `applications.commands`,
   and bot permissions: `Send Messages`, `Manage Messages` (needed to delete
   ghost pings), `Embed Links`, `Mention Everyone`. Invite the bot using the
   generated URL.
4. Start the bot — slash commands are registered globally on first `on_ready`
   and may take up to an hour to propagate. For faster iteration, change the
   sync call in `bot.py` to a guild-scoped sync.

## Command

- `/tag-intersection` — opens an ephemeral role-picker. Pick 1–25 roles, press
  **執行 Tag**, and the bot fires a notification only to members who hold
  *all* of them, then posts a clean Embed summary.

Restricted (by default UI gate + runtime check) to users with **Manage Roles**
or **Mention Everyone**.
