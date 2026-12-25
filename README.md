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

The XP system is enabled by default in each server. A member can earn XP once every **60 seconds** per server:

- **10 to 15 XP** at random for a message that counts.
- **Up to 10 bonus XP** for longer messages (1 for every 2 different words).
- **3 bonus XP** for an attachment.
- **25 XP** at most per message.

Nothing is earned for bot commands, repeating your last rewarded message, or messages with fewer than 5 letters or digits or fewer than 3 different characters (links, mentions and custom emojis are not counted). An attachment still earns XP on its own.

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

Every command works both as a prefix command and as a slash command. Invite the bot with the `bot` and `applications.commands` OAuth2 scopes. Slash commands are synced at startup; global updates can take some time to appear. Slash command replies are private, prefix command replies are normal channel messages.

## Project layout

- `bot.py` - entry point.
- `core/` - bot class, settings, embeds, prefixes, durations and error handling.
- `commands/` - one folder per help category.
- `commands/catalog.py` - descriptions, usage and permissions of every command.

To add a command, add its entry to `catalog.py`, then write it in a cog. A new file also needs a line in `EXTENSIONS` in `core/config.py`.
