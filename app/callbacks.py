import utils.data as dataManager
import utils.StringsManager as stringsManager
import utils.ErrorManager as errorManager
import utils.buttons as Buttons
import utils.HydrogramUtils as hydroUtils
import utils as utils
import utils.NowPlaying as nowPlaying
from app.admins import handleAdminDataCallback
import time
import re
import spotipy
import asyncio

from aiogram import F, Router, html, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions, InputMediaPhoto, BufferedInputFile
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from app.cache import usersCachedData, chatCachedData, config

class Reg(StatesGroup):
    welcome = State()
    warnLimit = State()
    farewell = State()
    npAccount = State()
    yandexToken = State()
    antispamReason = State()
    bldtimeChanger = State()
    steamAccountId = State()
    steamApiKey = State()
    welcomeTopicId = State()
    farewellTopicId = State()
    captchaTopicId = State()
    systemMessagesTopicId = State()
    addRpCmd = State()
    editRpCmd = State()
    addBadWord = State()
    wordFilterTime = State()
    addNote = State()
    editNote = State()

router = Router()

strings = stringsManager.Localizer()

async def rememberMessageToEdit(callback: CallbackQuery, state: FSMContext, **extra):
    await state.update_data(
        messageToEditId=callback.message.message_id,
        messageToEditChatId=callback.message.chat.id,
        **extra
    )

async def editRememberedMessage(bot: Bot, state: FSMContext, text: str, reply_markup=None):
    data = await state.get_data()
    chatId = data.get("messageToEditChatId")
    messageId = data.get("messageToEditId")
    if chatId is None or messageId is None:
        return
    try:
        return await bot.edit_message_text(text, chat_id=chatId, message_id=messageId, reply_markup=reply_markup)
    except Exception as e:
        return

async def renderWarnLimitSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    return await strings.t(
        "settings.chatSettings.warnLimitScreen.text",
        userId,
        warnLimit=chat.data["warnLimit"],
        max=config["limits"]["warns"][1],
        min=config["limits"]["warns"][0],
        buttons=await Buttons.getWarnLimitSettingsKb(userId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
    )

async def renderSteamSettings(userId: int, notice: str = "") -> str:
    user = dataManager.User(userId); await user.load()
    apiKeyStatus = await strings.t("settings.steam.status.apiSet", userId) if user.data["steamApiKey"] else (
        await strings.t("settings.steam.status.noAPi", userId, freeRequests=config["steamFreeAttempts"])
    )
    accountStatus = (
        await strings.t("settings.steam.status.accIdSet", userId, accountId=user.data["steamAccountId"])
        if user.data["steamAccountId"] else await strings.t("settings.steam.status.noAccId", userId)
    )
    return await strings.t(
        "settings.steam.text",
        userId,
        apiKeyStatus=apiKeyStatus,
        accountStatus=accountStatus,
        buttons=await Buttons.getSteamSettings(userId),
        backButton=await Buttons.getBackButton(userId, f"privateSettings.{userId}.1")
    )


async def renderMusicSettings(userId: int) -> str:
    user = dataManager.User(userId); await user.load()
    provider_code = user.data.get("musicProvider", "lastfm")
    provider_map = {
        "spotify": "🎶 Spotify",
        "lastfm": "🙏 Last.FM",
        "yandex": "🎧 Yandex Music",
    }
    provider_label = provider_map.get(provider_code, "🙏 Last.FM")
    has_sp = bool(user.data.get("spotifyAccessToken"))
    has_lf = bool(user.data.get("nowPlayingName"))
    has_ym = bool(user.data.get("yandexAccessToken"))
    sp_status = (
        await strings.t("nowPlaying.accountLinked", userId, accountName="Spotify")
        if has_sp
        else await strings.t("nowPlaying.accountNotLinked", userId)
    )
    lf_status = (
        await strings.t("nowPlaying.accountLinked", userId, accountName=html.quote(str(user.data["nowPlayingName"])))
        if has_lf
        else await strings.t("nowPlaying.accountNotLinked", userId)
    )
    ym_status = (
        await strings.t("nowPlaying.accountLinked", userId, accountName="Yandex Music")
        if has_ym
        else await strings.t("nowPlaying.accountNotLinked", userId)
    )
    return await strings.t(
        "settings.musicSettings.text",
        userId,
        provider=provider_label,
        spotifyStatus=sp_status,
        lastfmStatus=lf_status,
        yandexStatus=ym_status,
        buttons=await Buttons.getNowPlayingSettingsKb(userId),
        backButton=await Buttons.getBackButton(userId, f"privateSettings.{userId}.1"),
    )


async def editCallbackOrInline(callback: CallbackQuery, bot: Bot, text: str, reply_markup=None):
    if callback.message:
        return await callback.message.edit_text(text, reply_markup=reply_markup)
    elif callback.inline_message_id:
        return await bot.edit_message_text(text=text, inline_message_id=callback.inline_message_id, reply_markup=reply_markup)

async def renderBotLinksDetectorSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    return await strings.t(
        "settings.chatSettings.botLinkDetectorScreen.text",
        userId,
        botLinksDetectorStatus=await strings.t("common.turnOnStatus", userId) if chat.data["botLinkDetector"] else await strings.t("common.turnOffStatus", userId),
        botLinksDetectorAction=await strings.t(f"moderation.bldActions.{chat.data['botLinkDetectorAction'][0]}", userId),
        botLinksDetectorTime=utils.secondsToTime(chat.data["botLinkDetectorAction"][1], usersCachedData.get(userId, {}).get("lang", "ru")),
        buttons=await Buttons.getBotLinksDetectorKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2")
    )

async def renderCaptchaSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    topicInfo = "" if chat.data["captchaMessageThreadId"] is None or not chat.data["captcha"] else await strings.t(
        "settings.topicIdValue", userId, topicId=chat.data["captchaMessageThreadId"]
    )
    return await strings.t(
        "settings.chatSettings.captchaScreen.text",
        userId,
        topicInfo=topicInfo,
        buttons=await Buttons.captchaSettingsKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2")
    )

async def renderWelcomeSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    topicInfo = "" if chat.data["welcomeMessageThreadId"] is None or chat.data["welcomeText"] is None else await strings.t(
        "settings.topicIdValue", userId, topicId=chat.data["welcomeMessageThreadId"]
    )
    return await strings.t(
        "settings.chatSettings.welcomeScreen.text",
        userId,
        topicInfo=topicInfo,
        buttons=await Buttons.newWelcomeButtons(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
    )

async def renderFarewellSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    topicInfo = "" if chat.data["farewellMessageThreadId"] is None or chat.data["farewellText"] is None else await strings.t(
        "settings.topicIdValue", userId, topicId=chat.data["farewellMessageThreadId"]
    )
    return await strings.t(
        "settings.chatSettings.farewellScreen.text",
        userId,
        topicInfo=topicInfo,
        buttons=await Buttons.newFarewellButtons(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
    )

async def renderSystemMessagesSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    topicInfo = "" if chat.data["systemMessagesThreadId"] is None or not chat.data["systemMessages"] else await strings.t(
        "settings.topicIdValue", userId, topicId=chat.data["systemMessagesThreadId"]
    )
    return await strings.t(
        "settings.chatSettings.systemMessagesScreen.text",
        userId,
        topicInfo=topicInfo,
        buttons=await Buttons.systemMessagesSettingsKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2")
    )

async def renderAyugramSettings(userId: int, chatId: int) -> str:
    return await strings.t(
        "settings.chatSettings.ayugram.screen.text",
        userId,
        buttons=await Buttons.ayugramSettingsKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.3")
    )


async def renderAntispamSettings(userId: int, chatId: int) -> str:
    return await strings.t(
        "settings.chatSettings.antispamScreen.text",
        userId,
        buttons=await Buttons.antispamSettingsKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.3"),
    )


def parseRpCommandSpec(raw_text: str):
    """Parse strictly `<cmd> | <emoji> | <action>`."""
    text = (raw_text or "").strip()
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        return None
    cmd_name = parts[0].lower().strip()
    emoji = parts[1].strip()
    action_text = "|".join(parts[2:]).strip()
    if not cmd_name or not emoji or not action_text:
        return None
    return cmd_name, emoji, action_text


async def renderRpCommandsSettings(userId: int, chatId: int, page: int = 1) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    count = len(chat.data.get("rpCommands") or {})
    return await strings.t(
        "settings.chatSettings.rpCommands.screen.text",
        userId,
        count=count,
        buttons=await Buttons.getRpCommandsSettingsKb(userId, chatId, page),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2"),
    )


async def renderRpCommandDetail(userId: int, chatId: int, idx: int, page: int = 1) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    rp_items = list((chat.data.get("rpCommands") or {}).items())
    if idx < 0 or idx >= len(rp_items):
        return await renderRpCommandsSettings(userId, chatId, page)
    cmd_name, cmd_data = rp_items[idx]
    emoji = cmd_data.get("emoji", "🎭") if isinstance(cmd_data, dict) else "🎭"
    action = cmd_data.get("action", "") if isinstance(cmd_data, dict) else str(cmd_data)
    return await strings.t(
        "settings.chatSettings.rpCommands.detail.text",
        userId,
        command=html.quote(str(cmd_name)),
        emoji=html.quote(str(emoji)),
        action=html.quote(str(action)),
        buttons=await Buttons.getRpCommandDetailKb(userId, idx, page),
        backButton=await Buttons.getBackButton(userId, f"rpCommandsSettings.{userId}.{page}"),
    )


async def renderWordFilterSettings(userId: int, chatId: int) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    action_cfg = chat.data.get("bannedWordsAction") or ["deleteMsg", 1800]
    words_count = len(chat.data.get("bannedWords") or [])
    return await strings.t(
        "settings.chatSettings.wordFilter.screen.text",
        userId,
        status=await strings.t("common.turnOnStatus", userId) if chat.data.get("bannedWordsEnabled") else await strings.t("common.turnOffStatus", userId),
        action=await strings.t(f"moderation.bldActions.{action_cfg[0]}", userId),
        duration=utils.secondsToTime(action_cfg[1], usersCachedData.get(userId, {}).get("lang", "ru")),
        count=words_count,
        buttons=await Buttons.getWordFilterKb(userId, chatId),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2"),
    )


async def renderWordFilterList(userId: int, chatId: int, page: int = 1) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    words = chat.data.get("bannedWords") or []
    return await strings.t(
        "settings.chatSettings.wordFilter.list.text",
        userId,
        count=len(words),
        buttons=await Buttons.getWordFilterListKb(userId, chatId, page) or await strings.t("lists.isEmpty", userId),
        backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}"),
    )


async def renderNotesSettings(userId: int, chatId: int, page: int = 1) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    count = len(chat.data.get("notes") or {})
    return await strings.t(
        "settings.chatSettings.notes.screen.text",
        userId,
        count=count,
        buttons=await Buttons.getNotesSettingsKb(userId, chatId, page),
        backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.2"),
    )


async def renderNoteDetail(userId: int, chatId: int, idx: int, page: int = 1) -> str:
    chat = dataManager.Chat(chatId); await chat.load()
    note_items = list((chat.data.get("notes") or {}).items())
    if idx < 0 or idx >= len(note_items):
        return await renderNotesSettings(userId, chatId, page)
    note_name, note_text = note_items[idx]
    return await strings.t(
        "settings.chatSettings.notes.detail.text",
        userId,
        name=html.quote(str(note_name)),
        content=str(note_text),
        buttons=await Buttons.getNoteDetailKb(userId, idx, page),
        backButton=await Buttons.getBackButton(userId, f"notesSettings.{userId}.{page}"),
    )

@router.message(Reg.systemMessagesTopicId)
async def regSystemMessagesTopicID(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()
    try:
        newTopicId = int(str(message.text).strip())
    except (ValueError, TypeError):
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setSystemMessagesTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    deleteMessage = None
    try:
        deleteMessage = await bot.send_message(chat_id=chatId, message_thread_id=newTopicId, text=".")
    except Exception:
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setSystemMessagesTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    chat.data["systemMessagesThreadId"] = newTopicId
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await strings.t("settings.newTopicIdValid", userId, topicId=chat.data["systemMessagesThreadId"])
        + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"systemMessagesSettings.{userId}")
    )
    try: 
        await message.delete()
        await deleteMessage.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.captchaTopicId)
async def regCaptchaTopicID(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()
    try:
        newTopicId = int(str(message.text).strip())
    except (ValueError, TypeError):
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setCaptchaTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    deleteMessage = None
    try:
        deleteMessage = await bot.send_message(chat_id=chatId, message_thread_id=newTopicId, text=".")
    except Exception:
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setCaptchaTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    chat.data["captchaMessageThreadId"] = newTopicId
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await strings.t("settings.newTopicIdValid", userId, topicId=chat.data["captchaMessageThreadId"])
        + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"captchaSettings.{userId}")
    )
    try: 
        await message.delete()
        await deleteMessage.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.farewellTopicId)
async def regFarewellTopicID(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()
    try:
        newTopicId = int(str(message.text).strip())
    except (ValueError, TypeError):
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setFarewellTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    deleteMessage = None
    try:
        deleteMessage = await bot.send_message(chat_id=chatId, message_thread_id=newTopicId, text=".")
    except Exception:
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setFarewellTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    chat.data["farewellMessageThreadId"] = newTopicId
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await strings.t("settings.newTopicIdValid", userId, topicId=chat.data["farewellMessageThreadId"])
        + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"changeFarewell.{userId}")
    )
    try: 
        await message.delete()
        await deleteMessage.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.welcomeTopicId)
async def regWelcomeTopicID(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()
    try:
        newTopicId = int(str(message.text).strip())
    except (ValueError, TypeError):
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setWelcomeTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    deleteMessage = None
    try:
        deleteMessage = await bot.send_message(chat_id=chatId, message_thread_id=newTopicId, text=".")
    except Exception:
        await editRememberedMessage(
            bot, state,
            await strings.t("settings.newTopicIdInvalid", userId)
            + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"setWelcomeTopicId.{userId}")
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    chat.data["welcomeMessageThreadId"] = newTopicId
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await strings.t("settings.newTopicIdValid", userId, topicId=chat.data["welcomeMessageThreadId"])
        + "\n<hr/>\n" + await Buttons.getBackButton(userId, f"changeWelcome.{userId}")
    )
    try: 
        await message.delete()
        await deleteMessage.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.steamAccountId)
async def reqSteamAccountId(message: Message, state: FSMContext, bot: Bot):
    userId = message.from_user.id
    user = dataManager.User(userId); await user.load()
    newId = message.text
    user.data["steamAccountId"] = newId
    await user.save()
    await editRememberedMessage(
        bot, state,
        await strings.t(
            "settings.steam.newAccId",
            userId,
            backButton=await Buttons.getBackButton(userId, f"steamSettings.{userId}")
        )
    )
    try: await message.delete()
    except Exception: pass
    await state.clear()  

@router.message(Reg.steamApiKey)
async def reqSteamApiKey(message: Message, state: FSMContext, bot: Bot):
    userId = message.from_user.id
    user = dataManager.User(userId); await user.load()
    newKey = message.text
    user.data["steamApiKey"] = newKey
    await user.save()
    await editRememberedMessage(
        bot, state,
        await strings.t(
            "settings.steam.newApi",
            userId,
            backButton=await Buttons.getBackButton(userId, f"steamSettings.{userId}")
        )
    )
    try: await message.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.bldtimeChanger)
async def regBLDTIme(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        return
    chat = dataManager.Chat(chatId); await chat.load()
    newTime = message.text
    try:
        newIntTime = utils.timeToSeconds(newTime, True)
    except ValueError:
        await editRememberedMessage(bot, state, await strings.t("moderation.bldChangeTimeError", userId, backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}")))
        await state.clear()
        return
    if newIntTime == None:
        await editRememberedMessage(bot, state, await strings.t("moderation.bldChangeTimeError", userId, backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}")))
        await state.clear()
        return
    chat.data['botLinkDetectorAction'][1] = newIntTime
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await strings.t(
            "moderation.bldChangeTimeSuccess",
            userId,
            newTime=utils.secondsToTime(newIntTime),
            backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}")
        )
    )
    await state.clear()

@router.message(Reg.antispamReason)
async def regAntispamReason(message: Message, state: FSMContext, bot: Bot):
    userId = message.from_user.id
    if userId not in config['adminsIds']: return
    reason = message.text
    antispam = dataManager.Antispam(); await antispam.load()
    data = await state.get_data()
    spammerId = data.get("spammerId")
    await antispam.addUser(spammerId, userId, reason)
    await editRememberedMessage(bot, state, "<blockquote><tg-emoji emoji-id=\"5308041633202182757\">✔️</tg-emoji> <code>{spammerId}</code> был забанен по причине <code>{reason}</code>, япппии</blockquote>".format(spammerId=str(spammerId), reason=reason))
    try: await message.delete()
    except Exception: pass
    await state.clear()

@router.callback_query(F.data.split(".")[0] == "cancelState")
async def cancelStateCallback(callback: CallbackQuery, state: FSMContext):
    userId = callback.from_user.id
    chatId = callback.message.chat.id
    callbackArgs = callback.data.split(".")
    if userId != int(callbackArgs[1]):
        user = dataManager.User(userId); await user.load()
        return await callback.answer(await strings.t("common.notForYou", userId), show_alert=await utils.getCompact(userId))
    await state.clear()
    await callback.message.delete()

@router.message(Reg.welcome)
async def regWelcome(message: Message, state: FSMContext, bot: Bot):
    if not message.html_text and not message.rich_message: return

    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()

    newWelcome = message.get_html_text()
    chat.data["welcomeText"] = newWelcome
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await renderWelcomeSettings(userId, chatId)
    )
    try: await message.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.farewell)
async def regFarewell(message: Message, state: FSMContext, bot: Bot):
    if not message.html_text and not message.rich_message: return

    chatId = message.chat.id
    userId = message.from_user.id
    chat = dataManager.Chat(chatId); await chat.load()

    newWelcome = message.get_html_text()
    chat.data["farewellText"] = newWelcome
    await chat.save()
    await editRememberedMessage(
        bot, state,
        await renderFarewellSettings(userId, chatId)
    )
    try: await message.delete()
    except Exception: pass
    await state.clear()

@router.message(Reg.npAccount)
async def regNPAccount(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    user = dataManager.User(userId); await user.load()
    newNickname = (message.text or "").strip()
    user.data["nowPlayingName"] = newNickname or None
    await user.save()
    await editRememberedMessage(bot, state, await renderMusicSettings(userId))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.yandexToken)
async def regYandexToken(message: Message, state: FSMContext, bot: Bot):
    userId = message.from_user.id
    user = dataManager.User(userId); await user.load()
    raw_token = (message.text or "").strip()
    m = re.search(r"access_token=([^&\s]+)", raw_token)
    if m:
        raw_token = m.group(1)
    user.data["yandexAccessToken"] = raw_token or None
    if raw_token:
        user.data["musicProvider"] = "yandex"
    await user.save()
    await editRememberedMessage(bot, state, await renderMusicSettings(userId))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.addRpCmd)
async def regAddRpCmd(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    parsed = parseRpCommandSpec(message.text or "")
    if not parsed:
        await editRememberedMessage(
            bot, state,
            await strings.t(
                "settings.chatSettings.rpCommands.formatError",
                userId,
                backButton=await Buttons.getBackButton(userId, f"rpCommandsSettings.{userId}.1"),
            ),
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    cmd_name, emoji, action_text = parsed
    chat = dataManager.Chat(chatId); await chat.load()
    chat.data.setdefault("rpCommands", {})[cmd_name] = {"emoji": emoji, "action": action_text}
    await chat.save()
    await editRememberedMessage(bot, state, await renderRpCommandsSettings(userId, chatId, 1))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.editRpCmd)
async def regEditRpCmd(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    data = await state.get_data()
    idx = int(data.get("rpIdx", 0))
    page = int(data.get("rpPage", 1))
    chat = dataManager.Chat(chatId); await chat.load()
    rp_items = list((chat.data.get("rpCommands") or {}).items())
    if idx < 0 or idx >= len(rp_items):
        await state.clear()
        return
    old_name, old_val = rp_items[idx]
    raw = (message.text or "").strip()
    if "|" in raw:
        parts = [p.strip() for p in raw.split("|")]
        if len(parts) >= 3:
            new_name = parts[0].lower() or old_name
            emoji = parts[1] or "🎭"
            action_text = "|".join(parts[2:]).strip()
        else:
            new_name = old_name
            emoji = parts[0] or (old_val.get("emoji", "🎭") if isinstance(old_val, dict) else "🎭")
            action_text = parts[1]
    else:
        new_name = old_name
        emoji = old_val.get("emoji", "🎭") if isinstance(old_val, dict) else "🎭"
        action_text = raw

    if not action_text:
        await state.clear()
        return

    new_dict = {}
    for k, v in rp_items:
        if k == old_name:
            new_dict[new_name] = {"emoji": emoji, "action": action_text}
        else:
            new_dict[k] = v
    chat.data["rpCommands"] = new_dict
    await chat.save()
    await editRememberedMessage(bot, state, await renderRpCommandDetail(userId, chatId, idx, page))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.addBadWord)
async def regAddBadWord(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    raw = (message.text or "").strip().lower()
    words = [w.strip() for w in re.split(r"[,;\n]+", raw) if w.strip()]
    if words:
        chat = dataManager.Chat(chatId); await chat.load()
        current = chat.data.setdefault("bannedWords", [])
        for w in words:
            if w not in current:
                current.append(w)
        await chat.save()
    await editRememberedMessage(bot, state, await renderWordFilterSettings(userId, chatId))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.wordFilterTime)
async def regWordFilterTime(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    try:
        newIntTime = utils.timeToSeconds(message.text or "", True)
    except ValueError:
        newIntTime = None
    if newIntTime is None:
        await editRememberedMessage(
            bot, state,
            await strings.t("moderation.bldChangeTimeError", userId, backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}"))
        )
        await state.clear()
        return
    chat = dataManager.Chat(chatId); await chat.load()
    if not isinstance(chat.data.get("bannedWordsAction"), list) or len(chat.data["bannedWordsAction"]) < 2:
        chat.data["bannedWordsAction"] = ["deleteMsg", newIntTime]
    else:
        chat.data["bannedWordsAction"][1] = newIntTime
    await chat.save()
    await editRememberedMessage(bot, state, await renderWordFilterSettings(userId, chatId))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.addNote)
async def regAddNote(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    raw = (message.get_html_text() or message.text or "").strip()
    note_name = None
    note_content = None
    if "|" in raw:
        parts = raw.split("|", 1)
        note_name = re.sub(r"<[^>]+>", "", parts[0]).strip().lstrip("#").lower()
        note_content = parts[1].strip()
    elif "\n" in raw:
        parts = raw.split("\n", 1)
        note_name = re.sub(r"<[^>]+>", "", parts[0]).strip().lstrip("#").lower()
        note_content = parts[1].strip()
    if not note_name or not note_content:
        await editRememberedMessage(
            bot, state,
            await strings.t(
                "settings.chatSettings.notes.formatError",
                userId,
                backButton=await Buttons.getBackButton(userId, f"notesSettings.{userId}.1"),
            ),
        )
        try: await message.delete()
        except Exception: pass
        await state.clear()
        return
    chat = dataManager.Chat(chatId); await chat.load()
    chat.data.setdefault("notes", {})[note_name] = note_content
    await chat.save()
    await editRememberedMessage(bot, state, await renderNotesSettings(userId, chatId, 1))
    try: await message.delete()
    except Exception: pass
    await state.clear()


@router.message(Reg.editNote)
async def regEditNote(message: Message, state: FSMContext, bot: Bot):
    chatId = message.chat.id
    userId = message.from_user.id
    if not await utils.checkRights("can_change_info", userId, chatId):
        await state.clear()
        return
    data = await state.get_data()
    idx = int(data.get("noteIdx", 0))
    page = int(data.get("notePage", 1))
    new_content = (message.get_html_text() or message.text or "").strip()
    if not new_content:
        await state.clear()
        return
    chat = dataManager.Chat(chatId); await chat.load()
    note_items = list((chat.data.get("notes") or {}).items())
    if 0 <= idx < len(note_items):
        note_name, _ = note_items[idx]
        chat.data["notes"][note_name] = new_content
        await chat.save()
    await editRememberedMessage(bot, state, await renderNoteDetail(userId, chatId, idx, page))
    try: await message.delete()
    except Exception: pass
    await state.clear()

@router.callback_query(
    F.data.startswith("adminUserKey.")
    | F.data.startswith("adminConfigKey.")
    | F.data.startswith("adminUserPage.")
    | F.data.startswith("adminConfigPage.")
    | F.data.startswith("adminChatPage.")
    | F.data.startswith("adminChatKey.")
    | F.data.startswith("adminUserEdit.")
    | F.data.startswith("adminConfigEdit.")
    | F.data.startswith("adminChatEdit.")
    | F.data.startswith("adminUserCancelEdit.")
    | F.data.startswith("adminConfigCancelEdit.")
    | F.data.startswith("adminChatCancelEdit.")
    | (F.data == "adminClose")
)
async def adminDataCallbacks(callback: CallbackQuery, state: FSMContext):
    await handleAdminDataCallback(callback, state)


@router.callback_query()
async def callbacks(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if callback.data.startswith("skip@"): return await callback.answer()

    userId = callback.from_user.id
    chatId = callback.message.chat.id if callback.message else userId
    try: 
        callbackArgs = callback.data.split(".")
        if callbackArgs[0] == "addToAntispamIgnoreList":
            if not await utils.checkRights("can_restrict_members", userId, chatId):
                return await callback.answer(await strings.t(
                        "rights.noRightsCallback", 
                        userId, 
                        True,
                        rights=await strings.t("rights.can_restrict_members", userId, True)
                    ), 
                    show_alert=await utils.getCompact(userId))
            chat = dataManager.Chat(chatId); await chat.load()
            spammerId = int(callbackArgs[1])
            if spammerId not in chat.data["antispamIgnoreList"]: 
                chat.data["antispamIgnoreList"].append(spammerId)
                await chat.save()
            user = await hydroUtils.getUser(spammerId)
            userName = await utils.getUserName(hydroUtils.generateFullname(user) if user else str(spammerId), spammerId, chatId)
            
            unmuted, reason = await utils.unmuteUser(spammerId, chatId, bot)
            return await callback.message.edit_text(await strings.t("antispam.addToIgnoreListSuccess" if unmuted else "antispam.addToIgnoreListUnmuteError", userId, userName=userName))

        elif callbackArgs[0] == "unmute":
            chatData = dataManager.Chat(callback.message.chat.id); await chatData.load()
            if not await utils.checkRights("can_restrict_members", userId, chatId):
                return await callback.answer(await strings.t(
                        "rights.noRightsCallback", 
                        userId, 
                        True,
                        rights=await strings.t("rights.can_restrict_members", userId, True)
                    ), 
                    show_alert=await utils.getCompact(userId))
            
            mutedUserId = int(callbackArgs[1])
            unmutedUser = await bot.get_chat_member(chatId, mutedUserId)
            if callback.from_user.id == mutedUserId:
                return await callback.answer()

            unmuted, reason = await utils.unmuteUser(mutedUserId, chatId, bot)
            if not unmuted:
                if reason == "rights": await callback.message.edit_text(await strings.t("rights.botNeedRights", userId))
                return
            
            text = await strings.t("moderation.unmuteText", userId, 
                name=await utils.getUserName(unmutedUser.user.full_name, mutedUserId, callback.message.chat.id)
            )

            return await callback.message.edit_text(text)
        
        elif callbackArgs[0] == "unban":
            chatData = dataManager.Chat(callback.message.chat.id); await chatData.load()
            if not await utils.checkRights("can_restrict_members", userId, chatId):
                return await callback.answer(await strings.t(
                    "rights.noRightsCallback", 
                    userId, 
                    True,
                    rights=await strings.t("rights.can_restrict_members", userId, True)
                ), 
                show_alert=await utils.getCompact(userId))

            mutedUserId = int(callbackArgs[1])
            if callback.from_user.id == mutedUserId:
                return await callback.answer()
            unmutedUser = await bot.get_chat_member(chatId, mutedUserId)
            try:
                if unmutedUser.status not in ["kicked", "restricted", "left"]:
                    chatData.data["bans"] = [ban for ban in chatData.data["bans"] if ban["userId"] != mutedUserId]
                    await chatData.save()
                    return await callback.message.edit_text(await strings.t("moderation.unbanNoNeed", userId))
                await bot.unban_chat_member(
                    chat_id=callback.message.chat.id,
                    user_id=mutedUserId,
                    only_if_banned=True
                )
            except Exception as e:
                if str(e) == "Telegram server says - Bad Request: not enough rights":
                    return await callback.message.edit_text(await strings.t("rights.botNeedRights", userId))
                print(e)
                        
            chatData.data["bans"] = [ban for ban in chatData.data["bans"] if ban["userId"] != mutedUserId]
            await chatData.save()
            
            text = await strings.t("moderation.unbanText", userId, 
                name=await utils.getUserName(unmutedUser.user.full_name, mutedUserId, callback.message.chat.id)
            )

            return await callback.message.edit_text(text)
        
        elif callbackArgs[0] == "banAntispam":
            if userId not in config['adminsIds']: return
            spammerId = callbackArgs[1]

            await callback.message.edit_text("<blockquote><tg-emoji emoji-id=\"5282866360274133534\">🚫</tg-emoji> Введите причину:</blockquote>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text=await strings.t("common.cancelButton", userId), callback_data=f"cancelState.{userId}", style="danger")
                ]
            ]))
            await rememberMessageToEdit(callback, state, spammerId=spammerId)
            return await state.set_state(Reg.antispamReason)

        if userId != int(callbackArgs[1]):
            user = dataManager.User(userId); await user.load()
            return await callback.answer(await strings.t("common.notForYou", userId), show_alert=await utils.getCompact(userId))

        if callbackArgs[0] == "resetNickname":
            participant = dataManager.Participant(int(callbackArgs[1]), chatId); await participant.load()
            participant.data["nickname"] = None
            await participant.save()
            await callback.message.edit_text(await strings.t("profile.resetNicknameYes", userId))
        
        elif callbackArgs[0] == "setNickname":
            participant = dataManager.Participant(int(callbackArgs[1]), chatId); await participant.load()
            participant.data["nickname"] = callbackArgs[2].replace("&Space&", " ")
            await participant.save()
            await callback.message.edit_text(await strings.t("profile.newNicknameYes", userId, name=participant.data["nickname"]))
        
        elif callbackArgs[0] == "upgradeBoost":
            user = dataManager.User(userId); await user.load()
            upgradeCost = 2 + round(user.data["boost"])
            if user.data["diamonds"] < upgradeCost:
                await callback.message.edit_text(await strings.t("economy.noDiamonds", userId, diamonds=upgradeCost - user.data["diamonds"]))
                return
            
            user.data["boost"] += 0.1
            user.data["boost"] = round(user.data["boost"], 1)
            user.data["diamonds"] -= upgradeCost
            await user.save()
            await callback.message.edit_text(await strings.t("profile.upgradeBoostText", userId, boost=user.data['boost']))
        
        elif callbackArgs[0] == "upgradeBoostAll":
            user = dataManager.User(userId); await user.load()
            upgraded_count = 0
            
            while True:
                upgradeCost = 2 + round(user.data["boost"])
                
                if user.data["diamonds"] < upgradeCost:
                    break
                    
                user.data["diamonds"] -= upgradeCost
                user.data["boost"] = round(user.data["boost"] + 0.1, 1)
                upgraded_count += 1

            if upgraded_count > 0:
                await user.save()
                await callback.message.edit_text(await strings.t("profile.upgradeBoostText", userId, boost=user.data['boost']))
            else:
                await callback.message.edit_text(await strings.t("economy.noDiamonds", userId, diamonds=upgradeCost - user.data["diamonds"]))

        elif callbackArgs[0] == "deleteMessage":
            await callback.message.delete()
        
        elif callbackArgs[0] == "privateSettings":
            page = int(callbackArgs[2])
            await callback.message.edit_text(await strings.t(f'settings.text', userId, buttons=await Buttons.getUserSettings(userId, page), backButton=await Buttons.getBackButton(userId, f"allSettings.{userId}")))
        
        elif callbackArgs[0] == "chatSettings":
            page = int(callbackArgs[2])
            await callback.message.edit_text(await strings.t(f'settings.text', userId, buttons=await Buttons.getChatSettings(chatId, userId, page), backButton=await Buttons.getBackButton(userId, f"allSettings.{userId}")))
        
        elif callbackArgs[0] == "allSettings":
            await callback.message.edit_text(await strings.t("settings.menu", userId, buttons=await Buttons.getSettingsButtons(userId, chatId == userId), closeButton=await Buttons.getCloseButton(userId)))
        
        elif callbackArgs[0] == "setDataPrivate":
            user = dataManager.User(callback.from_user.id); await user.load()
            cmd = callbackArgs[2]
            page = int(callbackArgs[3])
            user.data[cmd] = not user.data[cmd]
            await user.save()
            await callback.message.edit_text(await strings.t(f'settings.text', userId, buttons=await Buttons.getUserSettings(userId, page), backButton=await Buttons.getBackButton(userId, f"allSettings.{userId}")))
        
        elif callbackArgs[0] == "setDataChat":
            cmd = callbackArgs[2]
            page = int(callbackArgs[3])
            chatData = dataManager.Chat(callback.message.chat.id); await chatData.load()
            user = dataManager.User(userId); await user.load()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chatData.data[cmd] = not chatData.data[cmd]
            await chatData.save()
            await callback.message.edit_text(await strings.t(f'settings.text', userId, buttons=await Buttons.getChatSettings(chatId, userId, page), backButton=await Buttons.getBackButton(userId, f"allSettings.{userId}")))
        
        elif callbackArgs[0] == "antispamInfo":
            await callback.message.edit_text(await strings.t("antispam.info", userId))
        
        elif callbackArgs[0] == "languageSettings":
            await callback.message.edit_text(await strings.t("settings.privateSettings.lang.text", userId, buttons=await Buttons.getLangButtons(userId), backButton=await Buttons.getBackButton(userId, f"privateSettings.{userId}.1")))
        
        elif callbackArgs[0] == "chatLanguageSettings":
            await callback.message.edit_text(await strings.t(
                "settings.chatSettings.lang.text",
                userId,
                buttons=await Buttons.getLangButtons(userId, chatId, True),
                backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
            ))
        
        elif callbackArgs[0] == "setLang":
            lang = callbackArgs[2]
            data = dataManager.User(callback.from_user.id); await data.load()
            data.data["lang"] = lang
            await data.save()
            try: 
                 await callback.message.edit_text(await strings.t("settings.privateSettings.lang.text", userId, buttons=await Buttons.getLangButtons(userId), backButton=await Buttons.getBackButton(userId, f"privateSettings.{userId}.1")))
            except Exception:
                await callback.answer()
        
        elif callbackArgs[0] == "setChatLang":
            lang = callbackArgs[2]
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            data = dataManager.Chat(chatId); await data.load()
            data.data["lang"] = lang
            await data.save()
            try: 
                await callback.message.edit_text(await strings.t(
                    "settings.chatSettings.lang.text",
                    userId,
                    buttons=await Buttons.getLangButtons(userId, chatId, True),
                    backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
                ))
            except Exception:
                await callback.answer()
        
        elif callbackArgs[0] == "commandSettings":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return

            page = int(callbackArgs[2])
            await callback.message.edit_text(await strings.t(
                "settings.chatSettings.commands.text",
                userId,
                buttons=await Buttons.getCommandsSettings(userId, chatId, page),
                backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
            ))
        
        elif callbackArgs[0] == "setCommand":
            command = callbackArgs[2]
            page = int(callbackArgs[3])
            chatData = dataManager.Chat(chatId); await chatData.load()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chatData.data["commands"][command] = not chatData.data["commands"][command]
            await chatData.save()
            await callback.message.edit_text(await strings.t(
                "settings.chatSettings.commands.text",
                userId,
                buttons=await Buttons.getCommandsSettings(userId, chatId, page),
                backButton=await Buttons.getBackButton(userId, f"chatSettings.{userId}.1")
            ))
        
        elif callbackArgs[0] == "changeWelcome":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderWelcomeSettings(userId, chatId))
        
        elif callbackArgs[0] == "changeFarewell":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderFarewellSettings(userId, chatId))
        
        if callbackArgs[0] == "resetWelcomeText":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["welcomeText"] = None
            await chat.save()
            await callback.message.edit_text(await renderWelcomeSettings(
                userId, chatId, notice=await strings.t("settings.welcomeTextIsReset", userId)
            ))
        
        if callbackArgs[0] == "resetFarewellText":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["farewellText"] = None
            await chat.save()
            await callback.message.edit_text(await renderFarewellSettings(
                userId, chatId, notice=await strings.t("settings.farewellTextIsReset", userId)
            ))
        
        elif callbackArgs[0] == "captcha":
            userId = callbackArgs[1]
            chatId = callbackArgs[2]
            answer = callbackArgs[3]
            captchaId = callbackArgs[4]
            if captchaId == answer:
                error = False
                try:
                    await bot.restrict_chat_member(
                        chat_id=callback.message.chat.id,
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
                    error = True
                await callback.message.reply(await strings.t("captcha.correct" if not error else "captcha.correctError", userId))
                await callback.message.delete()
            else:
                await callback.message.reply(await strings.t("captcha.incorrect", userId))
                await callback.message.delete()
        
        elif callbackArgs[0] == "changeWarnLimit":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderWarnLimitSettings(userId, chatId))
        
        elif callbackArgs[0] == "setWarnLimit":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            if callbackArgs[2] == "minus":
                chat = dataManager.Chat(chatId); await chat.load()
                if chat.data["warnLimit"] > config["limits"]["warns"][0]:
                    chat.data["warnLimit"] -= 1
                    await chat.save()
                    await callback.message.edit_text(await renderWarnLimitSettings(userId, chatId))
                else:
                    await callback.answer()
            elif callbackArgs[2] == "plus":
                chat = dataManager.Chat(chatId); await chat.load()
                if chat.data["warnLimit"] < config["limits"]["warns"][1]:
                    chat.data["warnLimit"] += 1
                    await chat.save()
                    await callback.message.edit_text(await renderWarnLimitSettings(userId, chatId))
                else:
                    await callback.answer()
        
        elif callbackArgs[0] == "addToPack":
            sticker_obj = callback.message.sticker or callback.message.document
            if not sticker_obj:
                return await callback.answer()
            owner_id = (await utils.getChatOwner(chatId)) or userId
            g = await utils.addToStickerPack(bot, chatId, owner_id, sticker_obj.file_id)
            chat = dataManager.Chat(chatId); await chat.load()
            if g and chat.data.get("stickerPackName"):
                await callback.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text=await strings.t("quote.viewPack", userId), url=f"https://t.me/addstickers/{chat.data['stickerPackName']}")
                    ]
                    ]))
        
        elif callbackArgs[0] == "nowPlayingSettings":
            await state.clear()
            await callback.message.edit_text(await renderMusicSettings(userId))
        
        elif callbackArgs[0] == "setMusicProvider":
            await state.clear()
            user = dataManager.User(userId); await user.load()
            user.data["musicProvider"] = callbackArgs[2]
            await user.save()
            await callback.message.edit_text(await renderMusicSettings(userId))

        elif callbackArgs[0] == "unconnectNPAccount":
            user = dataManager.User(userId); await user.load()
            target_prov = callbackArgs[2] if len(callbackArgs) > 2 else user.data.get("musicProvider", "lastfm")
            key_map = {
                "lastfm": "nowPlayingName",
                "spotify": "spotifyAccessToken",
                "yandex": "yandexAccessToken",
            }
            user.data[key_map.get(target_prov, "nowPlayingName")] = None
            await user.save()
            await callback.message.edit_text(await renderMusicSettings(userId))

        elif callbackArgs[0] == "changeNowPlayingShowOnInfoStatus":
            user = dataManager.User(userId); await user.load()
            user.data["nowPlayingShowOnInfo"] = not user.data["nowPlayingShowOnInfo"]
            await user.save()
            await callback.message.edit_text(await renderMusicSettings(userId))
        
        elif callbackArgs[0] == "changeBotLinksDetectorAction":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await strings.t(
                "settings.chatSettings.botLinkDetectorActions.text",
                userId,
                buttons=await Buttons.generateBldActionsList(userId, chatId),
                backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}")
            ))

        elif callbackArgs[0] == "botLinksDetectorSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderBotLinksDetectorSettings(userId, chatId))
        
        elif callbackArgs[0] == "changeBotLinkDetectorStatus":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["botLinkDetector"] = not chat.data["botLinkDetector"]
            await chat.save()
            await callback.message.edit_text(await renderBotLinksDetectorSettings(userId, chatId))
        
        elif callbackArgs[0] == "setBldAction":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            action = callbackArgs[2].replace(",", ".")
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["botLinkDetectorAction"][0] = action
            await chat.save()
            try: 
                await callback.message.edit_text(await strings.t(
                    "settings.chatSettings.botLinkDetectorActions.text",
                    userId,
                    buttons=await Buttons.generateBldActionsList(userId, chatId),
                    backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}")
                ))
            except Exception:
                await callback.answer()
        
        elif callbackArgs[0] == "steamSettings":
            await state.clear()
            await callback.message.edit_text(await renderSteamSettings(userId))
        
        elif callbackArgs[0] == "resetSteamApiKey":
            user = dataManager.User(userId); await user.load()
            user.data["steamApiKey"] = None
            await user.save()
            await callback.message.edit_text(await renderSteamSettings(userId))
        
        elif callbackArgs[0] == "resetSteamAccountId":
            user = dataManager.User(userId); await user.load()
            user.data["steamAccountId"] = None
            await user.save()
            await callback.message.edit_text(await renderSteamSettings(userId))
        
        elif callbackArgs[0] == "changeSteamShowOnInfoStatus":
            user = dataManager.User(userId); await user.load()
            user.data["showSteamGameOnInfo"] = not user.data["showSteamGameOnInfo"]
            await user.save()
            await callback.message.edit_text(await renderSteamSettings(userId))
        
        elif callbackArgs[0] in ("banlist", "mutelist"):
            isMute = callbackArgs[0] == "mutelist"
            page = int(callbackArgs[2])
            if not await utils.getCommandStatus("muteList" if isMute else "banList", chatId): return

            chatData = dataManager.Chat(chatId); await chatData.load()
            items = []
            restList = utils.splitList(chatData.data["mutes" if isMute else "bans"], 7)

            page = max(1, min(page, len(restList)))
            restType = "mute" if isMute else "ban"

            for i in restList[page - 1]:
                try:
                    userData = await bot.get_chat_member(chat_id=chatId, user_id=i["userId"])
                    name = await utils.getUserName(userData.user.full_name, i["userId"], onlyText=True)
                except Exception:
                    name = "Unknown"
                items.append(f"<li><tg-button type=\"callback_data\" style=\"link\" data=\"viewRestUser.{userId}.{i['userId']}.{page}.{restType}\">{name}</tg-button></li>")

            pages = None
            if len(restList) != 1:
                pagesButtons = []
                if page > 1:
                    pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='{callbackArgs[0]}.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")
            
                pagesButtons.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page} / {len(restList)}</tg-button>")
            
                if page < len(restList):
                    pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='{callbackArgs[0]}.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")
            
                pages = "<tg-button-row>" + "".join(pagesButtons) + "</tg-button-row>"

            text = await strings.t(f"lists.{restType}.text", userId, 
                users=("<ul>" + "".join(items) + "</ul>") if items else await strings.t("lists.isEmpty", userId),
                infoButton=await strings.t("lists.restInfo", userId, infoId=userId),
            ) + ("" if pages is None else await strings.t("lists.restButtons", userId, buttons=pages))

            await callback.message.edit_text(text)
        
        elif callbackArgs[0] == "captchaSettings":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderCaptchaSettings(userId, chatId))

        elif callbackArgs[0] == "changeCaptcha":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["captcha"] = not chat.data["captcha"]
            await chat.save()
            await callback.message.edit_text(await renderCaptchaSettings(userId, chatId))

        elif callbackArgs[0] == "setFarewell":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t("settings.enterNewFarewellText", userId, backButton=await Buttons.getBackButton(userId, f"changeFarewell.{userId}", "danger"))
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.farewell)

        elif callbackArgs[0] == "connectNPAccount":
            user = dataManager.User(userId); await user.load()
            target_prov = callbackArgs[2] if len(callbackArgs) > 2 else user.data.get("musicProvider", "lastfm")
            if target_prov == "lastfm":
                await callback.message.edit_text(await strings.t("settings.musicSettings.lastfm.enterName", userId, backButton=await Buttons.getBackButton(userId, f"nowPlayingSettings.{userId}", "danger")))
                await rememberMessageToEdit(callback, state)
                await state.set_state(Reg.npAccount)
            elif target_prov == "yandex":
                await callback.message.edit_text(await strings.t("settings.musicSettings.yandex.enterToken", userId, backButton=await Buttons.getBackButton(userId, f"nowPlayingSettings.{userId}", "danger")))
                await rememberMessageToEdit(callback, state)
                await state.set_state(Reg.yandexToken)
            elif target_prov == "spotify":
                from bot import bmodels
                link = bmodels.spotifyAuth.get_authorize_url()
                me = await bot.me()
                await callback.message.edit_text(await strings.t("settings.musicSettings.spotify.loginUrl", userId, registerButton=f"<tg-button-row><tg-button type='url' style='link' url='{link}'>{await strings.t('settings.musicSettings.spotify.register', userId)}</tg-button></tg-button-row>", botsDirect=f"<tg-button-row><tg-button type='url' style='success' url='https://t.me/{me.username}'>{await strings.t('settings.musicSettings.spotify.botsDirect', userId)}</tg-button></tg-button-row>", backButton=await Buttons.getBackButton(userId, f"nowPlayingSettings.{userId}", "danger")))


        elif callbackArgs[0] == "setWelcome":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return

            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t("settings.enterNewWelcomeText", userId, backButton=await Buttons.getBackButton(userId, f"changeWelcome.{userId}", "danger"))
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.welcome)

        elif callbackArgs[0] == "changeBotLinksDetectorTime":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t("moderation.bldChangeTime", userId, backButton=await Buttons.getBackButton(userId, f"botLinksDetectorSettings.{userId}", "danger"))
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.bldtimeChanger)

        elif callbackArgs[0] == "setSteamApiKey":
            await callback.message.edit_text(
                await strings.t("settings.steam.enterApi", userId, backButton=await Buttons.getBackButton(userId, f"steamSettings.{userId}", "danger"))
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.steamApiKey)

        elif callbackArgs[0] == "setSteamAccountId":
            await callback.message.edit_text(
                await strings.t("settings.steam.enterAccId", userId, backButton=await Buttons.getBackButton(userId, f"steamSettings.{userId}", "danger"))
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.steamAccountId)

        elif callbackArgs[0] == "setWelcomeTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t(
                    "settings.enterNewTopicId",
                    userId,
                    buttons=await Buttons.getTopicIdInputButtons(
                        userId, f"removeWelcomeTopicId.{userId}", f"changeWelcome.{userId}"
                    )
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.welcomeTopicId)

        elif callbackArgs[0] == "removeWelcomeTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return

            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["welcomeMessageThreadId"] = None
            await chat.save()
            await callback.message.edit_text(await renderWelcomeSettings(userId, chatId))
            await state.clear()

        elif callbackArgs[0] == "removeFarewellTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["farewellMessageThreadId"] = None
            await chat.save()
            await callback.message.edit_text(await renderFarewellSettings(userId, chatId))
            await state.clear()

        elif callbackArgs[0] == "setFarewellTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return

            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t(
                    "settings.enterNewTopicId",
                    userId,
                    buttons=await Buttons.getTopicIdInputButtons(
                        userId, f"removeFarewellTopicId.{userId}", f"changeFarewell.{userId}"
                    )
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.farewellTopicId)

        elif callbackArgs[0] == "removeCaptchaTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["captchaMessageThreadId"] = None
            await chat.save()
            await callback.message.edit_text(await renderCaptchaSettings(userId, chatId))
            await state.clear()

        elif callbackArgs[0] == "setCaptchaTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t(
                    "settings.enterNewTopicId",
                    userId,
                    buttons=await Buttons.getTopicIdInputButtons(
                        userId, f"removeCaptchaTopicId.{userId}", f"captchaSettings.{userId}"
                    )
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.captchaTopicId)

        elif callbackArgs[0] == "systemMessagesSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderSystemMessagesSettings(userId, chatId))

        elif callbackArgs[0] == "setSystemMessagesTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            await callback.message.edit_text(
                await strings.t(
                    "settings.enterNewTopicId",
                    userId,
                    buttons=await Buttons.getTopicIdInputButtons(
                        userId, f"removeSystemMessagesTopicId.{userId}", f"systemMessagesSettings.{userId}"
                    )
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.systemMessagesTopicId)

        elif callbackArgs[0] == "removeSystemMessagesTopicId":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["systemMessagesThreadId"] = None
            await chat.save()
            await callback.message.edit_text(await renderSystemMessagesSettings(userId, chatId))
            await state.clear()

        elif callbackArgs[0] == "changeSystemMessages":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["systemMessages"] = not chat.data["systemMessages"]
            await chat.save()
            await callback.message.edit_text(await renderSystemMessagesSettings(userId, chatId))

        elif callbackArgs[0] == "ayugramSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderAyugramSettings(userId, chatId))

        elif callbackArgs[0] == "changeAyugramDeleteDeletedReplies":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["ayugramDeleteDeletedReplies"] = not chat.data.get("ayugramDeleteDeletedReplies", True)
            await chat.save()
            await callback.message.edit_text(await renderAyugramSettings(userId, chatId))

        elif callbackArgs[0] == "antispamSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderAntispamSettings(userId, chatId))

        elif callbackArgs[0] == "toggleBotAntispam":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["antispam"] = not chat.data.get("antispam", True)
            await chat.save()
            await callback.message.edit_text(await renderAntispamSettings(userId, chatId))

        elif callbackArgs[0] == "toggleCasAntispam":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["casAntispam"] = not chat.data.get("casAntispam", False)
            await chat.save()
            await callback.message.edit_text(await renderAntispamSettings(userId, chatId))

        elif callbackArgs[0] == "rpCommandsSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            page = int(callbackArgs[2]) if len(callbackArgs) > 2 else 1
            await callback.message.edit_text(await renderRpCommandsSettings(userId, chatId, page))

        elif callbackArgs[0] == "addRpCommandPrompt":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.rpCommands.enterNew",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"rpCommandsSettings.{userId}.1", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.addRpCmd)

        elif callbackArgs[0] == "viewRpCmd":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            await callback.message.edit_text(await renderRpCommandDetail(userId, chatId, idx, page))

        elif callbackArgs[0] == "editRpCmd":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.rpCommands.enterEdit",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"viewRpCmd.{userId}.{idx}.{page}", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state, rpIdx=idx, rpPage=page)
            await state.set_state(Reg.editRpCmd)

        elif callbackArgs[0] == "deleteRpCmd":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            chat = dataManager.Chat(chatId); await chat.load()
            rp_items = list((chat.data.get("rpCommands") or {}).keys())
            if 0 <= idx < len(rp_items):
                chat.data["rpCommands"].pop(rp_items[idx], None)
                await chat.save()
            await callback.message.edit_text(await renderRpCommandsSettings(userId, chatId, page))

        elif callbackArgs[0] == "clearAllRpCommands":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["rpCommands"] = {}
            await chat.save()
            await callback.message.edit_text(await renderRpCommandsSettings(userId, chatId, 1))

        elif callbackArgs[0] == "wordFilterSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(await renderWordFilterSettings(userId, chatId))

        elif callbackArgs[0] == "toggleWordFilter":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["bannedWordsEnabled"] = not chat.data.get("bannedWordsEnabled", False)
            await chat.save()
            await callback.message.edit_text(await renderWordFilterSettings(userId, chatId))

        elif callbackArgs[0] == "addWordFilterPrompt":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.wordFilter.enterWords",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.addBadWord)

        elif callbackArgs[0] == "wordFilterList":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            page = int(callbackArgs[2]) if len(callbackArgs) > 2 else 1
            await callback.message.edit_text(await renderWordFilterList(userId, chatId, page))

        elif callbackArgs[0] == "delWordFilter":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            chat = dataManager.Chat(chatId); await chat.load()
            words = chat.data.get("bannedWords") or []
            if 0 <= idx < len(words):
                words.pop(idx)
                await chat.save()
            if words:
                await callback.message.edit_text(await renderWordFilterList(userId, chatId, page))
            else:
                await callback.message.edit_text(await renderWordFilterSettings(userId, chatId))

        elif callbackArgs[0] == "clearWordFilter":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["bannedWords"] = []
            await chat.save()
            await callback.message.edit_text(await renderWordFilterSettings(userId, chatId))

        elif callbackArgs[0] == "changeWordFilterAction":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.botLinkDetectorActions.text",
                    userId,
                    buttons=await Buttons.generateWordFilterActionsList(userId, chatId),
                    backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}"),
                )
            )

        elif callbackArgs[0] == "setWordFilterAction":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            action = callbackArgs[2]
            chat = dataManager.Chat(chatId); await chat.load()
            if not isinstance(chat.data.get("bannedWordsAction"), list) or len(chat.data["bannedWordsAction"]) < 2:
                chat.data["bannedWordsAction"] = [action, 1800]
            else:
                chat.data["bannedWordsAction"][0] = action
            await chat.save()
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.botLinkDetectorActions.text",
                    userId,
                    buttons=await Buttons.generateWordFilterActionsList(userId, chatId),
                    backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}"),
                )
            )

        elif callbackArgs[0] == "changeWordFilterTime":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t(
                    "moderation.bldChangeTime",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"wordFilterSettings.{userId}", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.wordFilterTime)

        elif callbackArgs[0] == "notesSettings":
            await state.clear()
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            page = int(callbackArgs[2]) if len(callbackArgs) > 2 else 1
            await callback.message.edit_text(await renderNotesSettings(userId, chatId, page))

        elif callbackArgs[0] == "addNotePrompt":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.notes.enterNew",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"notesSettings.{userId}.1", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state)
            await state.set_state(Reg.addNote)

        elif callbackArgs[0] == "viewNote":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            await callback.message.edit_text(await renderNoteDetail(userId, chatId, idx, page))

        elif callbackArgs[0] == "editNote":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            await callback.message.edit_text(
                await strings.t(
                    "settings.chatSettings.notes.enterEdit",
                    userId,
                    backButton=await Buttons.getBackButton(userId, f"viewNote.{userId}.{idx}.{page}", "danger"),
                )
            )
            await rememberMessageToEdit(callback, state, noteIdx=idx, notePage=page)
            await state.set_state(Reg.editNote)

        elif callbackArgs[0] == "deleteNote":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            idx = int(callbackArgs[2])
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            chat = dataManager.Chat(chatId); await chat.load()
            note_keys = list((chat.data.get("notes") or {}).keys())
            if 0 <= idx < len(note_keys):
                chat.data["notes"].pop(note_keys[idx], None)
                await chat.save()
            await callback.message.edit_text(await renderNotesSettings(userId, chatId, page))

        elif callbackArgs[0] == "clearAllNotes":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chat = dataManager.Chat(chatId); await chat.load()
            chat.data["notes"] = {}
            await chat.save()
            await callback.message.edit_text(await renderNotesSettings(userId, chatId, 1))

        elif callbackArgs[0] == "shop":
            await callback.message.edit_text(
                await strings.t(
                    "shop.menu",
                    userId,
                    buttons=await Buttons.getShopMenuKb(userId),
                    closeButton=await Buttons.getCloseButton(userId),
                )
            )

        elif callbackArgs[0] == "shopCat":
            category = callbackArgs[2]
            page = int(callbackArgs[3]) if len(callbackArgs) > 3 else 1
            await callback.message.edit_text(
                await strings.t(
                    "shop.category",
                    userId,
                    category=await strings.t(f"shop.categories.{category}", userId),
                    buttons=await Buttons.getShopCategoryKb(userId, category, page),
                    backButton=await Buttons.getBackButton(userId, f"shop.{userId}"),
                )
            )

        elif callbackArgs[0] == "buyItem":
            itemId = callbackArgs[2]
            category = callbackArgs[3] if len(callbackArgs) > 3 else "menu"
            page = callbackArgs[4] if len(callbackArgs) > 4 else "1"
            back_target = f"shop.{userId}" if category == "menu" else f"shopCat.{userId}.{category}.{page}"

            itemData = next((i for i in config["shopItems"] if i.get("id", 0) == itemId), None)
            if itemData is None:
                return await callback.message.edit_text(
                    await strings.t(
                        "shop.buyError2",
                        userId,
                        backButton=await Buttons.getBackButton(userId, back_target),
                    )
                )

            item_val, item_type = itemData["item"][0], itemData["item"][1]
            if item_type == "ingredients":
                desc_text = await strings.t("shop.descriptions.ingredients", userId)
            elif item_type == "medals":
                medal_info = config.get("medalsList", {}).get(str(item_val), {})
                icon = medal_info.get("icon", "")
                font_id = itemData.get("font") or (itemData["item"][2] if len(itemData["item"]) > 2 else None) or medal_info.get("font")
                alph = config.get("fontsList", {}).get(str(font_id), {}).get("alphabet") if font_id is not None else None
                if isinstance(alph, dict) and alph:
                    preview = utils.formatNameWithAlphabet(callback.from_user.full_name, userId, alph, translit=True)
                    desc_text = await strings.t("shop.descriptions.medalWithFont", userId, icon=icon, preview=preview)
                else:
                    desc_text = await strings.t("shop.descriptions.medal", userId, icon=icon)
            elif item_type == "fonts":
                font_info = config.get("fontsList", {}).get(str(item_val), {})
                alph = font_info.get("alphabet")
                preview = utils.formatNameWithAlphabet(callback.from_user.full_name, userId, alph, translit=True)
                desc_text = await strings.t("shop.descriptions.font", userId, preview=preview)
            elif item_type in ("cookies", "diamonds"):
                desc_text = await strings.t(f"shop.descriptions.{item_type}", userId, count=item_val)
            else:
                desc_text = ""
            description_block = f"<blockquote><p>{desc_text}</p></blockquote>" if desc_text else ""

            confirm_buttons = (
                f"<tg-button-row>"
                f"<tg-button type='callback_data' style='danger' data='{back_target}'>{await strings.t('common.noButton', userId)}</tg-button>"
                f"<tg-button type='callback_data' style='success' data='buyItemYes.{userId}.{itemId}.{category}.{page}'>{await strings.t('common.yesButton', userId)}</tg-button>"
                f"</tg-button-row>"
            )
            await callback.message.edit_text(
                await strings.t(
                    "shop.buyQuestion",
                    userId,
                    item=config["shopLocales"][itemData["title"]],
                    price=utils.formatItemCost(itemData["cost"]),
                    description=description_block,
                    buttons=confirm_buttons,
                )
            )

        elif callbackArgs[0] == "buyItemYes":
            itemId = callbackArgs[2]
            category = callbackArgs[3] if len(callbackArgs) > 3 else "menu"
            page = callbackArgs[4] if len(callbackArgs) > 4 else "1"
            back_target = f"shop.{userId}" if category == "menu" else f"shopCat.{userId}.{category}.{page}"
            back_btn = await Buttons.getBackButton(userId, back_target)

            itemData = next((i for i in config["shopItems"] if i.get("id", 0) == itemId), None)
            if itemData is None:
                return await callback.message.edit_text(
                    await strings.t("shop.buyError2", userId, backButton=back_btn)
                )

            count = itemData["item"][0]
            itemType = itemData["item"][1]
            cost_val, cost_curr = itemData["cost"][0], itemData["cost"][1]
            item_title = config["shopLocales"][itemData["title"]]
            item_price = utils.formatItemCost(itemData["cost"])

            user = dataManager.User(userId); await user.load()

            if itemType == "ingredients":
                if user.data["ingredients"]:
                    return await callback.message.edit_text(
                        await strings.t("shop.alreadyBuyed", userId, item=item_title, backButton=back_btn)
                    )
                if user.data[cost_curr] >= cost_val:
                    user.data["ingredients"] = True
                    user.data[cost_curr] -= cost_val
                    await user.save()
                    return await callback.message.edit_text(
                        await strings.t("shop.buySuccess", userId, item=item_title, price=item_price, backButton=back_btn)
                    )
            elif itemType == "medals":
                if count in user.data["medals"]:
                    return await callback.message.edit_text(
                        await strings.t("shop.alreadyBuyed", userId, item=item_title, backButton=back_btn)
                    )
                if user.data[cost_curr] >= cost_val:
                    user.data["medals"].append(count)
                    medal_info = config.get("medalsList", {}).get(str(count), {})
                    font_id = itemData.get("font") or (itemData["item"][2] if len(itemData["item"]) > 2 else None) or medal_info.get("font")
                    if font_id is not None and str(font_id) in config.get("fontsList", {}):
                        if str(font_id) not in [str(f) for f in user.data.get("fonts", [])]:
                            user.data.setdefault("fonts", []).append(str(font_id))
                    user.data[cost_curr] -= cost_val
                    await user.save()
                    return await callback.message.edit_text(
                        await strings.t("shop.buySuccess", userId, item=item_title, price=item_price, backButton=back_btn)
                    )
            elif itemType == "fonts":
                if count in user.data.get("fonts", []):
                    return await callback.message.edit_text(
                        await strings.t("shop.alreadyBuyed", userId, item=item_title, backButton=back_btn)
                    )
                if user.data[cost_curr] >= cost_val:
                    user.data.setdefault("fonts", []).append(count)
                    user.data[cost_curr] -= cost_val
                    await user.save()
                    return await callback.message.edit_text(
                        await strings.t("shop.buySuccess", userId, item=item_title, price=item_price, backButton=back_btn)
                    )
            elif itemType in ("cookies", "diamonds"):
                if (itemId in user.data["buyedItems"]) and itemData["oneBuy"]:
                    return await callback.message.edit_text(
                        await strings.t("shop.alreadyBuyed", userId, item=item_title, backButton=back_btn)
                    )
                if user.data[cost_curr] >= cost_val:
                    user.data[itemType] += count
                    user.data[cost_curr] -= cost_val
                    if itemId not in user.data["buyedItems"]:
                        user.data["buyedItems"].append(itemId)
                    await user.save()
                    return await callback.message.edit_text(
                        await strings.t("shop.buySuccess", userId, item=item_title, price=item_price, backButton=back_btn)
                    )

            return await callback.message.edit_text(
                await strings.t(
                    "shop.buyError1",
                    userId,
                    count=cost_val - user.data[cost_curr],
                    type=await strings.t(f"economy.currency.{cost_curr}", userId),
                    backButton=back_btn,
                )
            )
        
        elif callbackArgs[0] == "previewDataText":
            if not await utils.checkRights("can_change_info", userId, chatId):
                return
            chatData = dataManager.Chat(chatId); await chatData.load()
            if callbackArgs[2] == "farewellText":
                if chatData.data["farewellText"] == None:
                    return await callback.answer(await strings.t("settings.noFarewellText", userId), show_alert=True if not (await utils.getCompact(userId)) else False)
                text = chatData.data["farewellText"]
            elif callbackArgs[2] == "welcomeText":
                if chatData.data["welcomeText"] == None:
                    return await callback.answer(await strings.t("settings.noWelcomeText", userId), show_alert=True if not (await utils.getCompact(userId)) else False)
                text = chatData.data["welcomeText"]
            back_target = f"{'changeWelcome' if callbackArgs[2] == 'welcomeText' else 'changeFarewell'}.{userId}"
            await callback.message.edit_text(f"{text}\n<hr/>\n{await Buttons.getBackButton(userId, back_target)}")
        
        elif callbackArgs[0] in ("musicPause", "musicPrev", "musicNext"):
            action = callbackArgs[0]
            user_data = usersCachedData.get(int(userId))
            if not user_data:
                u = dataManager.User(userId); await u.load()
                user_data = u.data

            provider = user_data.get("musicProvider", "lastfm")
            if provider == "spotify":
                data = await nowPlaying.fetchSpotifyTrack(userId, allowPaused=True)
                if not data or data.get("empty"):
                    return await callback.answer(await strings.t("nowPlaying.nothingPlaying", userId), show_alert=True)

                try:
                    if action == "musicPause":
                        if data.get("playing"):
                            await nowPlaying.callSpotify(userId, lambda sp: sp.pause_playback)
                            data["playing"] = False
                        else:
                            await nowPlaying.callSpotify(userId, lambda sp: sp.start_playback)
                            data["playing"] = True
                    elif action == "musicPrev":
                        await nowPlaying.callSpotify(userId, lambda sp: sp.previous_track)
                        await asyncio.sleep(0.35)
                        data = await nowPlaying.fetchSpotifyTrack(userId, allowPaused=True) or data
                    elif action == "musicNext":
                        await nowPlaying.callSpotify(userId, lambda sp: sp.next_track)
                        await asyncio.sleep(0.35)
                        data = await nowPlaying.fetchSpotifyTrack(userId, allowPaused=True) or data
                except Exception as e:
                    if "PREMIUM_REQUIRED" in str(e):
                        return await callback.answer(await strings.t("nowPlaying.spotifyPremiumRequired", userId), show_alert=True)
                    return await callback.answer("Ошибка управления плеером", show_alert=True)

                if not data or data.get("empty"):
                    return await callback.answer()
                card_text = await Buttons.renderMusicCardText(userId, data, bot=bot)
                await editCallbackOrInline(callback, bot, card_text)
                return await callback.answer()

            elif provider == "yandex":
                ym_action = "pause" if action == "musicPause" else ("prev" if action == "musicPrev" else "next")
                data = await nowPlaying.controlYandexTrack(userId, ym_action)
                if not data or data.get("empty"):
                    return await callback.answer(await strings.t("nowPlaying.nothingPlaying", userId), show_alert=True)
                card_text = await Buttons.renderMusicCardText(userId, data, bot=bot)
                await editCallbackOrInline(callback, bot, card_text)
                return await callback.answer()

            return await callback.answer()

                
        elif callbackArgs[0] == "medals":
            buttons = await Buttons.getMedalsButtons(userId, callback.from_user.full_name)
            if buttons == None: buttons = await strings.t("settings.medals.emptyMedalsList", userId=userId)
            await callback.message.edit_text(await strings.t("settings.medals.text", userId=userId, buttons=buttons, backButton=await Buttons.getBackButton(userId, f'privateSettings.{userId}.1')))

        elif callbackArgs[0] == "setMedal":
            user = dataManager.User(userId); await user.load()
            user.data["medalForShow"] = callbackArgs[2] if callbackArgs[2] != "null" else None
            await user.save()

            buttons = await Buttons.getMedalsButtons(userId, callback.from_user.full_name)
            if buttons == None: buttons = await strings.t("settings.medals.emptyMedalsList", userId=userId)
            await callback.message.edit_text(await strings.t("settings.medals.text", userId=userId, buttons=buttons, backButton=await Buttons.getBackButton(userId, f'privateSettings.{userId}.1')))

        elif callbackArgs[0] == "setFont":
            user = dataManager.User(userId); await user.load()
            user.data["fontForShow"] = callbackArgs[2] if callbackArgs[2] not in ("0", "null") else "0"
            await user.save()

            buttons = await Buttons.getMedalsButtons(userId, callback.from_user.full_name)
            if buttons == None: buttons = await strings.t("settings.medals.emptyMedalsList", userId=userId)
            await callback.message.edit_text(await strings.t("settings.medals.text", userId=userId, buttons=buttons, backButton=await Buttons.getBackButton(userId, f'privateSettings.{userId}.1')))

        elif callbackArgs[0] == "toggleMedalTranslit":
            user = dataManager.User(userId); await user.load()
            user.data["translitMedalFont"] = not user.data.get("translitMedalFont", False)
            await user.save()

            buttons = await Buttons.getMedalsButtons(userId, callback.from_user.full_name)
            if buttons == None: buttons = await strings.t("settings.medals.emptyMedalsList", userId=userId)
            await callback.message.edit_text(await strings.t("settings.medals.text", userId=userId, buttons=buttons, backButton=await Buttons.getBackButton(userId, f'privateSettings.{userId}.1')))

        elif callbackArgs[0] == "switchTop":
            text, count = await utils.getTop(chatId, callbackArgs[3], not callbackArgs[2] == "1")
            if text is None: return
            await callback.message.edit_text(await strings.t("top.text", userId, title=await strings.t(f"top{".global" if not callbackArgs[2] == "1" else ""}.{callbackArgs[3]}", userId, count=count), users=text, buttons=await Buttons.getTopButton(userId, callbackArgs[3], not callbackArgs[2] == "1")))

        elif callbackArgs[0] == "top":
            text, count = await utils.getTop(chatId, callbackArgs[2], callbackArgs[3] == "1")
            if text is None: return
            await callback.message.edit_text(await strings.t("top.text", userId, title=await strings.t(f"top{".global" if callbackArgs[3] == "1" else ""}.{callbackArgs[2]}", userId, count=count), users=text, buttons=await Buttons.getTopButton(userId, callbackArgs[2], callbackArgs[3] == "1")))

        elif callbackArgs[0] == "restListInfo":
            user = dataManager.User(userId); await user.load()
            await callback.answer(await strings.t("lists.restButtonInfo", userId), show_alert=not user.data["compact"])

        elif callbackArgs[0] == "viewRestUser":
            restId = callbackArgs[2]
            page = callbackArgs[3]
            restType = callbackArgs[4] if len(callbackArgs) > 4 else "ban"
            listKey = "mutes" if restType == "mute" else "bans"
            infoKey = "lists.mute.info" if restType == "mute" else "lists.ban.info"
            backCmd = "mutelist" if restType == "mute" else "banlist"

            chatObj = dataManager.Chat(chatId); await chatObj.load()
            chatData = chatObj.data
            userObj = dataManager.User(userId); await userObj.load()
            for i in chatData[listKey]:
                if i["userId"] != int(restId):
                    continue
                user = await hydroUtils.getUser(restId)
                if i.get("adminId", None) is not None:
                    admin = await hydroUtils.getUser(i["adminId"])
                    adminName = await utils.getUserName(hydroUtils.generateFullname(admin) if admin is not None else "Unknown", i["adminId"])
                else:
                    adminName = "Unknown"

                if i.get("until", None) is not None:
                    until = utils.secondsToTime((i["until"] - round(time.time())), userObj.data["lang"])
                else:
                    until = await strings.t("common.forever", userId)

                await callback.message.edit_text(
                    await strings.t(
                        infoKey, 
                        userId,
                        userName=await utils.getUserName(hydroUtils.generateFullname(user) if user is not None else "Unknown", restId),
                        adminName=adminName,
                        time=until,
                        reason=i.get("reason", None) if i.get("reason", None) is not None else "Unknown",
                        backButton=await Buttons.getBackButton(userId, f"{backCmd}.{userId}.{page}")
                    )
                )
                break

            await callback.answer()
        
        elif callbackArgs[0] in []:
            user = dataManager.User(userId); await user.load()
            return await callback.answer(
                    await strings.t("settings.error", userId),
                    show_alert=True if not user.data["compact"] else False
                )

        await callback.answer()
    except Exception as e:
        if str(e) in [
            "Telegram server says - Bad Request: message is not modified: specified new message content and reply markup are exactly the same as a current content and reply markup of the message",
            "Telegram server says - Bad Request: query is too old and response timeout expired or query ID is invalid"
        ]:
            return
        
        elif "Telegram server says - Flood control exceeded on method" in str(e):
            return await callback.answer(await strings.t("common.floodwaitError", userId, seconds=getattr(e, "retry_after", 5)), show_alert=await utils.getCompact(userId))
        await errorManager.reportError(callback.message, e)
