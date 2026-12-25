"""Finding songs with yt-dlp."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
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
    info: dict = field(default=None, repr=False)  # saved lookup, reused to start faster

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
    if not info.get("url"):  # a playlist or channel page
        raise SongError("That link isn't a single playable song.")
    return yt_dlp.YoutubeDL.sanitize_info(info)


async def find_track(query, requester):
    info = await asyncio.to_thread(_extract, _target(query))
    return Track(info.get("title") or "Unknown title", info["webpage_url"],
                 info.get("duration") or 0, requester, info)


def open_stream(track):
    """Have yt-dlp download the song to a pipe.

    YouTube rejects FFmpeg when it fetches the audio address itself (403), so
    yt-dlp does the download. Handing it the lookup made by find_track avoids a
    second one. If that address has expired, yt-dlp looks the song up again.
    """
    command = [sys.executable, "-m", "yt_dlp", "--format", OPTIONS["format"], "--no-playlist",
               "--quiet", "--no-warnings", "--output", "-"]
    path = None
    if track.info:
        with tempfile.NamedTemporaryFile("w", suffix=".info.json", delete=False) as file:
            json.dump(track.info, file)
            path = file.name
        command += ["--load-info-json", path]
    else:
        command += ["--", track.url]
    stream = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    stream.info_path = path
    return stream


def close_stream(stream):
    """Stop the download and delete its temporary file."""
    if stream.poll() is None:
        stream.kill()
        stream.wait()
    if getattr(stream, "info_path", None):
        try:
            os.remove(stream.info_path)
        except OSError as error:
            print(f"Could not delete {stream.info_path}: {error}")
