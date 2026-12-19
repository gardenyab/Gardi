from email.mime import text

import utils.data as dataManager
import utils.StringsManager as stringsManager
import utils.ErrorManager as errorManager
import utils.HydrogramUtils as hydroUtils
import utils.Steam as steamApi
import utils.buttons as Buttons
import utils.NowPlaying as nowPlaying
import utils.richMessage as richMessage
import utils as utils
import app.aliases as aliases
import os
import sys
import random
import time
import copy
import json
import re
import yaml
import asyncio

from aiogram.types import Message, InlineKeyboardMarkup, ChatMemberUpdated, ChatPermissions, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, WebAppInfo, BufferedInputFile
from aiogram.types.input_file import FSInputFile
from aiogram import Router, F, html, Bot
from aiogram.filters import Command, CommandObject
from aiogram.enums import ContentType
from datetime import datetime
from app.cache import usersCachedData, chatCachedData, usersLangsCachedData, chatLangsCachedData, config, langs, captcha_tasks, captcha_info
from aiogram.enums import DiceEmoji

router = Router()
strings = stringsManager.Localizer()

RESTRICT_CONFIG = {
    "userId": 0,
    "reason": None,
    "until": None,
    "adminId": None
}

@router.chat_member(F.new_chat_member.status == "kicked")
async def kickTrigger(event: ChatMemberUpdated):
    chatId = event.chat.id
    user = event.from_user
    try:
        chatData = dataManager.Chat(chatId); await chatData.load()
        updated = False
        for i in chatData.data["bans"]:
            if i["userId"] == event.new_chat_member.user.id:
                chatData.data["bans"][chatData.data["bans"].index(i)]["until"] = None
                chatData.data["bans"][chatData.data["bans"].index(i)]["reason"] = None
                chatData.data["bans"][chatData.data["bans"].index(i)]["adminId"] = event.from_user.id
                await chatData.save()
                updated = True
                break

        if not updated:
            banData = {
                "userId": 0,
                "reason": None,
                "until": None,
                "adminId": None
            }
            banData["userId"] = event.new_chat_member.user.id
            banData["until"] = None
            banData["reason"] = None
            banData["adminId"] = event.from_user.id
            chatData.data["bans"].append(banData)
                                
        await chatData.save()
    except Exception as e:
        await errorManager.reportError(event, e)

@router.chat_member((F.new_chat_member.status == "restricted") | (F.old_chat_member.status == "restricted"))
async def muteTrigger(event: ChatMemberUpdated):
    chatId = event.chat.id
    if event.from_user and event.bot and event.from_user.id == event.bot.id:
        return
    try:
        targetUserId = event.new_chat_member.user.id
        newMember = event.new_chat_member
        isMuted = newMember.status == "restricted" and not getattr(newMember, "can_send_messages", True)
        isUnmuted = (
            newMember.status in ["member", "administrator", "creator"]
            or (newMember.status == "restricted" and getattr(newMember, "can_send_messages", False))
        )
        if not isMuted and not isUnmuted:
            return

        chatData = dataManager.Chat(chatId); await chatData.load()
        if isMuted:
            until_date = getattr(newMember, "until_date", None)
            if isinstance(until_date, datetime):
                ts = round(until_date.timestamp())
                until = ts if ts > 0 else None
            elif isinstance(until_date, (int, float)) and until_date > 0:
                until = round(until_date)
            else:
                until = None

            adminId = event.from_user.id if event.from_user else None
            updated = False
            for i in chatData.data["mutes"]:
                if i["userId"] == targetUserId:
                    i["until"] = until
                    i["reason"] = None
                    i["adminId"] = adminId
                    updated = True
                    break

            if not updated:
                chatData.data["mutes"].append({
                    "userId": targetUserId,
                    "reason": None,
                    "until": until,
                    "adminId": adminId
                })
            await chatData.save()
        elif isUnmuted:
            newMutes = [m for m in chatData.data["mutes"] if m["userId"] != targetUserId]
            if len(newMutes) != len(chatData.data["mutes"]):
                chatData.data["mutes"] = newMutes
                await chatData.save()
    except Exception as e:
        await errorManager.reportError(event, e)

@router.message(Command("addMedal"))
async def addMedalCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return
    parts = (message.text or "").split()
    if len(parts) < 4:
        return await message.reply("Формат: /addMedal <id> <name> <icon>")

    cfg = dataManager.Config(); await cfg.load()
    a = parts[1] # id медали
    b = parts[2] # имя медали
    c = " ".join(parts[3:]) # текст медали

    cfg.data["medalsList"][a] = {"icon": c, "name": b}
    await cfg.save()
    
    await message.reply(f"Добавил медальку {a}: {b} с текстом {c}")

@router.message(Command("set"))
async def setCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user or len((message.text or "").split()) < 3:
        return await message.reply("Ответьте на сообщение: /set <key> <value>")

    user = dataManager.User(message.reply_to_message.from_user.id); await user.load()
    a = message.text.split()[1]
    b = message.text.split()[2]
    try:
        b = int(b)
    except Exception:
        pass
    user.data[a] = b
    await user.save()
    await message.reply(f"у этого юзера {a} теперь {b}")

@router.message(Command("kazik"))
async def kazikCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        return
    value = int(parts[1])
    user = dataManager.User(message.from_user.id); await user.load()
    if user.data["cookies"] < value: return
    if value <= 0: return
    msg = await message.answer_dice(emoji=DiceEmoji.SLOT_MACHINE)
    await asyncio.sleep(2)
    user.data["cookies"] -= round(value)
    result = utils.getSlotText(msg.dice.value)
    a, b = utils.multiplyCurrency(value, result)
    strs = {
        "0": "BAR",
        "1": "🍇",
        "2": "🍋",
        "3": "<tg-emoji emoji-id=\"5057547642872005662\">🔠</tg-emoji>"
    }
    user.data["cookies"] += round(a)
    await user.save()
    await message.reply(await strings.t("slots.text", userId, value=utils.getCurrency(value, "cookies", user.data["lang"]), slot1=strs[result[0]], slot2=strs[result[1]], slot3=strs[result[2]], result=await strings.t(f"slots.{'lose' if b >= 1 else 'win'}", userId, value2=round(a - value if b >= 1 else value - a))))

@router.message(F.text.lower().in_(aliases.TOP))
async def topCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("top", chatId): return
    try:
        text, count = await utils.getTop(chatId, "cookies", chatId == userId)
        if text is None:
            return await message.reply(await strings.t("lists.isEmpty", userId))

        await message.reply(await strings.t("top.text", userId, title=await strings.t("top.global.cookies" if chatId == userId else "top.cookies", userId, count=count), users=text, buttons=await Buttons.getTopButton(userId, "cookies", chatId == userId)))

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("givem"))
async def givemCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user or len((message.text or "").split()) < 2:
        return

    user = dataManager.User(message.reply_to_message.from_user.id); await user.load()
    user.data["medals"].append(message.text.split()[1])
    await user.save()
    await message.reply("Выдал")


@router.message(Command("givef"))
async def givefCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return
    if not message.reply_to_message or not message.reply_to_message.from_user or len((message.text or "").split()) < 2:
        return

    user = dataManager.User(message.reply_to_message.from_user.id); await user.load()
    user.data["fonts"].append(message.text.split()[1])
    await user.save()
    await message.reply("Выдал шрифт")


@router.message(Command("rmAllMedals"))
async def rmAllMedalsCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return

    user = dataManager.User(userId); await user.load()
    user.data["medals"] = []
    user.data["fonts"] = []
    user.data["fontForShow"] = "0"
    await user.save()
    await message.reply("Ok rm")

@router.message(Command("getAllMedals"))
async def getAllMedalsCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return

    user = dataManager.User(userId); await user.load()
    medals = []
    for i in config["medalsList"]:
        medals.append(i)
    fonts = []
    for i in config.get("fontsList", {}):
        fonts.append(i)
    user.data["medals"] = medals
    user.data["fonts"] = fonts
    await user.save()
    await message.reply("Ok")

@router.message(Command("update"))
async def updateCmd(message: Message):
    userId = message.from_user.id
    if userId not in config["adminsIds"]:
        return

    await message.answer("⏳ Выполняю git pull...")
    repositoryPath = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        process = await asyncio.create_subprocess_exec(
            "git",
            "pull",
            cwd=repositoryPath,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError as e:
        await utils.log(f"<b>Bot update</b> could not start git pull: {e}")
        return await message.answer(f"❌ Не удалось запустить git pull: {html.quote(str(e))}")

    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=120)
    except asyncio.TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.communicate()
        await utils.log("<b>Bot update</b> failed: git pull timed out.")
        return await message.answer("❌ git pull не завершился за 120 секунд.")

    if process.returncode != 0:
        details = html.quote(output.decode("utf-8", errors="replace")[-700:])
        await utils.log(f"<b>Bot update</b> failed (exit code {process.returncode}).")
        return await message.answer(
            f"❌ git pull завершился с ошибкой (код {process.returncode}).\n<pre>{details}</pre>"
        )

    await message.answer("Перезапуск...")
    os.execl(sys.executable, sys.executable, *sys.argv)

@router.message(Command("rich"))
async def richCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if not message.reply_to_message or not (message.reply_to_message.text or message.reply_to_message.caption):
            return
        await message.reply(message.reply_to_message.text or message.reply_to_message.caption)
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(F.web_app_data)
async def web_app_data_handler(message: Message, bot: Bot):
    try:
        userId = message.from_user.id
        rawData = message.web_app_data.data 
        parsedData = json.loads(rawData)
        chatId = int(parsedData["chatId"])
        captchaId = parsedData["captchaId"]
        try:
            result, error = await utils.unmuteUser(userId, chatId, bot)
            if not result:
                if error == "rights":
                    print("No rights")
            else:
                task = captcha_tasks.get(chatId, {}).pop(userId, None)

                if task:
                    task.cancel()
                if captchaId in captcha_info:
                    captchaChatId = int(captcha_info[captchaId].split("_")[0])
                    captchaMessageId = int(captcha_info[captchaId].split("_")[1])
                    captcha_info.pop(captchaId, None)
                    await bot.delete_message(captchaChatId, captchaMessageId)
        except Exception as e:
            await utils.log(str(e))
        
        await message.answer("Размутила", parse_mode="HTML")
        
    except json.JSONDecodeError:
        await message.answer("❌ Произошла ошибка при чтении данных из Web App.")

@router.message(Command("ping"))
async def pingCmd(message: Message):
    start = time.perf_counter_ns()
    msg = await message.reply("...")
    ping = round((time.perf_counter_ns() - start) / 10**6, 3)
    await msg.edit_text(f"Ping: {ping} ms")

@router.message(Command("change"))
async def stsCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    userData = dataManager.User(userId)
    await userData.load()
    userData.data["musicProvider"] = "spotify" if userData.data["musicProvider"] == "lastfm" else "lastfm"
    await userData.save()
    await message.reply("Ok")

@router.message(F.text.lower().split()[0].in_([".scode"]))
async def scodeCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        from bot import bmodels
        parts = message.text.split(" ")
        if len(parts) < 2:
            return
        url = parts[1]
        code = await asyncio.to_thread(bmodels.spotifyAuth.parse_auth_response_url, url)
        token = await asyncio.to_thread(bmodels.spotifyAuth.get_access_token, code, True, True)
        userData = dataManager.User(userId)
        await userData.load()
        userData.data["spotifyAccessToken"] = token
        await userData.save()
        await message.reply("Ok")

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("stf"))
async def stCmd(message: Message):
    from bot import bmodels
    link = bmodels.spotifyAuth.get_authorize_url()
    await message.reply(link)


@router.business_message()
async def on_client_message(message: Message, bot: Bot):
    "Тестовая функция, не используется в релизах"

    connection = await bot.get_business_connection(message.business_connection_id)

    if not message.from_user or message.from_user.id != connection.user.id:
        print("Сообщение отправил сам владелец аккаунта!")
        return

    if message.text and message.text.lower() == ",info":
        await bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=message.message_id,
            text="Типа тупая херока но на аиограм",
            business_connection_id=message.business_connection_id
        )

@router.message(Command("rsource"))
async def getRichSourceHtmlCmd(message: Message):
    if not message.reply_to_message or not message.reply_to_message.rich_message:
        return await message.answer("Answer to a rich message to get its HTML source code.")

    text = richMessage.richToHtml(message.reply_to_message.rich_message)
    await message.answer(
        f"{html.quote(text)}"
    )

@router.message(Command("str"))
async def strCmd(message: Message):
    userId = message.from_user.id
    parts = (message.text or "").split()
    if len(parts) < 2:
        return
    key = parts[1]
    await message.reply(await strings.t(key, userId))

@router.message(F.text.lower().in_(aliases.SET_RULES))
async def setRulesCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if not await utils.checkRights("can_change_info", userId, chatId): return

        if len(message.text.split()) > 2 or not utils._isRealReply(message) or not message.reply_to_message.get_html_text():
            return await message.reply(await strings.t("moderation.useSetRulesWithReply", userId))
        
        chatData = dataManager.Chat(chatId); await chatData.load()
        chatData.data["rules"] = message.reply_to_message.get_html_text()
        await chatData.save()
        await message.reply(await strings.t("moderation.setRulesSuccess", userId))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.RULES))
async def rulesCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        chatData = dataManager.Chat(chatId); await chatData.load()
        if chatData.data["rules"] != None:
            await message.reply(chatData.data["rules"])
        else: 
            await message.reply(await strings.t("moderation.chatRulesNotSet", userId))
    except Exception as e:
        await errorManager.reportError(message, e)


def _parseRpCmdText(body: str):
    text = (body or "").strip()
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        return None
    cmd_name = parts[0].lower().strip()
    emoji = parts[1].strip()
    action_text = "|".join(parts[2:]).strip()
    if not cmd_name or not emoji or not action_text:
        return None
    return cmd_name, emoji, action_text


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.ADD_RP_CMD)
async def addRpCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        body = (message.text or "").split(maxsplit=1)
        parsed = _parseRpCmdText(body[1] if len(body) > 1 else "")
        if not parsed:
            return await message.reply(await strings.t("rp.addUsage", userId))
        cmd_name, emoji, action_text = parsed
        chat = dataManager.Chat(chatId); await chat.load()
        chat.data.setdefault("rpCommands", {})[cmd_name] = {"emoji": emoji, "action": action_text}
        await chat.save()
        await message.reply(
            await strings.t(
                "rp.added",
                userId,
                command=html.quote(cmd_name),
                emoji=html.quote(emoji),
                action=html.quote(action_text),
            )
        )
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.DEL_RP_CMD)
async def delRpCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            return await message.reply(await strings.t("rp.delUsage", userId))
        cmd_name = parts[1].strip().lower()
        chat = dataManager.Chat(chatId); await chat.load()
        rp_cmds = chat.data.get("rpCommands") or {}
        if cmd_name not in rp_cmds:
            return await message.reply(await strings.t("rp.notFound", userId, command=html.quote(cmd_name)))
        rp_cmds.pop(cmd_name, None)
        await chat.save()
        await message.reply(await strings.t("rp.deleted", userId, command=html.quote(cmd_name)))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(F.text.lower().in_(aliases.RP_LIST))
async def rpListCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        chat = dataManager.Chat(chatId); await chat.load()
        builtin_lines = [
            f"• {v['emoji']} <code>{html.quote(k)}</code> — {html.quote(v['action'])}"
            for k, v in aliases.BUILTIN_RP_COMMANDS.items()
        ]
        custom_rp = chat.data.get("rpCommands") or {}
        custom_lines = [
            f"• {(v.get('emoji', '🎭') if isinstance(v, dict) else '🎭')} <code>{html.quote(str(k))}</code> — {html.quote(str(v.get('action', '') if isinstance(v, dict) else v))}"
            for k, v in custom_rp.items()
        ]
        custom_block = "\n".join(custom_lines) if custom_lines else await strings.t("common.thereIsNot", userId)
        await message.reply(
            await strings.t(
                "rp.listText",
                userId,
                builtin="\n".join(builtin_lines),
                custom=custom_block,
            )
        )
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.ADD_NOTE)
async def addNoteCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        raw_text = (message.text or "").strip()
        parts = raw_text.split(maxsplit=2)
        if len(parts) < 2:
            return await message.reply(await strings.t("notes.addUsage", userId))
        note_name = parts[1].strip().lstrip("#").lower()
        note_content = None
        if utils._isRealReply(message) and message.reply_to_message:
            note_content = message.reply_to_message.get_html_text() or message.reply_to_message.text or message.reply_to_message.caption
        elif len(parts) >= 3:
            full_html = message.get_html_text() or message.text or ""
            split_html = full_html.split(maxsplit=2)
            note_content = split_html[2].strip() if len(split_html) >= 3 else parts[2].strip()
        if not note_name or not note_content:
            return await message.reply(await strings.t("notes.addUsage", userId))
        chat = dataManager.Chat(chatId); await chat.load()
        chat.data.setdefault("notes", {})[note_name] = note_content
        await chat.save()
        await message.reply(await strings.t("notes.added", userId, name=html.quote(note_name)))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.DEL_NOTE)
async def delNoteCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            return await message.reply(await strings.t("notes.delUsage", userId))
        note_name = parts[1].strip().lstrip("#").lower()
        chat = dataManager.Chat(chatId); await chat.load()
        notes = chat.data.get("notes") or {}
        if note_name not in notes:
            return await message.reply(await strings.t("notes.notFound", userId, name=html.quote(note_name)))
        notes.pop(note_name, None)
        await chat.save()
        await message.reply(await strings.t("notes.deleted", userId, name=html.quote(note_name)))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(F.text.lower().in_(aliases.NOTES_LIST))
async def notesListCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        chat = dataManager.Chat(chatId); await chat.load()
        notes = chat.data.get("notes") or {}
        if not notes:
            return await message.reply(await strings.t("notes.empty", userId))
        items = "\n".join(f"• <code>#{html.quote(str(k))}</code>" for k in notes.keys())
        await message.reply(await strings.t("notes.listText", userId, notes=items))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.ADD_BAD_WORD)
async def addBadWordCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            return await message.reply(await strings.t("wordFilter.addUsage", userId))
        words = [w.strip().lower() for w in re.split(r"[,;\n]+", parts[1]) if w.strip()]
        chat = dataManager.Chat(chatId); await chat.load()
        current = chat.data.setdefault("bannedWords", [])
        added = []
        for w in words:
            if w not in current:
                current.append(w)
                added.append(w)
        chat.data["bannedWordsEnabled"] = True
        await chat.save()
        await message.reply(await strings.t("wordFilter.added", userId, words=html.quote(", ".join(added or words))))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(lambda m: m.text and m.text.split()[0].lower() in aliases.DEL_BAD_WORD)
async def delBadWordCmdHandler(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if chatId == userId:
        return
    try:
        if not await utils.checkRights("can_change_info", userId, chatId):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            return await message.reply(await strings.t("wordFilter.delUsage", userId))
        word = parts[1].strip().lower()
        chat = dataManager.Chat(chatId); await chat.load()
        current = chat.data.get("bannedWords") or []
        if word in current:
            current.remove(word)
            await chat.save()
            await message.reply(await strings.t("wordFilter.deleted", userId, word=html.quote(word)))
        else:
            await message.reply(await strings.t("wordFilter.notFound", userId, word=html.quote(word)))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(Command("sendAll"))
async def sendAllCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if userId not in config["adminsIds"]:
            return
        if not message.reply_to_message:
            return
        text = message.reply_to_message.get_html_text() or message.reply_to_message.text
        if not text:
            return
        success = 0
        chats = 0
        errors = 0
        chatIds = await utils.getAllChatIds()
        for targetChatId in chatIds:
            chats += 1
            try:
                data = dataManager.Chat(targetChatId); await data.load()
                if data.data.get("news") is True:
                    try:
                        await bot.send_message(chat_id=targetChatId, text=text)
                        success += 1
                    except Exception:
                        errors += 1
            except ValueError:
                errors += 1
                continue
            
        await message.reply(f"Удачно: {success}, ошибки: {errors}, всего: {chats}")
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(["гтоп"]))
async def globalCookieTopCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesTop", chatId): return
    try:
        text, count = await utils.getTop(chatId, "cookies", True)
        if text is None:
            return await message.reply(await strings.t("lists.isEmpty", userId))
        await message.reply(await strings.t("top.text", userId, title=await strings.t("top.global.cookies", userId, count=count), users=text, buttons=await Buttons.getTopButton(userId, "cookies", True)))

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.BURNED_COOKIE_TOP))
async def burnedCookieTopCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesTop", chatId): return
    try:
        text, count = await utils.getTop(chatId, "burnedCookies", True)
        if text is None:
            return await message.reply(await strings.t("lists.isEmpty", userId))
        await message.reply(await strings.t("top.text", userId, title=await strings.t("top.global.burnedCookies", userId, count=count), users=text, buttons=await Buttons.getTopButton(userId, "burnedCookies", True)))

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.BAKE))
async def bakeCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesFarm", chatId): return
    try:
        user = dataManager.User(userId); await user.load()
        timeAfterLastFarm = int(time.time()) - user.data["bakeTime"]

        if not user.data["isBake"]:
            if not user.data["ingredients"]: return await message.reply(await strings.t("economy.ingredientsError", userId))

            user.data["isBake"] = True
            user.data["bakeTime"] = int(time.time())
            await user.save()
            await message.reply(await strings.t("economy.bakeText", userId, time=config["bakeTime"] // 60))

        elif user.data["isBake"]:
            if timeAfterLastFarm < config["bakeTime"]: return await message.reply(await strings.t("economy.bakeError", userId, time=(config["bakeTime"] // 60) - (timeAfterLastFarm // 60)))

            minCookie, maxCookie = config["bakeCookies"]
            cookiesPlus = random.randint(minCookie, maxCookie)
            
            if timeAfterLastFarm > (config["bakeTime"] + config["bakeCollectTime"]):
                user.data["ingredients"] = False
                user.data["bakeTime"] = 0
                user.data["isBake"] = False
                user.data["burnedCookies"] += round(cookiesPlus * (user.data["boost"] * config["globalBoost"]))
                await user.save()

                return await message.reply(await strings.t("economy.bakeBurned", userId, cookies=round(cookiesPlus * (user.data["boost"] * config["globalBoost"]))))
            
            user.data["ingredients"] = False
            user.data["bakeTime"] = 0
            user.data["isBake"] = False
            user.data["cookies"] = round(user.data["cookies"] + (cookiesPlus * (user.data["boost"] * config["globalBoost"])))
            user.data["bakeTime"] = 0
            await user.save()
            
            text = await strings.t("economy.bakeSuccess", userId, cookies=round(cookiesPlus * (user.data["boost"] * config["globalBoost"])))
            await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.SHOP))
async def shopCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("shop", chatId): return
    try:
        await message.reply(
            await strings.t(
                "shop.menu",
                userId,
                buttons=await Buttons.getShopMenuKb(userId),
                closeButton=await Buttons.getCloseButton(userId),
            )
        )
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("addPromocode"))
async def addPromocodeCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if userId not in config["adminsIds"]:
            return
        if len(message.text.split()) < 6:
            return await message.reply("Enter promocode in format: /addPromocode {code} {cookies} {diamonds} {boost} {activations}")
        code = message.text.split()[1]
        cookies = int(message.text.split()[2])
        diamonds = int(message.text.split()[3])
        boost = float(message.text.split()[4])
        activations = int(message.text.split()[5]) if message.text.split()[5].lower() != "none" else None
        promocodes = dataManager.Promocodes(); await promocodes.load()
        if code in promocodes.data:
            return await message.reply("Promocode already exists!")
        await promocodes.addPromocode(code, cookies, diamonds, boost, activations)
        botMe = await bot.me()
        await message.reply(f"Promocode <code>{code}</code> added with cookies: {cookies}, diamonds: {diamonds}, boost: {boost}, activations: {activations}. Link: <a href='https://t.me/{botMe.username}?start={code}'>Tap tap</a>")
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("removePromocode"))
async def removePromocodeCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if userId not in config["adminsIds"]:
            return
        if len(message.text.split()) < 2:
            return await message.reply("Enter promocode in format: /removePromocode {code}")
        code = message.text.split()[1]
        promocodes = dataManager.Promocodes(); await promocodes.load()
        if code not in promocodes.data:
            return await message.reply("Promocode does not exist!")
        await promocodes.removePromocode(code)
        await message.reply(f"Promocode <code>{code}</code> removed.")
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.STEAM_ACCOUNT_INFO))
async def steamAccountId(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("steamInfo", chatId): return
    try:
        user = dataManager.User(userId); await user.load()
        if user.data["steamAccountId"] == None:
            await message.reply(await strings.t("inline.steamConnectInstruction", userId))
        elif user.data["steamApiKey"] == None:
            steam = steamApi.SteamApi(config["defaultSteamApiKey"], user.data["steamAccountId"], userId)
            if user.data["steamFreeAttempts"] < config["steamFreeAttempts"]:
                data = await steam.getAccountInfo()
                try:
                    text = await strings.t(
                        "steam.accountInfo", 
                        userId,
                        photoLink=data['avatarfull'],
                        personaName=data["personaname"],
                        level=data["steam_level"],
                        playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                        createDate=data["timecreated"],
                        recentGames=data["recentGames"]
                    )
                    await message.reply(text)
                except Exception:
                    text = await strings.t(
                        "steam.accountInfo",
                        userId,
                        personaName=data["personaname"],
                        level=data["steam_level"],
                        playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                        createDate=data["timecreated"],
                        recentGames=data["recentGames"],
                        photoLink=""
                    )
                    await message.reply(text)
                user.data["steamFreeAttempts"] += 1
                await user.save()
            else:
                data = user.data["steamCachedData"]
                try:
                    text = await strings.t(
                        "steam.accountInfo", 
                        userId,
                        photoLink=data['avatarfull'],
                        personaName=data["personaname"],
                        level=data["steam_level"],
                        playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                        createDate=data["timecreated"],
                        recentGames=data["recentGames"]
                    ) + f"\n{await strings.t('inline.cachedDataDesc', userId, steamRequests=user.data['steamFreeAttempts'], totalFreeSteamRequests=config['steamFreeAttempts'])}"
                    await message.reply(text)
                except Exception:
                    text = await strings.t(
                        "steam.accountInfo", 
                        userId,
                        personaName=data["personaname"],
                        level=data["steam_level"],
                        playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                        createDate=data["timecreated"],
                        recentGames=data["recentGames"],
                        photoLink=""
                    ) + f"\n{await strings.t('inline.cachedDataDesc', userId, steamRequests=user.data['steamFreeAttempts'], totalFreeSteamRequests=config['steamFreeAttempts'])}"
                    await message.reply(text)
        else:
            steam = steamApi.SteamApi(user.data["steamApiKey"], user.data["steamAccountId"], userId)
            data = await steam.getAccountInfo()
            try:
                text = await strings.t(
                    "steam.accountInfo", 
                    userId,
                    personaName=data["personaname"],
                    level=data["steam_level"],
                    playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                    createDate=data["timecreated"],
                    recentGames=data["recentGames"],
                    photoLink=data['avatarfull']
                )
                await message.reply(text)
            except Exception:
                text = await strings.t(
                    "steam.accountInfo", 
                    userId,
                    personaName=data["personaname"],
                    level=data["steam_level"],
                    playerStatus=await strings.t(f"steam.status{data['personastate']}", userId),
                    createDate=data["timecreated"],
                    recentGames=data["recentGames"],
                    photoLink=""
                )
                await message.reply(text)

    except Exception as e:
        await errorManager.reportError(message, e, True)

@router.message(lambda m: m.text and (m.text.lower().strip() in aliases.NOW_PLAYING or m.text.lower().split()[0] in aliases.NOW_PLAYING))
async def nowPlayingCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("nowPlaying", chatId): return
    try:
        user = dataManager.User(userId)
        await user.load()

        musicProvider = user.data.get("musicProvider")
        hasMusicAccount = (
            (musicProvider == "lastfm" and bool(user.data.get("nowPlayingName")))
            or (musicProvider == "spotify" and bool(user.data.get("spotifyAccessToken")))
            or (musicProvider == "yandex" and bool(user.data.get("yandexAccessToken")))
        )

        if hasMusicAccount:
            allow_paused = musicProvider in ("spotify", "yandex")
            data = await nowPlaying.fetchLastFmNp(userId, allowPaused=allow_paused)

            if data and (data.get("playing") or (allow_paused and not data.get("empty"))):
                card_text = await Buttons.renderMusicCardText(userId, data, bot=bot)
                await message.reply(card_text)
            else:
                await message.reply(await strings.t("nowPlaying.nothingPlaying", userId))
        else:
            await message.reply(await strings.t("nowPlaying.accountNotConnected", userId))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(Command("sconnect", "spotify"))
async def sconnectCmd(message: Message):
    userId = message.from_user.id
    try:
        from bot import bmodels
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            link = bmodels.spotifyAuth.get_authorize_url()
            return await message.reply(await strings.t("nowPlaying.spotifyConnectAccount", userId, link=link))

        raw_code = parts[1].strip()
        if "code=" in raw_code:
            parsed = bmodels.spotifyAuth.parse_response_code(raw_code)
            if parsed and parsed != raw_code:
                raw_code = parsed
            else:
                m = re.search(r"code=([^&\s]+)", raw_code)
                if m:
                    raw_code = m.group(1)

        token_info = await asyncio.to_thread(bmodels.spotifyAuth.get_access_token, raw_code, as_dict=True, check_cache=False)
        if not token_info or "access_token" not in token_info:
            return await message.reply(await strings.t("nowPlaying.error", userId))

        user = dataManager.User(userId)
        await user.load()
        user.data["spotifyAccessToken"] = token_info
        user.data["musicProvider"] = "spotify"
        await user.save()
        try:
            await message.delete()
        except Exception:
            pass
        await message.answer(await strings.t("nowPlaying.spotifyConnected", userId))
    except Exception as e:
        await errorManager.reportError(message, e)


@router.message(Command("yconnect", "yandex"))
async def yconnectCmd(message: Message):
    userId = message.from_user.id
    try:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            return await message.reply("/yconnect {token}")
        raw_token = parts[1].strip()
        m = re.search(r"access_token=([^&\s]+)", raw_token)
        if m:
            raw_token = m.group(1)
        user = dataManager.User(userId)
        await user.load()
        user.data["yandexAccessToken"] = raw_token if raw_token != "!" else None
        if raw_token != "!":
            user.data["musicProvider"] = "yandex"
        await user.save()
        try:
            await message.delete()
        except Exception:
            pass
        await message.answer(await strings.t("nowPlaying.yandexConnected", userId) if raw_token != "!" else "Reset")
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("lconnect"))
async def lconnectCmd(message: Message):
    userId = message.from_user.id
    if len(message.text.split()) > 1:
       name = message.text.split()[1]
       user = dataManager.User(userId); await user.load()
       user.data['nowPlayingName'] = name if name != "!" else None
       await user.save()
       await message.reply("Done!" if name != "!" else "REset")
    else:
        await message.reply("/lconnect {name}")
    
@router.message(Command("thread"))
async def threadCmd(message: Message):
    userId = message.from_user.id
    await message.reply(str(message.message_thread_id))

@router.message(Command("restart"))
async def restartCmd(message: Message):
    userId = message.from_user.id
    if userId in config["adminsIds"]:
        await utils.log("<b>Bot</b> is restarting...")
        os.system("cls" if os.name == "nt" else "clear")
        os.execl(sys.executable, sys.executable, *sys.argv)

@router.message(Command("reloadLocales"))
async def reloadLocalesCmd(message: Message):
    userId = message.from_user.id
    if userId in config["adminsIds"]:
        strings.reloadAll()
        await utils.log("Reloaded locales!")

@router.message(Command("source"))
async def getSourceHtmlCmd(message: Message):
    if not message.reply_to_message:
        return await message.answer("Answer to a message to get its HTML source code.")

    await message.answer(
        f"{html.quote(message.reply_to_message.get_html_text())}"
    )

@router.message(Command("fq"))
async def generateFakeQuoteCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if len(message.text.split()) == 1 or len(message.text.split()) == 2:
            return await message.reply(await strings.t("quote.enterUNAndText", userId))
            
        waitMsg = await message.reply(await strings.t("quote.wait", userId))
        try:
            fileName = await utils.generateQuote(await utils.generateFakeMessages(" ".join(message.text.split()[1:]), bot))
        except ValueError:
            return await waitMsg.edit_text(await strings.t("quote.createError", userId))
        if fileName == None:
            return await waitMsg.edit_text(await strings.t("quote.generateError", userId))
        photo = FSInputFile(fileName)
        await waitMsg.delete()
        await message.answer_document(document=photo, caption="Quote by @your_bot_username &lt;3", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=await strings.t("quote.addToPack", userId), callback_data=f"addToPack.{userId}")
            ]
            ]))
        os.remove(fileName)
    except Exception as e:
        await errorManager.reportError(message, e)
        
@router.message(Command("q"))
async def generateQuoteCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        if not message.reply_to_message:
            return await message.reply(await strings.t("quote.needReply", userId))
        waitMsg = await message.reply(await strings.t("quote.wait", userId))
        fileName = await utils.generateQuote(
            await utils.generateMessage(message.reply_to_message, message.bot)
        )
        if fileName == None:
            return await waitMsg.edit_text(await strings.t("quote.generateError", userId))
        photo = FSInputFile(fileName)
        await waitMsg.delete()
        await message.answer_document(document=photo, caption="Quote by @your_bot_username &lt;3", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=await strings.t("quote.addToPack", userId), callback_data=f"addToPack.{userId}")
            ]
            ]))
        os.remove(fileName)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(Command("start"))
async def startCommandHandler(message: Message, command: CommandObject, bot: Bot):
    userId = message.from_user.id
    args = command.args
    if args:
        if args == "settings":
            return await settingsCmd(message, bot)
        
        if args.split("_")[0] == "captcha":
            user = dataManager.User(message.from_user.id); await user.load()
            lang = user.data["lang"]
            chatId = int(args.split("_")[1])
            captchaId = str(args.split("_")[2])
            captcha_url = config.get("captchaUrl", "https://example.com/g-captcha")
            web_app_url = f"{captcha_url}?lang={lang}&chat_id={chatId}&captcha_id={captchaId}"
            chatInfo = await bot.get_chat(chatId)
            keyboard = ReplyKeyboardMarkup(
                keyboard=[
                    [
                        KeyboardButton(text=await strings.t("captcha.open", userId), web_app=WebAppInfo(url=web_app_url))
                    ]
                ],
                resize_keyboard=True
            )
                
            return await message.reply(await strings.t("captcha.complete2", userId, chatName=chatInfo.title), reply_markup=keyboard)
    
        promocodes = dataManager.Promocodes(); await promocodes.load()
        user = dataManager.User(userId); await user.load()
        if args in promocodes.data and args not in user.data["promocodes"]:
            if promocodes.data[args]["activations"] is not None and promocodes.data[args]["activations"] <= 0:
                return await message.reply(await strings.t("economy.promocodeActivationsError", userId))
            user.data["cookies"] += promocodes.data[args]["cookies"]
            user.data["diamonds"] += promocodes.data[args]["diamonds"]
            user.data["boost"] += promocodes.data[args]["boost"]
            if promocodes.data[args]["activations"] is not None:
                await promocodes.decreaseActivations(args)
            user.data["promocodes"].append(args)
            await user.save()
            await message.reply(await strings.t("economy.promocodeActivated", userId))
        else:
            await message.reply(await strings.t("economy.promocodeError", userId))
    else:
        await startCmd(message, bot)

@router.message(F.text.lower().in_(aliases.CHANGELOG))
async def changelogCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        await message.reply(await strings.t("common.changelogLink", userId), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=await strings.t("common.changelogButton", userId), url=config["changelogUrl"])]]))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.BOOST))
async def boostCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("boost", chatId): return
    try:
        user = dataManager.User(userId); await user.load()
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=await strings.t("profile.upgradeBoostButton", userId), callback_data=f"upgradeBoost.{userId}")
            ],
            [
                InlineKeyboardButton(text=await strings.t("profile.upgradeBoostAllButton", userId), callback_data=f"upgradeBoostAll.{userId}")
            ]
        ])
        await message.reply(await strings.t("profile.boost", userId, boost=user.data["boost"], cost=(2 + round(user.data["boost"]))), reply_markup=markup)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(lambda m: m.text and any(m.text.lower().startswith(alias) for alias in aliases.SET_NAME))
async def setNameCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("nameChange", chatId): return
    try:
        return await message.reply(await strings.t("common.commandUnavailable", userId, newsChannelUsername=config["newsChannelUsername"]))
        if len(message.text.split()) <= 1:
            return
        if message.text in aliases.SET_NAME: return await message.reply(await strings.t("common.incorrectNameLength", userId, min=config["limits"]["nameLength"][0], max=config["limits"]["nameLength"][1]))
        newNick = " ".join(message.text.split()[1:])
        if len(newNick) >= config["limits"]["nameLength"][0] and len(newNick) <= config["limits"]["nameLength"][1]:
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [
                    await kb.Button("standart", f"setNickname.{userId}.{newNick.replace(' ', '&Space&')}", await strings.t("common.yesButton", userId)), await kb.Button("standart", f"deleteMessage.{userId}", await strings.t("common.noButton", userId))
                ]
            ])
            await message.reply(await strings.t("profile.newNickname", userId, name=newNick), reply_markup=markup)
        else:
            await message.reply(await strings.t("common.incorrectNameLength", userId, min=config["limits"]["nameLength"][0], max=config["limits"]["nameLength"][1]))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.RESET_NAME))
async def resetNameCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("nameChange", chatId): return
    try:
        return await message.reply(await strings.t("common.commandUnavailable", userId, newsChannelUsername=config["newsChannelUsername"]))
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                await kb.Button("standart", f"resetNickname.{userId}", await strings.t("common.yesButton", userId)), await kb.Button("standart", f"deleteMessage.{userId}", await strings.t("common.noButton", userId))
            ]
        ])
        await message.reply(await strings.t("profile.resetNickname", userId), reply_markup=markup)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.BAG))
async def bagCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("bag", chatId): return
    try:
        user = dataManager.User(userId); await user.load()
        text = await strings.t("profile.bag", userId, cookies=user.data["cookies"], diamonds=user.data["diamonds"], boost=user.data["boost"])
        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

COOKIES_KEYWORDS = {
    "печенье", "печеньки", "печенек", "печенька", "печеньку", "печенья", "куки",
    "печиво", "печива", "печив", "кукі",
    "cookie", "cookies", "c", "п", "🍪"
}
DIAMONDS_KEYWORDS = {
    "кристалл", "кристалла", "кристаллов", "кристаллы", "кристаллик", "кристалик",
    "кристали", "кристал", "кристалы", "кристалів",
    "алмаз", "алмаза", "алмазов", "алмазы", "алмазик", "діамант", "діаманти", "діамантів",
    "diamond", "diamonds", "crystal", "crystals", "d", "к", "д", "💎"
}

def _parseTransferArgs(message: Message):
    """Extract target mention/id, currency ('cookies'|'diamonds'), and amount from message."""
    text = message.text or ""
    entities = message.entities or []

    mentionUser = None
    mentionUsername = None
    cleanText = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else ""

    for ent in entities:
        if ent.type == "text_mention" and ent.user and mentionUser is None:
            mentionUser = ent.user
            span = ent.extract_from(text)
            if span:
                cleanText = cleanText.replace(span, "", 1)
        elif ent.type == "mention" and mentionUsername is None:
            mentionUsername = ent.extract_from(text)
            if mentionUsername:
                cleanText = cleanText.replace(mentionUsername, "", 1)

    currency = None
    numTokens = []
    unknownTokens = []

    for tok in cleanText.split():
        low = tok.lower()
        if low in COOKIES_KEYWORDS:
            currency = "cookies"
        elif low in DIAMONDS_KEYWORDS:
            currency = "diamonds"
        elif tok.lstrip("+-").isdigit():
            numTokens.append(int(tok))
        else:
            unknownTokens.append(tok)

    return mentionUser, mentionUsername, currency, numTokens, unknownTokens

@router.message(F.text.lower().split()[0].in_(aliases.TRANSFER))
async def transferCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("transfer", chatId): return
    try:
        mentionUser, mentionUsername, currency, numTokens, unknownTokens = _parseTransferArgs(message)
        if not numTokens:
            return

        targetUserId = None
        targetFullName = None
        targetIsBot = False
        amount = None

        if mentionUser is not None:
            targetUserId = mentionUser.id
            targetFullName = mentionUser.full_name
            targetIsBot = mentionUser.is_bot
            amount = numTokens[0]
        elif mentionUsername is not None:
            u = await hydroUtils.getUser(mentionUsername.lstrip("@"))
            if u is None:
                return await message.reply(await strings.t("common.userNotFoundInChat", userId))
            targetUserId = u.id
            targetFullName = getattr(u, "full_name", None) or hydroUtils.generateFullname(u)
            targetIsBot = getattr(u, "is_bot", False)
            amount = numTokens[0]
        elif utils._isRealReply(message) and message.reply_to_message.from_user:
            rep = message.reply_to_message.from_user
            targetUserId = rep.id
            targetFullName = rep.full_name
            targetIsBot = rep.is_bot
            amount = numTokens[0]
        elif len(numTokens) >= 2:
            # One number is target user ID and the other is transfer amount
            idIdx = next((idx for idx, n in enumerate(numTokens) if n >= 100000), 0)
            targetIdCandidate = numTokens[idIdx]
            amount = next(n for idx, n in enumerate(numTokens) if idx != idIdx)
            u = await hydroUtils.getUser(targetIdCandidate)
            if u is not None:
                targetUserId = u.id
                targetFullName = getattr(u, "full_name", None) or hydroUtils.generateFullname(u)
                targetIsBot = getattr(u, "is_bot", False)
        else:
            amount = numTokens[0]

        if currency is None:
            if unknownTokens:
                return
            currency = "cookies"

        if amount <= 0:
            return await message.reply(await strings.t("common.enterNum", userId, num=0))

        if targetUserId is None:
            return await message.reply(await strings.t("common.replyToMessage", userId))

        if targetUserId == userId or targetIsBot:
            return

        sender = dataManager.User(userId); await sender.load()
        receiver = dataManager.User(targetUserId); await receiver.load()

        if sender.data[currency] < amount:
            currencyName = await strings.t(f"economy.currency.{currency}", userId)
            return await message.reply(await strings.t("transfer.notEnough", userId, currency=currencyName))

        sender.data[currency] -= amount
        receiver.data[currency] += amount
        await sender.save()
        await receiver.save()

        recipientName = await utils.getUserName(targetFullName, targetUserId, chatId)
        currencyText = utils.getCurrency(amount, currency, sender.data["lang"])
        await message.reply(await strings.t("transfer.success", userId, name=recipientName, currencyText=currencyText))

        if receiver.data.get("notification", True):
            try:
                notifyCurrencyText = utils.getCurrency(amount, currency, receiver.data["lang"])
                await bot.send_message(
                    targetUserId,
                    await strings.t("transfer.notify", targetUserId, currencyText=notifyCurrencyText)
                )
            except Exception:
                pass
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.DIAMONDS_TOP))
async def diamondsTopCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("diamondsTop", chatId): return
    try:
        admins = await hydroUtils.getUsers(chatId)
        users = []
        async for i in admins:
            if int(i.user.id) not in usersCachedData:
                user = dataManager.User(i.user.id); await user.load()
                if user.data["diamonds"] <= 0:
                    continue
                users.append({"userName": i.user.first_name, "userId": i.user.id, "diamonds": user.data["diamonds"]})
            else:
                if usersCachedData[int(i.user.id)]["diamonds"] <= 0:
                    continue
                users.append({"userName": i.user.first_name, "userId": i.user.id, "diamonds": usersCachedData[int(i.user.id)]["diamonds"]}) 
        users.sort(key=lambda x: x['diamonds'], reverse=True)
        users = users[:10]
        messageText = []
        if users == []: return await message.reply(await strings.t("lists.isEmpty", userId))
        for i in users:
            userName = await utils.getUserName(i["userName"], i["userId"], chatId)
            emojis = ["<tg-emoji emoji-id='5794182096603847292'>1⃣</tg-emoji>", "<tg-emoji emoji-id='5794303034292968945'>2⃣</tg-emoji>", "<tg-emoji emoji-id='5794031944547178894'>3⃣</tg-emoji>"]
            userIndex = (users.index(i) + 1) if (users.index(i) + 1) > 3 else emojis[users.index(i)]
            messageText += [f"<blockquote>{userIndex}. <b>{userName}</b> ~ {i['diamonds']}</blockquote>"]
        text = await strings.t("economy.diamondsTopText", userId, users="\n".join(messageText))
        await message.reply(text)

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.COOKIE_TOP))
async def cookieTopCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesTop", chatId): return
    try:
        admins = await hydroUtils.getUsers(chatId)
        users = []
        async for i in admins:
            if int(i.user.id) not in usersCachedData:
                user = dataManager.User(i.user.id); await user.load()
                if user.data["cookies"] <= 0:
                    continue
                users.append({"userName": i.user.first_name, "userId": i.user.id, "cookies": user.data["cookies"]})
            else:
                if usersCachedData[int(i.user.id)]["cookies"] <= 0:
                    continue
                users.append({"userName": i.user.first_name, "userId": i.user.id, "cookies": usersCachedData[int(i.user.id)]["cookies"]}) 
            
        users.sort(key=lambda x: x['cookies'], reverse=True)
        users = users[:10]
        messageText = []
        if users == []: return await message.reply(await strings.t("lists.isEmpty", userId))
        for i in users:
            userName = await utils.getUserName(i["userName"], i["userId"], chatId)
            emojis = ["<tg-emoji emoji-id='5794182096603847292'>1⃣</tg-emoji>", "<tg-emoji emoji-id='5794303034292968945'>2⃣</tg-emoji>", "<tg-emoji emoji-id='5794031944547178894'>3⃣</tg-emoji>"]
            userIndex = (users.index(i) + 1) if (users.index(i) + 1) > 3 else emojis[users.index(i)]
            messageText += [f"<blockquote>{userIndex}. <b>{userName}</b> ~ {i['cookies']}</blockquote>"]
        text = await strings.t("economy.cookiesTopText", userId, users="\n".join(messageText))
        await message.reply(text)

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.CHAT_ACTIVITY))
async def chatActivityCmd(message: Message):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesTop", chatId): return
    try:
        admins = await hydroUtils.getUsers(chatId)
        users = []
        stata = "all"
        if len(message.text.lower().split()) > 1:
            stata = message.text.lower().split()[1] if message.text.lower().split()[1] in ["daily", "weekly", "monthly"] else "all"
        date_code = utils.getDateCode(1) if stata == "daily" else utils.getDateCode(2) if stata == "weekly" else utils.getDateCode(3) if stata == "monthly" else None
        async for i in admins:
            user = dataManager.Participant(i.user.id, chatId); await user.load()
            if stata != "all":
                activetr = user.data["active"][stata].get(date_code, 0)
                if activetr <= 0:
                    continue
            else: 
                if user.data["active"]["all"] <= 0:
                    continue
                activetr = user.data["active"]["all"]

            users.append({"userName": i.user.first_name, "userId": i.user.id, "active": activetr})
        users.sort(key=lambda x: x['active'], reverse=True)
        users = users[:10]
        messageText = []
        if users == []: return await message.reply(await strings.t("lists.isEmpty", userId))
        for i in users:
            userName = await utils.getUserName(i["userName"], i["userId"], chatId)
            emojis = ["<tg-emoji emoji-id='5794182096603847292'>1⃣</tg-emoji>", "<tg-emoji emoji-id='5794303034292968945'>2⃣</tg-emoji>", "<tg-emoji emoji-id='5794031944547178894'>3⃣</tg-emoji>"]
            userIndex = (users.index(i) + 1) if (users.index(i) + 1) > 3 else emojis[users.index(i)]
            messageText += [f"<blockquote>{userIndex}. <b>{userName}</b> ~ {i['active']}</blockquote>"]
        text = await strings.t("profile.chatActivity", userId, active="\n".join(messageText))
        await message.reply(text)

    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.COOKIE))
async def farmCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("cookiesFarm", chatId): return
    try:
        user = dataManager.User(userId); await user.load()
        lang = user.data["lang"]
        if round(time.time()) - user.data["farmTime"] < config["farmTime"]:
            remainingTime = config["farmTime"] - (round(time.time()) - user.data["farmTime"])
            sTime = utils.secondsToTime(remainingTime, lang)
            
            text = await strings.t("farm.wait", userId, time=sTime)
            await message.reply(text)
            return

        minCookie, maxCookie = config["cookiesPerFarm"]
        minDiamonds, maxDiamonds = config["diamondsPerFarm"]
        
        cookiesPlus = random.randint(minCookie, maxCookie)
        diamondsPlus = random.randint(minDiamonds, maxDiamonds)
        earnedCookies = round(cookiesPlus * (user.data["boost"] * config["globalBoost"]))
        
        user.data["cookies"] = round(user.data["cookies"] + earnedCookies)
        user.data["diamonds"] += diamondsPlus
        user.data["farmTime"] = round(time.time())
        await user.save()
        
        text = await strings.t("farm.text", userId, 
            name=await utils.getUserName(message.from_user.full_name, userId, chatId),
            cookies=utils.getCurrency(earnedCookies, "cookies", lang),
            minutes=utils.secondsToTime(config["farmTime"], lang),
            boost=user.data["boost"] * config["globalBoost"],
            diamonds=await strings.t("farm.andDiamonds", userId, diamonds=utils.getCurrency(diamondsPlus, "diamonds", lang)) if diamondsPlus > 0 else "",
            time=utils.secondsToTime(config["farmTime"], lang))
        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.INFO))
async def infoCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        await message.reply(await strings.t("profile.info", userId, version=config["version"]))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.HELP))
async def helpCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        await message.reply(await strings.t("general.help", userId))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.REPORT))
async def reportCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        reportUserId = dataOfUser["id"]
        reportUserName = dataOfUser["name"]
        messageText = dataOfUser["text"] or "Нету"
        if reportUserId == userId:
            await message.reply(await strings.t("antispam.yourselfReport", userId))
            return
        reason = await strings.t("antispam.reasonOther", lang="ru") if len(lines) == 1 else lines[1]
        text = """
<tg-emoji emoji-id="5213285132709929474">🆘</tg-emoji>  <b>О мой бог...</b> #жалоба
<blockquote>{userName1} (<code>{userId1}</code>) пожаловался на {userName2} (<code>{userId2}</code>)</blockquote>

<b>•. Причина тряски</b>
<blockquote>{reason}</blockquote>
<b>•. Сообщение</b>
<blockquote>{message}</blockquote>
""".format(
    userName1=await utils.getUserName(message.from_user.full_name, userId, chatId),
    userId1=userId,
    userName2=reportUserName,
    userId2=reportUserId,
    reason=reason,
    message=messageText
)
        await bot.send_message(chat_id=config["logsChatId"], text=text, reply_markup=await Buttons.getAntispamKb(reportUserId, userId), message_thread_id=3954)
        message_text = await strings.t("antispam.reportSent", userId)
        await message.reply(message_text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.SETTINGS))
async def settingsCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        await message.reply(await strings.t("settings.menu", userId, buttons=await Buttons.getSettingsButtons(userId, chatId == userId), closeButton=await Buttons.getCloseButton(userId)))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.START))
async def startCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        user_id = message.from_user.id
        me = await bot.get_me()
        keyboard = await Buttons.getStartButtons(userId, userId == chatId)
        user_name = message.from_user.first_name
        message_text = await strings.t("general.start", userId, name=await utils.getUserName(user_name, user_id, chatId))
        await message.reply(message_text, parse_mode='HTML', reply_markup=keyboard, disable_web_page_preview=True)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(lambda m: m.text and any(m.text.lower().startswith(alias) for alias in aliases.WHO_ARE_YOU))
async def whoAreYouCmd(message: Message, bot: Bot):
    callerUserId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("whoAreYou", chatId): return
    try:
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser is None: return await message.reply(await strings.t("common.replyToMessage", callerUserId))
        targetUserId = dataOfUser["id"]
        userName = dataOfUser["name"]
        participantData = dataManager.Participant(targetUserId, chatId); await participantData.load()
        chatData = dataManager.Chat(chatId); await chatData.load()
        try:
            member = await bot.get_chat_member(chatId, targetUserId)
        except Exception as e:
            if "PARTICIPANT_ID_INVALID" in str(e): return await message.reply(await strings.t("common.userNotFoundInChat", callerUserId))
            return
        userStatus = (
            await strings.t("profile.left", callerUserId) if member.status in ["left", "kicked"] else
            await strings.t("profile.bot", callerUserId) if member.user.is_bot else
            await strings.t("profile.owner", callerUserId) if member.status == "creator" else
            await strings.t("profile.admin", callerUserId) if member.status in ["administrator", "owner"] else
            await strings.t("profile.member", callerUserId))
        userData = dataManager.User(targetUserId); await userData.load()
        firstJoinVal = participantData.data["firstJoin"]
        joinDateStr = utils.secondsToTime(firstJoinVal, datetimeFormat=True) if isinstance(firstJoinVal, (int, float)) and firstJoinVal > 0 else "—"
        messageText = await strings.t("profile.whoAreYou", callerUserId,
            start=random.choice(config["userInfoEmoji"]),
            name=userName,
            status=userStatus,
            reputation=participantData.data["reputation"],
            warns=len(participantData.data["warns"]),
            warnLimit=chatData.data["warnLimit"],
            joinDate=joinDateStr,
            d=participantData.data["active"]["daily"].get(utils.getDateCode(1), 0),
            w=participantData.data["active"]["weekly"].get(utils.getDateCode(2), 0),
            m=participantData.data["active"]["monthly"].get(utils.getDateCode(3), 0),
            all=participantData.data["active"]["all"]
        )
        
        if userData.data["showSteamGameOnInfo"] and userData.data.get("steamAccountId"):
            steam = steamApi.SteamApi(userData.data["steamApiKey"] or config["defaultSteamApiKey"], userData.data["steamAccountId"], targetUserId)
            game = await steam.getCurrentGame()
            if game is not None:
                someText = await strings.t(
                    "nowPlaying.info", 
                    callerUserId,
                    game=game["title"],
                )
                messageText += "\n" + someText
        
        hasMusic = (
            (userData.data.get("musicProvider") == "lastfm" and userData.data.get("nowPlayingName"))
            or (userData.data.get("musicProvider") == "spotify" and userData.data.get("spotifyAccessToken"))
            or (userData.data.get("musicProvider") == "yandex" and userData.data.get("yandexAccessToken"))
        )
        if hasMusic and userData.data['nowPlayingShowOnInfo']:
            data = await nowPlaying.fetchLastFmNp(targetUserId, True)
            if data and data.get("playing"):
                someText = await strings.t(
                    "nowPlaying.whoAreYou", 
                    callerUserId,
                    title=data["title"],
                    artist=data["artist"]
                )
                messageText += "\n" + someText
        await message.reply(messageText)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.WHO_AM_I))
async def whoAmICmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("whoAmI", chatId): return
    try:
        participantData = dataManager.Participant(userId, chatId); await participantData.load()
        chatData = dataManager.Chat(chatId); await chatData.load()
        member = await bot.get_chat_member(chatId, userId)
        userName = await utils.getUserName(message.from_user.full_name, userId, chatId)
        userStatus = (
            await strings.t("profile.left", userId) if member.status in ["left", "kicked"] else 
            await strings.t("profile.bot", userId) if member.user.is_bot else
            await strings.t("profile.owner", userId) if member.status == "creator" else
            await strings.t("profile.admin", userId) if member.status in ["administrator", "owner"] else
            await strings.t("profile.member", userId)
        )
        userData = dataManager.User(userId); await userData.load()
        firstJoinVal = participantData.data["firstJoin"]
        joinDateStr = utils.secondsToTime(firstJoinVal, datetimeFormat=True) if isinstance(firstJoinVal, (int, float)) and firstJoinVal > 0 else "—"
        messageText = await strings.t("profile.whoAmI", userId, 
            start=random.choice(config["userInfoEmoji"]),
            name=userName,
            status=userStatus,
            reputation=participantData.data["reputation"],
            warns=len(participantData.data["warns"]),
            warnLimit=chatData.data["warnLimit"],
            joinDate=joinDateStr,
            d=participantData.data["active"]["daily"].get(utils.getDateCode(1), 0),
            w=participantData.data["active"]["weekly"].get(utils.getDateCode(2), 0),
            m=participantData.data["active"]["monthly"].get(utils.getDateCode(3), 0),
            all=participantData.data["active"]["all"]
        )
        
        if userData.data["showSteamGameOnInfo"] and userData.data.get("steamAccountId"):
            steam = steamApi.SteamApi(userData.data["steamApiKey"] or config["defaultSteamApiKey"], userData.data["steamAccountId"], userId)
            game = await steam.getCurrentGame()
            if game is not None:
                someText = await strings.t(
                    "nowPlaying.info", 
                    userId,
                    game=game["title"],
                )
                messageText += "\n" + someText
        hasMusic = (
            (userData.data.get("musicProvider") == "lastfm" and userData.data.get("nowPlayingName"))
            or (userData.data.get("musicProvider") == "spotify" and userData.data.get("spotifyAccessToken"))
            or (userData.data.get("musicProvider") == "yandex" and userData.data.get("yandexAccessToken"))
        )
        if hasMusic and userData.data['nowPlayingShowOnInfo']:
            data = await nowPlaying.fetchLastFmNp(userId, True)
            if data and data.get("playing"):
                someText = await strings.t(
                    "nowPlaying.whoAmI", 
                    userId,
                    title=data["title"],
                    artist=data["artist"],
                )
                messageText += "\n" + someText
        await message.reply(messageText)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.content_type == ContentType.VIDEO_NOTE)
async def videoMessageCmd(message: Message, bot: Bot):
    from bot import bmodels
    userId = message.from_user.id
    chatId = message.chat.id
    message_wait = None
    try:
        if chatId != userId:
            chatData = dataManager.Chat(chatId); await chatData.load()
            if not chatData.data["speechToText"]:
                return
                
        message_wait = await message.reply(
            await strings.t("general.recognizeSpeech", userId)
        )

        video_buffer = await bot.download(message.video_note.file_id)
        video_buffer.seek(0)
        
        video_buffer.name = "video.mp4"
        transcription = await bmodels.asyncGroq.audio.transcriptions.create(
            file=video_buffer,
            model="whisper-large-v3",
            response_format="text"
        )
        
        text_result = transcription.strip()
        
        if not text_result or text_result.lower() == "none":
            await message_wait.edit_text(
                await strings.t("general.recognizeError", userId)
            )
        else:
            await message_wait.edit_text(f"<blockquote>{html.quote(text_result)}</blockquote>", parse_mode="HTML")
            
    except Exception as e:
        if message_wait:
            await message_wait.edit_text(await strings.t("general.recognizeError", userId))
        else:
            await message.reply(await strings.t("general.recognizeError", userId))
        await errorManager.reportError(message, e)

@router.message(F.voice)
async def voiceMessageCmd(message: Message, bot: Bot):
    from bot import bmodels
    userId = message.from_user.id
    chatId = message.chat.id
    message_wait = None
    try:
        if chatId != userId:
            chatData = dataManager.Chat(chatId); await chatData.load()
            if not chatData.data["speechToText"]: return
        
        user = dataManager.User(userId); await user.load()
        if user.data["speechToText"] == False: return
                
        message_wait = await message.reply(
            await strings.t("general.recognizeSpeech", userId)
        )

        voice_buffer = await bot.download(message.voice.file_id)
        voice_buffer.seek(0)

        voice_buffer.name = "voice.ogg"
        transcription = await bmodels.asyncGroq.audio.transcriptions.create(
            file=voice_buffer,
            model="whisper-large-v3",
            response_format="text"
        )
        
        text_result = transcription.strip()
        
        if not text_result or text_result.lower() == "none":
            await message_wait.edit_text(
                await strings.t("general.recognizeError", userId)
            )
        else:
            await message_wait.edit_text(f"<blockquote>{html.quote(text_result)}</blockquote>", parse_mode="HTML")
            
    except Exception as e:
        if message_wait:
            await message_wait.edit_text(await strings.t("general.recognizeError", userId))
        else:
            await message.reply(await strings.t("general.recognizeError", userId))
        await errorManager.reportError(message, e)

@router.chat_member(F.new_chat_member.status == "left")
async def farewellTrigger(event: ChatMemberUpdated):
    chatId = event.chat.id
    user = event.new_chat_member.user
    try:
        chat = dataManager.Chat(chatId); await chat.load()
        if chat.data["farewellText"] is None:
            return
        safe_name = html.quote(user.full_name or "")
        safe_title = html.quote(event.chat.title or "")
        try:
            text = chat.data["farewellText"].format(userName=safe_name, userLink=f"<a href='tg://user?id={user.id}'>{safe_name}</a>", time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'), chatTitle=safe_title)
        except Exception:
            text = chat.data["farewellText"]
        try: await event.bot.send_message(chat_id=chatId, text=text, message_thread_id=chat.data["farewellMessageThreadId"])
        except Exception: await event.bot.send_message(chat_id=chatId, text=text)
    except Exception as e:
        await errorManager.reportError(event, e)

@router.message(F.new_chat_members | F.community_chat_joined)
async def welcomeTrigger(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        antispam = dataManager.Antispam(); await antispam.load()
        chat = dataManager.Chat(chatId); await chat.load()
        
        members = message.new_chat_members or [message.from_user]

        for member in members:
            spam_reason = None
            if member.id not in chat.data["antispamIgnoreList"]:
                if chat.data.get("antispam", True) and str(member.id) in antispam.data and not antispam.data[str(member.id)].get("onlyIgnore", False):
                    spam_reason = antispam.data[str(member.id)]["reason"]
                elif chat.data.get("casAntispam", False) and not member.is_bot:
                    if await utils.checkCasBan(member.id):
                        spam_reason = "CAS (Combot Anti-Spam)"

            if spam_reason is not None:
                try:
                    await bot.restrict_chat_member(
                        chat_id=message.chat.id,
                        user_id=member.id,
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
                            can_change_info=False,
                            can_invite_users=False,
                            can_pin_messages=False,
                            can_manage_topics=False
                        ),
                        until_date=1000000000000000
                    )
                    text = await strings.t("antispam.spammerDetected", userId, isChat=True, reason=spam_reason, userName=await utils.getUserName(member.full_name, member.id, chatId)) + f"{await utils.mentionChatAdmins(chatId)}"

                    await bot.send_message(
                        chat_id=chatId,
                        text=text, 
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=await strings.t("antispam.addToIgnoreList", userId, isChat=True), callback_data=f"addToAntispamIgnoreList.{member.id}")]]),
                        message_thread_id=chat.data["welcomeMessageThreadId"]
                    )
                    continue
                except Exception:
                    await bot.send_message(chat_id=chatId, text=await strings.t("antispam.error", userId, isChat=True, userName=await utils.getUserName(member.full_name, member.id, chatId)) + f"{await utils.mentionChatAdmins(chatId)}", message_thread_id=chat.data["welcomeMessageThreadId"])
                    continue
            
            if member.is_bot: continue
            
            if chat.data["captcha"]:
                me = await bot.get_chat_member(chatId, bot.id)
                if me.status != "member":
                    if me.can_restrict_members:
                        try:
                            await bot.restrict_chat_member(
                                chat_id=message.chat.id,
                                user_id=member.id,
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
                                    can_change_info=False,
                                    can_invite_users=False,
                                    can_pin_messages=False,
                                    can_manage_topics=False
                                ),
                                until_date=1000000000000000
                            )
                        except Exception:
                            await utils.log(f"Failed to restrict newly joined member {member.id} in chat {chatId}")
                            continue
                        
                        captchaId = utils.generateId(8)
                        me = await bot.me()
                        caption = await strings.t("captcha.complete1", member.id, userName=html.quote(member.full_name or ""), link=f"https://t.me/{me.username}?start=captcha_{message.chat.id}_{captchaId}")
                        try:
                            msg = await bot.send_message(
                                chat_id=chatId,
                                text=caption,
                                message_thread_id=chat.data["captchaMessageThreadId"]
                            )
                        except Exception:
                            msg = await bot.send_message(
                                chat_id=chatId,
                                text=caption
                            )

                        captcha_info[captchaId] = f"{msg.chat.id}_{msg.message_id}"
                        captcha_tasks.setdefault(chatId, {})[member.id] = asyncio.create_task(utils.captchaTimeout(bot, chatId, member.id, msg.message_id))
            
            if chat.data["welcomeText"] is None: continue
            
            safe_name = html.quote(member.full_name or "")
            safe_title = html.quote(message.chat.title or "")
            try:
                text = chat.data["welcomeText"].format(userName=safe_name, userLink=f"<a href='tg://user?id={member.id}'>{safe_name}</a>", time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'), chatTitle=safe_title)
            except Exception:
                text = chat.data["welcomeText"]
            try: await bot.send_message(chat_id=chatId, text=text, message_thread_id=chat.data["welcomeMessageThreadId"])
            except Exception: await bot.send_message(chat_id=chatId, text=text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.CHECK_ANTISPAM))
async def checkSpamCmd(message: Message):
    userId = message.from_user.id
    try:
        antispamData = dataManager.Antispam(); await antispamData.load()
        for i in antispamData.data:
            if int(i) == userId:
                return await message.reply(await strings.t("antispam.youInAntispam", userId, reason=antispamData.data[i]["reason"], supportChat=config["supportChatUsername"]))
        await message.reply(await strings.t("antispam.youNotInAntispam", userId))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().in_(aliases.ADMIN_LIST))
async def adminsListCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("adminList", chatId): return
    try:
        chatData = dataManager.Chat(chatId); await chatData.load()
        userData = dataManager.User(userId); await userData.load()

        adminList = await bot.get_chat_administrators(chatId)
        
        adminsConfig = {
            "owner": None,
            "admins": []
        }
        
        for i in adminList:
            if i.status == "creator": adminsConfig["owner"] = await utils.getUserName(i.user.full_name, i.user.id, chatId)
            else: adminsConfig["admins"].append(i)
        
        adminsName = []
        for i in adminsConfig["admins"]:
            adminsName.append("•. " + await utils.getUserName(i.user.full_name, i.user.id, chatId) + "\n")
        
        text = await strings.t("lists.adminListText", userId, owner=adminsConfig["owner"], admins="".join(adminsName) if len(adminsName) != 0 else await strings.t("common.thereIsNot", userId))
        
        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

async def _sendRestList(message: Message, bot: Bot, commandName: str, listKey: str, cbPrefix: str, restType: str, textKey: str):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus(commandName, chatId): return
    try:
        chatData = dataManager.Chat(chatId); await chatData.load()
        items = []
        restList = utils.splitList(chatData.data[listKey], 7)
        for i in restList[0]:
            try:
                userData = await bot.get_chat_member(chat_id=chatId, user_id=i["userId"])
                name = await utils.getUserName(userData.user.full_name, i["userId"], onlyText=True)
            except Exception:
                name = "Unknown"
            items.append(f"<li><tg-button type=\"callback_data\" style=\"link\" data=\"viewRestUser.{userId}.{i['userId']}.1.{restType}\">{name}</tg-button></li>")
        
        pagesButtons = []
        pages = None
        if len(restList) != 1:
            pagesButtons.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{1} / {len(restList)}</tg-button>")
            pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='{cbPrefix}.{userId}.2'>{await strings.t('common.nextButton', userId)}</tg-button>")
            pages = "<tg-button-row>" + "".join(pagesButtons) + "</tg-button-row>"
            
        text = await strings.t(textKey, userId, 
            users=("<ul>" + "".join(items) + "</ul>") if items else await strings.t("lists.isEmpty", userId),
            infoButton=await strings.t("lists.restInfo", userId, infoId=userId),
        ) + ("" if pages is None else await strings.t("lists.restButtons", userId, buttons=pages))
        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.MUTE_LIST))
async def muteListCmd(message: Message, bot: Bot):
    await _sendRestList(message, bot, "muteList", "mutes", "mutelist", "mute", "lists.mute.text")

@router.message(F.text.lower().split()[0].in_(aliases.BAN_LIST))
async def banListCmd(message: Message, bot: Bot):
    await _sendRestList(message, bot, "banList", "bans", "banlist", "ban", "lists.ban.text")

@router.message(F.text.lower().in_(aliases.WARN_LIST))
async def warnListCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("warn", chatId): return
    try:
        user = dataManager.Participant(userId, chatId); await user.load()
        warns = []
        for i in user.data["warns"]:
            try:
                userData = await bot.get_chat_member(chat_id=chatId, user_id=i["adminId"])
                admin_full_name = userData.user.full_name
            except Exception:
                admin_full_name = "Unknown"
            warns.append(await strings.t("lists.warnItem", userId, 
                name=await utils.getUserName(admin_full_name, i['adminId'], chatId),
                time=time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(i['until'])) if i['until'] is not None else await strings.t("common.forever", userId),
                reason=i['reason']
            ))
        
        text = await strings.t("lists.warnText", userId, 
            warns="".join(warns) if warns else await strings.t("lists.isEmpty", userId)
        )
        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.BAN))
async def banCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("ban", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        bannedUserId = dataOfUser["id"]
        bannedUserFullName = dataOfUser["name"]
        bannedUserName = utils.findUserName(lines[0])

        if userId == bannedUserId:
            return await message.reply(await strings.t("rights.cantLimitYourself", userId))
        
        useIsAdmin, userStatus = await utils.userIsAdmin(bannedUserId, chatId)
        if useIsAdmin:
            if userStatus == "creator":
                return await message.reply(await strings.t(f"rights.userIsOwner{random.randint(1, 4)}", userId))
            elif userStatus == "administrator":
                return await message.reply(await strings.t("rights.userIsAlsoAdmin", userId))

        reason = lines[1] if len(lines) > 1 else await strings.t("moderation.reasonNotSpecified", userId)

        banTime = " ".join(lines[0].split()[1:-1]) if bannedUserName else " ".join(lines[0].split()[1:])
        if banTime not in ["", " "]:
            banTime = utils.timeToSeconds(banTime)
        else:
            banTime = None
        
        muted, reason2 = await utils.banUser(userId, bannedUserId, chatId, banTime, reason)
        if not muted:
            if reason2 == "rights": await message.reply(await strings.t("rights.botNeedRights", userId))
            elif reason2 == "admin": await message.reply(await strings.t("rights.userIsAdmin", userId))
            elif reason2 == "bot": await message.reply(await strings.t("rights.botCannotLimit", userId))
            return
        
        text = await strings.t("moderation.banText", userId, 
            name=bannedUserFullName,
            time=await strings.t("common.forever", userId) if not banTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(banTime - round(time.time())))),
            admin=await utils.getUserName(message.from_user.full_name, userId, chatId),
            reason=reason
        )
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=await strings.t("moderation.unbanButton", userId), callback_data=f"unban.{bannedUserId}")
            ]
        ])
        await message.reply(text, reply_markup=markup)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.UNBAN))
async def unbanCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("ban", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        bannedUserId = dataOfUser["id"]
        bannedUserFullName = dataOfUser["name"]

        if userId == bannedUserId:
            return await message.reply(await strings.t("moderation.unbanNoNeed", userId))
        
        unbanned, reason = await utils.unbanUser(bannedUserId, chatId, bot)
        if not unbanned:
            if reason == "rights": await message.reply(await strings.t("rights.botNeedRights", userId))
            return

        unbanText = await strings.t("moderation.unbanText", userId, name=bannedUserFullName)
        await message.reply(unbanText)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.MUTE))
async def muteCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("mute", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        chatData = dataManager.Chat(chatId); await chatData.load()
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        mutedUserId = dataOfUser["id"]
        mutedUserFullName = dataOfUser["name"]
        mutedUserName = utils.findUserName(lines[0])
    
        if userId == mutedUserId:
            return await message.reply(await strings.t("rights.cantLimitYourself", userId))
        
        useIsAdmin, userStatus = await utils.userIsAdmin(mutedUserId, chatId)
        if useIsAdmin:
            if userStatus == "creator":
                return await message.reply(await strings.t(f"rights.userIsOwner{random.randint(1, 4)}", userId))
            elif userStatus == "administrator":
                return await message.reply(await strings.t("rights.userIsAlsoAdmin", userId))

        
        muteTime = " ".join(lines[0].split()[1:-1]) if mutedUserName else " ".join(lines[0].split()[1:])
        if muteTime not in ["", " "]:
            muteTime = utils.timeToSeconds(muteTime)
        else:
            muteTime = None
        reason = lines[1] if len(lines) > 1 else await strings.t("moderation.reasonNotSpecified", userId)
        
        muted, reason2 = await utils.muteUser(userId, mutedUserId, chatId, muteTime, reason)
        if not muted:
            if reason2 == "rights": await message.reply(await strings.t("rights.botNeedRights", userId))
            elif reason2 == "admin": await message.reply(await strings.t("rights.userIsAdmin", userId))
            elif reason2 == "bot": await message.reply(await strings.t("rights.botCannotLimit", userId))
            return

        text = await strings.t("moderation.muteText", userId, 
            name=mutedUserFullName,
            time=await strings.t("common.forever", userId) if not muteTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(muteTime - round(time.time())))),
            admin=await utils.getUserName(message.from_user.full_name, userId, chatId),
            reason=reason
        )
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=await strings.t("moderation.unmuteButton", userId), callback_data=f"unmute.{mutedUserId}")
            ]
        ])
        await message.reply(text, reply_markup=markup)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.UNMUTE))
async def unmuteCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("mute", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        chatData = dataManager.Chat(chatId); await chatData.load()
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        mutedUserId = dataOfUser["id"]
        mutedUserFullName = dataOfUser["name"]

        if userId == mutedUserId:
            return await message.reply(await strings.t("moderation.unbanNoNeed", userId))

        unmuted, reason = await utils.unmuteUser(mutedUserId, chatId, bot)
        if not unmuted:
            if reason == "rights": await message.reply(await strings.t("rights.botNeedRights", userId))
            return
            
        unbanText = await strings.t("moderation.unmuteText", userId, name=mutedUserFullName)
        await message.reply(unbanText)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.KICK))
async def kickCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("kick", chatId): return
    try:
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        kickUserId = dataOfUser["id"]
        kickUserFullName = dataOfUser["name"]
        
        if not await utils.checkRights("can_restrict_members", userId, chatId): 
            if userId != kickUserId: return
        lines = utils.getLines(message.text)

        useIsAdmin, userStatus = await utils.userIsAdmin(kickUserId, chatId)
        if useIsAdmin:
            if userStatus == "creator":
                return await message.reply(await strings.t(f"rights.userIsOwner{random.randint(1, 4)}", userId))
            elif userStatus == "administrator":
                return await message.reply(await strings.t("rights.userIsAlsoAdmin", userId))

        try: 
            await bot.ban_chat_member(
                chat_id=chatId,
                user_id=kickUserId
            )
            await bot.unban_chat_member(
                chat_id=chatId,
                user_id=kickUserId,
                only_if_banned=True
            )

        except Exception as e:
            if str(e) == "Telegram server says - Bad Request: not enough rights":
                await message.reply(await strings.t("rights.botNeedRights", userId))
            elif str(e) == "Telegram server says - Bad Request: user is an administrator of the chat":
                await message.reply(await strings.t("rights.userIsAdmin", userId))
            elif str(e) == "Telegram server says - Bad Request: can't restrict self":
                await message.reply(await strings.t("rights.botCannotLimit", userId))
            return
                
        await message.reply(await strings.t("moderation.kickText", userId, name=kickUserFullName) if userId != kickUserId else await strings.t("moderation.youreKickedYourself", userId))
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.WARN))
async def warnCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("warn", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        chatData = dataManager.Chat(chatId); await chatData.load()
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        warnedUserId = dataOfUser["id"]
        warnedUserFullName = dataOfUser["name"]
        warnedUserName = utils.findUserName(lines[0])
        if userId == warnedUserId:
            return await message.reply(await strings.t("rights.cantLimitYourself", userId))
        
        useIsAdmin, userStatus = await utils.userIsAdmin(warnedUserId, chatId)
        if useIsAdmin:
            if userStatus == "creator":
                return await message.reply(await strings.t(f"rights.userIsOwner{random.randint(1, 4)}", userId))
            elif userStatus == "administrator":
                return await message.reply(await strings.t("rights.userIsAlsoAdmin", userId))

        reason = lines[1] if len(lines) > 1 else await strings.t("moderation.reasonNotSpecified", userId)

        warnTime = " ".join(lines[0].split()[1:-1]) if warnedUserName else " ".join(lines[0].split()[1:])
        if warnTime not in ["", " "]:
            warnTime = utils.timeToSeconds(warnTime)
        else:
            warnTime = None
        
        user = dataManager.Participant(warnedUserId, chatId); await user.load()
        warn = copy.deepcopy(RESTRICT_CONFIG)
        warn["adminId"] = userId
        warn["until"] = warnTime
        warn["reason"] = reason
        user.data["warns"].append(warn)
        banned = False
        warnsCount = len(user.data["warns"])
        if len(user.data["warns"]) >= chatData.data["warnLimit"]:
            user.data["warns"] = []
            await user.save()
            banned = True
            try:
                await bot.ban_chat_member(
                    chat_id=message.chat.id,
                    user_id=warnedUserId,
                    until_date=1000000000000000
                )
            except Exception as e:
                if str(e) == "Telegram server says - Bad Request: not enough rights":
                    await message.reply(await strings.t("rights.botNeedRights", userId))
                elif str(e) == "Telegram server says - Bad Request: user is an administrator of the chat":
                    await message.reply(await strings.t("rights.userIsAdmin", userId))
                elif str(e) == "Telegram server says - Bad Request: can't restrict self":
                    await message.reply(await strings.t("rights.botCannotLimit", userId))
                return

        await user.save()

        text = await strings.t("moderation.warnText", userId, 
            name=warnedUserFullName,
            time=await strings.t("common.forever", userId) if not warnTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(warnTime - round(time.time())))),
            warns=warnsCount,
            warnLimit=chatData.data["warnLimit"],
            admin=await utils.getUserName(message.from_user.full_name, userId, chatId),
            reason=reason
        ) if not banned else await strings.t("moderation.warnLimitText", userId, 
            name=warnedUserFullName,
            warns=warnsCount,
            warnLimit=chatData.data["warnLimit"]
        )

        await message.reply(text)
    except Exception as e:
        await errorManager.reportError(message, e)

@router.message(F.text.lower().split()[0].in_(aliases.UNWARN))
async def unwarnCmd(message: Message, bot: Bot):
    userId = message.from_user.id
    chatId = message.chat.id
    if not await utils.getCommandStatus("warn", chatId): return
    try:
        if not await utils.checkRights("can_restrict_members", userId, chatId): return
        chatData = dataManager.Chat(chatId); await chatData.load()
        lines = utils.getLines(message.text)
        dataOfUser = await utils.getUserDataFromMessage(message)
        if dataOfUser == None: return await message.reply(await strings.t("common.replyToMessage", userId))
        warnedUserId = dataOfUser["id"]
        warnedUserFullName = dataOfUser["name"]

        if userId == warnedUserId:
            return await message.reply(await strings.t("moderation.unwarnYourself", userId))
        
        user = dataManager.Participant(warnedUserId, chatId); await user.load()
        warnType = ""
        warnsCount = None
        warnNum = None

        if len(user.data["warns"]) == 0:
            return await message.reply(await strings.t("moderation.unwarnNoWarns", userId))

        if len(lines[0].split()) > 1 and lines[0].split()[1].startswith("№"):
            warnNum = int(lines[0].split()[1].replace("№", ""))
            try:
                warnType = "num"
                user.data["warns"].remove(user.data["warns"][warnNum - 1])
            except Exception:
                return
        elif len(lines[0].split()) > 1 and lines[0].split()[1].startswith("#"):
            warnsCount = int(lines[0].split()[1].replace("#", ""))
            try:
                warnType = "count"
                del user.data["warns"][:warnsCount]
            except Exception as e:
                return
        else:
            try:
                warnType = "first"
                user.data["warns"].remove(user.data["warns"][0])
            except Exception:
                return
        await user.save()

        await message.reply(await strings.t("moderation.unwarn1Text", userId, warns=len(user.data["warns"]) + 1) if warnType == "first" else await strings.t("moderation.unwarnCountText", userId, count=warnsCount) if warnType == "count" else await strings.t("moderation.unwarnNumText", userId, num=warnNum))
    except Exception as e:
        await errorManager.reportError(message, e)

async def _applyAutoModeration(message: Message, bot: Bot, chat, action: str, duration: int, reason_text: str):
    userId = message.from_user.id
    chatId = message.chat.id
    me = await bot.me()
    if action == "mute":
        muteTime = duration + round(time.time()) if duration else None
        ok, err = await utils.muteUser(me.id, userId, chatId, muteTime, reason_text)
        if ok:
            text = await strings.t(
                "moderation.muteText",
                userId,
                name=await utils.getUserName(message.from_user.full_name, userId, chatId),
                time=await strings.t("common.forever", userId) if not muteTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(duration))),
                admin=await utils.getUserName(me.full_name, me.id, chatId),
                reason=reason_text,
            )
            markup = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=await strings.t("moderation.unmuteButton", userId), callback_data=f"unmute.{userId}")
            ]])
            await message.reply(text, reply_markup=markup)
        try:
            await bot.delete_message(chatId, message.message_id)
        except Exception:
            pass
    elif action == "ban":
        banTime = duration + round(time.time()) if duration else None
        ok, err = await utils.banUser(me.id, userId, chatId, banTime, reason_text)
        if ok:
            text = await strings.t(
                "moderation.banText",
                userId,
                name=await utils.getUserName(message.from_user.full_name, userId, chatId),
                time=await strings.t("common.forever", userId) if not banTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(duration))),
                admin=await utils.getUserName(me.full_name, me.id, chatId),
                reason=reason_text,
            )
            markup = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=await strings.t("moderation.unbanButton", userId), callback_data=f"unban.{userId}")
            ]])
            await message.reply(text, reply_markup=markup)
        try:
            await bot.delete_message(chatId, message.message_id)
        except Exception:
            pass
    elif action == "warn":
        warnTime = duration + round(time.time()) if duration else None
        part = dataManager.Participant(userId, chatId); await part.load()
        warn = copy.deepcopy(RESTRICT_CONFIG)
        warn["adminId"] = me.id
        warn["until"] = warnTime
        warn["reason"] = reason_text
        part.data["warns"].append(warn)
        banned = False
        warnsCount = len(part.data["warns"])
        if warnsCount >= chat.data["warnLimit"]:
            part.data["warns"] = []
            await part.save()
            banned = True
            await utils.banUser(me.id, userId, chatId, None, reason_text)
        else:
            await part.save()
        text = await strings.t(
            "moderation.warnText",
            userId,
            name=await utils.getUserName(message.from_user.full_name, userId, chatId),
            time=await strings.t("common.forever", userId) if not warnTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(duration))),
            warns=warnsCount,
            warnLimit=chat.data["warnLimit"],
            admin=await utils.getUserName(me.full_name, me.id, chatId),
            reason=reason_text,
        ) if not banned else await strings.t(
            "moderation.warnLimitText",
            userId,
            name=await utils.getUserName(message.from_user.full_name, userId, chatId),
            warns=warnsCount,
            warnLimit=chat.data["warnLimit"],
        )
        await message.reply(text)
        try:
            await bot.delete_message(chatId, message.message_id)
        except Exception:
            pass
    elif action == "deleteMsg":
        try:
            await bot.delete_message(chatId, message.message_id)
        except Exception:
            pass


async def _tryHandleNoteOrRpCommand(message: Message, bot: Bot, chat) -> bool:
    raw = (message.text or "").strip()
    if not raw:
        return False
    userId = message.from_user.id
    chatId = message.chat.id

    # 1. Quick notes (#заметка or !заметка)
    if (raw.startswith("#") or raw.startswith("!")) and len(raw.split()) == 1:
        note_key = raw[1:].strip().lower()
        notes = chat.data.get("notes") or {}
        if note_key in notes:
            await message.reply(notes[note_key])
            return True

    # 2. RP commands (custom + built-in)
    if not await utils.getCommandStatus("rp", chatId):
        return False

    first_line = utils.getLines(raw)[0] if utils.getLines(raw) else raw
    lower_line = first_line.lower()

    all_rp = dict(aliases.BUILTIN_RP_COMMANDS)
    for k, v in (chat.data.get("rpCommands") or {}).items():
        if isinstance(v, dict):
            all_rp[str(k).lower()] = {"emoji": v.get("emoji", "🎭"), "action": v.get("action", "")}
        else:
            all_rp[str(k).lower()] = {"emoji": "🎭", "action": str(v)}

    matched_cmd = None
    for cmd_name in sorted(all_rp.keys(), key=len, reverse=True):
        if lower_line == cmd_name or lower_line.startswith(cmd_name + " "):
            matched_cmd = cmd_name
            break

    if not matched_cmd:
        return False

    rp_info = all_rp[matched_cmd]
    remainder = first_line[len(matched_cmd):].strip()

    target_id = None
    target_name = None

    if utils._isRealReply(message) and message.reply_to_message and message.reply_to_message.from_user:
        rep_u = message.reply_to_message.from_user
        target_id = rep_u.id
        target_name = await utils.getUserName(rep_u.full_name, rep_u.id, chatId)
    else:
        for ent in (message.entities or []):
            if ent.type == "text_mention" and ent.user:
                target_id = ent.user.id
                target_name = await utils.getUserName(ent.user.full_name, ent.user.id, chatId)
                span = ent.extract_from(message.text or "")
                if span:
                    remainder = remainder.replace(span, "", 1).strip()
                break
            elif ent.type == "mention":
                mention_str = ent.extract_from(message.text or "")
                if mention_str:
                    u = await hydroUtils.getUser(mention_str.lstrip("@"))
                    if u:
                        target_id = u.id
                        full_n = getattr(u, "full_name", None) or hydroUtils.generateFullname(u)
                        target_name = await utils.getUserName(full_n, u.id, chatId)
                        remainder = remainder.replace(mention_str, "", 1).strip()
                        break

    if target_id is None or target_name is None:
        return False

    target_user = dataManager.User(target_id); await target_user.load()
    if not target_user.data.get("rp", True):
        await message.reply(await strings.t("rp.targetDisabled", userId, name=target_name))
        return True

    sender_name = await utils.getUserName(message.from_user.full_name, userId, chatId)
    lines = utils.getLines(raw)
    comment = lines[1].strip() if len(lines) > 1 and lines[1].strip() else (remainder if remainder and not remainder.startswith("@") else "")

    emoji = rp_info.get("emoji", "🎭")
    action_text = rp_info.get("action", "")
    comment_block = f"\n<blockquote>💬 «{html.quote(comment)}»</blockquote>" if comment else ""
    await message.reply(
        f"{emoji} | {sender_name} {action_text} {target_name}{comment_block}"
    )
    return True


@router.message()
async def otherMessageActions(message: Message, bot: Bot):
    if not message.from_user:
        return
    userId = message.from_user.id
    chatId = message.chat.id
    try:
        chat = dataManager.Chat(chatId); await chat.load()
        raw_plain = message.text or message.caption or ""
        if raw_plain and chatId != userId and chat.data.get("bannedWordsEnabled") and chat.data.get("bannedWords"):
            found_words = utils.findWordsInText(raw_plain, chat.data["bannedWords"])
            if found_words:
                is_admin = await utils.userIsAdmin(userId, chatId) != (False, None)
                if is_admin:
                    try:
                        await bot.delete_message(chatId, message.message_id)
                    except Exception:
                        pass
                    return
                act_cfg = chat.data.get("bannedWordsAction") or ["deleteMsg", 1800]
                reason_str = await strings.t("wordFilter.reason", userId)
                await _applyAutoModeration(message, bot, chat, act_cfg[0], act_cfg[1], reason_str)
                return

        if await _tryHandleNoteOrRpCommand(message, bot, chat):
            return

        text = message.get_html_text()
        if text is None: return
        text = text.replace("\"", " ")
        pattern = re.compile(
            r"^\s*<blockquote>\s*"
            r"<a\s+href\s*=\s*[\"']?tg://user\?id=\d+[\"']?\s*>\s*"
            r"<b>.*?</b>\s*"
            r"</a>\s*"
            r".*?"
            r"</blockquote>",
            re.DOTALL | re.IGNORECASE,
        )
        text2 = re.sub(r"\s*\r?\n\s*", "", text).strip()
        if pattern.match(text2):
            chat = dataManager.Chat(chatId); await chat.load()
            if chat.data.get("ayugramDeleteDeletedReplies", True):
                try:
                    await message.delete()
                except Exception: pass
        for i in text.split():
            if i.startswith("@") or i.startswith("t.me/") or i.startswith("https://t.me/") or i.startswith("http://t.me/"):
                chat = dataManager.Chat(chatId); await chat.load()
                botLinkDetectorActivated = chat.data["botLinkDetector"]
                botLinkDetectorAction = chat.data["botLinkDetectorAction"]
                if not botLinkDetectorActivated: break
                if await utils.userIsAdmin(userId, chatId) != (False, None):
                    break
                username = i.replace("@", "").replace("t.me/", "").replace("https://", "").replace("http://", "").split("/")[0].split("?")[0]
                try:
                    user = await hydroUtils.getUser(username)
                    if user and user.is_bot:
                        if botLinkDetectorAction[0] == "mute":
                            muteTime = botLinkDetectorAction[1] + round(time.time())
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
                                        can_change_info=False,
                                        can_invite_users=False,
                                        can_pin_messages=False,
                                        can_manage_topics=False
                                    ),
                                    until_date=muteTime if muteTime else 1000000000000000
                                )
                            except Exception as e:
                                if "not enough rights" in str(e):
                                    await message.reply(await strings.t("rights.botNeedRights", userId))
                                elif "user is an administrator of the chat" in str(e):
                                    await message.reply(await strings.t("rights.userIsAdmin", userId))
                                elif "can't restrict self" in str(e):
                                    await message.reply(await strings.t("rights.botCannotLimit", userId))
                                else: print(str(e))
                                return 

                            updated = False
                            for mute_item in chat.data["mutes"]:
                                if mute_item["userId"] == userId:
                                    mute_item["until"] = muteTime
                                    mute_item["reason"] = await strings.t("moderation.linkToBotFound", userId)
                                    updated = True
                                    break

                            if not updated:
                                mutesData = copy.deepcopy(RESTRICT_CONFIG)
                                mutesData["userId"] = userId
                                mutesData["until"] = muteTime
                                mutesData["reason"] = await strings.t("moderation.linkToBotFound", userId)
                                chat.data["mutes"].append(mutesData)
                            
                            await chat.save()
                            me = await bot.me()
                            text = await strings.t("moderation.muteText", userId, 
                                name=html.quote(message.from_user.full_name or ""),
                                time=await strings.t("common.forever", userId) if not muteTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(muteTime - round(time.time())))),
                                admin=await utils.getUserName(me.full_name, me.id, chatId),
                                reason=await strings.t("moderation.linkToBotFound", userId)
                            )
                            markup = InlineKeyboardMarkup(inline_keyboard=[
                                [
                                    InlineKeyboardButton(text=await strings.t("moderation.unmuteButton", userId), callback_data=f"unmute.{userId}")
                                ]
                            ])
                            await message.reply(text, reply_markup=markup)
                            try:
                                await bot.delete_message(chatId, message.message_id)
                            except Exception: return

                        elif botLinkDetectorAction[0] == "ban":
                            banTime = botLinkDetectorAction[1] + round(time.time())
                            try:
                                await bot.ban_chat_member(
                                    chat_id=message.chat.id,
                                    user_id=userId,
                                    until_date=banTime if banTime else 1000000000000000
                                )
                            except Exception as e:
                                if "not enough rights" in str(e):
                                    await message.reply(await strings.t("rights.botNeedRights", userId))
                                elif "user is an administrator of the chat" in str(e):
                                    await message.reply(await strings.t("rights.userIsAdmin", userId))
                                elif "can't restrict self" in str(e):
                                    await message.reply(await strings.t("rights.botCannotLimit", userId))
                                else: print(str(e))
                                return 

                            updated = False
                            for ban_item in chat.data["bans"]:
                                if ban_item["userId"] == userId:
                                    ban_item["until"] = banTime
                                    ban_item["reason"] = await strings.t("moderation.linkToBotFound", userId)
                                    updated = True
                                    break

                            if not updated:
                                bansData = copy.deepcopy(RESTRICT_CONFIG)
                                bansData["userId"] = userId
                                bansData["until"] = banTime
                                bansData["reason"] = await strings.t("moderation.linkToBotFound", userId)
                                chat.data["bans"].append(bansData)
                            
                            await chat.save()
                            me = await bot.me()
                            text = await strings.t("moderation.banText", userId, 
                                name=html.quote(message.from_user.full_name or ""),
                                time=await strings.t("common.forever", userId) if not banTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(banTime - round(time.time())))),
                                admin=await utils.getUserName(me.full_name, me.id, chatId),
                                reason=await strings.t("moderation.linkToBotFound", userId)
                            )
                            markup = InlineKeyboardMarkup(inline_keyboard=[
                                [
                                    InlineKeyboardButton(text=await strings.t("moderation.unbanButton", userId), callback_data=f"unban.{userId}")
                                ]
                            ])
                            await message.reply(text, reply_markup=markup)
                            try:
                                await bot.delete_message(chatId, message.message_id)
                            except Exception: return
                        
                        elif botLinkDetectorAction[0] == "warn":
                            warnTime = botLinkDetectorAction[1] + round(time.time())
                            user = dataManager.Participant(userId, chatId); await user.load()
                            warn = copy.deepcopy(RESTRICT_CONFIG)
                            warn["adminId"] = userId
                            warn["until"] = warnTime
                            warn["reason"] = await strings.t("moderation.linkToBotFound", userId)
                            user.data["warns"].append(warn)
                            banned = False
                            warnsCount = len(user.data["warns"])
                            if len(user.data["warns"]) >= chat.data["warnLimit"]:
                                user.data["warns"] = []
                                await user.save()
                                banned = True
                                try:
                                    await bot.ban_chat_member(
                                        chat_id=message.chat.id,
                                        user_id=userId,
                                        until_date=1000000000000000
                                    )
                                except Exception as e:
                                    if "not enough rights" in str(e):
                                        await message.reply(await strings.t("rights.botNeedRights", userId))
                                    elif "user is an administrator of the chat" in str(e):
                                        await message.reply(await strings.t("rights.userIsAdmin", userId))
                                    elif "can't restrict self" in str(e):
                                        await message.reply(await strings.t("rights.botCannotLimit", userId))
                                    return

                            await user.save()

                            me = await bot.me()

                            text = await strings.t("moderation.warnText", userId, 
                                name=await utils.getUserName(message.from_user.full_name, userId, chatId),
                                time=await strings.t("common.forever", userId) if not warnTime else await strings.t("common.for", userId, time=str(utils.secondsToTime(warnTime - round(time.time())))),
                                warns=warnsCount,
                                warnLimit=chat.data["warnLimit"],
                                admin=await utils.getUserName(me.full_name, me.id, chatId),
                                reason=await strings.t("moderation.linkToBotFound", userId)
                            ) if not banned else await strings.t("moderation.warnLimitText", userId, 
                                name=await utils.getUserName(message.from_user.full_name, userId, chatId),
                                warns=warnsCount,
                                warnLimit=chat.data["warnLimit"]
                            )

                            await message.reply(text)
                            try:
                                await bot.delete_message(chatId, message.message_id)
                            except Exception: return
                        
                        elif botLinkDetectorAction[0] == "deleteMsg":
                            try:
                                await bot.delete_message(chatId, message.message_id)
                            except Exception: return
                        break
                except Exception: 
                    break
    except Exception as e:
        await errorManager.reportError(message, e)
