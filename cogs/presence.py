import os
import random
from collections import deque
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import nextcord
from nextcord.ext import commands, tasks

# Presence is global for the bot account, so it is driven by one "home" guild.
HOME_GUILD_ID = int(os.getenv("PRESENCE_GUILD_ID", "1357420845970100335"))
FRYDERYK_ID = 1509172325541740605

# How long a channel counts as "busy" and how many messages it takes.
ACTIVITY_WINDOW = timedelta(hours=1)
BUSY_PER_HOUR = 40
# How long after Fryderyk speaks the bot keeps commenting on him.
FRYDERYK_MINUTES = 10
NIGHT_START, NIGHT_END = 1, 8

# Pools picked at random. {n} = number, {channel} = channel name without the
# emoji prefix. Unlike Fryderyk these live in code, not in the database, because
# this bot has no database layer at all.
LINES = {
    "voice": [
        "podsłuchuje voice ({n} os.)",
        "na voice, nie pytaj",
        "{n} os. na voice i żadna nie mutuje",
    ],
    "fryderyk": [
        "patrzy, jak fryderyk się kompromituje",
        "nie, fryderyk nie ma racji",
        "fryderyk znowu coś wymyślił",
        "czyta fryderyka, traci czas",
    ],
    "busy": [
        "nie nadąża za #{channel}",
        "#{channel} się rozpędziło",
        "scrolluje #{channel}, bez entuzjazmu",
    ],
    "night": [
        "śpi",
        "render leci, on śpi",
        "4:00, jeszcze chwilę",
    ],
    "idle": [
        "retopologia",
        "unwrapuje, nie przeszkadzać",
        "czeka na drukarkę",
        "lutuje coś małego",
        "szuka czegoś cytrynowego",
        "osu, tylko trudne mapy",
        "blender znowu crashnął",
        "mam wkurwa na uczelniany net",
        "patrzy w monitor",
        "idk",
    ],
}


class PresenceCog(commands.Cog):
    """
    Keeps the bot's custom status in sync with what is going on. Every ~2 min the
    first matching rule wins: people on voice, Fryderyk talking recently, a busy
    channel, night time (idle) and finally a random line from the pool.

    Everything is derived from what the gateway already gives us - voice states
    and an in-memory window of recent messages - so there is no database call and
    nothing to fail at boot.
    """

    def __init__(self, client, config):
        self.client = client
        self.config = config
        self.tz = ZoneInfo(os.getenv("TIMEZONE", "Europe/Warsaw"))
        # (timestamp, channel_name) for human messages in the last ACTIVITY_WINDOW.
        self.recent = deque(maxlen=2000)
        self.last_fryderyk = None
        self._last = None

    @commands.Cog.listener()
    async def on_ready(self):
        # Started here, not in __init__: cogs are built before the event loop runs.
        # on_ready also fires on reconnects, hence the guard.
        if not self.update_presence.is_running():
            self.update_presence.start()

    def cog_unload(self):
        self.update_presence.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: nextcord.Message):
        if not message.guild or message.guild.id != HOME_GUILD_ID:
            return

        if message.author.id == FRYDERYK_ID:
            self.last_fryderyk = datetime.now(timezone.utc)
            return

        if message.author.bot:
            return

        self.recent.append(
            (datetime.now(timezone.utc), getattr(message.channel, "name", "") or "")
        )

    # --- rule evaluation ---

    def _voice_count(self, guild):
        return sum(
            1
            for channel in guild.voice_channels
            for member in channel.members
            if not member.bot
        )

    def _busiest_channel(self):
        """Returns (channel_name, count) for the busiest channel in the window."""
        cutoff = datetime.now(timezone.utc) - ACTIVITY_WINDOW
        while self.recent and self.recent[0][0] < cutoff:
            self.recent.popleft()

        counts = {}
        for _, name in self.recent:
            counts[name] = counts.get(name, 0) + 1
        if not counts:
            return None
        return max(counts.items(), key=lambda item: item[1])

    @staticmethod
    def _pick(kind, **fmt):
        pool = LINES.get(kind) or []
        if not pool:
            return None
        line = random.choice(pool)
        try:
            return line.format(**fmt)
        except (KeyError, IndexError, ValueError):
            return line

    def _decide(self):
        guild = self.client.get_guild(HOME_GUILD_ID)

        voice = self._voice_count(guild) if guild is not None else 0
        if voice:
            return nextcord.Status.online, self._pick("voice", n=voice)

        if self.last_fryderyk is not None:
            fresh = datetime.now(timezone.utc) - self.last_fryderyk
            if fresh < timedelta(minutes=FRYDERYK_MINUTES):
                return nextcord.Status.online, self._pick("fryderyk")

        busiest = self._busiest_channel()
        if busiest and busiest[1] >= BUSY_PER_HOUR:
            return nextcord.Status.online, self._pick(
                "busy", channel=busiest[0].split("┃")[-1]
            )

        hour = datetime.now(self.tz).hour
        is_night = (
            (NIGHT_START <= hour < NIGHT_END)
            if NIGHT_START <= NIGHT_END
            else (hour >= NIGHT_START or hour < NIGHT_END)
        )
        if is_night and (not busiest or busiest[1] < 5):
            return nextcord.Status.idle, self._pick("night")

        return nextcord.Status.online, self._pick("idle")

    @tasks.loop(seconds=120)
    async def update_presence(self):
        try:
            status, text = self._decide()
            text = (text or "")[:128] or None
            if (status, text) == self._last:
                return
            activity = nextcord.CustomActivity(name=text) if text else None
            await self.client.change_presence(status=status, activity=activity)
            self._last = (status, text)
        except Exception as e:
            print(f"[presence] update failed: {e}")
