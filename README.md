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

## Music

Music needs two programs on the computer running the bot. On Windows:

1. `winget install Gyan.FFmpeg` (plays the audio)
2. `winget install DenoLand.Deno` (needed for YouTube)

Then open a new terminal and run `pip install -U -r requirements.txt`. Boomer needs the **Connect** and **Speak** permissions.

- `!play <song or link>` - play or queue a song (YouTube search, YouTube or SoundCloud link). Alias `!p`.
- `!pause`, `!resume`, `!skip` - control playback.
- `!queue` - show what's playing and what's next, with a menu to play a queued song now and Previous / Next pages. Aliases `!q`, `!np`.
- `!stop` - clear the queue and leave. Alias `!leave`.

Only members in the bot's voice channel can control it. It leaves after 3 minutes with an empty queue or 1 minute alone. Playlists are not supported.

If YouTube stops working, update with `pip install -U "yt-dlp[default]"` and restart the bot.

## XP and ranking system

The XP system is enabled by default in each server. Every message that counts earns XP immediately:

- **12 to 18 XP** at random for a message that counts.
- **Up to 10 bonus XP** for longer messages (1 for every different word).
- **5 bonus XP** for an attachment.
- **30 XP** at most per message.

Nothing is earned for bot commands, repeating your last rewarded message, or messages with fewer than 4 letters or digits or fewer than 3 different characters (links, mentions and custom emojis are not counted). An attachment still earns XP on its own.

XP, rankings, system settings, and level rewards are saved in `levels.db` in the project root. The database is created automatically and survives bot restarts.

### Member commands

- `!rank` - show your level and XP progress.
- `!rank @member` - show another member's rank.
- `!leaderboard` - show the overall top 10. Use `!leaderboard weekly` or `!leaderboard monthly` for the current week or month.
- `!lb` - leaderboard alias.

The leaderboard has a menu for Weekly, Monthly or Overall, plus Previous and Next buttons. Weeks start on Monday and months on the 1st, using the host computer's clock. Weekly and monthly XP is counted from the day this feature is first run. Each page shows 10 members. Only the person who opened the leaderboard can use its buttons.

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

The total XP required to reach each level increases as members progress: `20 × level² + 60 × level` (level 1 at 80 XP, level 5 at 800, level 10 at 2,600). At each level-up, members also receive any earlier role reward they are missing. The `rank` command shows the member's current progress toward the next level.

## Other notes

- The bot must be online to collect XP and send level-up announcements.
- The `levels.db` file contains server/member XP data. Back it up if you want to preserve rankings when moving the project.
- Keep `.env`, `.venv/`, and `__pycache__/` out of public repositories.

### Rank and leaderboard images

The `rank` and `leaderboard` commands send generated PNG image cards instead of embeds. The leaderboard still shows 10 members per page. Its navigation buttons are plain-text **Previous** and **Next** buttons without emojis. Pillow is installed automatically when you run `pip install -r requirements.txt`.

## Restoring roles

`!restore @member` gives a member the roles they had before they left or were kicked or banned. They must be back in the server first (unban them if needed). It needs the **Manage Roles** permission.

Boomer saves roles when it starts, whenever they change and when a member leaves, so it can only restore members it has seen with those roles since this feature was added. Deleted roles, roles managed by integrations, the Muted role and roles ranked too high are skipped.

## Shared economy

Coins, items, upgrades, cooldowns and the rich list are the same in every server. XP, levels, ranks and level rewards stay separate per server.

The first start after updating merges the old per-server wallets (coins and trophies add up; upgrades keep the best) and saves `economy.per-server-backup.db` first.

## Economy level

One global level, separate from each server's chat levels. You earn XP from `!daily` (50), `!cook` (10), `!deliver` (15) and successful hunts (20). Level N starts at `50 x N x (N+1)` XP and pays N x 100 coins. It shows in `!profile`. Change the numbers in `commands/economy/ranks.py`.

## Menus

`!profile` has a menu for Overview, Kitchen, Hunting and (on your own) Cooldowns. `!recipes`, `!armory` and `!cooldowns` open it on that page. `!rich` switches between coins and economy level.

## Confirmations

`!give`, `!gift`, `!take`, `!buy` and `!trade` ask for Confirm or Cancel first (30 seconds). A trade still needs the buyer to press Accept.

## Noodle economy

Members must agree to the rules (**I agree** button) before using any economy command, once in total. Edit them in `commands/economy/rules.py` and raise `RULES_VERSION` to ask everyone again.

- `!daily`, `!cook`, `!cooldowns`, `!balance`, `!rich`, `!recipes`, `!shop`, `!buy`, `!give`
- `!deliver` (hourly), `!coinflip 100 tails` (up to 5,000 per bet), and a bonus for cooking 5 times in a day.
- `!gift @member 1000`, `!take @member 1000` - bot owner only.
- Cooldowns and rewards are at the top of `commands/economy/kitchen.py`. `COOK_WAIT` is set to 10 seconds for testing.
- `!slots 100`, `!blackjack 100` - casino games, up to 5,000 per bet.
- `!hunt` - aim with the arrow buttons and shoot. `!armory` lists weapons and trophies, `!arm bow` equips one you own. Buy weapons and kitchen tools in `!shop` (menus) or with `!buy`.
- `!profile [@member]` - level, noodles, gear and trophies.
- Bought weapons wear out (bow 10 hunts, shotgun 15, rifle 20). Change `DURABILITY` in `commands/economy/games.py`.
- Cooldown notices delete themselves when the cooldown ends.
- `!roulette 100 red` - red, black, even, odd pay x2; a single number pays x36.
- `!trade @member deer 500 2` - offer weapons or trophies for noodles; the buyer presses Accept.
- After a cooldown notice, repeats of that command are ignored until the cooldown ends.
- `!economyrules` - read the rules.

## Command limit

Anyone using more than 5 commands in 10 seconds is told to slow down. Change `LIMIT` and `WINDOW` in `core/ratelimit.py`.

## Time zones

- `!tz set Tunis` - save your city and time zone. `Paris, France` and `Africa/Tunis` work too.
- `!tz` or `!tz @member` - show the location, time zone and local time.
- `!tz list` - show everyone who has set one.
- `!tz remove` - delete yours.

City lookup uses the free [Open-Meteo geocoding API](https://open-meteo.com/en/docs/geocoding-api) (non-commercial use). Entries are saved per server in `timezones.db`.

## Snipe

`!snipe` shows the last message deleted in the channel, for up to 10 minutes. `!snipe list` pages through the last 25 with Back / Next buttons, and `!snipe clear` (Manage Messages) forgets them. Deleted messages are kept in memory only. Bot messages, bulk deletes such as `!clear`, and messages sent before the bot started are not captured.

## Giveaways

Staff (**Manage Server**, **Manage Messages** or **Timeout Members**) run giveaways. Members join with the **Enter** button, and the host is whoever starts it.

- `!giveaway start 1d 1 Discord Nitro donor: @member message: Good luck!` - duration, winners, prize, then any options. `channel:`, `role:` (needed to enter) and `image:` also work. The donor message is sent in its own embed.
- `!giveaway` lists running giveaways.
- `!giveaway end <ID|link>`, `!giveaway reroll <ID|link> [winners]`, `!giveaway cancel <ID|link>`

Giveaways are saved in `giveaways.db`. One that ran out while the bot was off is drawn at the next start.

## Tags and triggers

Tags are saved messages. Anyone can send one with `!tag <name>`; managing them needs **Manage Messages**.

- `!tag create rules Be kind.` or `!tag embed rules Server rules | Be kind.`
- `!tag edit`, `!tag delete`, `!tag list`
- `!tag set <name> <option> <value>` customizes the embed. Options: `title`, `color`, `author`, `authoricon`, `footer`, `footericon`, `image`, `thumbnail`, `url` (the title's link). Use `none` to remove one. Triggers that send the tag use the same look.

Ticket footers are a field in the **Edit panel** and **Edit ticket message** forms, written as `Text | icon link`. Leave it empty for the default footer, or type `none` to hide it.

`!tag edit <name>` with no text opens the same kind of editor for a tag. `!tag embed <name>` with no text creates a new embed tag there.

Triggers need **Manage Server**. Put phrases of more than one word in quotes.

- `!trigger reply "good morning" Morning!`
- `!trigger tag "the rules" rules`
- `!trigger react "good job" 🎉`
- `!trigger` lists them and `!trigger delete good job` removes one.

Phrases match whole words and ignore capitals. A message gets at most one reply and three reactions, and replies are limited to one every 5 seconds per channel.

## Temporary bans

`!softban @member 7d Spamming` (or `!tempban`) bans someone and unbans them when the time is up, up to 365 days. It needs **Ban Members**. Running it again changes the duration, `!ban` makes it permanent and `!unban` ends it early. The bot must be running to lift a ban; if it was off, it does so when it next starts.

## Slash commands

Every command works both as a prefix command and as a slash command. Invite the bot with the `bot` and `applications.commands` OAuth2 scopes. Slash commands are synced at startup; global updates can take some time to appear. Slash command replies are private, prefix command replies are normal channel messages.

## Project layout

- `bot.py` - entry point.
- `core/` - bot class, settings, embeds, prefixes, durations and error handling.
- `commands/` - one folder per help category.
- `commands/catalog.py` - descriptions, usage and permissions of every command.

To add a command, add its entry to `catalog.py`, then write it in a cog. A new file also needs a line in `EXTENSIONS` in `core/config.py`.

## Text to speech

Join a voice channel and run `!tts Hello` (or `/tts say`). `!tts channel #channel` sets the channel Boomer joins and reads by itself:

- **A voice channel:** Boomer joins as soon as someone is in it and reads its chat.
- **A text channel:** Boomer joins your voice channel when you write there.

It leaves when no one is left. After `!tts leave` it stays out until that voice channel empties, or you use `!tts join`. Each member can set their own voice, speed and pitch; server settings need **Manage Server**. See `!help voice` for every command.

It needs FFmpeg and an internet connection. Speech is generated by Microsoft Edge's online voices through `edge-tts`, so spoken text is sent to Microsoft. Music and text to speech share one voice connection: `play` takes it over, and `tts` waits until music is stopped.

## Personal voice channels

An administrator runs `!vc setup` once. Anyone who joins **➕ Join to create** gets their own channel and is moved into it. The owner controls it with the buttons in its chat or with `!vc` commands (see `!help voice`): name, member limit, lock, hide, permit, remove and transfer. Name and limit are remembered. The channel is deleted when everyone leaves.

Boomer needs **Manage Channels**, **Manage Roles**, **Move Members** and **Connect**.

## Tickets

1. An administrator runs `!ticket setup @Staff #support`. Boomer creates a **Tickets** category and posts an **Open a ticket** button.
2. Optional: staff run `!ticket panel` to change the panel and the message inside new tickets. The message can use `{user}`, `{subject}`, `{details}`, `{number}` and `{server}`.
3. Optional: `!ticket transcripts #private-channel` keeps a text copy of every deleted ticket.
4. Members press the button (or run `!ticket open <subject>`) and get a private channel. Each member can have one open ticket.

Staff can claim, unclaim, close, reopen and delete tickets, and use `!ticket add` / `!ticket remove`. The staff role and anyone with **Manage Server** count as staff. Boomer needs **Manage Channels** and **Manage Roles**.

## Translating

`!tr fr Good morning` translates into French; the source language is detected. `!tr Bonjour` translates into English, `!tr en>ar Hello` sets the source, and replying to a message with `!tr ar` translates it. Members can also right-click (or long-press) a message and choose **Apps → Translate** to get it privately in their Discord language.

Text goes to Google's free translation endpoint (unofficial), or to MyMemory if that fails.

## Turning commands off

Staff (**Manage Server**, **Manage Messages** or **Timeout Members**) can switch a command or a whole category on and off.

- `!command disable music` - off in the whole server.
- `!command enable music #music` - then allow it in one channel.
- `!command disable rank #general` - off in one channel.
- `!command list [#channel]` shows every command and whether it is enabled. `!command reset` removes all rules and needs **Manage Server**. Quote two-word names: `"ticket open"`.

Channel rules beat server rules, and threads follow their parent channel. `help`, `command`, `prefix`, `blacklist` and `servers` can't be turned off. Buttons already posted (ticket panels, menus) keep working.

## Log channels

Administrators can send the moderation log to up to 5 channels with `!modlog add` and `!modlog remove`. `!modlog set` replaces them all with one that shows everything.

Each channel shows `all`, `public` or `private` logs:

- `!modlog add #punishments public` - bans, softbans, unbans, kicks, timeouts, mutes and their reversals.
- `!modlog add #staff-logs private` - roles, restores, clears, locks, unlocks and slowmode.

Bot blacklist changes are public logs, posted only in the support server (found through the support invite). The log type switches apply before channel routing.

## Tests

Run `python -m unittest discover tests`.

## Anti-spam

`!antispam on` watches for floods (5 messages in 5 seconds), the same message 4 times in 30 seconds, and 6 or more mentions in one message. It deletes the spam, times the sender out for 5 minutes and logs it. Members with **Manage Messages** are ignored.

- `!antispam` shows the settings and `!antispam off` stops it.
- `!antispam limit 6 5` changes the flood limit.
- `!antispam timeout 10m` changes the timeout.
- `!antispam ignore #channel` or `@role` adds an exception; run it again to remove it.

Managing it needs **Manage Server**. The bot needs **Manage Messages** and **Timeout Members**.

## Anti-raid and lockdown

- `!antiraid on [age]` kicks accounts younger than the age (default `7d`) as they join. `!antiraid off` stops it, and `!antiraid` shows the setting.
- `!lockdown [reason]` stops members from sending messages, reacting, creating threads and joining voice in public channels. `!lockdown end` restores the previous permissions.

Lockdown needs Administrator to use, and the bot needs Manage Roles plus the permissions it is blocking. Staff (Manage Messages or Timeout Members) can still talk. Channels created during a lockdown and per-member allows are not locked.
