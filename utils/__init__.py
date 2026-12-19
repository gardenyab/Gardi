import utils.data as dataManager
import utils.HydrogramUtils as hydroUtils
import utils.StringsManager as stringsManager
import re
import os
import wave
import time
import aiohttp
import traceback
import utils as utils
import random
import secrets
import string
import io
import base64
import asyncio
import unicodedata
import spotipy
import utils.NowPlaying as nowPlaying
import utils.Steam as steamApi

from datetime import datetime
from colorama import Fore
from aiogram.types import InputSticker, BufferedInputFile, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest
from PIL import Image, ImageDraw, ImageFont
from aiogram import Bot, html
from aiogram.types import Message, ChatPermissions
from aiogram.enums import DiceEmoji
from app.cache import config, captcha_tasks, usersCachedData, chatCachedData, participantsCachedData, langs

strings = stringsManager.Localizer()

_http_session: aiohttp.ClientSession | None = None

_SEARCH_CONFUSABLES = str.maketrans({
    "а": "a", "в": "b", "с": "c", "е": "e", "н": "h", "і": "i",
    "ј": "j", "к": "k", "м": "m", "о": "o", "р": "p", "ѕ": "s",
    "т": "t", "у": "y", "х": "x", "ӏ": "l",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "μ": "m",
    "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "y", "χ": "x",
})


async def getHttpSession() -> aiohttp.ClientSession:
    global _http_session
    if _http_session is None or _http_session.closed:
        timeout = aiohttp.ClientTimeout(total=30)
        _http_session = aiohttp.ClientSession(timeout=timeout)
    return _http_session


async def closeHttpSession():
    global _http_session
    if _http_session is not None and not _http_session.closed:
        await _http_session.close()
        _http_session = None


async def fetch(url: str):
    session = await getHttpSession()
    async with session.get(url) as response:
        return await response.json()


_cas_cache: dict[int, tuple[bool, float]] = {}


async def checkCasBan(userId: int) -> bool:
    cas_api_key = config.get("casApiKey", "")
    if not cas_api_key:
        return False

    now = time.time()
    cached = _cas_cache.get(int(userId))
    if cached is not None and (now - cached[1]) < 3600:
        return cached[0]
    url = f"https://api.cas.chat/check?user_id={int(userId)}&api_key={cas_api_key}"
    is_banned = False
    try:
        session = await getHttpSession()
        async with session.get(url, timeout=5) as resp:
            if resp.status == 200:
                data = await resp.json()
                is_banned = bool(isinstance(data, dict) and data.get("ok") is True)
    except Exception:
        pass
    _cas_cache[int(userId)] = (is_banned, now)
    return is_banned


async def banUser(adminId: int, userId: int, chatId: int, banTime: int | None = None, reason: str | None = None):
    from bot import bot
    chatData = dataManager.Chat(chatId)
    await chatData.load()
    try:
        await bot.ban_chat_member(
            chat_id=chatId,
            user_id=userId,
            until_date=banTime
        )
    except Exception as e:
        if "not enough rights" in str(e):
            return False, "rights"
        elif "user is an administrator of the chat" in str(e):
            return False, "admin"
        elif "can't restrict self" in str(e):
            return False, "bot"
        return False, "rights"

    updated = False
    for i in chatData.data["bans"]:
        if i["userId"] == userId:
            i["until"] = banTime
            i["reason"] = reason
            i["adminId"] = adminId
            updated = True
            break

    if not updated:
        banData = {
            "userId": userId,
            "reason": reason,
            "until": banTime,
            "adminId": adminId
        }
        chatData.data["bans"].append(banData)

    await chatData.save()
    return True, None


async def unbanUser(userId: int, chatId: int, bot: Bot):
    chatData = dataManager.Chat(chatId)
    await chatData.load()
    try:
        user = await bot.get_chat_member(chatId, userId)
        if user.status not in ["kicked", "restricted", "left"]:
            chatData.data["bans"] = [ban for ban in chatData.data["bans"] if ban["userId"] != userId]
            await chatData.save()
            return True, None
        await bot.unban_chat_member(
            chat_id=chatId,
            user_id=userId,
            only_if_banned=True
        )
    except Exception as e:
        if "not enough rights" in str(e):
            return False, "rights"

    chatData.data["bans"] = [ban for ban in chatData.data["bans"] if ban["userId"] != userId]
    await chatData.save()
    return True, None


def multiplyCurrency(value: int, slotResult) -> tuple[float, float]:
    nValue = value
    raznica = 1
    for i in slotResult:
        nValue *= config["slotValues"][i]
        raznica *= config["slotValues"][i]
    return nValue, raznica


def getCurrency(value: int, currency: str = "cookies", lang: str = "ru") -> str:
    strs = {
        "ru": {
            "cookies": {
                "1": "печенье",
                "2": "печеньки",
                "5": "печенек"
            },
            "diamonds": {
                "1": "кристалл",
                "2": "кристалла",
                "5": "кристаллов"
            },
            "burnedCookies": {
                "1": "сожжённое печенье",
                "2": "сожжённые печеньки",
                "5": "сожжённых печенек"
            }
        },
        "ua": {
            "cookies": {
                "1": "печиво",
                "2": "печива",
                "5": "печив"
            },
            "diamonds": {
                "1": "кристал",
                "2": "кристали",
                "5": "кристалів"
            },
            "burnedCookies": {
                "1": "спалене печиво",
                "2": "спалені печива",
                "5": "спалених печив"
            }
        },
        "eng": {
            "cookies": {
                "1": "cookie",
                "2": "cookies",
                "5": "cookies"
            },
            "diamonds": {
                "1": "diamond",
                "2": "diamonds",
                "5": "diamonds"
            },
            "burnedCookies": {
                "1": "burned cookie",
                "2": "burned cookies",
                "5": "burned cookies"
            }
        },
        "ja": {
            "cookies": {
                "1": "クッキー",
                "2": "クッキー",
                "5": "クッキー"
            },
            "diamonds": {
                "1": "ダイヤ",
                "2": "ダイヤ",
                "5": "ダイヤ"
            },
            "burnedCookies": {
                "1": "焦げたクッキー",
                "2": "焦げたクッキー",
                "5": "焦げたクッキー"
            }
        }
    }

    if lang not in strs:
        lang = "ru"
    if currency not in strs[lang]:
        currency = "cookies"

    abs_val = abs(int(value))
    if 11 <= abs_val % 100 <= 19:
        form = "5"
    else:
        lastDigit = abs_val % 10
        if lastDigit in [5, 6, 7, 8, 9, 0]:
            form = "5"
        elif lastDigit in [2, 3, 4]:
            form = "2"
        else:
            form = "1"

    return f"{value} {strs[lang][currency][form]}"


def getSlotText(dice_value: int):
    #           бар       виноград         лимон        7
    values = ["0", "1", "2", "3"]

    dice_value -= 1
    result = []
    for _ in range(3):
        result.append(values[dice_value % 4])
        dice_value //= 4
    return result


async def getTop(chatId: int, currency: str = "cookies", globalTop: bool = False):
    users = []
    userConfig = "<li value='{num}' type='1'><p>{name} ~ {count}</p></li>"

    match globalTop:
        case False:
            admins = await hydroUtils.getUsers(chatId)
            async for i in admins:
                uid = int(i.user.id)
                if uid not in usersCachedData:
                    user = dataManager.User(uid)
                    await user.load()
                val = usersCachedData.get(uid, {}).get(currency, 0)
                if val <= 0:
                    continue
                users.append({
                    "userName": hydroUtils.generateFullname(i.user),
                    "userId": uid,
                    "value": val,
                })
            users.sort(key=lambda x: x["value"], reverse=True)
            users = users[:config["topCount"]["local"]]
        case True:
            for uid, udata in list(usersCachedData.items()):
                val = udata.get(currency, 0)
                if val <= 0:
                    continue
                users.append({"userName": None, "userId": uid, "value": val})
            users.sort(key=lambda x: x["value"], reverse=True)
            users = users[:config["topCount"]["global"]]

            async def _resolve_user(entry):
                try:
                    u = await hydroUtils.getUser(entry["userId"])
                    name = hydroUtils.generateFullname(u) if u else "Unknown name"
                except Exception:
                    name = "Unknown name"
                return {"userName": name, "userId": entry["userId"], "value": entry["value"]}

            users = list(await asyncio.gather(*(_resolve_user(u) for u in users)))

    if not users:
        return None, None
    finalText = []
    for idx, i in enumerate(users, start=1):
        userName = await utils.getUserName(i["userName"], i["userId"], chatId)
        finalText.append(userConfig.format(num=idx, name=userName, count=i['value']))
    return "<ol>{users}</ol>".format(users="".join(finalText)), len(users)


async def getAllChatIds(dbPath: str = "./data/database.db"):
    if chatCachedData:
        return list(chatCachedData.keys())
    db = await dataManager.getDb()
    async with db.execute("SELECT chatId FROM chats") as cursor:
        return [int(row[0]) for row in await cursor.fetchall()]


async def getAllUserIds(dbPath: str = "./data/database.db"):
    if usersCachedData:
        return list(usersCachedData.keys())
    db = await dataManager.getDb()
    async with db.execute("SELECT userId FROM users") as cursor:
        return [int(row[0]) for row in await cursor.fetchall()]


def _normalizeSearchText(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).casefold().translate(_SEARCH_CONFUSABLES)
    return "".join(
        character
        for character in text
        if unicodedata.category(character)[0] in {"L", "N"}
    )


def findWordsInText(text: str, words: list[str]) -> list[str]:
    """Return the input words found in text despite inserted separators or lookalike letters."""
    normalizedText = _normalizeSearchText(text)
    return [
        word
        for word in words
        if (normalizedWord := _normalizeSearchText(word)) and normalizedWord in normalizedText
    ]


async def kickUser(userId: int, chatId: int, bot: Bot):
    try:
        await bot.ban_chat_member(chatId, userId)
        await bot.unban_chat_member(chatId, userId)
    except Exception as e:
        if "not enough rights" in str(e):
            return False, "rights"
        elif "user is an administrator of the chat" in str(e):
            return False, "admin"
        elif "can't restrict self" in str(e):
            return False, "bot"
        return False, "rights"
    return True, None


async def captchaTimeout(bot: Bot, chatId: int, userId: int, msgId: int):
    try:
        await asyncio.sleep(300)

        if userId in captcha_tasks.get(chatId, {}):
            result, reason = await kickUser(userId, chatId, bot)

            if result:
                captcha_tasks[chatId].pop(userId, None)
                try:
                    await bot.delete_message(chatId, msgId)
                except Exception:
                    pass

    except asyncio.CancelledError:
        pass


def generateId(lenght: int = 8):
    alphabet = string.ascii_letters + string.digits
    randomId = ''.join(secrets.choice(alphabet) for _ in range(lenght))
    return randomId


def shortText(text: str, limit: int = 60) -> str:
    if not text:
        return ""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    if limit <= 3:
        return text[:limit]
    return text[: limit - 3] + "..."


def getDateCode(dateType: int):
    """
    1 - current day
    2 - current week
    3 - current month
    """
    now = datetime.now()
    currentDay = now.strftime("%d")
    currentWeek = now.strftime("%W")
    currentMonth = now.strftime("%m")
    currentYear = now.strftime("%Y")

    match dateType:
        case 1:
            return f"{currentDay}{currentMonth}{currentYear}"
        case 2:
            return f"{currentWeek}{currentYear}"
        case 3:
            return f"{currentMonth}{currentYear}"


def addWatermark(imagePath, savePath, text, fontPath: str = "./assets/fonts/font.ttf"):
    image = Image.open(imagePath)
    draw = ImageDraw.Draw(image)

    try:
        if not re.search(r"[А-Яа-яЁё]", text):
            font = ImageFont.truetype("./assets/fonts/googlesans.ttf", 100)
        else:
            font = ImageFont.truetype(fontPath, 100)
    except IOError as e:
        print(str(e))
        font = ImageFont.load_default()

    img_width, img_height = image.size
    bbox = font.getbbox(text)
    x = (img_width - (bbox[2] - bbox[0])) / 2 - bbox[0]
    y = (img_height - (bbox[3] - bbox[1])) / 2 - bbox[1]

    draw.text((x, y), text, font=font, fill="black")
    image.save(savePath)


def formatItemCost(cost):
    items = {
        "diamonds": "💎",
        "cookies": "🍪"
    }
    return f"{cost[0]} {items[cost[1]]}"


async def muteUser(adminId: int, userId: int, chatId: int, muteTime: int | None = None, reason: str | None = None):
    from bot import bot
    chatData = dataManager.Chat(chatId)
    await chatData.load()
    try:
        await bot.restrict_chat_member(
            chat_id=chatId,
            user_id=userId,
            permissions=ChatPermissions(
                can_send_messages=False,
                can_send_audios=False,
                can_send_documents=False,
                can_send_photos=False,
                can_send_videos=False,
                can_send_video_notes=False,
                can_send_voice_notes=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False,
                can_react_to_messages=False,
                can_edit_tag=False,
                can_change_info=False,
                can_invite_users=False,
                can_pin_messages=False,
                can_manage_topics=False
            ),
            until_date=muteTime or 1000000000000000
        )
    except Exception as e:
        if "not enough rights" in str(e):
            return False, "rights"
        elif "user is an administrator of the chat" in str(e):
            return False, "admin"
        elif "can't restrict self" in str(e):
            return False, "bot"
        return False, "rights"

    updated = False
    for i in chatData.data["mutes"]:
        if i["userId"] == userId:
            i["until"] = muteTime
            i["reason"] = reason
            i["adminId"] = adminId
            updated = True
            break

    if not updated:
        muteData = {
            "userId": userId,
            "reason": reason,
            "until": muteTime,
            "adminId": adminId
        }
        chatData.data["mutes"].append(muteData)

    await chatData.save()
    return True, None


async def unmuteUser(userId: int, chatId: int, bot: Bot):
    chatData = dataManager.Chat(chatId)
    await chatData.load()
    try:
        user = await bot.get_chat_member(chatId, userId)
        if user.status not in ["kicked", "restricted", "left"]:
            chatData.data["mutes"] = [mute for mute in chatData.data["mutes"] if mute["userId"] != userId]
            await chatData.save()
            return True, None
        await bot.restrict_chat_member(
            chat_id=chatId,
            user_id=userId,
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
    except Exception as e:
        if "not enough rights" in str(e):
            return False, "rights"

    chatData.data["mutes"] = [mute for mute in chatData.data["mutes"] if mute["userId"] != userId]
    await chatData.save()
    return True, None


def splitList(normalList, chunk: int = 5):
    return [normalList[i:i + chunk] for i in range(0, len(normalList), chunk)] if normalList != [] else [[]]


async def download_bytes(url):
    if not url or not isinstance(url, str):
        return None
    try:
        session = await getHttpSession()
        async with session.get(url, timeout=5) as resp:
            if resp.status == 200:
                return await resp.read()
    except Exception:
        pass
    return None


def _isRealReply(message) -> bool:
    reply = getattr(message, "reply_to_message", None)
    if reply is None:
        return False

    if getattr(reply, "forum_topic_created", None):
        return False

    if (
        getattr(message, "is_topic_message", False)
        and message.message_thread_id is not None
        and reply.message_id == message.message_thread_id
    ):
        return False

    return True


async def getUserDataFromMessage(message):
    data = {
        "id": None,
        "name": None,
        "text": None
    }

    if _isRealReply(message):
        reply = message.reply_to_message
        if reply.from_user and not reply.from_user.is_bot:
            data["id"] = reply.from_user.id
            data["name"] = await getUserName(reply.from_user.full_name, reply.from_user.id, message.chat.id)
            data["text"] = reply.text or reply.caption
            return data

    text = message.text or message.caption
    if not text:
        return None
    entities = message.entities or message.caption_entities or []

    mentionUsername = None
    for ent in entities:
        if ent.type == "text_mention" and ent.user:
            u = ent.user
            data["id"] = u.id
            data["name"] = await getUserName(u.full_name, u.id, message.chat.id)
            return data
        if ent.type == "mention" and mentionUsername is None:
            mentionUsername = ent.extract_from(text)

    identifier = mentionUsername
    if not identifier:
        lines = getLines(text)
        if not lines or not lines[0].strip():
            return None
        firstLine = lines[0].split()
        if len(firstLine) < 2:
            return None
        identifier = findUserName(lines[0]) or firstLine[-1]

    identifier = identifier.lstrip("@")
    if not identifier:
        return None
    if identifier.lstrip("-").isdigit():
        identifier = int(identifier)

    try:
        user = await hydroUtils.getUser(identifier)
    except Exception:
        return None

    if user is None:
        return None

    full_name = getattr(user, "full_name", None) or hydroUtils.generateFullname(user)
    data["id"] = user.id
    data["name"] = await getUserName(full_name, user.id, message.chat.id)
    return data


async def hasBotInText(text: str) -> bool:
    for i in text.split():
        if i.startswith("@") or i.startswith("t.me/") or i.startswith("https://t.me/") or i.startswith("http://t.me/"):
            username = i.replace("@", "").replace("t.me/", "").replace("https://", "").replace("http://", "").split("/")[0].split("?")[0]
            if not username:
                continue
            try:
                user = await hydroUtils.getUser(username)
                if user and user.is_bot:
                    return True
            except Exception:
                continue
    return False


def checkMessageTime(message):
    from bot import startTime
    return True if message.date.timestamp() < startTime else False


async def getChatOwner(chatId: int):
    from bot import bot
    try:
        adminList = await bot.get_chat_administrators(chatId)
        for i in adminList:
            if i.status == "creator":
                return i.user.id
    except Exception:
        pass
    return None


def resizePhoto(file_content: bytes, newWidth: int = 512, newHeight: int = 512, photoFormat: str = "WEBP"):
    with Image.open(io.BytesIO(file_content)) as img:
        width, height = img.size

        if width > height:
            new_width = newWidth
            new_height = max(1, int(height * (newWidth / width)))
        else:
            new_height = newHeight
            new_width = max(1, int(width * (newHeight / height)))

        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        out_buffer = io.BytesIO()
        img.save(out_buffer, format=photoFormat)
        return out_buffer.getvalue()


async def addToStickerPack(bot: Bot, chatId: int, userId: int, fileId: str, packName: str = None):
    me = await bot.me()
    packName = packName or "q{chatId}_{num}_by_{username}"
    packTitle = "Quotes by @{username} <3 #{num}"
    num = 1
    username = me.username

    chat = dataManager.Chat(chatId)
    await chat.load()
    if chat.data["stickerPackName"] is None:
        chat.data["stickerPackName"] = packName.format(
            chatId=abs(chatId),
            username=username,
            num=num
        )
        await chat.save()
    else:
        try:
            parts = chat.data["stickerPackName"].split("_by_")[0].split("_")
            num = int(parts[-1])
        except Exception:
            num = 1

    newSticker = InputSticker(
        sticker=fileId,
        emoji_list=["💬"],
        format="static"
    )

    try:
        try:
            await bot.get_sticker_set(chat.data["stickerPackName"])
        except TelegramBadRequest as e:
            if "STICKERSET_INVALID" in e.message:
                await bot.create_new_sticker_set(
                    user_id=userId,
                    name=chat.data["stickerPackName"],
                    title=packTitle.format(
                        username=username,
                        num=num
                    ),
                    stickers=[newSticker],
                    sticker_format="static"
                )
                return True

        await bot.add_sticker_to_set(
            user_id=userId,
            name=chat.data["stickerPackName"],
            sticker=newSticker
        )
        return True

    except TelegramBadRequest as e:
        if "STICKERSET_INVALID" in e.message:
            try:
                await bot.create_new_sticker_set(
                    user_id=userId,
                    name=chat.data["stickerPackName"],
                    title=packTitle.format(
                        username=username,
                        num=num
                    ),
                    stickers=[newSticker],
                    sticker_format="static"
                )
                await chat.save()
                return True
            except Exception as create_err:
                print(str(create_err))
                return False

        elif "STICKERS_TOO_MUCH" in e.message:
            num += 1
            chat.data["stickerPackName"] = packName.format(
                chatId=abs(chatId),
                username=username,
                num=num
            )
            await chat.save()
            await bot.create_new_sticker_set(
                user_id=userId,
                name=chat.data["stickerPackName"],
                title=packTitle.format(
                    username=username,
                    num=num
                ),
                stickers=[newSticker],
                sticker_format="static"
            )
            return True
        else:
            return False


async def generateFakeMessages(text: str, bot: Bot):
    """
    Создает фейковые JSON сообщения для цитат
    """
    if text.strip() == "":
        raise ValueError("Отсутствуют вообще какие либо значения")

    messageLines = text.split(";")
    messages = []

    for message in messageLines:
        message = message.strip()
        if not message:
            continue

        newMessage = {
            "from": {
                "id": 0,
                "first_name": None,
                "last_name": None,
                "username": None,
                "photo": {},
                "emoji_status": None
            },
            "text": None,
            "entities": [],
            "avatar": True,
            "replyMessage": None
        }

        parts = message.split()
        username = parts[0]

        try:
            user = await hydroUtils.getUser(username)
            if user is None:
                return None

            newMessage["from"]["id"] = user.id
            newMessage["from"]["first_name"] = user.first_name
            newMessage["from"]["last_name"] = user.last_name or ""
            newMessage["from"]["username"] = user.username
            try:
                file_io = await hydroUtils.downloadMedia(user.photo.small_file_id)
                content = file_io.read()
                encoded = base64.b64encode(content).decode('utf-8').replace('\n', '')
                photo = f"data:image/jpeg;base64,{encoded}"

                newMessage["from"]["photo"] = {"url": photo}
            except Exception:
                if getattr(user, "photo", None):
                    newMessage["from"]["photo"] = {
                        "big_file_id": user.photo.big_file_id
                    }
                else:
                    newMessage["from"]["photo"] = {}

        except Exception:
            return None
        if "-r" in message:
            main_text_part, reply_part = message.split("-r", 1)
            r_parts = reply_part.strip().split()

            if r_parts:
                r_username = r_parts[0]
                try:
                    r_user = await hydroUtils.getUser(r_username)
                    if r_user:
                        newMessage["replyMessage"] = {
                            "name": r_user.first_name,
                            "text": " ".join(r_parts[1:]),
                            "chatId": r_user.id,
                            "entities": [],
                            "from": {
                                "id": r_user.id,
                                "name": r_user.first_name,
                                "photo": {"big_file_id": r_user.photo.big_file_id} if getattr(r_user, "photo", None) else {}
                            }
                        }
                except Exception:
                    pass

            main_words = main_text_part.strip().split()
            newMessage["text"] = " ".join(main_words[1:])
        else:
            newMessage["text"] = " ".join(parts[1:])
        messages.append(newMessage)
    return messages


async def generateMessage(message: Message, bot: Bot):
    u = message.from_user
    photo_base64 = None
    try:
        photos = await bot.get_user_profile_photos(u.id, limit=1)
        if photos.photos:
            file_io = await bot.download(photos.photos[0][-1].file_id)
            content = file_io.read()
            encoded = base64.b64encode(content).decode('utf-8').replace('\n', '')
            photo_base64 = f"data:image/jpeg;base64,{encoded}"
    except Exception as e:
        print(f"Ошибка загрузки аватара: {e}")

    newMessage = {
        "from": {
            "id": u.id,
            "first_name": u.first_name,
            "last_name": u.last_name or "",
            "username": u.username or "",
            "photo": {"url": photo_base64} if photo_base64 else {},
            "emoji_status": None
        },
        "text": message.text or message.caption or "",
        "entities": [],
        "avatar": True
    }

    if message.photo:
        target_photo = message.photo[-1]
        file_io = await bot.download(target_photo.file_id)
        content = file_io.read()
        encoded = base64.b64encode(content).decode('utf-8')
        photo_obj = {"url": f"data:image/jpeg;base64,{encoded}"}
        newMessage["media"] = photo_obj
        newMessage["mediaType"] = "image"
        newMessage["mediaCrop"] = False

    input_entities = message.entities or message.caption_entities
    if input_entities:
        entities = []
        for i in input_entities:
            entity_data = {
                "type": i.type,
                "offset": i.offset,
                "length": i.length
            }
            if i.type == "text_link":
                entity_data["url"] = i.url
            elif i.type == "custom_emoji":
                entity_data["custom_emoji_id"] = i.custom_emoji_id

            entities.append(entity_data)
        newMessage["entities"] = entities

    if message.reply_to_message:
        rm = message.reply_to_message
        ru = rm.from_user
        newMessage["replyMessage"] = {
            "name": ru.full_name if ru else "Hidden User",
            "text": rm.text or rm.caption or "Media",
            "chatId": ru.id if ru else 0,
            "entities": []
        }

    return [newMessage]


async def generateQuote(messages, endpoint: str = None, backgroundColor: str = "#1b1b1b", width: int = 512, height: int = 512, scale: int = 2, emojiBrand: str = "apple", quoteType: str = "quote"):
    if not messages:
        raise ValueError("Сообщения отсутствуют")

    endpoint = endpoint or config.get("quotesEndpoint", "https://kok.gay/gayotes/generate.webp")

    payloadMessages = []
    for i in messages:
        newMessage = {
            "from": {
                "id": i["from"].get("id", 0),
                "first_name": i["from"].get("first_name"),
                "last_name": i["from"].get("last_name"),
                "username": i["from"].get("username"),
                "photo": i["from"].get("photo"),
                "emoji_status": i["from"].get("emoji_status")
            },
            "text": i.get("text", ""),
            "entities": i.get("entities", []),
            "avatar": i.get("avatar", True),
            "replyMessage": i.get("replyMessage")
        }
        if "media" in i:
            newMessage["media"] = i["media"]
            newMessage["mediaType"] = i.get("mediaType", "image")
            newMessage["mediaCrop"] = i.get("mediaCrop", False)
        payloadMessages.append(newMessage)
    payload = {
        "botToken": config["botToken"],
        "backgroundColor": backgroundColor,
        "width": width,
        "height": height,
        "scale": scale,
        "emojiBrand": emojiBrand,
        "messages": payloadMessages
    }

    try:
        session = await getHttpSession()
        async with session.post(endpoint, json=payload, timeout=30) as r:
            if r.status != 200:
                err_text = await r.text()
                print(f"Ошибка API (Код {r.status}): {err_text}")
                return None

            content_type = r.headers.get('Content-Type', '')

            if 'application/json' in content_type:
                data = await r.json()
                if 'image' in data:
                    img_bytes = base64.b64decode(data['image'])
                else:
                    print(f"JSON ошибка: {data}")
                    return None
            else:
                img_bytes = await r.read()

        img_bytes = await asyncio.to_thread(resizePhoto, img_bytes)

        fileName = f'quote_{random.randint(10000, 99999)}.webp'
        with open(fileName, 'wb') as f:
            f.write(img_bytes)

        return fileName
    except Exception as e:
        print(f"Исключение в generateQuote: {e}")
        print(traceback.format_exc())
        return None


def getHtmlCode(message):
    """
    Возвращает текст сообщения с HTML тегами
    """
    return message.html_text or None


def markdownToHtml(text):
    pattern = r"\*\*\s*\[(.*?)\]\((.*?)\)\s*\*\*"

    def replace_link(match):
        label, link = match.groups()
        return f'<b><a href="{link}">{label}</a></b>'

    return re.sub(pattern, replace_link, text)


async def getCompact(userId: int):
    user = dataManager.User(userId)
    await user.load()
    return not user.data["compact"]


async def userIsAdmin(userId: int, chatId: int):
    from bot import bot
    try:
        user = await bot.get_chat_member(chatId, userId)
        if user.status in ["administrator", "creator"]:
            return True, user.status
        else:
            return False, None
    except Exception:
        return False, None


async def checkRights(rights, userId: int, chatId: int):
    from bot import bot
    if chatId == userId:
        return True
    try:
        user = await bot.get_chat_member(chatId, userId)
    except Exception:
        return False
    if user.status == "creator":
        return True
    if user.status in ["member", "left", "kicked", "restricted"]:
        return False
    if isinstance(rights, str):
        return bool(getattr(user, rights, False))
    else:
        for i in rights:
            if not getattr(user, i, False):
                return False
        return True


def findUserName(text: str):
    args = text.split()
    for i in args:
        if i.startswith("@"):
            return i
    return None


def getLines(text):
    return [line.strip() for line in text.splitlines()]


CYRILLIC_TO_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "і": "i", "ї": "i", "є": "e", "ґ": "g",
}


def formatNameWithAlphabet(userName: str, userId: int, alphabet: dict | None = None, translit: bool = False) -> str:
    try:
        cleaned = re.sub(r'[^а-яА-ЯёЁіІїЇєЄa-zA-Z0-9&\.\-\!\?\:\(\)\[\]\s\|\\\/\%\$\#\@\^\&\*\"\'\;\`\~\,]', '', str(userName or ""))
        if cleaned.strip() == "":
            cleaned = str(userId)
        if isinstance(alphabet, dict) and alphabet:
            out = []
            for ch in cleaned:
                lower_ch = ch.lower()
                if lower_ch in alphabet:
                    out.append(alphabet[lower_ch])
                elif translit and lower_ch in CYRILLIC_TO_LATIN:
                    for lat_ch in CYRILLIC_TO_LATIN[lower_ch]:
                        out.append(alphabet[lat_ch] if lat_ch in alphabet else html.quote(lat_ch))
                else:
                    out.append(html.quote(ch))
            return "".join(out)
        return html.quote(cleaned)
    except Exception:
        return str(userId)


async def getUserName(userName: str, userId: int, chatId: int = 0, mention=False, onlyText: bool = False):
    if userName is None or str(userName).strip() == "":
        userName = str(userId)
    user = dataManager.User(userId)
    await user.load()
    showMedal = False
    medals = config.get("medalsList", {})
    fonts = config.get("fontsList", {})
    medal = None
    alphabet = None
    if user.data["medalForShow"] not in ("0", 0):
        if user.data["medalForShow"] is None:
            valid_medals = [m for m in user.data["medals"] if str(m) in medals]
            if valid_medals:
                chosen = random.choice(valid_medals)
                medal = medals[str(chosen)]["icon"]
                showMedal = True
        else:
            chosen = user.data["medalForShow"]
            if chosen not in user.data["medals"] or str(chosen) not in medals:
                valid_medals = [m for m in user.data["medals"] if str(m) in medals]
                if valid_medals:
                    chosen = random.choice(valid_medals)
                    medal = medals[str(chosen)]["icon"]
                    showMedal = True
                else:
                    showMedal = False
            else:
                medal = medals[str(chosen)]["icon"]
                showMedal = True

    chosen_font = user.data.get("fontForShow", "0")
    if chosen_font not in ("0", 0, None, "null"):
        if str(chosen_font) in [str(f) for f in user.data.get("fonts", [])] and str(chosen_font) in fonts:
            alphabet = fonts[str(chosen_font)].get("alphabet")

    translitMedalFont = user.data.get("translitMedalFont", False)
    userName = formatNameWithAlphabet(userName, userId, alphabet, translit=translitMedalFont)
    formattedName = (
        (f'<a href="tg://user?id={userId}">{userName}</a>' if mention else f'<a href="tg://openmessage?user_id={userId}">{userName}</a>')
        if not onlyText else userName
    )
    return (
        (f"{medal} • " if showMedal and user.data["medalForShow"] != 0 else "")
        + formattedName
        + ("<p></p>" if isinstance(alphabet, dict) and alphabet else "")
    )


async def error(text, eId: int, silent=False):
    from bot import bot
    text = str(text)

    debugText = text
    htmlTags = [
        "<blockquote>", "</blockquote>",
        "<b>", "</b>",
        "<i>", "</i>",
        "<code>", "</code>",
        "<u>", "</u>",
        "<tg-spoiler>", "</tg-spoiler>",
        "<s>", "</s>"
    ]
    for i in htmlTags:
        debugText = debugText.replace(i, "")

    print(Fore.RED + "[ ERROR ] ~ " + Fore.WHITE + debugText)

    if silent:
        return

    logMessageText = """•. <b>{date}</b>\nID: <code>{id}</code>
<blockquote expandable>{text}</blockquote>"""
    try:
        text2 = logMessageText.format(
            date=secondsToTime(round(time.time()), datetimeFormat=True),
            id=eId,
            text=text
        )
        await bot.send_message(chat_id=config["logsChatId"], message_thread_id=3867, text=text2)
    except Exception:
        text = text.replace("<", "‹").replace(">", "›")
        text2 = logMessageText.format(
            date=secondsToTime(round(time.time()), datetimeFormat=True),
            id=eId,
            text=text
        )
        try:
            await bot.send_message(chat_id=config["logsChatId"], message_thread_id=3867, text=text2)
        except Exception:
            pass


async def log(text, onlyDebug: bool = False):
    from bot import bot
    text = str(text)

    debugText = text
    htmlTags = [
        "<blockquote>", "</blockquote>",
        "<b>", "</b>",
        "<i>", "</i>",
        "<code>", "</code>",
        "<u>", "</u>",
        "<tg-spoiler>", "</tg-spoiler>",
        "<s>", "</s>"
    ]
    for i in htmlTags:
        debugText = debugText.replace(i, "")

    print(Fore.CYAN + "[ DEBUG ] ~ " + Fore.WHITE + debugText)

    if onlyDebug:
        return

    logMessageText = """•. <b>{date}</b>
<blockquote expandable>{text}</blockquote>"""
    try:
        text2 = logMessageText.format(
            date=secondsToTime(round(time.time()), datetimeFormat=True),
            text=text
        )
        await bot.send_message(chat_id=config["logsChatId"], message_thread_id=3867, text=text2)
    except Exception:
        text = text.replace("<", "‹").replace(">", "›")
        text2 = logMessageText.format(
            date=secondsToTime(round(time.time()), datetimeFormat=True),
            text=text
        )
        try:
            await bot.send_message(chat_id=config["logsChatId"], message_thread_id=3867, text=text2)
        except Exception:
            pass


def secondsToTime(seconds: int, lang: str = "ru", datetimeFormat: bool = False):
    seconds = max(0, int(seconds))
    if datetimeFormat:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(seconds))

    units = {
        "ru": [
            ("год", "года", "лет", 31536000),
            ("месяц", "месяца", "месяцев", 2592000),
            ("неделя", "недели", "недель", 604800),
            ("день", "дня", "дней", 86400),
            ("час", "часа", "часов", 3600),
            ("минута", "минуты", "минут", 60),
            ("секунда", "секунды", "секунд", 1)
        ],
        "ua": [
            ("рік", "роки", "років", 31536000),
            ("місяць", "місяці", "місяців", 2592000),
            ("тиждень", "тижні", "тижнів", 604800),
            ("день", "дні", "днів", 86400),
            ("година", "години", "годин", 3600),
            ("хвилина", "хвилини", "хвилин", 60),
            ("секунда", "секунди", "секунд", 1)
        ],
        "eng": [
            ("year", "years", "years", 31536000),
            ("month", "months", "months", 2592000),
            ("week", "weeks", "weeks", 604800),
            ("day", "days", "days", 86400),
            ("hour", "hours", "hours", 3600),
            ("minute", "minutes", "minutes", 60),
            ("second", "seconds", "seconds", 1)
        ],
        "ja": [
            ("年", "年", "年", 31536000),
            ("ヶ月", "ヶ月", "ヶ月", 2592000),
            ("週間", "週間", "週間", 604800),
            ("日", "日", "日", 86400),
            ("時間", "時間", "時間", 3600),
            ("分", "分", "分", 60),
            ("秒", "秒", "秒", 1)
        ]
    }

    if lang not in units:
        lang = "eng"

    result = []
    for singular, few, many, value in units[lang]:
        count = seconds // value
        if count > 0:
            if lang == "eng":
                word = singular if count == 1 else many
            else:
                if count % 10 == 1 and count % 100 != 11:
                    word = singular
                elif 2 <= count % 10 <= 4 and not (12 <= count % 100 <= 14):
                    word = few
                else:
                    word = many
            result.append(f"{count} {word}")
            seconds %= value

    return " ".join(result) if result else f"0 {units[lang][-1][2]}"


def timeToSeconds(text: str, onlyTotal: bool = False):
    units = {
        "с": 1, "сек": 1, "секунда": 1, "секунды": 1, "секунд": 1, "секунду": 1, "секунди": 1, "s": 1, "sec": 1, "second": 1, "seconds": 1,
        "м": 60, "мин": 60, "минута": 60, "минуту": 60, "minutes": 60, "минуты": 60, "минут": 60, "хв": 60, "хвилина": 60, "хвилини": 60, "хвилин": 60, "m": 60, "min": 60, "minute": 60,
        "ч": 3600, "час": 3600, "часа": 3600, "часов": 3600, "год": 3600, "година": 3600, "години": 3600, "годин": 3600, "h": 3600, "hr": 3600, "hour": 3600, "hours": 3600,
        "д": 86400, "дн": 86400, "день": 86400, "дня": 86400, "дней": 86400, "дні": 86400, "днів": 86400, "d": 86400, "day": 86400, "days": 86400,
        "н": 604800, "нед": 604800, "неделя": 604800, "неделю": 604800, "недели": 604800, "недель": 604800, "тиждень": 604800, "тижні": 604800, "тижнів": 604800, "w": 604800, "week": 604800, "weeks": 604800,
        "мес": 2592000, "месяц": 2592000, "месяца": 2592000, "месяцев": 2592000, "місяць": 2592000, "місяці": 2592000, "місяців": 2592000, "month": 2592000, "months": 2592000,
        "г": 31536000, "года": 31536000, "лет": 31536000, "рік": 31536000, "роки": 31536000, "років": 31536000, "y": 31536000, "year": 31536000, "years": 31536000
    }

    forever_words = {
        "навсегда", "назавжди", "пермач", "перманентно", "вечно", "вечность",
        "forever", "perm", "permanent", "always"
    }

    cleaned_text = text.strip().lower()

    if cleaned_text in forever_words:
        return None

    if cleaned_text in units:
        total_seconds = units[cleaned_text]
        return (round(time.time()) + total_seconds) if not onlyTotal else total_seconds

    compact_matches = re.findall(r"(\d+)\s*([а-яёіїєa-z]+)", cleaned_text)
    if compact_matches:
        total_seconds = 0
        for num_str, unit in compact_matches:
            if unit not in units:
                return None
            total_seconds += int(num_str) * units[unit]
        if total_seconds > 0:
            return (round(time.time()) + total_seconds) if not onlyTotal else total_seconds

    return None


def checkFileSize(message, fileSize: int = 1048576, fileType: str = ".json"):
    doc = message.document
    if not doc or not doc.file_name:
        return False
    if doc.file_size >= fileSize:
        return False
    return doc.file_name.lower().endswith(fileType)


async def getCommandStatus(name: str, chatId: int):
    chat = dataManager.Chat(chatId)
    await chat.load()
    return chat.data["commands"].get(name, True)


async def updateParticipantsStats(userId: int, chatId: int):
    if chatId == userId:
        return None
    user = dataManager.User(userId)
    await user.load()
    participant = dataManager.Participant(userId, chatId)
    await participant.load()
    participant.data['active']["all"] += 1
    participant.data['active']["daily"][getDateCode(1)] = participant.data['active']["daily"].get(getDateCode(1), 0) + 1
    participant.data['active']["weekly"][getDateCode(2)] = participant.data['active']["weekly"].get(getDateCode(2), 0) + 1
    participant.data['active']["monthly"][getDateCode(3)] = participant.data['active']["monthly"].get(getDateCode(3), 0) + 1
    await participant.save()
    antispamData = dataManager.Antispam()
    await antispamData.load()
    if str(userId) in antispamData.data:
        return 'User is in antispam database'
    return None


async def reportAboutSpammer(spammerId: int, spammerName: str, chatId: int, chatTitle: str):
    from bot import bot
    ownerId = await getChatOwner(chatId)
    if ownerId is None:
        return
    ownerData = dataManager.User(ownerId)
    await ownerData.load()
    chatData = dataManager.Chat(chatId)
    await chatData.load()
    if spammerId in chatData.data["antispamIgnoreList"]:
        return

    try:
        await bot.ban_chat_member(
            chat_id=chatId,
            user_id=spammerId,
            until_date=1000000000000000
        )
        status = "done"
    except Exception:
        status = "error"

    if status == "done":
        return

    text = await strings.t("antispam.deleteError", ownerId, chatTitle=chatTitle, userName=spammerName, spammerId=spammerId)
    if f"antispamAlert{spammerId}" in ownerData.data["messages"]:
        if round(time.time()) - ownerData.data["messages"][f"antispamAlert{spammerId}"]["time"] >= 30:
            if ownerData.data["notification"]:
                try:
                    await bot.send_message(ownerId, text)
                except Exception:
                    pass
    else:
        if ownerData.data["notification"]:
            try:
                await bot.send_message(ownerId, text)
            except Exception:
                pass
    ownerData.data["messages"][f"antispamAlert{spammerId}"] = {
        "time": round(time.time()),
        "title": await strings.t("antispam.warning", ownerId),
        "text": text
    }
    await ownerData.save()


async def mentionChatAdmins(chatId: int, onlyOwner: bool = False):
    from bot import bot
    try:
        admins = await bot.get_chat_administrators(chatId)
        admin_mentions = []
        for admin in admins:
            if admin.user.is_bot:
                continue
            if onlyOwner and admin.status != "creator":
                continue
            mention = f'<a href="tg://user?id={admin.user.id}">⁬</a>'
            admin_mentions.append(mention)
        mentions_text = "".join(admin_mentions)
        return mentions_text
    except Exception as e:
        await log(f"Error mentioning chat admins: {e}", True)
        return ""
