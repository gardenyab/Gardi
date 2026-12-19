import datetime
import utils.data as dataManager
import utils
import io

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps
from app.cache import usersCachedData

class Banners:
    def __init__(self, title, artists, track_cover, font_bytes):
        self.title = title[0:25]
        if self.title != title:
            self.title = self.title + "..."
        self.artists = (artists if isinstance(artists, str) else ", ".join(artists))[0:35]
        self.track_cover = track_cover
        self.font_bytes = font_bytes

    def _get_font(self, size):
        if not self.font_bytes:
            return ImageFont.load_default()
        try:
            return ImageFont.truetype(io.BytesIO(self.font_bytes), size)
        except Exception:
            return ImageFont.load_default()

    def _prepare_cover(self, w, h, radius):
        cover = Image.open(io.BytesIO(self.track_cover)).convert("RGBA")
        cover = ImageOps.fit(cover, (w, h), Image.Resampling.LANCZOS)

        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((0, 0, w, h), radius=radius, fill=255)

        output = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        output.paste(cover, (0, 0), mask=mask)
        return output

    def _prepare_background(self, w, h):
        bg = Image.open(io.BytesIO(self.track_cover)).convert("RGBA")
        bg = ImageOps.fit(bg, (w, h), Image.Resampling.BICUBIC)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=40))
        bg = ImageEnhance.Brightness(bg).enhance(0.4)
        return bg

    def horizontal(self):
        W, H = 1500, 600
        padding = 60

        cover_w = 640
        cover_h = 360

        title_font = self._get_font(55)
        artist_font = self._get_font(45)

        img = self._prepare_background(W, H)
        draw = ImageDraw.Draw(img)

        cover = self._prepare_cover(cover_w, cover_h, radius=40)

        cover_y = (H - cover_h) // 2
        img.paste(cover, (padding, cover_y), cover)

        text_x = padding + cover_w + 50

        draw.text((text_x, cover_y + 80), self.title[:35], font=title_font, fill="white")
        draw.text((text_x, cover_y + 170), self.artists[:45], font=artist_font, fill="#B3B3B3")

        by = io.BytesIO()
        img.save(by, format="PNG")
        by.seek(0)
        return by

class SteamApi():
    def __init__(self, apiKey: str, accountId: str, userId: int):
        self.apiKey = apiKey
        self.accountId = accountId
        self.userId = userId
        self.base_url = 'http://api.steampowered.com'

    async def getAccountInfo(self):
        if not self.apiKey or not self.accountId:
            return {}
        params = {'key': self.apiKey, 'steamid': self.accountId}
        url_profile = f'{self.base_url}/ISteamUser/GetPlayerSummaries/v0002/'
        profile_params = {'key': self.apiKey, 'steamids': self.accountId}

        session = await utils.getHttpSession()
        try:
            async with session.get(url_profile, params=profile_params, timeout=5) as profile_req:
                if profile_req.status != 200:
                    return {}

                profile_res = await profile_req.json()
                players = profile_res.get('response', {}).get('players', [])
                if not players:
                    return {}
                response = players[0]
        except Exception:
            return {}

        url_recent = f'{self.base_url}/IPlayerService/GetRecentlyPlayedGames/v0001/'
        try:
            async with session.get(url_recent, params=params, timeout=5) as recent_req:
                if recent_req.status == 200:
                    recent_res = await recent_req.json()
                    recent_games_list = recent_res.get('response', {}).get('games', [])

                    games = []
                    for game in recent_games_list:
                        games.append(f'<blockquote>•. {game["name"]} ~ <b>{game.get("playtime_2weeks", 0)}м. ({game.get("playtime_forever", 0)}м.)</b></blockquote>')
                    response["recentGames"] = '\n'.join(games[:5]) if games else "Нет недавних игр"
                else:
                    response["recentGames"] = "Нет недавних игр"
        except Exception:
            response["recentGames"] = "Нет недавних игр"

        for date_field in ['lastlogoff', 'timecreated']:
            if date_field in response and isinstance(response[date_field], (int, float)):
                response[date_field] = datetime.datetime.fromtimestamp(response[date_field]).isoformat().replace('T', ' ')
        if "timecreated" not in response:
            response["timecreated"] = "Скрыто"

        url_level = f'{self.base_url}/IPlayerService/GetSteamLevel/v0001/'
        try:
            async with session.get(url_level, params=params, timeout=5) as level_req:
                if level_req.status == 200:
                    level_res = await level_req.json()
                    response['steam_level'] = level_res.get('response', {}).get('player_level', 0)
                else:
                    response['steam_level'] = 0
        except Exception:
            response['steam_level'] = 0

        url_bans = f'{self.base_url}/ISteamUser/GetPlayerBans/v0001/'
        try:
            async with session.get(url_bans, params={'key': self.apiKey, 'steamids': self.accountId}, timeout=5) as bans_req:
                if bans_req.status == 200:
                    bans_res = await bans_req.json()
                    if 'players' in bans_res and len(bans_res['players']) > 0:
                        ban_data = bans_res['players'][0]
                        response['vac_banned'] = ban_data.get('VACBanned', False)
                        response['community_banned'] = ban_data.get('CommunityBanned', False)
                        response['number_of_vac_bans'] = ban_data.get('NumberOfVACBans', 0)
        except Exception:
            pass

        user = dataManager.User(self.userId)
        await user.load()
        user.data["steamCachedData"] = response
        await user.save()
        return response

    async def getFullOwnedGames(self):
        if not self.apiKey or not self.accountId:
            return {}
        url = f'{self.base_url}/IPlayerService/GetOwnedGames/v0001/'
        params = {
            'key': self.apiKey,
            'steamid': self.accountId,
            'include_appinfo': 'true',
            'format': 'json'
        }
        try:
            session = await utils.getHttpSession()
            async with session.get(url, params=params, timeout=5) as resp:
                if resp.status == 200:
                    res = await resp.json()
                    return res.get('response', {})
        except Exception:
            pass
        return {}

    async def getCurrentGame(self):
        data = await self.getAccountInfo()
        if not data:
            return None

        if "gameid" not in data:
            return None

        return {
            "title": data.get("gameextrainfo", "Unknown Game"),
            "id": data.get("gameid")
        }

    async def getFriends(self):
        if not self.apiKey or not self.accountId:
            return []
        url = f'{self.base_url}/ISteamUser/GetFriendList/v0001/'
        params = {'key': self.apiKey, 'steamid': self.accountId, 'relationship': 'friend'}
        try:
            session = await utils.getHttpSession()
            async with session.get(url, params=params, timeout=5) as resp:
                if resp.status == 200:
                    res = await resp.json()
                    return res.get('friendslist', {}).get('friends', [])
        except Exception:
            pass
        return []

    async def getGameDetails(self, appId: int):
        url = "https://store.steampowered.com/api/appdetails"
        user_lang = usersCachedData.get(int(self.userId), {}).get("lang", "ru")
        params = {'appids': appId, 'cc': "us", 'l': "russian" if user_lang == "ru" else 'english'}

        try:
            session = await utils.getHttpSession()
            async with session.get(url, params=params, timeout=5) as resp:
                if resp.status == 200:
                    res_json = await resp.json()
                    app_data = res_json.get(str(appId), {})
                    return app_data.get('data', {})
        except Exception:
            pass
        return None
