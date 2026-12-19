import os
import json
import time
import asyncio
import aiofiles
import copy
import utils
import aiosqlite

from app.cache import (
    usersCachedData,
    chatCachedData,
    participantsCachedData,
    usersLangsCachedData,
    chatLangsCachedData,
    antispamCachedData,
    promocodesCachedData,
    config,
)
from datetime import datetime
from typing import Optional, Dict, Any

DB_PATH = "./data/database.db"

_db: Optional[aiosqlite.Connection] = None
_db_lock = asyncio.Lock()
_dirty_users: set[int] = set()
_dirty_chats: set[int] = set()
_dirty_participants: set[str] = set()
_flush_task: Optional[asyncio.Task] = None

USER_CONFIG = {
    "lang": "ru",
    "news": True,
    "rp": True,
    "notification": True,
    "compact": False,
    "farmTime": 0,
    "cookies": 0,
    "diamonds": 0,
    "boost": 1,
    "promocodes": [],
    "nowPlayingName": None,
    "nowPlayingShowOnInfo": True,
    "medals": [],
    "medalForShow": None,
    "fonts": [],
    "fontForShow": "0",
    "burnedCookies": 0,
    "bakeTime": 0,
    "ingredients": False,
    "steamAccountId": None,
    "steamApiKey": None,
    "steamFreeAttempts": 0,
    "steamLastApiRequest": 0,
    "steamCachedData": {},
    "showSteamGameOnInfo": True,
    "speechToText": True,
    "buyedItems": [],
    "isBake": False,
    "steamApiRegion": "us",
    "messages": {},
    "richMessages": True,
    "musicProvider": "lastfm",
    "spotifyAccessToken": None,
    "yandexAccessToken": None,
    "toggleType": 0,
    "translitMedalFont": False
}

PARTICIPANT_CONFIG = {
    "firstJoin": None,
    "reputation": 0,
    "awards": [],
    "active": {
        "daily": {
            "dateChanged": 0
        },
        "weekly": {
            "dateChanged": 0
        },
        "monthly": {
            "dateChanged": 0
        },
        "all": 0
    },
    "mugs": [],
    "marriage": None,
    "relationship": [],
    "warns": [],
    "nickname": None
}

CHAT_CONFIG = {
    "lang": "ru",
    "news": True,
    "commands": {},
    "antispam": True,
    "casAntispam": False,
    "mutes": [],
    "bans": [],
    "speechToText": True,
    "warnLimit": 3,
    "welcomeText": None,
    "farewellText": None,
    "prefixes": False,
    "captcha": False,
    "botLinkDetector": False,
    "botLinkDetectorAction": ["mute", 18000],
    "stickerPackName": None,
    "antispamIgnoreList": [],
    "welcomeMessageThreadId": None,
    "farewellMessageThreadId": None,
    "captchaMessageThreadId": None,
    "rpCommands": {},
    "bannedWords": [],
    "bannedWordsEnabled": False,
    "bannedWordsAction": ["deleteMsg", 1800],
    "notes": {},
    "systemMessagesThreadId": None,
    "systemMessages": True,
    "ayugramDeleteDeletedReplies": True,
    "rules": None
}

COMMANDS_CONFIG = {
    "whoAreYou": True,
    "whoAmI": True,
    "report": True,
    "chatSettings": True,
    "mute": True,
    "ban": True,
    "kick": True,
    "warn": True,
    "muteList": True,
    "banList": True,
    "adminList": True,
    "cookiesFarm": True,
    "cookiesTop": True,
    "boost": True,
    "diamondsTop": True,
    "nameChange": True,
    "nowPlaying": True,
    "steamInfo": True,
    "bag": True,
    "shop": True,
    "top": True,
    "rp": True
}


async def getDb() -> aiosqlite.Connection:
    global _db
    if _db is not None:
        return _db
    async with _db_lock:
        if _db is None:
            os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
            conn = await aiosqlite.connect(DB_PATH, timeout=30.0)
            await conn.execute("PRAGMA journal_mode=WAL;")
            await conn.execute("PRAGMA synchronous=NORMAL;")
            await conn.execute("PRAGMA temp_store=MEMORY;")
            await conn.execute("PRAGMA cache_size=-32000;")
            await conn.execute("PRAGMA mmap_size=268435456;")
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    userId INTEGER PRIMARY KEY,
                    settings TEXT DEFAULT '{}'
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS chats (
                    chatId INTEGER PRIMARY KEY,
                    settings TEXT DEFAULT '{}'
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS participants (
                    patId TEXT PRIMARY KEY,
                    settings TEXT DEFAULT '{}'
                )
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS transfer_guards (
                    pairKey TEXT PRIMARY KEY,
                    data TEXT DEFAULT '{}'
                )
            """)
            await conn.commit()
            _db = conn
    return _db


def _scheduleFlush():
    global _flush_task
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _flush_task is None or _flush_task.done():
        _flush_task = loop.create_task(_delayedFlush())


async def _delayedFlush():
    await asyncio.sleep(0.5)
    await flushAllDirty()


async def flushAllDirty():
    if not (_dirty_users or _dirty_chats or _dirty_participants):
        return
    db = await getDb()

    users_to_save = list(_dirty_users)
    chats_to_save = list(_dirty_chats)
    parts_to_save = list(_dirty_participants)
    _dirty_users.clear()
    _dirty_chats.clear()
    _dirty_participants.clear()

    try:
        if users_to_save:
            user_rows = [
                (uid, json.dumps(usersCachedData[uid], ensure_ascii=False))
                for uid in users_to_save
                if uid in usersCachedData
            ]
            if user_rows:
                await db.executemany(
                    "INSERT INTO users (userId, settings) VALUES (?, ?) "
                    "ON CONFLICT(userId) DO UPDATE SET settings = excluded.settings",
                    user_rows,
                )

        if chats_to_save:
            chat_rows = [
                (cid, json.dumps(chatCachedData[cid], ensure_ascii=False))
                for cid in chats_to_save
                if cid in chatCachedData
            ]
            if chat_rows:
                await db.executemany(
                    "INSERT INTO chats (chatId, settings) VALUES (?, ?) "
                    "ON CONFLICT(chatId) DO UPDATE SET settings = excluded.settings",
                    chat_rows,
                )

        if parts_to_save:
            part_rows = [
                (pid, json.dumps(participantsCachedData[pid], ensure_ascii=False))
                for pid in parts_to_save
                if pid in participantsCachedData
            ]
            if part_rows:
                await db.executemany(
                    "INSERT INTO participants (patId, settings) VALUES (?, ?) "
                    "ON CONFLICT(patId) DO UPDATE SET settings = excluded.settings",
                    part_rows,
                )

        await db.commit()
    except Exception as e:
        print(f"Error flushing database batch: {e}")


async def closeDb():
    global _db
    await flushAllDirty()
    if _db is not None:
        await _db.close()
        _db = None


def _normalizeUserData(data: dict) -> tuple[dict, bool]:
    changed = False
    if not data or not isinstance(data, dict):
        data = copy.deepcopy(USER_CONFIG)
        data["createdAt"] = time.time()
        changed = True

    for key, value in USER_CONFIG.items():
        if key not in data:
            data[key] = copy.deepcopy(value)
            changed = True

    for obsolete_key in ("geminiPrompt", "geminiModel", "geminiImageModel", "geminiVisionModel", "geminiApiKey", "useMedalFont"):
        if obsolete_key in data:
            data.pop(obsolete_key, None)
            changed = True

    if data.get("fontForShow") is None:
        data["fontForShow"] = "0"
        changed = True

    rounded_boost = round(float(data.get("boost", 1)), 1)
    if data.get("boost") != rounded_boost:
        data["boost"] = rounded_boost
        changed = True

    if data.get("vip", False):
        data["cookies"] += 10000
        data["vip"] = False
        data["vipTime"] = 0
        changed = True

    current_day = int(datetime.now().strftime("%d%m%Y"))
    if current_day != data.get("steamLastApiRequest"):
        data["steamLastApiRequest"] = current_day
        data["steamFreeAttempts"] = 0
        changed = True

    return data, changed


def _normalizeChatData(data: dict) -> tuple[dict, bool]:
    changed = False
    if not data or not isinstance(data, dict):
        data = copy.deepcopy(CHAT_CONFIG)
        data["createdAt"] = time.time()
        changed = True

    for key, value in CHAT_CONFIG.items():
        if key not in data:
            data[key] = copy.deepcopy(value)
            changed = True

    if "commands" not in data or not isinstance(data["commands"], dict):
        data["commands"] = {}
        changed = True

    for cmd, default_val in COMMANDS_CONFIG.items():
        if cmd not in data["commands"]:
            data["commands"][cmd] = default_val
            changed = True

    return data, changed


def _normalizeParticipantData(data: dict) -> tuple[dict, bool]:
    changed = False
    if not data or not isinstance(data, dict):
        data = copy.deepcopy(PARTICIPANT_CONFIG)
        data["firstJoin"] = int(time.time())
        data["createdAt"] = time.time()
        changed = True

    for key, value in PARTICIPANT_CONFIG.items():
        if key not in data:
            data[key] = copy.deepcopy(value)
            changed = True

    now = datetime.now()
    current_day = int(now.strftime("%d"))
    current_week = int(now.strftime("%W"))
    current_month = int(now.strftime("%m"))
    current_year = int(now.strftime("%Y"))

    active = data.get("active")
    if not isinstance(active, dict):
        active = copy.deepcopy(PARTICIPANT_CONFIG["active"])
        data["active"] = active
        changed = True

    if isinstance(active.get("daily"), list):
        active["daily"] = {"dateChanged": current_month, f"{utils.getDateCode(1)}": active["daily"].count(current_day)}
        changed = True
    if isinstance(active.get("weekly"), list):
        active["weekly"] = {"dateChanged": current_year, f"{utils.getDateCode(2)}": active["weekly"].count(current_week)}
        changed = True
    if isinstance(active.get("monthly"), list):
        active["monthly"] = {"dateChanged": current_year, f"{utils.getDateCode(3)}": active["monthly"].count(current_month)}
        changed = True

    if not isinstance(active.get("daily"), dict) or active["daily"].get("dateChanged", 0) != current_month:
        active["daily"] = {"dateChanged": current_month}
        changed = True
    if not isinstance(active.get("weekly"), dict) or active["weekly"].get("dateChanged", 0) != current_year:
        active["weekly"] = {"dateChanged": current_year}
        changed = True
    if not isinstance(active.get("monthly"), dict) or active["monthly"].get("dateChanged", 0) != current_year:
        active["monthly"] = {"dateChanged": current_year}
        changed = True

    if isinstance(active.get("all"), list):
        active["all"] = len(active["all"])
        changed = True

    current_time = int(time.time())
    old_warns = data.get("warns") or []
    new_warns = [warn for warn in old_warns if isinstance(warn, dict) and (warn.get("until") is None or warn["until"] > current_time)]
    if len(new_warns) != len(old_warns):
        data["warns"] = new_warns
        changed = True

    return data, changed


class Antispam():
    _loaded = False

    def __init__(self):
        self.data = antispamCachedData

    async def load(self):
        if Antispam._loaded:
            self.data = antispamCachedData
            return
        try:
            filePath = "./data/antispam.json"
            async with aiofiles.open(filePath, 'r', encoding='utf-8') as file:
                content = await file.read()
                if content.strip():
                    loaded = json.loads(content)
                    if isinstance(loaded, dict):
                        antispamCachedData.clear()
                        antispamCachedData.update(loaded)
        except (FileNotFoundError, EOFError, ValueError):
            pass
        Antispam._loaded = True
        self.data = antispamCachedData

    async def save(self):
        if not isinstance(self.data, dict):
            return
        if self.data is not antispamCachedData:
            antispamCachedData.clear()
            antispamCachedData.update(self.data)
        try:
            filePath = "./data/antispam.json"
            async with aiofiles.open(filePath, mode='w', encoding='utf-8') as f:
                await f.write(json.dumps(antispamCachedData, ensure_ascii=False, indent=4))
        except Exception:
            pass

    async def addUser(self, userId, adminId, reason, onlyIgnore=False):
        await self.load()
        self.data[str(userId)] = {"reason": str(reason), "adminId": str(adminId), "onlyIgnore": onlyIgnore}
        await self.save()

    async def deleteUser(self, userId):
        await self.load()
        try:
            del self.data[str(userId)]
            await self.save()
        except KeyError:
            print(f"User with ID {userId} not found in antispam list")
        except Exception:
            pass


class Promocodes():
    _loaded = False

    def __init__(self):
        self.data = promocodesCachedData

    async def load(self):
        if Promocodes._loaded:
            self.data = promocodesCachedData
            return
        try:
            filePath = "./data/promocodes.json"
            async with aiofiles.open(filePath, 'r', encoding='utf-8') as file:
                content = await file.read()
                if content.strip():
                    loaded = json.loads(content)
                    if isinstance(loaded, dict):
                        promocodesCachedData.clear()
                        promocodesCachedData.update(loaded)
        except (FileNotFoundError, EOFError, ValueError):
            pass
        Promocodes._loaded = True
        self.data = promocodesCachedData

    async def save(self):
        if not isinstance(self.data, dict):
            return
        if self.data is not promocodesCachedData:
            promocodesCachedData.clear()
            promocodesCachedData.update(self.data)
        try:
            filePath = "./data/promocodes.json"
            async with aiofiles.open(filePath, mode='w', encoding='utf-8') as f:
                await f.write(json.dumps(promocodesCachedData, ensure_ascii=False, indent=4))
        except Exception:
            pass

    async def addPromocode(self, code: str, cookies: int = 0, diamonds: int = 0, boost: float = 0.0, activations: int = None):
        await self.load()
        self.data[code] = {
            "cookies": cookies,
            "diamonds": diamonds,
            "boost": boost,
            "activations": activations,
        }
        await self.save()
        await utils.log(f"Promocode '{code}' added with cookies: {cookies}, diamonds: {diamonds}, boost: {boost}, activations: {activations}", True)

    async def decreaseActivations(self, code: str):
        await self.load()
        if code in self.data:
            if self.data[code]["activations"] is not None and self.data[code]["activations"] > 0:
                self.data[code]["activations"] -= 1
                await self.save()
                await utils.log(f"Promocode '{code}' activations decremented to {self.data[code]['activations']}", True)
            else:
                await utils.log(f"Promocode '{code}' has unlimited activations or no activations left.", True)
        else:
            await utils.log(f"Promocode '{code}' not found.", True)

    async def removePromocode(self, code: str):
        await self.load()
        if code in self.data:
            del self.data[code]
            await self.save()
            await utils.log(f"Promocode '{code}' removed.", True)
        else:
            await utils.log(f"Promocode '{code}' not found.", True)


CONFIG_SPLIT_KEYS = {
    "./data/shop.json": {"shopItems", "shopLocales"},
    "./data/medals.json": {"medalsList", "fontsList"},
    "./data/casino.json": {"slotValues"},
}
MAIN_CONFIG_PATH = "./data/config.json"


async def loadAllConfigs() -> dict:
    merged = {}
    for path in [MAIN_CONFIG_PATH, *CONFIG_SPLIT_KEYS.keys()]:
        try:
            async with aiofiles.open(path, 'r', encoding='utf-8') as file:
                content = await file.read()
                if content.strip():
                    merged.update(json.loads(content))
        except (FileNotFoundError, EOFError, ValueError):
            pass
    config.clear()
    config.update(merged)
    return config


class Config():
    def __init__(self):
        self.data = {}

    def cacheConfig(self):
        for i in self.data.keys():
            config[i] = self.data[i]

    async def load(self):
        if config:
            self.data = config
            return
        self.data = await loadAllConfigs()

    async def save(self):
        if not self.data or not isinstance(self.data, dict) or len(self.data) == 0:
            return
        buckets = {path: {} for path in CONFIG_SPLIT_KEYS}
        main_data = {}
        for k, v in self.data.items():
            placed = False
            for path, keys in CONFIG_SPLIT_KEYS.items():
                if k in keys:
                    buckets[path][k] = v
                    placed = True
                    break
            if not placed:
                main_data[k] = v
        async with aiofiles.open(MAIN_CONFIG_PATH, mode='w', encoding='utf-8') as f:
            await f.write(json.dumps(main_data, ensure_ascii=False, indent=4))
        for path, bucket in buckets.items():
            async with aiofiles.open(path, mode='w', encoding='utf-8') as f:
                await f.write(json.dumps(bucket, ensure_ascii=False, indent=4))
        self.cacheConfig()


class User():
    def __init__(self, userId):
        self.userId = int(userId)
        self.data = usersCachedData.get(self.userId, {})

    def syncCache(self):
        usersCachedData[self.userId] = self.data

    async def ensureUserExists(self) -> Dict[str, Any]:
        if self.userId in usersCachedData:
            return usersCachedData[self.userId]
        db = await getDb()
        async with db.execute("SELECT settings FROM users WHERE userId = ?", (self.userId,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except json.JSONDecodeError:
                    return {}

        newSettings = copy.deepcopy(USER_CONFIG)
        newSettings["createdAt"] = time.time()
        usersCachedData[self.userId] = newSettings
        _dirty_users.add(self.userId)
        _scheduleFlush()
        return newSettings

    async def getSettings(self) -> Dict[str, Any]:
        if self.userId in usersCachedData:
            return usersCachedData[self.userId]
        data = await self.ensureUserExists()
        usersCachedData[self.userId] = data
        return data

    async def updateSettings(self, newSettings: Dict[str, Any]):
        usersCachedData[self.userId] = newSettings
        _dirty_users.add(self.userId)
        _scheduleFlush()

    async def load(self):
        if self.userId in usersCachedData:
            data = usersCachedData[self.userId]
            current_day = int(datetime.now().strftime("%d%m%Y"))
            if current_day != data.get("steamLastApiRequest"):
                data["steamLastApiRequest"] = current_day
                data["steamFreeAttempts"] = 0
                _dirty_users.add(self.userId)
                _scheduleFlush()
            self.data = data
            return

        raw = await self.getSettings()
        data, dataChanged = _normalizeUserData(raw)
        self.data = data
        self.syncCache()
        if dataChanged:
            await self.save()

    async def save(self):
        if not self.data or not isinstance(self.data, dict):
            return
        try:
            self.syncCache()
            _dirty_users.add(self.userId)
            _scheduleFlush()
        except Exception as e:
            print(f"Error saving User data for userId: {self.userId}. {str(e)}")


class Participant():
    def __init__(self, userId, chatId):
        self.oldParticipantId = f"{int(userId)}{abs(int(chatId))}"
        self.participantId = f"{int(userId)}_{abs(int(chatId))}"
        self.data = participantsCachedData.get(self.participantId, {})

    async def ensurePartExists(self) -> Dict[str, Any]:
        if self.participantId in participantsCachedData:
            return participantsCachedData[self.participantId]
        db = await getDb()
        async with db.execute("SELECT settings FROM participants WHERE patId = ?", (self.participantId,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except json.JSONDecodeError:
                    return {}

        newSettings = copy.deepcopy(PARTICIPANT_CONFIG)
        newSettings["firstJoin"] = int(time.time())
        newSettings["createdAt"] = time.time()
        participantsCachedData[self.participantId] = newSettings
        _dirty_participants.add(self.participantId)
        _scheduleFlush()
        return newSettings

    async def getSettings(self) -> Dict[str, Any]:
        return await self.ensurePartExists()

    async def updateSettings(self, newSettings: Dict[str, Any]):
        participantsCachedData[self.participantId] = newSettings
        _dirty_participants.add(self.participantId)
        _scheduleFlush()

    async def load(self):
        if self.participantId in participantsCachedData:
            data = participantsCachedData[self.participantId]
            current_time = int(time.time())
            warns = data.get("warns")
            if warns:
                filtered = [w for w in warns if isinstance(w, dict) and (w.get("until") is None or w["until"] > current_time)]
                if len(filtered) != len(warns):
                    data["warns"] = filtered
                    _dirty_participants.add(self.participantId)
                    _scheduleFlush()
            self.data = data
            return

        raw = await self.getSettings()
        data, changed = _normalizeParticipantData(raw)
        self.data = data
        participantsCachedData[self.participantId] = data
        if changed:
            await self.save()

    async def save(self):
        if not self.data or not isinstance(self.data, dict):
            return
        try:
            participantsCachedData[self.participantId] = self.data
            _dirty_participants.add(self.participantId)
            _scheduleFlush()
        except Exception as e:
            print(f"Error saving Participant data for userId: {self.participantId}. {str(e)}")


class Chat():
    def __init__(self, chatId):
        self.chatId = int(chatId)
        self.data = chatCachedData.get(self.chatId, {})

    def syncCache(self):
        chatCachedData[self.chatId] = self.data

    async def ensureChatExists(self) -> Dict[str, Any]:
        if self.chatId in chatCachedData:
            return chatCachedData[self.chatId]
        db = await getDb()
        async with db.execute("SELECT settings FROM chats WHERE chatId = ?", (self.chatId,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except json.JSONDecodeError:
                    return {}

        newSettings = copy.deepcopy(CHAT_CONFIG)
        newSettings["createdAt"] = time.time()
        chatCachedData[self.chatId] = newSettings
        _dirty_chats.add(self.chatId)
        _scheduleFlush()
        return newSettings

    async def getSettings(self) -> Dict[str, Any]:
        if self.chatId in chatCachedData:
            return chatCachedData[self.chatId]
        data = await self.ensureChatExists()
        chatCachedData[self.chatId] = data
        return data

    async def updateSettings(self, newSettings: Dict[str, Any]):
        chatCachedData[self.chatId] = newSettings
        _dirty_chats.add(self.chatId)
        _scheduleFlush()

    async def load(self):
        if self.chatId in chatCachedData:
            self.data = chatCachedData[self.chatId]
            return

        raw = await self.getSettings()
        data, dataChanged = _normalizeChatData(raw)
        self.data = data
        self.syncCache()
        if dataChanged:
            await self.save()

    async def save(self):
        if not self.data or not isinstance(self.data, dict):
            return
        try:
            self.syncCache()
            _dirty_chats.add(self.chatId)
            _scheduleFlush()
        except Exception as e:
            print(f"Error saving Chat data for chatId: {self.chatId}. {str(e)}")


async def preloadAllData():
    """Preload all users, chats, participants, antispam, and promocodes in bulk."""
    db = await getDb()

    async with db.execute("SELECT chatId, settings FROM chats") as cursor:
        rows = await cursor.fetchall()
    for chat_id_raw, settings_raw in rows:
        cid = int(chat_id_raw)
        try:
            parsed = json.loads(settings_raw) if settings_raw else {}
        except json.JSONDecodeError:
            parsed = {}
        data, changed = _normalizeChatData(parsed)
        chatCachedData[cid] = data
        if changed:
            _dirty_chats.add(cid)

    async with db.execute("SELECT userId, settings FROM users") as cursor:
        rows = await cursor.fetchall()
    for user_id_raw, settings_raw in rows:
        uid = int(user_id_raw)
        try:
            parsed = json.loads(settings_raw) if settings_raw else {}
        except json.JSONDecodeError:
            parsed = {}
        data, changed = _normalizeUserData(parsed)
        usersCachedData[uid] = data
        if changed:
            _dirty_users.add(uid)

    async with db.execute("SELECT patId, settings FROM participants") as cursor:
        rows = await cursor.fetchall()
    for pat_id_raw, settings_raw in rows:
        pid = str(pat_id_raw)
        try:
            parsed = json.loads(settings_raw) if settings_raw else {}
        except json.JSONDecodeError:
            parsed = {}
        data, changed = _normalizeParticipantData(parsed)
        participantsCachedData[pid] = data
        if changed:
            _dirty_participants.add(pid)

    await Antispam().load()
    await Promocodes().load()
    await flushAllDirty()


async def sendDbBackup(bot, chatId: int | None = None):
    from aiogram.types import FSInputFile

    if chatId is None:
        chatId = config.get("backupChatId", 0)
    if not chatId:
        raise ValueError("backupChatId is not configured")

    await flushAllDirty()
    db = await getDb()
    now = datetime.now()
    timestamp = now.strftime("%Y-%m-%d_%H-%M-%S")
    caption_time = now.strftime("%Y-%m-%d %H:%M:%S")
    backup_path = os.path.join(os.path.dirname(DB_PATH), f"backup_{timestamp}.db")
    async with aiosqlite.connect(backup_path) as backup_db:
        await db.backup(backup_db)
    try:
        await bot.send_document(
            chat_id=chatId,
            document=FSInputFile(backup_path, filename=f"database_{timestamp}.db"),
            caption=f"🗄 <b>Бекап БД</b>\n🕒 <code>{caption_time}</code>",
        )
    finally:
        if os.path.exists(backup_path):
            os.remove(backup_path)
