import asyncio
import io
import json
import random
import string
import time
import urllib.parse
import uuid

import aiofiles
import aiohttp
import spotipy
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from aiogram.types import BufferedInputFile

import utils
import utils.data as dataManager
from app.cache import config, usersCachedData

DEFAULT_COVER_URL = "https://community.spotify.com/t5/image/serverpage/image-id/55829iC2AD64ADB887E2A5/image-size/large?v=v2&px=999"
FONT_URL = "https://raw.githubusercontent.com/kamekuro/assets/master/fonts/Onest-Bold.ttf"

_cached_font_bytes: bytes | None = None
_banner_file_cache: dict[str, tuple[str, float]] = {}


async def getFontBytes() -> bytes | None:
    global _cached_font_bytes
    if _cached_font_bytes is not None:
        return _cached_font_bytes
    for path in ("./assets/fonts/font.ttf", "./fonts/font.ttf"):
        try:
            async with aiofiles.open(path, "rb") as f:
                _cached_font_bytes = await f.read()
                return _cached_font_bytes
        except FileNotFoundError:
            continue
    try:
        _cached_font_bytes = await utils.download_bytes(FONT_URL)
    except Exception:
        _cached_font_bytes = None
    return _cached_font_bytes


class Banners:
    def __init__(
        self,
        title: str,
        artists: str,
        cover_bytes: bytes | None,
        font_bytes: bytes | None,
        duration_ms: int = 0,
        progress_ms: int = 0,
        blur_intensity: int = 40,
    ):
        self.title = title or "Unknown"
        self.artists = artists or "Unknown"
        self.duration_ms = duration_ms or 0
        self.progress_ms = progress_ms or 0
        self.blur_intensity = blur_intensity
        self.cover = (
            Image.open(io.BytesIO(cover_bytes)).convert("RGBA")
            if cover_bytes
            else Image.new("RGBA", (600, 600), (30, 30, 30, 255))
        )
        self.font_bytes = font_bytes

    def _get_font(self, size: int):
        if self.font_bytes:
            return ImageFont.truetype(io.BytesIO(self.font_bytes), size)
        for path in ("./assets/fonts/font.ttf", "./fonts/font.ttf"):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
        return ImageFont.load_default()

    def _truncate_text(self, text: str, font, max_width: int, draw) -> str:
        if draw.textlength(text, font=font) <= max_width:
            return text
        ellipsis = "..."
        low, high = 0, len(text)
        best = ellipsis
        while low <= high:
            mid = (low + high) // 2
            candidate = text[:mid].rstrip() + ellipsis
            if draw.textlength(candidate, font=font) <= max_width:
                best = candidate
                low = mid + 1
            else:
                high = mid - 1
        return best

    def _create_glow(self, width: int, height: int, radius: int, color=(0, 0, 0, 180), blur: int = 30) -> Image.Image:
        glow = Image.new("RGBA", (width + blur * 4, height + blur * 4), (0, 0, 0, 0))
        draw = ImageDraw.Draw(glow)
        draw.rounded_rectangle(
            (blur * 2, blur * 2, width + blur * 2, height + blur * 2),
            radius=radius,
            fill=color,
        )
        return glow.filter(ImageFilter.GaussianBlur(blur))

    def _round_corners(self, im: Image.Image, rad: int) -> Image.Image:
        scale = 4
        w, h = im.size
        mask = Image.new("L", (w * scale, h * scale), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((0, 0, w * scale, h * scale), radius=rad * scale, fill=255)
        mask = mask.resize((w, h), Image.Resampling.LANCZOS)
        im_copy = im.copy()
        im_copy.putalpha(mask)
        return im_copy

    def _format_time(self, ms: int) -> str:
        seconds = max(0, (ms or 0) // 1000)
        return f"{seconds // 60}:{seconds % 60:02d}"

    def _create_background(self, width: int, height: int) -> Image.Image:
        bg = self.cover.copy()
        bg_ratio = bg.width / bg.height
        target_ratio = width / height
        if bg_ratio > target_ratio:
            new_height = height
            new_width = int(new_height * bg_ratio)
        else:
            new_width = width
            new_height = int(new_width / bg_ratio)
        bg = bg.resize((new_width, new_height), Image.Resampling.LANCZOS)
        left = (new_width - width) // 2
        top = (new_height - height) // 2
        bg = bg.crop((left, top, left + width, top + height))
        bg = bg.filter(ImageFilter.GaussianBlur(self.blur_intensity))
        enhancer = ImageEnhance.Brightness(bg)
        bg = enhancer.enhance(0.32)
        return bg

    def horizontal(self) -> io.BytesIO:
        W, H = 1500, 600
        bg = self._create_background(W, H)
        draw = ImageDraw.Draw(bg)

        cover_size = 460
        cover_x = 70
        cover_y = (H - cover_size) // 2

        shadow = self._create_glow(cover_size, cover_size, 40, (0, 0, 0, 180), blur=25)
        bg.paste(shadow, (cover_x - 50, cover_y - 40), shadow)

        cover_img = self.cover.resize((cover_size, cover_size), Image.Resampling.LANCZOS)
        cover_rounded = self._round_corners(cover_img, 40)
        bg.paste(cover_rounded, (cover_x, cover_y), cover_rounded)

        text_x = cover_x + cover_size + 70
        max_text_w = W - text_x - 80

        font_title = self._get_font(76)
        font_artist = self._get_font(46)
        font_time = self._get_font(34)

        title_text = self._truncate_text(self.title, font_title, max_text_w, draw)
        artist_text = self._truncate_text(self.artists, font_artist, max_text_w, draw)

        has_progress = self.duration_ms > 0
        if has_progress:
            draw.text((text_x, cover_y + 35), title_text, font=font_title, fill=(255, 255, 255, 255))
            draw.text((text_x, cover_y + 135), artist_text, font=font_artist, fill=(195, 195, 195, 255))

            bar_y = cover_y + 335
            bar_h = 16
            bar_radius = 8
            draw.rounded_rectangle(
                (text_x, bar_y, text_x + max_text_w, bar_y + bar_h),
                radius=bar_radius,
                fill=(255, 255, 255, 55),
            )
            progress_ratio = min(1.0, max(0.0, self.progress_ms / self.duration_ms))
            fill_w = max(bar_h, int(max_text_w * progress_ratio))
            draw.rounded_rectangle(
                (text_x, bar_y, text_x + fill_w, bar_y + bar_h),
                radius=bar_radius,
                fill=(255, 255, 255, 255),
            )

            cur_time_str = self._format_time(self.progress_ms)
            tot_time_str = self._format_time(self.duration_ms)
            time_y = bar_y + 32
            draw.text((text_x, time_y), cur_time_str, font=font_time, fill=(180, 180, 180, 255))
            tot_w = draw.textlength(tot_time_str, font=font_time)
            draw.text((text_x + max_text_w - tot_w, time_y), tot_time_str, font=font_time, fill=(180, 180, 180, 255))
        else:
            draw.text((text_x, H // 2 - 80), title_text, font=font_title, fill=(255, 255, 255, 255))
            draw.text((text_x, H // 2 + 20), artist_text, font=font_artist, fill=(180, 180, 180, 255))

        out = io.BytesIO()
        bg.save(out, format="PNG")
        out.seek(0)
        return out


async def fetchiTunesCover(query: str) -> str | None:
    url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=song&limit=1"
    try:
        session = utils.getHttpSession()
        async with session.get(url) as response:
            if response.status == 200:
                data = await response.json(content_type=None)
                if data.get("resultCount", 0) > 0:
                    artwork = data["results"][0].get("artworkUrl100")
                    if artwork:
                        return artwork.replace("100x100bb", "600x600bb")
    except Exception:
        pass
    return None


# ==================== SPOTIFY ====================

async def refreshAndGetSp(userId: int, token: dict):
    from bot import bmodels

    token_info = await asyncio.to_thread(bmodels.spotifyAuth.refresh_access_token, token["refresh_token"])
    user_data = dataManager.User(userId)
    await user_data.load()
    user_data.data["spotifyAccessToken"] = token_info
    await user_data.save()
    return spotipy.Spotify(auth=token_info["access_token"])


async def getSpotifyClient(userId: int) -> spotipy.Spotify | None:
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    token = user_data.get("spotifyAccessToken")
    if not token or not isinstance(token, dict) or "access_token" not in token:
        return None
    if token.get("expires_at") and int(time.time()) >= int(token["expires_at"]) - 30 and token.get("refresh_token"):
        try:
            return await refreshAndGetSp(userId, token)
        except Exception:
            pass
    return spotipy.Spotify(auth=token["access_token"])


async def callSpotify(userId: int, func_Getter, *args, **kwargs):
    userId = int(userId)
    sp = await getSpotifyClient(userId)
    if sp is None:
        return None
    try:
        method = func_Getter(sp)
        return await asyncio.to_thread(method, *args, **kwargs)
    except Exception as e:
        if getattr(e, "http_status", None) == 401 or "401" in str(e) or "The access token expired" in str(e):
            token = usersCachedData.get(userId, {}).get("spotifyAccessToken")
            if token and token.get("refresh_token"):
                sp = await refreshAndGetSp(userId, token)
                method = func_Getter(sp)
                return await asyncio.to_thread(method, *args, **kwargs)
        raise


async def fetchSpotifyTrack(userId: int, withoutImage: bool = False, allowPaused: bool = False) -> dict | None:
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    spotifyAccessToken = user_data.get("spotifyAccessToken")
    if not spotifyAccessToken or not isinstance(spotifyAccessToken, dict) or "access_token" not in spotifyAccessToken:
        return None

    try:
        currentPlayback = await callSpotify(userId, lambda sp: sp.current_playback)
    except Exception:
        return None

    if not currentPlayback or not currentPlayback.get("item"):
        return {"provider": "spotify", "playing": False, "empty": True} if allowPaused else None

    is_playing = bool(currentPlayback.get("is_playing", False))
    if not is_playing and not allowPaused:
        return {"provider": "spotify", "playing": False, "empty": True}

    item = currentPlayback["item"]
    track = item.get("name", "Unknown")
    track_id = item.get("id", "")
    artists = ", ".join([a.get("name", "") for a in item.get("artists", [])])
    album = item.get("album") or {}
    duration_ms = item.get("duration_ms", 0) or 0
    progress_ms = currentPlayback.get("progress_ms", 0) or 0

    album_images = album.get("images") or []
    cover_url = album_images[0].get("url") if album_images else None

    return {
        "provider": "spotify",
        "title": track,
        "artist": artists,
        "duration_ms": duration_ms,
        "progress_ms": progress_ms,
        "image": (cover_url or DEFAULT_COVER_URL) if not withoutImage else None,
        "playing": is_playing,
        "track_id": track_id,
    }


# ==================== LAST.FM ====================

async def fetchLastFmTrack(userId: int, withoutImage: bool = False) -> dict | None:
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    username = user_data.get("nowPlayingName")
    if not username:
        return None

    url = (
        f"http://ws.audioscrobbler.com/2.0/?method=user.getrecenttracks"
        f"&user={urllib.parse.quote(str(username))}&api_key={config.get('lastFmApiKey', '')}&format=json&limit=1"
    )
    try:
        session = utils.getHttpSession()
        async with session.get(url) as response:
            if response.status != 200:
                return None
            data = await response.json()
            recenttracks = data.get("recenttracks", {})
            tracks = recenttracks.get("track", [])
            if not tracks:
                return None
            if isinstance(tracks, dict):
                tracks = [tracks]

            track = tracks[0]
            artist_obj = track.get("artist", {})
            artist = artist_obj.get("#text", "Unknown") if isinstance(artist_obj, dict) else str(artist_obj)
            title = track.get("name", "Unknown")
            img_url = None

            if not withoutImage:
                images = track.get("image", [])
                img_url = images[-1]["#text"] if images and images[-1].get("#text") else None
                if img_url and "2a96cbd8b46e442fc41c2b86b821562f" in img_url:
                    img_url = None
                if not img_url:
                    img_url = await fetchiTunesCover(f"{artist} {title}") or await fetchiTunesCover(title)

            return {
                "provider": "lastfm",
                "title": title,
                "artist": artist,
                "image": (img_url or DEFAULT_COVER_URL) if not withoutImage else None,
                "playing": track.get("@attr", {}).get("nowplaying") == "true",
            }
    except Exception:
        return None


# ==================== YANDEX MUSIC (YNISON + REST API) ====================

async def _yandexGetTrackInfo(token: str, playable_id: str) -> dict | None:
    """Fetch Yandex Music track info directly via REST API."""
    url = f"https://api.music.yandex.net/tracks/{urllib.parse.quote(str(playable_id))}"
    headers = {
        "Authorization": f"OAuth {token}",
        "Accept": "application/json",
        "User-Agent": "Yandex-Music-API",
    }
    try:
        session = utils.getHttpSession()
        async with session.get(url, headers=headers) as resp:
            if resp.status != 200:
                return None
            payload = await resp.json(content_type=None)
            result = payload.get("result")
            if isinstance(result, list) and result:
                return result[0]
            if isinstance(result, dict):
                return result
    except Exception:
        return None
    return None


async def _yandexYnisonSession(token: str, action: str | None = None) -> dict:
    """
    Connects to Yandex Music Ynison WebSocket (as in YaMusic.py),
    fetches the current player state, and optionally applies a control action:
    action in (None, "pause", "prev", "next").
    """
    device_id = "".join(random.choices(string.ascii_lowercase, k=16))
    ws_proto = {
        "Ynison-Device-Id": device_id,
        "Ynison-Device-Info": json.dumps({"app_name": "Chrome", "type": 1}),
    }
    timeout = aiohttp.ClientTimeout(total=10)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.ws_connect(
                "wss://ynison.music.yandex.ru/redirector.YnisonRedirectService/GetRedirectToYnison",
                headers={
                    "Sec-WebSocket-Protocol": f"Bearer, v2, {json.dumps(ws_proto)}",
                    "Origin": "http://music.yandex.ru",
                    "Authorization": f"OAuth {token}",
                },
            ) as ws_redir:
                redir_msg = await ws_redir.receive()
                if not redir_msg or not redir_msg.data:
                    return {}
                redir_data = json.loads(redir_msg.data)

            host = redir_data.get("host")
            ticket = redir_data.get("redirect_ticket")
            if not host or not ticket:
                return {}

            ws_proto["Ynison-Redirect-Ticket"] = ticket
            init_payload = {
                "update_full_state": {
                    "player_state": {
                        "player_queue": {
                            "current_playable_index": -1,
                            "entity_id": "",
                            "entity_type": "VARIOUS",
                            "playable_list": [],
                            "options": {"repeat_mode": "NONE"},
                            "entity_context": "BASED_ON_ENTITY_BY_DEFAULT",
                            "version": {
                                "device_id": device_id,
                                "version": 9021243204784341000,
                                "timestamp_ms": 0,
                            },
                            "from_optional": "",
                        },
                        "status": {
                            "duration_ms": 0,
                            "paused": True,
                            "playback_speed": 1,
                            "progress_ms": 0,
                            "version": {
                                "device_id": device_id,
                                "version": 8321822175199937000,
                                "timestamp_ms": 0,
                            },
                        },
                    },
                    "device": {
                        "capabilities": {
                            "can_be_player": True,
                            "can_be_remote_controller": True,
                            "volume_granularity": 16,
                        },
                        "info": {
                            "device_id": device_id,
                            "type": "WEB",
                            "title": "Chrome Browser",
                            "app_name": "Chrome",
                        },
                        "volume_info": {"volume": 0},
                        "is_shadow": True,
                    },
                    "is_currently_active": False,
                },
                "rid": str(uuid.uuid4()),
                "player_action_timestamp_ms": 0,
                "activity_interception_type": "DO_NOT_INTERCEPT_BY_DEFAULT",
            }

            async with session.ws_connect(
                f"wss://{host}/ynison_state.YnisonStateService/PutYnisonState",
                headers={
                    "Sec-WebSocket-Protocol": f"Bearer, v2, {json.dumps(ws_proto)}",
                    "Origin": "http://music.yandex.ru",
                    "Authorization": f"OAuth {token}",
                },
            ) as ws:
                await ws.send_str(json.dumps(init_payload))
                response = await ws.receive()
                if not response or not response.data:
                    return {}
                ynison: dict = json.loads(response.data)

                if action in ("pause", "prev", "next"):
                    now_ms = int(time.time() * 1000)
                    ver_val = random.randint(10**18, 9 * 10**18)
                    player_state = ynison.get("player_state") or {}
                    status = dict(player_state.get("status") or {})
                    queue = dict(player_state.get("player_queue") or {})
                    playable_list = queue.get("playable_list") or []

                    if action == "pause":
                        new_paused = not bool(status.get("paused", False))
                        status["paused"] = new_paused
                        status["version"] = {
                            "device_id": device_id,
                            "version": ver_val,
                            "timestamp_ms": now_ms,
                        }
                        cmd_payload = {
                            "update_playing_status": {"playing_status": status},
                            "rid": str(uuid.uuid4()),
                            "player_action_timestamp_ms": now_ms,
                            "activity_interception_type": "DO_NOT_INTERCEPT_BY_DEFAULT",
                        }
                        await ws.send_str(json.dumps(cmd_payload))
                        try:
                            upd = await asyncio.wait_for(ws.receive(), timeout=2.0)
                            if upd and upd.data:
                                ynison = json.loads(upd.data)
                        except Exception:
                            pass
                        ynison.setdefault("player_state", {}).setdefault("status", {})["paused"] = new_paused

                    elif action in ("prev", "next") and playable_list:
                        cur_idx = int(queue.get("current_playable_index", 0))
                        if action == "next":
                            new_idx = (cur_idx + 1) % len(playable_list)
                        else:
                            new_idx = (cur_idx - 1) % len(playable_list)

                        status["progress_ms"] = 0
                        status["paused"] = False
                        status["version"] = {
                            "device_id": device_id,
                            "version": ver_val,
                            "timestamp_ms": now_ms,
                        }
                        queue["current_playable_index"] = new_idx
                        queue["version"] = {
                            "device_id": device_id,
                            "version": ver_val,
                            "timestamp_ms": now_ms,
                        }
                        cmd_payload = {
                            "update_player_state": {
                                "player_state": {
                                    "player_queue": queue,
                                    "status": status,
                                }
                            },
                            "rid": str(uuid.uuid4()),
                            "player_action_timestamp_ms": now_ms,
                            "activity_interception_type": "DO_NOT_INTERCEPT_BY_DEFAULT",
                        }
                        await ws.send_str(json.dumps(cmd_payload))
                        try:
                            upd = await asyncio.wait_for(ws.receive(), timeout=2.0)
                            if upd and upd.data:
                                ynison = json.loads(upd.data)
                        except Exception:
                            pass
                        ynison.setdefault("player_state", {}).setdefault("player_queue", {})["current_playable_index"] = new_idx
                        ynison.setdefault("player_state", {}).setdefault("status", {})["paused"] = False
                        ynison.setdefault("player_state", {}).setdefault("status", {})["progress_ms"] = 0

                return ynison
    except Exception:
        return {}


async def _parseYandexYnisonToTrack(token: str, ynison: dict, withoutImage: bool = False, allowPaused: bool = False) -> dict | None:
    if not ynison:
        return None
    player_state = ynison.get("player_state") or {}
    queue = player_state.get("player_queue") or {}
    playable_list = queue.get("playable_list") or []
    if not playable_list:
        return {"provider": "yandex", "playing": False, "empty": True} if allowPaused else None

    cur_idx = int(queue.get("current_playable_index", 0))
    if cur_idx < 0 or cur_idx >= len(playable_list):
        cur_idx = 0

    raw_track = playable_list[cur_idx]
    if raw_track.get("playable_type") == "LOCAL_TRACK":
        return {"provider": "yandex", "playing": False, "empty": True} if allowPaused else None

    status = player_state.get("status") or {}
    is_paused = bool(status.get("paused", False))
    is_playing = not is_paused

    if not is_playing and not allowPaused:
        return {"provider": "yandex", "playing": False, "empty": True}

    playable_id = str(raw_track.get("playable_id") or "")
    title = raw_track.get("title") or "Unknown"
    artist = raw_track.get("subtitle") or "Unknown"
    cover_url = None
    duration_ms = int(status.get("duration_ms") or 0)
    progress_ms = int(status.get("progress_ms") or 0)

    track_info = await _yandexGetTrackInfo(token, playable_id) if playable_id else None
    if track_info:
        title = track_info.get("title") or title
        artists_list = track_info.get("artists") or []
        if artists_list:
            artist = ", ".join(a.get("name", "") for a in artists_list if isinstance(a, dict) and a.get("name")) or artist
        if not duration_ms and track_info.get("durationMs"):
            duration_ms = int(track_info["durationMs"])
        if not withoutImage:
            cover_uri = track_info.get("coverUri") or track_info.get("ogImage")
            if cover_uri:
                cover_url = "https://" + cover_uri.replace("%%", "1000x1000")

    if not withoutImage and not cover_url:
        cover_opt = raw_track.get("cover_url_optional")
        if cover_opt:
            cover_url = "https://" + str(cover_opt).replace("%%", "1000x1000").lstrip("https://").lstrip("http://")
        else:
            cover_url = await fetchiTunesCover(f"{artist} {title}") or DEFAULT_COVER_URL

    return {
        "provider": "yandex",
        "title": title,
        "artist": artist,
        "duration_ms": duration_ms,
        "progress_ms": progress_ms,
        "image": (cover_url or DEFAULT_COVER_URL) if not withoutImage else None,
        "playing": is_playing,
        "track_id": playable_id,
    }


async def fetchYandexTrack(userId: int, withoutImage: bool = False, allowPaused: bool = False) -> dict | None:
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    token = user_data.get("yandexAccessToken")
    if not token:
        return None
    ynison = await _yandexYnisonSession(token, action=None)
    return await _parseYandexYnisonToTrack(token, ynison, withoutImage=withoutImage, allowPaused=allowPaused)


async def controlYandexTrack(userId: int, action: str) -> dict | None:
    """Control Yandex Music playback via Ynison ('pause', 'prev', 'next') and return updated track dict."""
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    token = user_data.get("yandexAccessToken")
    if not token:
        return None
    ynison = await _yandexYnisonSession(token, action=action)
    return await _parseYandexYnisonToTrack(token, ynison, withoutImage=False, allowPaused=True)


# ==================== COMMON ROUTERS & BANNERS ====================

async def fetchLastFmNp(userId: int, withoutImage: bool = False, allowPaused: bool = False) -> dict | None:
    """Router function that dispatches to Last.fm, Spotify, or Yandex Music according to user's musicProvider."""
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    provider = user_data.get("musicProvider", "lastfm")

    if provider == "spotify":
        return await fetchSpotifyTrack(userId, withoutImage=withoutImage, allowPaused=allowPaused)
    if provider == "yandex":
        return await fetchYandexTrack(userId, withoutImage=withoutImage, allowPaused=allowPaused)
    return await fetchLastFmTrack(userId, withoutImage=withoutImage)


async def currentMusicStatus(userId: int):
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    user_data = usersCachedData.get(userId, {})
    provider = user_data.get("musicProvider", "lastfm")

    if provider == "spotify":
        data = await fetchSpotifyTrack(userId, withoutImage=False, allowPaused=True)
    elif provider == "yandex":
        data = await fetchYandexTrack(userId, withoutImage=False, allowPaused=True)
    else:
        return None, "It works only with spotify or yandex"

    if not data or data.get("empty"):
        return None, "No track"
    return data, bool(data.get("playing", False))


async def getMusicMediaSrc(userId: int, data: dict, bot) -> str:
    """
    Generates the horizontal banner (1500x600), uploads it to logsChatId (cached for 20s),
    and returns `tg://photo?id=<file_id>` for `<img src="..."/>`.
    """
    userId = int(userId)
    provider = data.get("provider") or "lastfm"
    cover_url = data.get("image") or DEFAULT_COVER_URL

    logs_chat_id = config.get("logsChatId")
    if not logs_chat_id or not bot:
        return cover_url

    progress_bucket = (data.get("progress_ms", 0) or 0) // 15000
    cache_key = f"{provider}:{data.get('title')}:{data.get('artist')}:{progress_bucket}"
    now = time.time()
    cached = _banner_file_cache.get(cache_key)
    if cached and now - cached[1] < 25:
        return f"tg://photo?id={cached[0]}"

    try:
        cover_bytes = await utils.download_bytes(cover_url)
        font_bytes = await getFontBytes()
        banner_gen = Banners(
            title=str(data.get("title", "Unknown")),
            artists=str(data.get("artist", "Unknown")),
            cover_bytes=cover_bytes,
            font_bytes=font_bytes,
            duration_ms=int(data.get("duration_ms", 0) or 0),
            progress_ms=int(data.get("progress_ms", 0) or 0),
            blur_intensity=40,
        )
        banner_io = await asyncio.to_thread(banner_gen.horizontal)
        photo_file = BufferedInputFile(banner_io.getvalue(), filename="nowplaying.png")
        tmp_msg = await bot.send_photo(
            chat_id=logs_chat_id,
            photo=photo_file,
            disable_notification=True,
        )
        file_id = tmp_msg.photo[-1].file_id
        try:
            await tmp_msg.delete()
        except Exception:
            pass
        _banner_file_cache[cache_key] = (file_id, now)
        return f"tg://photo?id={file_id}"
    except Exception:
        return cover_url
