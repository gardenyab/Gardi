import asyncio
import os
import utils
import time
import json
import traceback
import utils.HydrogramUtils as hydroUtils
import utils.data as dataManager
import utils.StringsManager as stringsManager
import app.aliases as aliases
import app.shortcuts as shortcuts
import spotipy
from app.cache import config, chatCachedData, cacheConfig

from utils import getDateCode
from openai import OpenAI, AsyncOpenAI
from datetime import datetime
from colorama import Fore
from app import routers
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.types import Message, ChatPermissions
from typing import Callable, Dict, Any, Awaitable
from collections import defaultdict
from aiogram import BaseMiddleware

DB_PATH = "./data/database.db"

cacheConfig()

class Models():
    def __init__(self):
        self.groq = OpenAI(api_key=config["groqApiKey"], base_url="https://api.groq.com/openai/v1")
        self.asyncGroq = AsyncOpenAI(api_key=config["groqApiKey"], base_url="https://api.groq.com/openai/v1")
        self.scope = (
            "user-read-playback-state playlist-read-private playlist-read-collaborative"
            " user-modify-playback-state user-library-modify user-library-read"
            " playlist-modify-public playlist-modify-private"
        )
        self.spotifyAuth = spotipy.oauth2.SpotifyOAuth(
            client_id=config["spotifyClientId"],
            client_secret=config["spotifyClientSecret"],
            redirect_uri=config.get("spotifyRedirectUri", "https://example.com/spotify"),
            scope=self.scope,
        )

shortcuts.init()
strings = stringsManager.Localizer()
startTime = round(time.time())
bot = Bot(token=config["botToken"], default=DefaultBotProperties(
    parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
dp = Dispatcher()
bmodels = Models()

class BotsMiddleware(BaseMiddleware):
    def __init__(self):
        self.buffer = defaultdict(int)
        self.flush_task = asyncio.create_task(self.flush_periodically())

    async def isAntispam(self, user_id: int):
        antispamData = dataManager.Antispam()
        await antispamData.load()
        return str(user_id) in antispamData.data

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        if not event.from_user:
            return await handler(event, data)

        userId = event.from_user.id
        chatId = event.chat.id
        text = (event.text or event.caption or "").lower()
        if await self.isAntispam(userId) and text not in aliases.CHECK_ANTISPAM + aliases.START:
            if event.new_chat_members:
                for member in event.new_chat_members:
                    if member.id == userId:
                        return await handler(event, data)
            return

        if config.get("isBeta") and userId not in config.get("betaTestersIds", []):
            return

        if userId != chatId:
            self.buffer[(userId, chatId)] += 1

        return await handler(event, data)

    async def flush_periodically(self):
        while True:
            await asyncio.sleep(5)
            await self.do_flush()

    async def do_flush(self):
        if not self.buffer:
            return

        current_data = dict(self.buffer)
        self.buffer.clear()

        for (userId, chatId), count in current_data.items():
            await self.saveToDb(userId, chatId, count)
        await dataManager.flushAllDirty()

    async def saveToDb(self, userId: int, chatId: int, count: int):
        try:
            participant = dataManager.Participant(userId, chatId)
            await participant.load()
            if not isinstance(participant.data["active"]["all"], int):
                participant.data["active"]["all"] = len(participant.data["active"]["all"])
            participant.data["active"]["all"] += count
            day_code = getDateCode(1)
            week_code = getDateCode(2)
            month_code = getDateCode(3)
            participant.data['active']["daily"][day_code] = participant.data['active']["daily"].get(day_code, 0) + count
            participant.data['active']["weekly"][week_code] = participant.data['active']["weekly"].get(week_code, 0) + count
            participant.data['active']["monthly"][month_code] = participant.data['active']["monthly"].get(month_code, 0) + count
            await participant.save()
        except Exception:
            await utils.error(traceback.format_exc(), "hs")

async def periodicPermissionsCheck():
    while True:
        try:
            now = int(time.time())
            chatIds = [
                chatId for chatId, cdata in list(chatCachedData.items())
                if any((m.get("until") or 1000000000000) <= now for m in cdata.get("mutes", []))
                or any((b.get("until") or 1000000000000) <= now for b in cdata.get("bans", []))
            ]
            if chatIds:
                await checkPermissions(chatIds, bot)
        except Exception:
            await utils.error(traceback.format_exc(), "hs")
        await asyncio.sleep(30)

async def checkPermissions(chatIds, bot):
    for chatId in chatIds:
        chat = dataManager.Chat(chatId)
        await chat.load()

        if chat.data == {}:
            continue

        async def sendSystemMessage(text):
            if not chat.data.get("systemMessages", True):
                return
            try:
                await bot.send_message(chatId, text, message_thread_id=chat.data.get("systemMessagesThreadId"))
            except Exception:
                try:
                    await bot.send_message(chatId, text)
                except Exception:
                    pass

        if chat.data.get("mutes"):
            for i in list(chat.data["mutes"]):
                if (i.get("until") or 1000000000000) <= int(time.time()):
                    userId = i["userId"]
                    userName = await utils.getUserName(None, userId, chatId)
                    try:
                        await bot.restrict_chat_member(
                            chat_id=chatId,
                            user_id=int(userId),
                            permissions=ChatPermissions(
                                can_send_messages=True,
                                can_send_audios=True,
                                can_send_documents=True,
                                can_send_photos=True,
                                can_send_videos=True,
                                can_send_video_notes=True,
                                can_send_voice_notes=True,
                                can_send_polls=True,
                                can_send_other_messages=True,
                                can_add_web_page_previews=True,
                                can_react_to_messages=True,
                                can_edit_tag=True,
                                can_change_info=True,
                                can_invite_users=True,
                                can_pin_messages=True,
                                can_manage_topics=True
                            )
                        )
                        if i in chat.data["mutes"]:
                            chat.data["mutes"].remove(i)
                            await chat.save()

                        await sendSystemMessage(await strings.t("moderation.automaticUnmuteText", chatId, isChat=True, userName=userName))
                    except Exception as e:
                        if "not enough rights" in str(e):
                            if i in chat.data["mutes"]:
                                chat.data["mutes"].remove(i)
                                await chat.save()
                            await sendSystemMessage(await strings.t("moderation.automaticUnmuteError", chatId, isChat=True, userName=userName))
                        elif "user is an administrator of the chat" in str(e):
                            if i in chat.data["mutes"]:
                                chat.data["mutes"].remove(i)
                                await chat.save()
                            await sendSystemMessage(await strings.t("moderation.automaticUnmuteAdminError", chatId, isChat=True, userName=userName))
                            continue
                        await utils.error(traceback.format_exc(), "hs")

        if chat.data.get("bans"):
            for i in list(chat.data["bans"]):
                if (i.get("until") or 1000000000000) <= int(time.time()):
                    userId = i["userId"]
                    userName = await utils.getUserName(None, userId, chatId)
                    try:
                        await bot.unban_chat_member(
                            chat_id=chatId,
                            user_id=int(userId),
                            only_if_banned=True
                        )
                        if i in chat.data["bans"]:
                            chat.data["bans"].remove(i)
                            await chat.save()

                        await sendSystemMessage(await strings.t("moderation.automaticUnbanText", chatId, isChat=True, userName=userName))
                    except Exception as e:
                        if "not enough rights" in str(e):
                            if i in chat.data["bans"]:
                                chat.data["bans"].remove(i)
                                await chat.save()
                            await sendSystemMessage(await strings.t("moderation.automaticUnbanError", chatId, isChat=True, userName=userName))
                        elif "user is an administrator of the chat" in str(e):
                            if i in chat.data["bans"]:
                                chat.data["bans"].remove(i)
                                await chat.save()
                            await sendSystemMessage(await strings.t("moderation.automaticUnbanAdminError", chatId, isChat=True, userName=userName))
                            continue
                        await utils.error(traceback.format_exc(), "hs")

async def cacheAllData():
    await dataManager.loadAllConfigs()
    await dataManager.preloadAllData()
    print("Закешил")

async def periodicDbBackup():
    while True:
        await asyncio.sleep(2 * 60 * 60)
        try:
            await dataManager.sendDbBackup(bot)
        except Exception:
            await utils.error(traceback.format_exc(), "backup")

async def main():
    os.system("cls" if os.name == "nt" else "clear")

    print(Fore.CYAN + config["startText"] + Fore.WHITE)
    await cacheAllData()
    for router in routers:
        dp.include_router(router)

    middleware = BotsMiddleware()
    asyncio.create_task(periodicPermissionsCheck())
    asyncio.create_task(periodicDbBackup())
    hydrogram_task = asyncio.create_task(hydroUtils.main())
    polling_task = None
    try:
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            dp.message.outer_middleware(middleware)
            polling_task = asyncio.create_task(dp.start_polling(bot))
            done, _ = await asyncio.wait(
                (hydrogram_task, polling_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if hydrogram_task in done:
                await hydrogram_task
            await polling_task
        finally:
            await middleware.do_flush()
            await dataManager.closeDb()
            await utils.closeHttpSession()
            tasks = [hydrogram_task]
            if polling_task is not None:
                tasks.append(polling_task)
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    except Exception as e:
        print(f"\n~ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n{e.__class__.__name__}: {traceback.format_exc()}")
