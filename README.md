# Boomer Discord Bot

## Setup

1. Keep your existing `.env` file in the project root.
2. Make sure it contains your Discord bot token:
   `DISCORD_TOKEN=your_token_here`
3. Activate your virtual environment.
4. Install dependencies if needed:
   `pip install -r requirements.txt`
5. Start the bot:
   `python bot.py`

Do not share your `.env` file or publish your Discord token.

## XP and ranking system

The XP system is enabled by default in each server. Members earn a random **15 to 25 XP** for a qualifying message, with a **60-second cooldown** per member and server. Messages shorter than 5 characters, bot messages, and bot commands do not earn XP.

XP, rankings, system settings, and level rewards are saved in `levels.db` in the project root. The database is created automatically and survives bot restarts.

### Member commands

- `!rank` - show your level and XP progress.
- `!rank @member` - show another member's rank.
- `!leaderboard` - show the top 10 members.
- `!lb` - leaderboard alias.

The leaderboard has Previous and Next buttons. Each page shows 10 members. Only the person who opened the leaderboard can use its buttons.

### Administrator commands

Replace `!` with the server's current prefix.

- `!levels enable` - enable XP collection and level-up announcements.
- `!levels disable` - pause XP collection and level-up announcements. Existing XP and rewards are kept.
- `!levels status` - check whether the system is enabled.
- `!levelreward add 5 @Member` - give the Member role when someone reaches level 5.
- `!levelreward add 10 @Veteran` - add another reward.
- `!levelreward remove 10 @Veteran` - remove one role reward from level 10.
- `!levelreward remove 10` - remove all role rewards for level 10.
- `!levelreward list` - list configured rewards.

You can configure multiple roles for the same level. Boomer needs the **Manage Roles** permission, and its highest role must be above every reward role it needs to assign. Deleted or inaccessible roles are skipped and logged in the terminal.

### XP progression

The total XP required to reach each level increases as members progress. The `rank` command shows the member's current progress toward the next level.

## Other notes

- The bot must be online to collect XP and send level-up announcements.
- The `levels.db` file contains server/member XP data. Back it up if you want to preserve rankings when moving the project.
- Keep `.env`, `.venv/`, and `__pycache__/` out of public repositories.

### Rank and leaderboard images

The `rank` and `leaderboard` commands send generated PNG image cards instead of embeds. The leaderboard still shows 10 members per page. Its navigation buttons are plain-text **Previous** and **Next** buttons without emojis. Pillow is installed automatically when you run `pip install -r requirements.txt`.

## Slash commands

Boomer now supports slash commands alongside the existing prefix commands. For slash commands to appear, invite the bot with both the `bot` and `applications.commands` OAuth2 scopes. The bot syncs its slash commands with Discord when it starts; global command updates can take some time to appear.

Slash-command replies are private (ephemeral), while prefix-command replies remain normal channel messages. The `cooldown`, `lock`, and `unlock` slash commands use channel options instead of the flexible text parsing available in their prefix versions.
