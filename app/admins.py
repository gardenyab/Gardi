import json
import math

import utils.ErrorManager as errorManager
import utils.buttons as Buttons
import utils.data as dataManager

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from app.cache import config


router = Router()


class AdminEdit(StatesGroup):
    value = State()


def isAdmin(userId: int) -> bool:
    return userId in config.get("adminsIds", [])


def parseAdminValue(rawValue: str, previousValue):
    valueType = type(previousValue)
    if valueType is str:
        newValue = rawValue
    elif valueType is bool:
        normalized = rawValue.strip().lower()
        if normalized not in ("true", "false"):
            raise ValueError("Для логического значения введите true или false.")
        newValue = normalized == "true"
    elif valueType is int:
        newValue = int(rawValue.strip())
    elif valueType is float:
        newValue = float(rawValue.strip())
        if not math.isfinite(newValue):
            raise ValueError("Число должно быть конечным.")
    elif previousValue is None or valueType in (list, dict):
        def rejectConstant(value: str):
            raise ValueError(f"Недопустимая JSON-константа: {value}")

        newValue = json.loads(rawValue, parse_constant=rejectConstant)
        if previousValue is None:
            return newValue
    else:
        raise ValueError(f"Тип {valueType.__name__} нельзя редактировать.")

    if type(newValue) is not valueType:
        raise ValueError(f"Новый тип должен совпадать с текущим: {valueType.__name__}.")
    return newValue


@router.message(Command("userdata"))
async def openUserDataMenu(message: Message, command: CommandObject):
    if message.from_user is None or not isAdmin(message.from_user.id):
        return

    targetId = None
    if message.reply_to_message and message.reply_to_message.from_user:
        targetId = message.reply_to_message.from_user.id
    elif command.args:
        try:
            targetId = int(command.args.strip().split()[0])
        except ValueError:
            targetId = None

    if targetId is None:
        return await message.reply("Ответьте на сообщение пользователя командой /userdata или укажите его ID: /userdata <id>.")

    user = dataManager.User(targetId)
    await user.load()
    await message.reply_rich(await Buttons.getAdminDataMenu("user", targetId, user.data))


@router.message(Command("configdata"))
async def openConfigMenu(message: Message):
    if message.from_user is None or not isAdmin(message.from_user.id):
        return

    cfg = dataManager.Config()
    await cfg.load()
    await message.reply_rich(await Buttons.getAdminDataMenu("config", None, cfg.data))


@router.message(Command("chatdata"))
async def openChatDataMenu(message: Message, command: CommandObject):
    if message.from_user is None or not isAdmin(message.from_user.id):
        return

    chatId = None
    if command.args:
        try:
            chatId = int(command.args.strip().split()[0])
        except ValueError:
            chatId = None
    elif message.chat.type in ("group", "supergroup"):
        chatId = message.chat.id

    if chatId is None:
        return await message.reply(
            "В группе используйте /chatdata, либо укажите ID чата: /chatdata <id>."
        )

    chat = dataManager.Chat(chatId)
    await chat.load()
    await message.reply_rich(await Buttons.getAdminDataMenu("chat", chatId, chat.data))


async def handleAdminDataCallback(callback: CallbackQuery, state: FSMContext):
    if not isAdmin(callback.from_user.id):
        return await callback.answer("Команда доступна только администраторам.", show_alert=True)
    if callback.message is None:
        return await callback.answer()

    parts = callback.data.split(".")
    action = parts[0]
    if action == "adminClose":
        await callback.message.delete()
        return await callback.answer()

    if action == "adminUserPage":
        targetId, page = int(parts[1]), int(parts[2])
        user = dataManager.User(targetId)
        await user.load()
        await callback.message.edit_text(await Buttons.getAdminDataMenu("user", targetId, user.data, page))
    elif action == "adminConfigPage":
        page = int(parts[1])
        cfg = dataManager.Config()
        await cfg.load()
        await callback.message.edit_text(await Buttons.getAdminDataMenu("config", None, cfg.data, page))
    elif action == "adminChatPage":
        chatId, page = int(parts[1]), int(parts[2])
        chat = dataManager.Chat(chatId)
        await chat.load()
        await callback.message.edit_text(await Buttons.getAdminDataMenu("chat", chatId, chat.data, page))
    elif action == "adminUserKey":
        targetId, index = int(parts[1]), int(parts[2])
        user = dataManager.User(targetId)
        await user.load()
        keys = list(user.data)
        if index >= len(keys):
            return await callback.answer("Параметр уже недоступен.", show_alert=True)
        key = keys[index]
        value = user.data[key]
        await state.clear()
        await callback.message.edit_text(await Buttons.getAdminDataDetail("user", targetId, key, value, index))
    elif action == "adminConfigKey":
        index = int(parts[1])
        cfg = dataManager.Config()
        await cfg.load()
        keys = list(cfg.data)
        if index >= len(keys):
            return await callback.answer("Параметр уже недоступен.", show_alert=True)
        key = keys[index]
        value = cfg.data[key]
        await state.clear()
        await callback.message.edit_text(await Buttons.getAdminDataDetail("config", None, key, value, index))
    elif action == "adminChatKey":
        chatId, index = int(parts[1]), int(parts[2])
        chat = dataManager.Chat(chatId)
        await chat.load()
        keys = list(chat.data)
        if index >= len(keys):
            return await callback.answer("Параметр уже недоступен.", show_alert=True)
        key = keys[index]
        value = chat.data[key]
        await state.clear()
        await callback.message.edit_text(await Buttons.getAdminDataDetail("chat", chatId, key, value, index))
    elif action in ("adminUserEdit", "adminConfigEdit", "adminChatEdit"):
        scope = {"adminUserEdit": "user", "adminConfigEdit": "config", "adminChatEdit": "chat"}[action]
        if scope == "user":
            targetId, index = int(parts[1]), int(parts[2])
            user = dataManager.User(targetId)
            await user.load()
            keys = list(user.data)
            if index >= len(keys):
                return await callback.answer("Параметр уже недоступен.", show_alert=True)
            key = keys[index]
            value = user.data[key]
        elif scope == "chat":
            targetId, index = int(parts[1]), int(parts[2])
            chat = dataManager.Chat(targetId)
            await chat.load()
            keys = list(chat.data)
            if index >= len(keys):
                return await callback.answer("Параметр уже недоступен.", show_alert=True)
            key = keys[index]
            value = chat.data[key]
        else:
            targetId = None
            index = int(parts[1])
            cfg = dataManager.Config()
            await cfg.load()
            keys = list(cfg.data)
            if index >= len(keys):
                return await callback.answer("Параметр уже недоступен.", show_alert=True)
            key = keys[index]
            value = cfg.data[key]

        await state.set_data({
            "scope": scope,
            "targetId": targetId,
            "key": key,
            "index": index,
            "messageChatId": callback.message.chat.id,
            "messageId": callback.message.message_id,
        })
        await state.set_state(AdminEdit.value)
        await callback.message.edit_text(await Buttons.getAdminDataEditPrompt(scope, targetId, key, index, value))
    elif action in ("adminUserCancelEdit", "adminConfigCancelEdit", "adminChatCancelEdit"):
        editData = await state.get_data()
        scope = {"adminUserCancelEdit": "user", "adminConfigCancelEdit": "config", "adminChatCancelEdit": "chat"}[action]
        targetId = int(parts[1]) if scope in ("user", "chat") else None
        index = int(parts[2]) if scope in ("user", "chat") else int(parts[1])
        key = editData.get("key")
        if editData.get("scope") != scope or editData.get("index") != index or editData.get("targetId") != targetId or not key:
            return await callback.answer("Сеанс редактирования уже завершён.", show_alert=True)
        if scope == "user":
            user = dataManager.User(targetId)
            await user.load()
            data = user.data
        elif scope == "chat":
            chat = dataManager.Chat(targetId)
            await chat.load()
            data = chat.data
        else:
            cfg = dataManager.Config()
            await cfg.load()
            data = cfg.data
        if key not in data:
            await state.clear()
            return await callback.answer("Параметр больше не существует.", show_alert=True)
        await state.clear()
        await callback.message.edit_text(await Buttons.getAdminDataDetail(scope, targetId, key, data[key], index))

    await callback.answer()


@router.message(AdminEdit.value)
async def saveAdminDataValue(message: Message, state: FSMContext, bot: Bot):
    if message.from_user is None or not isAdmin(message.from_user.id):
        await state.clear()
        return
    if message.text is None:
        return await message.reply("Отправьте новое значение текстом.")

    editData = await state.get_data()
    scope = editData.get("scope")
    key = editData.get("key")
    targetId = editData.get("targetId")
    index = editData.get("index")
    messageChatId = editData.get("messageChatId")
    messageId = editData.get("messageId")
    try:
        if scope == "user":
            user = dataManager.User(targetId)
            await user.load()
            if key not in user.data:
                await state.clear()
                await bot.edit_message_text("Параметр пользователя больше не существует.", chat_id=messageChatId, message_id=messageId)
                return
            user.data[key] = parseAdminValue(message.text, user.data[key])
            await user.updateSettings(user.data)
            user.syncCache()
            updatedText = await Buttons.getAdminDataDetail("user", user.userId, key, user.data[key], index)
        elif scope == "config":
            cfg = dataManager.Config()
            await cfg.load()
            if key not in cfg.data:
                await state.clear()
                await bot.edit_message_text("Параметр конфига больше не существует.", chat_id=messageChatId, message_id=messageId)
                return
            cfg.data[key] = parseAdminValue(message.text, cfg.data[key])
            await cfg.save()
            updatedText = await Buttons.getAdminDataDetail("config", None, key, cfg.data[key], index)
        elif scope == "chat":
            chat = dataManager.Chat(targetId)
            await chat.load()
            if key not in chat.data:
                await state.clear()
                await bot.edit_message_text("Настройка чата больше не существует.", chat_id=messageChatId, message_id=messageId)
                return
            chat.data[key] = parseAdminValue(message.text, chat.data[key])
            await chat.updateSettings(chat.data)
            chat.syncCache()
            updatedText = await Buttons.getAdminDataDetail("chat", chat.chatId, key, chat.data[key], index)
        else:
            await state.clear()
            await bot.edit_message_text("Не удалось определить редактируемые данные. Откройте меню заново.", chat_id=messageChatId, message_id=messageId)
            return
    except (ValueError, json.JSONDecodeError) as error:
        if scope == "user":
            currentValue = user.data[key]
        elif scope == "chat":
            currentValue = chat.data[key]
        else:
            currentValue = cfg.data[key]
        return await bot.edit_message_text(
            await Buttons.getAdminDataEditPrompt(scope, targetId, key, index, currentValue, str(error)),
            chat_id=messageChatId,
            message_id=messageId,
        )
    except Exception as error:
        await state.clear()
        await errorManager.reportError(message, error)
        return

    await state.clear()
    await bot.edit_message_text(updatedText, chat_id=messageChatId, message_id=messageId)


@router.message(Command("backup"))
async def emergencyBackupCmd(message: Message, bot: Bot):
    if message.from_user is None or not isAdmin(message.from_user.id):
        return
    try:
        await dataManager.sendDbBackup(bot)
        await message.reply("✅ Бекап БД отправлен.")
    except Exception as error:
        await errorManager.reportError(message, error)