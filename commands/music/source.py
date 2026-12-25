"""Finding songs with yt-dlp."""
import asyncio
from dataclasses import dataclass
from urllib.parse import urlparse

import yt_dlp

# Only these sites are opened as links. The bot runs on a home computer, so an
# arbitrary link could be used to make it reach devices on the local network.
ALLOWED_HOSTS = ("youtube.com", "youtu.be", "soundcloud.com")

OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "socket_timeout": 15,
}


class SongError(Exception):
    """A message that is safe to show in Discord."""


@dataclass
class Track:
    title: str
    url: str
    duration: int
    requester: str

    @property
    def length(self):
        if not self.duration:
            return "live"
        minutes, seconds = divmod(int(self.duration), 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"

    @property
    def link(self):
        title = self.title[:80].replace("[", "(").replace("]", ")")
        return f"[{title}]({self.url})"


def _target(query):
    """A supported link as it is; anything else becomes a YouTube search."""
    query = query.strip().strip("<>")
    parsed = urlparse(query)
    if parsed.scheme not in ("http", "https"):
        return f"ytsearch1:{query}"
    host = (parsed.hostname or "").lower()
    if not any(host == site or host.endswith("." + site) for site in ALLOWED_HOSTS):
        raise SongError("Only YouTube and SoundCloud links are supported.")
    return query


def _extract(target):
    try:
        with yt_dlp.YoutubeDL(OPTIONS) as ydl:
            info = ydl.extract_info(target, download=False)
    except yt_dlp.utils.DownloadError as error:
        print(f"yt-dlp: {error}")
        raise SongError("I couldn't load that song. Details are in the bot's terminal.") from error
    if "entries" in info:  # a search result
        entries = list(info["entries"])
        if not entries:
            raise SongError("No results found.")
        info = entries[0]
    if not info.get("url"):
        raise SongError("That link isn't a single playable song.")
    return info


async def find_track(query, requester):
    info = await asyncio.to_thread(_extract, _target(query))
    return Track(info.get("title") or "Unknown title", info["webpage_url"],
                 info.get("duration") or 0, requester)


async def stream_info(track):
    """A fresh audio address. These expire, so fetch it right before playing."""
    return await asyncio.to_thread(_extract, track.url)
