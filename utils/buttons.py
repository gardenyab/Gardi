from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from app.cache import usersCachedData, chatCachedData, usersLangsCachedData, chatLangsCachedData, langs, config

import utils.data as dataManager
import utils
import html
import json
import random
import utils.StringsManager as stringsManager
import utils.NowPlaying as nowPlaying

strings = stringsManager.Localizer()
pageStyle = "link"


async def _ensureUser(userId: int) -> dict:
    userId = int(userId)
    if userId not in usersCachedData:
        u = dataManager.User(userId)
        await u.load()
    return usersCachedData[userId]


async def _ensureChat(chatId: int) -> dict:
    chatId = int(chatId)
    if chatId not in chatCachedData:
        c = dataManager.Chat(chatId)
        await c.load()
    return chatCachedData[chatId]


async def getTopButton(userId: int, currentCurrency: str, globalTop: bool = False):
    buttons = []
    buttons.append(f"<tg-button type='callback_data' style='{'success' if globalTop else 'danger'}' data='switchTop.{userId}.{'1' if globalTop else '0'}.{currentCurrency}'><tg-emoji emoji-id=\"5298584437338946835\">🌐</tg-emoji></tg-button>")
    buttons.append(f"<tg-button type='callback_data' style='{'success' if currentCurrency == 'cookies' else 'danger'}' data='top.{userId}.cookies.{'1' if globalTop else '0'}'><tg-emoji emoji-id=\"5370783443175086955\">🍪</tg-emoji></tg-button>")
    buttons.append(f"<tg-button type='callback_data' style='{'success' if currentCurrency == 'diamonds' else 'danger'}' data='top.{userId}.diamonds.{'1' if globalTop else '0'}'><tg-emoji emoji-id=\"5228981786477881645\">💎</tg-emoji></tg-button>")
    buttons.append(f"<tg-button type='callback_data' style='{'success' if currentCurrency == 'burnedCookies' else 'danger'}' data='top.{userId}.burnedCookies.{'1' if globalTop else '0'}'><tg-emoji emoji-id=\"5420315771991497307\">🔥</tg-emoji></tg-button>")
    buttons.append(f"<tg-button type='callback_data' style='{'success' if currentCurrency == 'boost' else 'danger'}' data='top.{userId}.boost.{'1' if globalTop else '0'}'><tg-emoji emoji-id=\"5445284980978621387\">🚀</tg-emoji></tg-button>")
    return f"<tg-button-row>{''.join(buttons)}</tg-button-row>"

async def getSettingsButtons(userId: int, pm: bool = True):
    buttons = []
    buttons.append("<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='privateSettings.{userId}.1'>{await strings.t('settings.privateSettings.button', userId) + config['pageSymbol']}</tg-button>"))
    if not pm:
        buttons.append("<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='chatSettings.{userId}.1'>{await strings.t('settings.chatSettings.button', userId) + config['pageSymbol']}</tg-button>"))
    return " ".join(buttons)

async def getMedalsButtons(userId: int, userName: str = None):
    user = await _ensureUser(userId)
    medals_cfg = config.get("medalsList", {})
    fonts_cfg = config.get("fontsList", {})
    medals_list = [m for m in user.get("medals", []) if str(m) in medals_cfg]
    fonts_list = [f for f in user.get("fonts", []) if str(f) in fonts_cfg]

    if not medals_list and not fonts_list:
        return None

    kb = []
    if medals_list:
        buttons = utils.splitList(medals_list)
        for i in buttons:
            text = []
            for a in i:
                text.append(f"<tg-button type='callback_data' style='{'success' if str(user['medalForShow']) == str(a) else 'danger'}' data='setMedal.{userId}.{a}'>{medals_cfg[str(a)]['icon']}</tg-button>")
            kb.append(f"<tg-button-row>{''.join(text)}</tg-button-row>")

        kb.append(f"<tg-button-row><tg-button type='callback_data' style='{'success' if user['medalForShow'] == '0' else 'danger'}' data='setMedal.{userId}.0'>{await strings.t('settings.medals.hide', userId)}</tg-button><tg-button type='callback_data' style='{'success' if user['medalForShow'] is None else 'primary'}' data='setMedal.{userId}.null'>{await strings.t('settings.medals.random', userId)}</tg-button></tg-button-row>")
    else:
        kb.append(await strings.t("settings.medals.emptyMedalsList", userId=userId))

    if fonts_list:
        chosen_font = str(user.get("fontForShow", "0") or "0")
        active_alphabet = fonts_cfg[chosen_font].get("alphabet") if (chosen_font in fonts_cfg and chosen_font in [str(f) for f in fonts_list]) else None

        kb.append("<hr/>")
        if active_alphabet:
            preview_name = utils.formatNameWithAlphabet(
                userName or str(userId),
                userId,
                active_alphabet,
                translit=user.get("translitMedalFont", False),
            )
            kb.append(f"<blockquote><p>{await strings.t('settings.medals.fontPreview', userId, preview=preview_name)}</p></blockquote>")

        font_btns = []
        for f_id in fonts_list:
            alph = fonts_cfg[str(f_id)].get("alphabet", {})
            letter_a = alph.get("a", "А")
            is_active = chosen_font == str(f_id)
            font_btns.append(f"<tg-button type='callback_data' style='{'success' if is_active else 'danger'}' data='setFont.{userId}.{f_id}'>{letter_a}</tg-button>")
        is_no_font = active_alphabet is None
        font_btns.append(f"<tg-button type='callback_data' style='{'success' if is_no_font else 'danger'}' data='setFont.{userId}.0'>А</tg-button>")

        for row in utils.splitList(font_btns, 5):
            if row:
                kb.append(f"<tg-button-row>{''.join(row)}</tg-button-row>")

        if active_alphabet:
            kb.append(f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('settings.medals.translitFont', userId), callback_data=f'toggleMedalTranslit.{userId}', state=user.get('translitMedalFont', False))}</tg-button-row>")

    return "".join(kb)

async def getLangButtons(userId: int, chatId: int = None, isChat: bool = False):
    availableLangs = config["availableLangs"]
    langsList = []
    if isChat:
        data = await _ensureChat(chatId)
    else:
        data = await _ensureUser(userId)

    for i in availableLangs:
        name = await strings.t("_name", lang=i, percent=(round(strings.countKeys(langs[i]) / strings.keysCount * 100)))
        text = f"{name}"
        callback = f'{"setLang" if not isChat else "setChatLang"}.{userId}.{i}'
        langsList.append({"text": text, "callback": callback, "style": "success" if data['lang'] == i else "danger"})

    buttons = utils.splitList(langsList, 5)
    kb = []
    for i in buttons:
        text = []
        for a in i:
            text.append(f"<tg-button type='callback_data' style='{a['style']}' data='{a['callback']}'>{a['text']}</tg-button>")
        kb.append(f"<tg-button-row>{''.join(text)}</tg-button-row>")

    return "".join(kb)

async def getCloseButton(userId: int, data: str = "deleteMessage", style: str = "danger"):
    if data == "deleteMessage":
        data = f"deleteMessage.{userId}"
    return f"<tg-button-row align='left'><tg-button type='callback_data' style='{style}' data='{data}'>{await strings.t('settings.closeButton', userId)}</tg-button></tg-button-row>"

async def getBackButton(userId: int, data: str, style: str = "primary"):
    return f"<tg-button-row><tg-button type='callback_data' style='{style}' data='{data}'>{await strings.t('settings.backButton', userId)}</tg-button></tg-button-row>"

async def getTopicIdInputButtons(userId: int, removeData: str, cancelData: str):
    removeButton = f"<tg-button-row><tg-button type='callback_data' style='primary' data='{removeData}'>{await strings.t('settings.removeTopicId', userId)}</tg-button></tg-button-row>"
    cancelButton = f"<tg-button-row><tg-button type='callback_data' style='danger' data='{cancelData}'>{await strings.t('common.cancelButton', userId)}</tg-button></tg-button-row>"
    return removeButton + cancelButton

async def getChatSettings(chatId, userId, page: int = 1):
    chat = await _ensureChat(chatId)
    all_buttons = [
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='chatLanguageSettings.{userId}'>{await strings.t('settings.chatSettings.lang.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='commandSettings.{userId}.1'>{await strings.t('settings.chatSettings.commands.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='changeWelcome.{userId}'>{await strings.t('settings.chatSettings.welcome', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='changeFarewell.{userId}'>{await strings.t('settings.chatSettings.farewell', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='changeWarnLimit.{userId}'>{await strings.t('settings.chatSettings.warnLimit', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='botLinksDetectorSettings.{userId}'>{await strings.t('settings.chatSettings.botLinkDetector', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='wordFilterSettings.{userId}'>{await strings.t('settings.chatSettings.wordFilter.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='rpCommandsSettings.{userId}.1'>{await strings.t('settings.chatSettings.rpCommands.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='notesSettings.{userId}.1'>{await strings.t('settings.chatSettings.notes.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='captchaSettings.{userId}'>{await strings.t('settings.chatSettings.captcha', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='systemMessagesSettings.{userId}'>{await strings.t('settings.chatSettings.systemMessages', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='ayugramSettings.{userId}'>{await strings.t('settings.chatSettings.ayugram.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='antispamSettings.{userId}'>{await strings.t('settings.chatSettings.antispam', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.chatSettings.news", userId), callback_data=f"setDataChat.{userId}.news.{page}", state=chat["news"])),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.chatSettings.speechToText", userId), callback_data=f"setDataChat.{userId}.speechToText.{page}", state=chat["speechToText"])),
    ]
    split_pages = utils.splitList(all_buttons, 5)
    pagesCount = len(split_pages)
    page = max(1, min(page, pagesCount))
    pages = list(split_pages[page - 1])

    pagesButtons = []
    if page > 1:
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='chatSettings.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")

    pagesButtons.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page} / {pagesCount}</tg-button>")

    if page < pagesCount:
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='chatSettings.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")

    pages = pages + ["<tg-button-row>" + "".join(pagesButtons) + "</tg-button-row>"]

    return " ".join(pages)


async def getUserSettings(userId: int, page: int = 1):
    user = await _ensureUser(userId)
    all_buttons = [
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='languageSettings.{userId}'>{await strings.t('settings.privateSettings.lang.button', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='nowPlayingSettings.{userId}'>{await strings.t('settings.privateSettings.music', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='steamSettings.{userId}'>{await strings.t('settings.privateSettings.steam', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=f"<tg-button type='callback_data' style='{pageStyle}' data='medals.{userId}'>{await strings.t('settings.privateSettings.medals', userId) + config['pageSymbol']}</tg-button>"),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.privateSettings.speechToText", userId), callback_data=f"setDataPrivate.{userId}.speechToText.{page}", state=user["speechToText"])),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.privateSettings.news", userId), callback_data=f"setDataPrivate.{userId}.news.{page}", state=user["news"])),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.privateSettings.rp", userId), callback_data=f"setDataPrivate.{userId}.rp.{page}", state=user["rp"])),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.privateSettings.notifications", userId), callback_data=f"setDataPrivate.{userId}.notification.{page}", state=user["notification"])),
        "<tg-button-row>{button}</tg-button-row>".format(button=getToogleButton(userId=userId, text=await strings.t("settings.privateSettings.compact", userId), callback_data=f"setDataPrivate.{userId}.compact.{page}", state=user["compact"])),
    ]
    split_pages = utils.splitList(all_buttons, 5)
    pagesCount = len(split_pages)
    page = max(1, min(page, pagesCount))
    pages = list(split_pages[page - 1])

    pagesButtons = []
    if page > 1:
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='privateSettings.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")

    pagesButtons.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page} / {pagesCount}</tg-button>")

    if page < pagesCount:
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='privateSettings.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")

    pages = pages + ["<tg-button-row>" + "".join(pagesButtons) + "</tg-button-row>"]
    return "".join(pages)

async def getNowPlayingSettingsKb(userId: int):
    user = await _ensureUser(userId)
    provider = user.get("musicProvider", "lastfm")
    buttons = []

    sp_style = "success" if provider == "spotify" else "danger"
    lf_style = "success" if provider == "lastfm" else "danger"
    ym_style = "success" if provider == "yandex" else "danger"
    buttons.append(
        "<tg-button-row>"
        f"<tg-button type='callback_data' style='{sp_style}' data='setMusicProvider.{userId}.spotify'><tg-emoji emoji-id='5215574165595139507'>🎶</tg-emoji> Spotify</tg-button>"
        f"<tg-button type='callback_data' style='{lf_style}' data='setMusicProvider.{userId}.lastfm'><tg-emoji emoji-id='5215690692352847549'>🙏</tg-emoji> Last.FM</tg-button>"
        f"<tg-button type='callback_data' style='{ym_style}' data='setMusicProvider.{userId}.yandex'><tg-emoji emoji-id='5429370800002084198'>🎧</tg-emoji> Yandex Music</tg-button>"
        "</tg-button-row>"
    )

    buttons.append(
        "<tg-button-row>{button}</tg-button-row>".format(
            button=getToogleButton(
                userId=userId,
                text=await strings.t("switches.showOnInfo", userId),
                callback_data=f"changeNowPlayingShowOnInfoStatus.{userId}",
                state=user.get("nowPlayingShowOnInfo", True),
            )
        )
    )

    if provider == "spotify":
        if user.get("spotifyAccessToken") is not None:
            buttons.append(
                f"<tg-button-row><tg-button type='switch_inline_query_current_chat' style='{pageStyle}'>{await strings.t('settings.musicSettings.test', userId)}</tg-button></tg-button-row>"
            )
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='danger' data='unconnectNPAccount.{userId}.spotify'>{await strings.t('settings.musicSettings.unlinkSpotify', userId)}</tg-button></tg-button-row>"
            )
        else:
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='success' data='connectNPAccount.{userId}.spotify'>{await strings.t('settings.musicSettings.linkSpotify', userId)}</tg-button></tg-button-row>"
            )
    elif provider == "yandex":
        if user.get("yandexAccessToken") is not None:
            buttons.append(
                f"<tg-button-row><tg-button type='switch_inline_query_current_chat' style='{pageStyle}'>{await strings.t('settings.musicSettings.test', userId)}</tg-button></tg-button-row>"
            )
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='danger' data='unconnectNPAccount.{userId}.yandex'>{await strings.t('settings.musicSettings.unlinkYandex', userId)}</tg-button></tg-button-row>"
            )
        else:
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='success' data='connectNPAccount.{userId}.yandex'>{await strings.t('settings.musicSettings.linkYandex', userId)}</tg-button></tg-button-row>"
            )
    else:
        if user.get("nowPlayingName") is not None:
            buttons.append(
                f"<tg-button-row><tg-button type='switch_inline_query_current_chat' style='{pageStyle}'>{await strings.t('settings.musicSettings.test', userId)}</tg-button></tg-button-row>"
            )
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='primary' data='connectNPAccount.{userId}.lastfm'>{await strings.t('settings.musicSettings.changeLastfm', userId)}</tg-button></tg-button-row>"
            )
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='danger' data='unconnectNPAccount.{userId}.lastfm'>{await strings.t('settings.musicSettings.unlinkLastfm', userId)}</tg-button></tg-button-row>"
            )
        else:
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='success' data='connectNPAccount.{userId}.lastfm'>{await strings.t('settings.musicSettings.linkLastfm', userId)}</tg-button></tg-button-row>"
            )

    return "".join(buttons)

def getToogleButton(userId: int, text: str, callback_data: str, state: bool) -> str:
    return f"<tg-button type='callback_data' style='{'success' if state else 'danger'}' data='{callback_data}'>{text + config['toggleText'].format('<tg-emoji emoji-id=\"5404633274435797429\">⚪️</tg-emoji>')}</tg-button>"

async def getAdminDataMenu(scope: str, targetId: int | None, data: dict, page: int = 0) -> str:
    keys = list(data)
    pageSize = 12
    pageCount = max(1, (len(keys) + pageSize - 1) // pageSize)
    page = max(0, min(page, pageCount - 1))
    start = page * pageSize
    prefix = {"user": "adminUser", "chat": "adminChat", "config": "adminConfig"}[scope]
    title = (
        f"Управление данными пользователя <code>{targetId}</code>" if scope == "user"
        else f"Настройки чата <code>{targetId}</code>" if scope == "chat"
        else "Управление конфигом"
    )

    buttons = [f"<b>{title}</b>"]
    for index in range(start, min(start + pageSize, len(keys))):
        key = keys[index]
        value = data[key]
        if any(secret in str(key).lower() for secret in ("token", "apikey", "secret", "password")):
            valuePreview = '"••••••"'
        else:
            valuePreview = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
        if len(valuePreview) > 48:
            valuePreview = valuePreview[:45] + "..."
        valueType = type(value).__name__
        callbackData = f"{prefix}Key.{targetId}.{index}" if scope in ("user", "chat") else f"{prefix}Key.{index}"
        label = f"{key} · {valueType} · {valuePreview}"
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='link' data='{callbackData}'>{html.escape(label)}</tg-button></tg-button-row>"
        )

    pageData = (
        f"{prefix}Page.{targetId}.{page}" if scope in ("user", "chat")
        else f"{prefix}Page.{page}"
    )
    navigation = []
    if page > 0:
        navigation.append(
            f"<tg-button type='callback_data' style='primary' data='{pageData.rsplit('.', 1)[0]}.{page - 1}'>← Назад</tg-button>"
        )
    navigation.append(
        f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page + 1}/{pageCount}</tg-button>"
    )
    if page + 1 < pageCount:
        navigation.append(
            f"<tg-button type='callback_data' style='primary' data='{pageData.rsplit('.', 1)[0]}.{page + 1}'>Далее →</tg-button>"
        )
    buttons.append(f"<tg-button-row>{''.join(navigation)}</tg-button-row>")
    buttons.append("<tg-button-row><tg-button type='callback_data' style='danger' data='adminClose'>Закрыть</tg-button></tg-button-row>")
    return "\n".join(buttons)

async def getAdminDataDetail(scope: str, targetId: int | None, key: str, value, index: int) -> str:
    prefix = {"user": "adminUser", "chat": "adminChat", "config": "adminConfig"}[scope]
    title = (
        f"Данные пользователя <code>{targetId}</code>" if scope == "user"
        else f"Настройка чата <code>{targetId}</code>" if scope == "chat"
        else "Настройка конфига"
    )
    valueText = json.dumps(value, ensure_ascii=False, indent=2, default=str)
    editData = f"{prefix}Edit.{targetId}.{index}" if scope in ("user", "chat") else f"{prefix}Edit.{index}"
    page = index // 12
    backData = f"{prefix}Page.{targetId}.{page}" if scope in ("user", "chat") else f"{prefix}Page.{page}"
    return (
        f"<b>{title}</b>\n"
        f"<b>{html.escape(key)}</b> · <code>{type(value).__name__}</code>\n"
        f"<pre>{html.escape(valueText)}</pre>\n"
        f"<tg-button-row><tg-button type='callback_data' style='primary' data='{editData}'>Редактировать</tg-button></tg-button-row>\n"
        f"<tg-button-row><tg-button type='callback_data' style='link' data='{backData}'>← К списку</tg-button></tg-button-row>"
    )

async def getAdminDataEditPrompt(scope: str, targetId: int | None, key: str, index: int, value, error: str | None = None) -> str:
    prefix = {"user": "adminUser", "chat": "adminChat", "config": "adminConfig"}[scope]
    cancelData = f"{prefix}CancelEdit.{targetId}.{index}" if scope in ("user", "chat") else f"{prefix}CancelEdit.{index}"
    title = (
        f"Редактирование данных пользователя <code>{targetId}</code>" if scope == "user"
        else f"Редактирование настроек чата <code>{targetId}</code>" if scope == "chat"
        else "Редактирование конфига"
    )
    prompt = f"<b>{title}</b>\nПараметр: <code>{html.escape(key)}</code> · тип: <code>{type(value).__name__}</code>"
    if value is None or isinstance(value, (list, dict)):
        prompt += "\nОтправьте новое значение как JSON."
    else:
        prompt += "\nОтправьте новое значение сообщением."
    if error:
        prompt += f"\n\n<b>Ошибка:</b> {html.escape(error)}"
    return (
        f"{prompt}\n"
        f"<tg-button-row><tg-button type='callback_data' style='link' data='{cancelData}'>Отмена</tg-button></tg-button-row>"
    )


async def getStartButtons(userId: int, isPm: bool = False):
    from bot import bot
    me = await bot.me()
    rows = [
        [
            InlineKeyboardButton(text=await strings.t("settings.privateSettingsButton", userId) + config["pageSymbol"], callback_data=f"privateSettings.{userId}.1")
        ],
        [
            InlineKeyboardButton(text=await strings.t("antispam.button", userId) + config["pageSymbol"], callback_data=f"antispamInfo.{userId}"),
            InlineKeyboardButton(text=await strings.t("common.eulaButton", userId), url="https://telegra.ph/Gardi--Pravila-i-Konfidencialnost-01-28")
        ],
    ]
    if isPm:
        rows.append([
            InlineKeyboardButton(text=await strings.t("common.addToGroup", userId) + config["pageSymbol"], url=f"https://t.me/{me.username}?startgroup&admin=promote_members+edit_messages+pin_messages")
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def getLanguageSettings(userId: int, chatId: int = 0, isChat: bool = False):
    availableLangs = config["availableLangs"]
    data = (await _ensureChat(chatId)) if isChat else (await _ensureUser(userId))
    buttons = []
    for i in availableLangs:
        name = await strings.t("_name", lang=i, percent=(round(strings.countKeys(langs[i]) / strings.keysCount * 100)))
        callback = f'{"setChatLang" if isChat else "setLang"}.{userId}.{i}'
        style = "success" if data["lang"] == i else "danger"
        buttons.append(f"<tg-button type='callback_data' style='{style}' data='{callback}'>{name}</tg-button>")
    rows = [
        f"<tg-button-row>{''.join(buttons[index:index + 2])}</tg-button-row>"
        for index in range(0, len(buttons), 2)
    ]
    rows.append(await getBackButton(userId, f"{'chatSettings' if isChat else 'privateSettings'}.{userId}.1"))
    return "".join(rows)

async def getCommandsSettings(userId: int, chatId: int, page: int):
    pages = utils.splitList(config["chatCommandsList"], 7)
    page = max(1, min(page, len(pages)))
    buttons = []
    chat = await _ensureChat(chatId)
    for i in pages[page - 1]:
        toggle = getToogleButton(userId=userId, text=await strings.t(f"switches.{i}", userId), callback_data=f"setCommand.{userId}.{i}.{page}", state=chat["commands"].get(i, True))
        buttons.append(f"<tg-button-row>{toggle}</tg-button-row>")

    pagesButtons = []
    if page > 1:
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='commandSettings.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")
    pagesButtons.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page}/{len(pages)}</tg-button>")

    if page < len(pages):
        pagesButtons.append(f"<tg-button type='callback_data' style='primary' data='commandSettings.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")
    buttons.append(f"<tg-button-row>{''.join(pagesButtons)}</tg-button-row>")
    return "".join(buttons)

async def newWelcomeButtons(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [f"<tg-button-row><tg-button type='callback_data' style='primary' data='setWelcome.{userId}'>{await strings.t('common.changeButton' if chat['welcomeText'] is not None else 'common.setButton', userId)}</tg-button></tg-button-row>"]
    if chat["welcomeText"] is not None:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='setWelcomeTopicId.{userId}.{chatId}'>{await strings.t('settings.changeTopicId' if chat['welcomeMessageThreadId'] is not None else 'settings.sendToTopic', userId)}</tg-button></tg-button-row>")
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='previewDataText.{userId}.welcomeText'>{await strings.t('common.previewButton', userId)}</tg-button></tg-button-row>")
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='danger' data='resetWelcomeText.{userId}.{chatId}'>{await strings.t('common.disableButton', userId)}</tg-button></tg-button-row>")
    return "".join(buttons)

async def newFarewellButtons(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [f"<tg-button-row><tg-button type='callback_data' style='primary' data='setFarewell.{userId}'>{await strings.t('common.changeButton' if chat['farewellText'] is not None else 'common.setButton', userId)}</tg-button></tg-button-row>"]
    if chat["farewellText"] is not None:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='setFarewellTopicId.{userId}.{chatId}'>{await strings.t('settings.changeTopicId' if chat['farewellMessageThreadId'] is not None else 'settings.sendToTopic', userId)}</tg-button></tg-button-row>")
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='previewDataText.{userId}.farewellText'>{await strings.t('common.previewButton', userId)}</tg-button></tg-button-row>")
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='danger' data='resetFarewellText.{userId}.{chatId}'>{await strings.t('common.disableButton', userId)}</tg-button></tg-button-row>")
    return "".join(buttons)

async def getCaptchaKb(userId: int, chatId: int, captchaId: int):
    captchaButtons = [
        [InlineKeyboardButton(text="💅", callback_data=f"captcha.{userId}.{chatId}.1.{captchaId}")],
        [InlineKeyboardButton(text="🐛", callback_data=f"captcha.{userId}.{chatId}.2.{captchaId}")],
        [InlineKeyboardButton(text="📸", callback_data=f"captcha.{userId}.{chatId}.3.{captchaId}")],
        [InlineKeyboardButton(text="🥀", callback_data=f"captcha.{userId}.{chatId}.4.{captchaId}")],
        [InlineKeyboardButton(text="🪵", callback_data=f"captcha.{userId}.{chatId}.5.{captchaId}")],
        [InlineKeyboardButton(text="😃", callback_data=f"captcha.{userId}.{chatId}.6.{captchaId}")],
        [InlineKeyboardButton(text="⭐", callback_data=f"captcha.{userId}.{chatId}.7.{captchaId}")],
        [InlineKeyboardButton(text="🎁", callback_data=f"captcha.{userId}.{chatId}.8.{captchaId}")]
    ]
    random.shuffle(captchaButtons)
    kb = [[captchaButtons[0][0], captchaButtons[1][0], captchaButtons[2][0], captchaButtons[3][0]],
          [captchaButtons[4][0], captchaButtons[5][0], captchaButtons[6][0], captchaButtons[7][0]]]
    return InlineKeyboardMarkup(inline_keyboard=kb)


async def getAntispamKb(spammerId: int, userId: int):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Забанить", callback_data=f"banAntispam.{spammerId}", icon_custom_emoji_id="5240173921495428441", style="danger"),
            InlineKeyboardButton(text="Пощадить", callback_data=f"deleteMessage.{userId}", icon_custom_emoji_id="5413883517299867506", style="success")
        ]
    ])
    return kb

async def getBotLinksDetectorKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [f"<tg-button-row><tg-button type='callback_data' style='{'danger' if chat['botLinkDetector'] else 'success'}' data='changeBotLinkDetectorStatus.{userId}'>{await strings.t('common.turnOff' if chat['botLinkDetector'] else 'common.turnOn', userId)}</tg-button></tg-button-row>"]
    if chat["botLinkDetector"]:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='changeBotLinksDetectorAction.{userId}'>{await strings.t('moderation.bldActionSettings', userId)}</tg-button></tg-button-row>")
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='changeBotLinksDetectorTime.{userId}'>{await strings.t('moderation.bldTimeSettings', userId)}</tg-button></tg-button-row>")
    return "".join(buttons)

async def generateBldActionsList(userId: int, chatId: int):
    availableActions = ["mute", "ban", "warn", "deleteMsg"]
    actionsList = []
    chat = await _ensureChat(chatId)

    for i in availableActions:
        text = f"{await strings.t(f'moderation.bldActions.{i}', userId)}{config['toggleText'].format('✅' if chat['botLinkDetectorAction'][0] == i else '❌')}"
        callback = f'setBldAction.{userId}.{i}'
        actionsList.append(f"<tg-button-row><tg-button type='callback_data' style='{'success' if chat['botLinkDetectorAction'][0] == i else 'danger'}' data='{callback}'>{text}</tg-button></tg-button-row>")
    return "".join(actionsList)

async def getSteamSettings(userId: int):
    user = await _ensureUser(userId)
    buttons = []
    if user["steamAccountId"] is not None:
        toggle = getToogleButton(userId=userId, text=await strings.t("switches.showOnInfo", userId), callback_data=f"changeSteamShowOnInfoStatus.{userId}", state=user["showSteamGameOnInfo"])
        buttons.append(f"<tg-button-row>{toggle}</tg-button-row>")
    buttons.append(f"<tg-button-row><tg-button type='callback_data' style='{'danger' if user['steamAccountId'] else 'success'}' data='{'resetSteamAccountId' if user['steamAccountId'] else 'setSteamAccountId'}.{userId}'>{await strings.t('settings.steam.unlink' if user['steamAccountId'] else 'settings.steam.link', userId) + config['pageSymbol']}</tg-button></tg-button-row>")
    if user["steamAccountId"] is not None:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='{'danger' if user['steamApiKey'] else 'success'}' data='{'resetSteamApiKey' if user['steamApiKey'] else 'setSteamApiKey'}.{userId}'>{await strings.t('settings.steam.rmApi' if user['steamApiKey'] else 'settings.steam.setApi', userId) + config['pageSymbol']}</tg-button></tg-button-row>")
    return "".join(buttons)

async def getWarnLimitSettingsKb(userId: int):
    return (
        f"<tg-button-row><tg-button type='callback_data' style='danger' data='setWarnLimit.{userId}.minus'><tg-emoji emoji-id=\"5429404287862065777\">〰️</tg-emoji></tg-button>"
        f"<tg-button type='callback_data' style='success' data='setWarnLimit.{userId}.plus'><tg-emoji emoji-id=\"5431757929940273672\">➕</tg-emoji></tg-button></tg-button-row>"
    )

async def captchaSettingsKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('captcha.button', userId), callback_data=f'changeCaptcha.{userId}', state=chat['captcha'])}</tg-button-row>"]
    if chat["captcha"]:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='setCaptchaTopicId.{userId}.{chatId}'>{await strings.t('settings.changeTopicId' if chat['captchaMessageThreadId'] is not None else 'settings.sendToTopic', userId)}</tg-button></tg-button-row>")
    return "".join(buttons)

async def systemMessagesSettingsKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('settings.systemMessagesButton', userId), callback_data=f'changeSystemMessages.{userId}', state=chat['systemMessages'])}</tg-button-row>"]
    if chat["systemMessages"]:
        buttons.append(f"<tg-button-row><tg-button type='callback_data' style='link' data='setSystemMessagesTopicId.{userId}'>{await strings.t('settings.changeTopicId' if chat['systemMessagesThreadId'] is not None else 'settings.sendToTopic', userId)}</tg-button></tg-button-row>")
    return "".join(buttons)

async def ayugramSettingsKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [
        f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('settings.chatSettings.ayugram.deleteDeletedReplies', userId), callback_data=f'changeAyugramDeleteDeletedReplies.{userId}', state=chat.get('ayugramDeleteDeletedReplies', True))}</tg-button-row>"
    ]
    return "".join(buttons)


async def antispamSettingsKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    buttons = [
        f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('settings.chatSettings.antispamScreen.botAntispam', userId), callback_data=f'toggleBotAntispam.{userId}', state=chat.get('antispam', True))}</tg-button-row>",
        f"<tg-button-row>{getToogleButton(userId=userId, text=await strings.t('settings.chatSettings.antispamScreen.casAntispam', userId), callback_data=f'toggleCasAntispam.{userId}', state=chat.get('casAntispam', False))}</tg-button-row>",
    ]
    return "".join(buttons)


async def getRpCommandsSettingsKb(userId: int, chatId: int, page: int = 1):
    chat = await _ensureChat(chatId)
    rp_cmds = list((chat.get("rpCommands") or {}).items())
    buttons = [
        f"<tg-button-row><tg-button type='callback_data' style='success' data='addRpCommandPrompt.{userId}'>{await strings.t('settings.chatSettings.rpCommands.addButton', userId)}</tg-button></tg-button-row>"
    ]
    if rp_cmds:
        pages = utils.splitList(rp_cmds, 6)
        page = max(1, min(page, len(pages)))
        for idx, (cmd_name, cmd_data) in enumerate(pages[page - 1]):
            global_idx = (page - 1) * 6 + idx
            emoji = cmd_data.get("emoji", "🎭") if isinstance(cmd_data, dict) else "🎭"
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='primary' data='viewRpCmd.{userId}.{global_idx}.{page}'>{emoji} {html.escape(str(cmd_name))}</tg-button></tg-button-row>"
            )
        if len(pages) > 1:
            nav = []
            if page > 1:
                nav.append(f"<tg-button type='callback_data' style='primary' data='rpCommandsSettings.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")
            nav.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page}/{len(pages)}</tg-button>")
            if page < len(pages):
                nav.append(f"<tg-button type='callback_data' style='primary' data='rpCommandsSettings.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")
            buttons.append(f"<tg-button-row>{''.join(nav)}</tg-button-row>")
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='danger' data='clearAllRpCommands.{userId}'>{await strings.t('settings.chatSettings.rpCommands.clearAllButton', userId)}</tg-button></tg-button-row>"
        )
    return "".join(buttons)


async def getRpCommandDetailKb(userId: int, idx: int, page: int = 1):
    return (
        f"<tg-button-row><tg-button type='callback_data' style='primary' data='editRpCmd.{userId}.{idx}.{page}'>{await strings.t('common.changeButton', userId)}</tg-button></tg-button-row>"
        f"<tg-button-row><tg-button type='callback_data' style='danger' data='deleteRpCmd.{userId}.{idx}.{page}'>{await strings.t('settings.chatSettings.rpCommands.deleteButton', userId)}</tg-button></tg-button-row>"
    )


async def getWordFilterKb(userId: int, chatId: int):
    chat = await _ensureChat(chatId)
    enabled = chat.get("bannedWordsEnabled", False)
    buttons = [
        f"<tg-button-row><tg-button type='callback_data' style='{'danger' if enabled else 'success'}' data='toggleWordFilter.{userId}'>{await strings.t('common.turnOff' if enabled else 'common.turnOn', userId)}</tg-button></tg-button-row>",
        f"<tg-button-row><tg-button type='callback_data' style='success' data='addWordFilterPrompt.{userId}'>{await strings.t('settings.chatSettings.wordFilter.addButton', userId)}</tg-button></tg-button-row>",
    ]
    words = chat.get("bannedWords") or []
    if words:
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='primary' data='wordFilterList.{userId}.1'>{await strings.t('settings.chatSettings.wordFilter.listButton', userId)} ({len(words)})</tg-button></tg-button-row>"
        )
    if enabled:
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='link' data='changeWordFilterAction.{userId}'>{await strings.t('moderation.bldActionSettings', userId)}</tg-button></tg-button-row>"
        )
        if (chat.get("bannedWordsAction") or ["deleteMsg", 1800])[0] in ("mute", "ban", "warn"):
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='link' data='changeWordFilterTime.{userId}'>{await strings.t('moderation.bldTimeSettings', userId)}</tg-button></tg-button-row>"
            )
    return "".join(buttons)


async def getWordFilterListKb(userId: int, chatId: int, page: int = 1):
    chat = await _ensureChat(chatId)
    words = list(chat.get("bannedWords") or [])
    buttons = []
    if words:
        pages = utils.splitList(words, 6)
        page = max(1, min(page, len(pages)))
        for idx, word in enumerate(pages[page - 1]):
            global_idx = (page - 1) * 6 + idx
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='danger' data='delWordFilter.{userId}.{global_idx}.{page}'>🗑 {html.escape(str(word))}</tg-button></tg-button-row>"
            )
        if len(pages) > 1:
            nav = []
            if page > 1:
                nav.append(f"<tg-button type='callback_data' style='primary' data='wordFilterList.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")
            nav.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page}/{len(pages)}</tg-button>")
            if page < len(pages):
                nav.append(f"<tg-button type='callback_data' style='primary' data='wordFilterList.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")
            buttons.append(f"<tg-button-row>{''.join(nav)}</tg-button-row>")
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='danger' data='clearWordFilter.{userId}'>{await strings.t('settings.chatSettings.wordFilter.clearAllButton', userId)}</tg-button></tg-button-row>"
        )
    return "".join(buttons)


async def generateWordFilterActionsList(userId: int, chatId: int):
    availableActions = ["deleteMsg", "warn", "mute", "ban"]
    actionsList = []
    chat = await _ensureChat(chatId)
    cur_action = (chat.get("bannedWordsAction") or ["deleteMsg", 1800])[0]
    for i in availableActions:
        text = f"{await strings.t(f'moderation.bldActions.{i}', userId)}{config['toggleText'].format('✅' if cur_action == i else '❌')}"
        callback = f"setWordFilterAction.{userId}.{i}"
        actionsList.append(f"<tg-button-row><tg-button type='callback_data' style='{'success' if cur_action == i else 'danger'}' data='{callback}'>{text}</tg-button></tg-button-row>")
    return "".join(actionsList)


async def getNotesSettingsKb(userId: int, chatId: int, page: int = 1):
    chat = await _ensureChat(chatId)
    notes = list((chat.get("notes") or {}).items())
    buttons = [
        f"<tg-button-row><tg-button type='callback_data' style='success' data='addNotePrompt.{userId}'>{await strings.t('settings.chatSettings.notes.addButton', userId)}</tg-button></tg-button-row>"
    ]
    if notes:
        pages = utils.splitList(notes, 6)
        page = max(1, min(page, len(pages)))
        for idx, (note_name, _) in enumerate(pages[page - 1]):
            global_idx = (page - 1) * 6 + idx
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='primary' data='viewNote.{userId}.{global_idx}.{page}'>📌 #{html.escape(str(note_name))}</tg-button></tg-button-row>"
            )
        if len(pages) > 1:
            nav = []
            if page > 1:
                nav.append(f"<tg-button type='callback_data' style='primary' data='notesSettings.{userId}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>")
            nav.append(f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page}/{len(pages)}</tg-button>")
            if page < len(pages):
                nav.append(f"<tg-button type='callback_data' style='primary' data='notesSettings.{userId}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>")
            buttons.append(f"<tg-button-row>{''.join(nav)}</tg-button-row>")
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='danger' data='clearAllNotes.{userId}'>{await strings.t('settings.chatSettings.notes.clearAllButton', userId)}</tg-button></tg-button-row>"
        )
    return "".join(buttons)


async def getNoteDetailKb(userId: int, idx: int, page: int = 1):
    return (
        f"<tg-button-row><tg-button type='callback_data' style='primary' data='editNote.{userId}.{idx}.{page}'>{await strings.t('common.changeButton', userId)}</tg-button></tg-button-row>"
        f"<tg-button-row><tg-button type='callback_data' style='danger' data='deleteNote.{userId}.{idx}.{page}'>{await strings.t('settings.chatSettings.notes.deleteButton', userId)}</tg-button></tg-button-row>"
    )

async def getShopMenuKb(userId: int):
    buttons = [
        f"<tg-button-row><tg-button type='callback_data' style='{pageStyle}' data='shopCat.{userId}.medals.1'>{await strings.t('shop.categories.medals', userId) + config['pageSymbol']}</tg-button></tg-button-row>",
        f"<tg-button-row><tg-button type='callback_data' style='{pageStyle}' data='shopCat.{userId}.fonts.1'>{await strings.t('shop.categories.fonts', userId) + config['pageSymbol']}</tg-button></tg-button-row>",
        f"<tg-button-row><tg-button type='callback_data' style='{pageStyle}' data='shopCat.{userId}.cookies.1'>{await strings.t('shop.categories.cookies', userId) + config['pageSymbol']}</tg-button></tg-button-row>",
        f"<tg-button-row><tg-button type='callback_data' style='{pageStyle}' data='shopCat.{userId}.diamonds.1'>{await strings.t('shop.categories.diamonds', userId) + config['pageSymbol']}</tg-button></tg-button-row>",
    ]
    for item in config.get("shopItems", []):
        if item.get("item", [None, None])[1] == "ingredients":
            promo_label = await strings.t(
                "shop.promoIngredients",
                userId,
                item=config["shopLocales"][item["title"]],
                price=utils.formatItemCost(item["cost"]),
            )
            buttons.append(
                f"<tg-button-row><tg-button type='callback_data' style='success' data='buyItem.{userId}.{item['id']}.menu.1'>{promo_label}</tg-button></tg-button-row>"
            )
            break
    return "".join(buttons)


async def getShopCategoryKb(userId: int, category: str, page: int):
    items = [i for i in config.get("shopItems", []) if i.get("item", [None, None])[1] == category]
    pages = utils.splitList(items, 7) or [[]]
    page = max(1, min(page, len(pages)))
    buttons = []
    for i in pages[page - 1]:
        title = config["shopLocales"][i["title"]] + " ~ " + utils.formatItemCost(i["cost"])
        buttons.append(
            f"<tg-button-row><tg-button type='callback_data' style='primary' data='buyItem.{userId}.{i.get('id', '0')}.{category}.{page}'>{title}</tg-button></tg-button-row>"
        )

    if len(pages) > 1:
        pagesButtons = []
        if page > 1:
            pagesButtons.append(
                f"<tg-button type='callback_data' style='primary' data='shopCat.{userId}.{category}.{page - 1}'>{await strings.t('common.prevButton', userId)}</tg-button>"
            )
        pagesButtons.append(
            f"<tg-button type='callback_data' style='link' data='skip@okDa'>{page}/{len(pages)}</tg-button>"
        )
        if page < len(pages):
            pagesButtons.append(
                f"<tg-button type='callback_data' style='primary' data='shopCat.{userId}.{category}.{page + 1}'>{await strings.t('common.nextButton', userId)}</tg-button>"
            )
        buttons.append(f"<tg-button-row>{''.join(pagesButtons)}</tg-button-row>")

    return "".join(buttons)

async def getSpotifyButtons(userId: int, playing: bool = None) -> str:
    if playing is None:
        _, playing_status = await nowPlaying.currentMusicStatus(userId)
        playing = False if isinstance(playing_status, str) else bool(playing_status)

    pause_icon = "<tg-emoji emoji-id='5807945302124012062'>⏸</tg-emoji>" if playing else "<tg-emoji emoji-id='5807414083388971488'>▶️</tg-emoji>"
    pause_style = "danger" if playing else "success"

    return (
        "<tg-button-row>"
        f"<tg-button type='callback_data' style='primary' data='musicPrev.{userId}'><tg-emoji emoji-id='5323403051887775429'>⏮</tg-emoji></tg-button>"
        f"<tg-button type='callback_data' style='{pause_style}' data='musicPause.{userId}'>{pause_icon}</tg-button>"
        f"<tg-button type='callback_data' style='primary' data='musicNext.{userId}'><tg-emoji emoji-id='5323616095150566666'>⏭</tg-emoji></tg-button>"
        "</tg-button-row>"
    )


async def renderMusicCardText(userId: int, data: dict, bot=None) -> str:
    provider = data.get("provider") or "lastfm"
    photo_link = await nowPlaying.getMusicMediaSrc(userId, data, bot) if bot else (data.get("image") or nowPlaying.DEFAULT_COVER_URL)
    title = html.escape(str(data.get("title", "Unknown")))
    artist = html.escape(str(data.get("artist", "Unknown")))

    base_text = await strings.t(
        "nowPlaying.inlineText",
        userId,
        photoLink=photo_link,
        title=title,
        artist=artist,
    )
    if provider in ("spotify", "yandex"):
        buttons = await getSpotifyButtons(userId, playing=data.get("playing", True))
        return f"{base_text}\n{buttons}"
    return base_text


