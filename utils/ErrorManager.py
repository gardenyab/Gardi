import random
import traceback
import utils as utils
import utils.StringsManager as stringsManager

from app.cache import config

strings = stringsManager.Localizer()

async def reportError(message, e, silent=False):
    chat_id = getattr(getattr(message, "chat", None), "id", None)
    user_id = getattr(getattr(message, "from_user", None), "id", None)
    message_id = getattr(message, "message_id", None)
    errorId = generateErrorId(chat_id, user_id, message_id)

    if e.__class__.__name__ == "PermissionError":
        return
    await utils.error(traceback.format_exc(), errorId, silent)

    if not hasattr(message, "reply") or user_id is None:
        return

    try:
        messageText = (
            await strings.t(
                "common.error",
                user_id,
                supportChatUsername=config["supportChatUsername"],
                emoji=random.choice(config["errorEmoji"]),
                errorId=errorId,
            )
            if e.__class__.__name__ != "TelegramNetworkError"
            else await strings.t("common.connectionError", user_id)
        )
        await message.reply(messageText, parse_mode='HTML')
    except Exception:
        pass

async def reportInlineError(userId: int, e):
    errorId = generateErrorId(userId=userId)

    if e.__class__.__name__ == "PermissionError":
        return ""
    await utils.error(traceback.format_exc(), errorId)
    messageText = (
        await strings.t("inline.errorText", userId, supportChatUsername=config["supportChatUsername"], errorId=errorId)
        if e.__class__.__name__ != "TelegramNetworkError"
        else await strings.t("common.connectionError", userId)
    )
    return messageText

def generateErrorId(chatId: int = None, userId: int = None, messageId: int = None):
    c_part = abs(int(chatId)) if chatId is not None else random.randint(100000000, 999999999)
    u_part = abs(int(userId)) if userId is not None else random.randint(100000000, 999999999)
    m_part = abs(int(messageId)) if messageId is not None else random.randint(1, 100)
    errorId = int(f"{c_part}{u_part}{m_part}{random.randint(100, 999)}") * random.randint(2, 29)
    errorId = (
        str(errorId)
        .replace("1", "A")
        .replace("2", "c")
        .replace("3", "H")
        .replace("4", "k")
        .replace("5", "a")
        .replace("6", "I")
        .replace("7", "u")
        .replace("8", "Q")
        .replace("9", "p")
        .replace("0", "J")
    )
    return errorId
