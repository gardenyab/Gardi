from aiogram import F, Router, html, Bot
from aiogram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    InputRichMessageContent,
    InputRichMessage,
    BufferedInputFile,
    ChosenInlineResult,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from app.cache import config

import asyncio
import utils.data as dataManager
import utils.StringsManager as stringsManager
import utils.ErrorManager as errorManager
import utils.NowPlaying as nowPlaying
import utils.Steam as steamApi
import utils.buttons as Buttons
import utils.richMessage as richMessage
import utils as utils

router = Router()
strings = stringsManager.Localizer()


def _makeRichInlineContent(html_text: str):
    if richMessage.detectHtmlFormat(html_text) == "rich":
        patched_html, media_list = richMessage.prepareRichMedia(html_text)
        return InputRichMessageContent(rich_message=InputRichMessage(html=patched_html, media=media_list))
    return InputTextMessageContent(message_text=html_text, parse_mode="HTML")


async def _getFontBytes() -> bytes | None:
    return await nowPlaying.getFontBytes()


@router.chosen_inline_result(F.result_id == "steamCurrentGame")
async def handle_steam_game(chosen_result: ChosenInlineResult):
    inline_id = chosen_result.inline_message_id
    bot = chosen_result.bot
    userId = chosen_result.from_user.id
    if not inline_id:
        return
    user = dataManager.User(userId)
    await user.load()
    steam = steamApi.SteamApi(user.data["steamApiKey"] or config["defaultSteamApiKey"], user.data["steamAccountId"], userId)
    game = await steam.getCurrentGame()
    if game is None:
        return await bot.edit_message_text(
            text=await strings.t("steam.currentGameNone", userId),
            inline_message_id=inline_id,
            reply_markup=None,
        )

    data = await steam.getGameDetails(int(game["id"]))
    if not data:
        return await bot.edit_message_text(
            text=await strings.t("steam.gameError", userId),
            inline_message_id=inline_id,
            reply_markup=None,
        )
    try:
        logs_chat_id = config.get("logsChatId")
        text = await strings.t(
            "steam.currentGameInfo",
            userId,
            gameTitle=data["name"],
            description=data.get("short_description", ""),
        )
        image_url = data.get("header_image")
        cover_bytes = await utils.download_bytes(image_url)
        font_bytes = await _getFontBytes()
        banner_gen = steamApi.Banners(data["name"], data.get("short_description", "")[:25], cover_bytes, font_bytes)
        banner_io = await asyncio.to_thread(banner_gen.horizontal)
        photo_file = BufferedInputFile(banner_io.getvalue(), filename="nowplaying.png")
        tmp_msg = await bot.send_photo(
            chat_id=logs_chat_id,
            photo=photo_file,
            disable_notification=True,
        )
        new_file_id = tmp_msg.photo[-1].file_id
        await tmp_msg.delete()
        await bot.edit_message_text(
            text=f"<img src='tg://photo?id={new_file_id}'/>\n{text}",
            inline_message_id=inline_id,
            reply_markup=None,
        )
    except Exception:
        await bot.edit_message_text(
            text=await strings.t(
                "steam.currentGameInfo",
                userId,
                gameTitle=data.get("name", "Unknown"),
                description=data.get("short_description", ""),
            ),
            inline_message_id=inline_id,
            reply_markup=None,
        )


@router.chosen_inline_result(F.result_id == "steamApiKeyNotEntered")
async def handle_steam_cached(chosen_result: ChosenInlineResult):
    inline_id = chosen_result.inline_message_id
    bot = chosen_result.bot
    userId = chosen_result.from_user.id
    if not inline_id:
        return
    user = dataManager.User(userId)
    await user.load()
    data = user.data.get("steamCachedData") or {}
    if not data:
        steam = steamApi.SteamApi(user.data["steamApiKey"] or config["defaultSteamApiKey"], user.data["steamAccountId"], userId)
        data = await steam.getAccountInfo()
    text = await strings.t(
        "steam.accountInfo",
        userId,
        photoLink=data.get("avatarfull") or data.get("avatar", ""),
        personaName=data.get("personaname", "Unknown"),
        level=data.get("steam_level", 0),
        playerStatus=await strings.t(f"steam.status{data.get('personastate', 0)}", userId),
        createDate=data.get("timecreated", "Скрыто"),
        recentGames=data.get("recentGames", "Нет недавних игр"),
    ) + f"\n{await strings.t('inline.cachedDataDesc', userId, steamRequests=user.data['steamFreeAttempts'], totalFreeSteamRequests=config['steamFreeAttempts'])}"
    await bot.edit_message_text(
        text=text,
        inline_message_id=inline_id,
        reply_markup=None,
    )


@router.chosen_inline_result(F.result_id == "steamAccountInfo")
async def handle_steam_info(chosen_result: ChosenInlineResult):
    inline_id = chosen_result.inline_message_id
    bot = chosen_result.bot
    userId = chosen_result.from_user.id
    if not inline_id:
        return
    user = dataManager.User(userId)
    await user.load()
    steam = steamApi.SteamApi(user.data["steamApiKey"] or config["defaultSteamApiKey"], user.data["steamAccountId"], userId)
    data = await steam.getAccountInfo()
    text = await strings.t(
        "steam.accountInfo",
        userId,
        photoLink=data.get("avatarfull") or data.get("avatar", ""),
        personaName=data.get("personaname", "Unknown"),
        level=data.get("steam_level", 0),
        playerStatus=await strings.t(f"steam.status{data.get('personastate', 0)}", userId),
        createDate=data.get("timecreated", "Скрыто"),
        recentGames=data.get("recentGames", "Нет недавних игр"),
    )
    if not user.data["steamApiKey"]:
        user.data["steamFreeAttempts"] += 1
        await user.save()
    await bot.edit_message_text(
        text=text,
        inline_message_id=inline_id,
        reply_markup=None,
    )


@router.chosen_inline_result(F.result_id == "nowPlayingText")
async def handle_now_playing(chosen_result: ChosenInlineResult):
    inline_id = chosen_result.inline_message_id
    bot = chosen_result.bot
    userId = chosen_result.from_user.id
    if not inline_id:
        return

    user = dataManager.User(userId)
    await user.load()
    provider = user.data.get("musicProvider")
    allow_paused = provider in ("spotify", "yandex")
    data = await nowPlaying.fetchLastFmNp(userId, allowPaused=allow_paused)

    if data is None:
        return await bot.edit_message_text(
            text=await strings.t("nowPlaying.error", userId),
            inline_message_id=inline_id,
            reply_markup=None,
        )

    if not data.get("playing") and (not allow_paused or data.get("empty")):
        return await bot.edit_message_text(
            text=await strings.t("nowPlaying.nothingPlaying", userId),
            inline_message_id=inline_id,
            reply_markup=None,
        )

    try:
        card_text = await Buttons.renderMusicCardText(userId, data, bot=bot)
        await bot.edit_message_text(
            text=card_text,
            inline_message_id=inline_id,
            reply_markup=None,
        )
    except Exception as e:
        print(e)
        fallback_data = dict(data)
        fallback_data["image"] = data.get("image") or nowPlaying.DEFAULT_COVER_URL
        card_text = await Buttons.renderMusicCardText(userId, fallback_data, bot=None)
        await bot.edit_message_text(
            text=card_text,
            inline_message_id=inline_id,
            reply_markup=None,
        )


@router.inline_query()
async def inlineDataHandler(inline_query: InlineQuery, bot: Bot):
    userId = inline_query.from_user.id
    try:
        if inline_query.query != "":
            return await inline_query.answer([], cache_time=5, is_personal=True)

        user = dataManager.User(userId)
        await user.load()
        dataB = await bot.me()
        inlineAnswers = []
        musicProvider = user.data.get("musicProvider")
        hasMusicAccount = (
            (musicProvider == "lastfm" and bool(user.data.get("nowPlayingName")))
            or (musicProvider == "spotify" and bool(user.data.get("spotifyAccessToken")))
            or (musicProvider == "yandex" and bool(user.data.get("yandexAccessToken")))
        )

        wait_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=await strings.t("common.waitPlease", userId),
                        callback_data="skip@okak_poshalka",
                    )
                ]
            ]
        )
        go_settings_btn = (
            f"<tg-button-row><tg-button type='url' style='primary' url='https://t.me/{dataB.username}?start=settings'>{await strings.t('common.goToBotSettings', userId)}</tg-button></tg-button-row>"
        )

        if hasMusicAccount:
            inlineAnswers.append(
                InlineQueryResultArticle(
                    id="nowPlayingText",
                    title=await strings.t("inline.pressToGetNPData", userId),
                    description=await strings.t("inline.pressToGetNPDataDesc", userId),
                    input_message_content=InputTextMessageContent(
                        message_text=await strings.t("common.collectingData", userId),
                        parse_mode="HTML",
                    ),
                    reply_markup=wait_kb,
                )
            )
        else:
            inlineAnswers.append(
                InlineQueryResultArticle(
                    id="accountNotConnected",
                    title=await strings.t("nowPlaying.accountNotConnectedInlineTitle", userId),
                    description=await strings.t("nowPlaying.clickForDetails", userId),
                    input_message_content=_makeRichInlineContent(
                        f"{await strings.t('nowPlaying.accountNotConnected', userId)}\n{go_settings_btn}"
                    ),
                )
            )

        if user.data["steamAccountId"] is None:
            inlineAnswers.append(
                InlineQueryResultArticle(
                    id="steamAccountNotConnected",
                    title=await strings.t("inline.steamNotConnectedTitle", userId),
                    description=await strings.t("nowPlaying.clickForDetails", userId),
                    input_message_content=_makeRichInlineContent(
                        f"{await strings.t('inline.steamConnectInstruction', userId)}\n{go_settings_btn}"
                    ),
                )
            )
        elif user.data["steamApiKey"] is None:
            if user.data["steamFreeAttempts"] < config["steamFreeAttempts"]:
                inlineAnswers.append(
                    InlineQueryResultArticle(
                        id="steamAccountInfo",
                        title=await strings.t("inline.pressToGetSteamInfo", userId),
                        description=await strings.t("inline.pressToGetSteamInfoDesc", userId),
                        input_message_content=InputTextMessageContent(
                            message_text=await strings.t("common.collectingData", userId),
                            parse_mode="HTML",
                        ),
                        reply_markup=wait_kb,
                    )
                )
                inlineAnswers.append(
                    InlineQueryResultArticle(
                        id="steamCurrentGame",
                        title=await strings.t("inline.pressToGetCurrentSteamGame", userId),
                        description=await strings.t("inline.pressToGetCurrentSteamGameDesc", userId),
                        input_message_content=InputTextMessageContent(
                            message_text=await strings.t("common.collectingData", userId),
                            parse_mode="HTML",
                        ),
                        reply_markup=wait_kb,
                    )
                )
            else:
                inlineAnswers.append(
                    InlineQueryResultArticle(
                        id="steamApiKeyNotEntered",
                        title=await strings.t(
                            "inline.steamApiKeyLimitTitle",
                            userId,
                            steamRequests=user.data["steamFreeAttempts"],
                            totalFreeSteamRequests=config["steamFreeAttempts"],
                        ),
                        description=await strings.t("inline.pressToSendLastSteamCachedData", userId),
                        input_message_content=InputTextMessageContent(
                            message_text=await strings.t("common.collectingData", userId),
                            parse_mode="HTML",
                        ),
                        reply_markup=wait_kb,
                    )
                )
        else:
            inlineAnswers.append(
                InlineQueryResultArticle(
                    id="steamAccountInfo",
                    title=await strings.t("inline.pressToGetSteamInfo", userId),
                    description=await strings.t("inline.pressToGetSteamInfoDesc", userId),
                    input_message_content=InputTextMessageContent(
                        message_text=await strings.t("common.collectingData", userId),
                        parse_mode="HTML",
                    ),
                    reply_markup=wait_kb,
                )
            )
            inlineAnswers.append(
                InlineQueryResultArticle(
                    id="steamCurrentGame",
                    title=await strings.t("inline.pressToGetCurrentSteamGame", userId),
                    description=await strings.t("inline.pressToGetCurrentSteamGameDesc", userId),
                    input_message_content=InputTextMessageContent(
                        message_text=await strings.t("common.collectingData", userId),
                        parse_mode="HTML",
                    ),
                    reply_markup=wait_kb,
                )
            )
        await inline_query.answer(inlineAnswers, cache_time=5, is_personal=True)
    except Exception as e:
        error_text = await errorManager.reportInlineError(userId, e)
        err_res = [
            InlineQueryResultArticle(
                id="error",
                title=await strings.t("inline.errorTitle", userId),
                description=await strings.t("inline.errorDesc", userId),
                input_message_content=_makeRichInlineContent(error_text),
            )
        ]
        await inline_query.answer(err_res, cache_time=0, is_personal=True)
