import json
import asyncio
import time
import utils as utils

app = None
_start_task = None
_user_cache: dict[str | int, tuple[float, object]] = {}
_USER_CACHE_TTL = 300.0


def _get_app():
    global app
    if app is None:
        from hydrogram import Client
        from app.cache import config

        data = config
        if not data.get("apiId"):
            with open("./data/config.json", 'r', encoding='utf-8') as file:
                data = json.load(file)
        app = Client(
            'Gardi',
            data["apiId"],
            data["apiHash"],
            bot_token=data["botToken"],
            workdir="./sessions",
        )
    return app


async def _ensure_started():
    global _start_task
    if _start_task is None:
        _start_task = asyncio.create_task(_get_app().start())
    await _start_task


async def getUser(userId: int | str):
    cache_key = str(userId).lower().lstrip("@")
    now = time.monotonic()
    cached = _user_cache.get(cache_key)
    if cached and (now - cached[0]) < _USER_CACHE_TTL:
        return cached[1]
    try:
        await _ensure_started()
        user = await _get_app().get_users(userId)
        if user is not None:
            _user_cache[cache_key] = (now, user)
            if getattr(user, "id", None) is not None:
                _user_cache[str(user.id)] = (now, user)
            if getattr(user, "username", None):
                _user_cache[user.username.lower()] = (now, user)
        return user
    except Exception:
        return None


def generateFullname(user):
    if user is None:
        return "Unknown"
    try:
        full = f"{user.first_name or ''} {user.last_name or ''}".strip()
        return full or "Unknown"
    except Exception:
        return "Some name"


async def getUsers(chatId: int):
    await _ensure_started()
    return _get_app().get_chat_members(chatId)


async def downloadMedia(fileId: str):
    await _ensure_started()
    return await _get_app().download_media(fileId, in_memory=True)


async def main():
    await _ensure_started()
    await utils.log("<b>Gardi</b> started successfully!")
