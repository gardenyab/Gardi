import re
import utils.richMessage as richMessage
import asyncio

from aiogram import Bot
from aiogram.types import (
    Message,
    InputRichMessage,
    InputRichMessageMedia,
    InputMediaPhoto,
    InputMediaVideo,
    InputMediaAudio,
    MessageEntity,
    LinkPreviewOptions,
    ReplyMarkupUnion,
    SuggestedPostParameters,
    InlineKeyboardMarkup,
    ChatIdUnion,
    ReplyParameters,
    ReplyMarkupUnion,
    InputMediaUnion
)
from typing import Any
from aiogram.client.default import Default
from aiogram.methods import SendMessage, EditMessageText

def _reply(
        self,
        text: str,
        direct_messages_topic_id: int | None = None,
        parse_mode: str | Default | None = Default("parse_mode"),
        entities: list[MessageEntity] | None = None,
        link_preview_options: LinkPreviewOptions | Default | None = Default("link_preview"),
        disable_notification: bool | None = None,
        protect_content: bool | Default | None = Default("protect_content"),
        allow_paid_broadcast: bool | None = None,
        message_effect_id: str | None = None,
        suggested_post_parameters: SuggestedPostParameters | None = None,
        reply_markup: ReplyMarkupUnion | None = None,
        callback_query_id: str | None = None,
        allow_sending_without_reply: bool | None = None,
        disable_web_page_preview: bool | Default | None = Default("link_preview_is_disabled"),
        **kwargs: Any,
    ):

    assert self.chat is not None, "This method can be used only if chat is present in the message."

    if richMessage.detectHtmlFormat(text) == "rich":
        patched_html, media_list = richMessage.prepareRichMedia(text)
        rich_msg = InputRichMessage(html=patched_html, media=media_list)
        p_content = None if isinstance(protect_content, Default) else protect_content

        async def send_rich_coro():
            return await self.bot.send_rich_message(
                chat_id=self.chat.id,
                message_thread_id=self.message_thread_id if self.is_topic_message else None,
                business_connection_id=self.business_connection_id,
                reply_parameters=self.as_reply_parameters(),
                rich_message=rich_msg,
                disable_notification=disable_notification,
                protect_content=p_content,
                message_effect_id=message_effect_id,
                reply_markup=reply_markup,
                **kwargs,
            )
        return send_rich_coro()

    return SendMessage(
        chat_id=self.chat.id,
        message_thread_id=self.message_thread_id if self.is_topic_message else None,
        business_connection_id=self.business_connection_id,
        reply_parameters=self.as_reply_parameters(),
        receiver_user_id=(
            self.from_user.id if self.ephemeral_message_id and self.from_user else None
        ),
        text=text,
        direct_messages_topic_id=direct_messages_topic_id,
        parse_mode=parse_mode,
        entities=entities,
        link_preview_options=link_preview_options,
        disable_notification=disable_notification,
        protect_content=protect_content,
        allow_paid_broadcast=allow_paid_broadcast,
        message_effect_id=message_effect_id,
        suggested_post_parameters=suggested_post_parameters,
        reply_markup=reply_markup,
        callback_query_id=callback_query_id,
        allow_sending_without_reply=allow_sending_without_reply,
        disable_web_page_preview=disable_web_page_preview,
        **kwargs,
    ).as_(self._bot)

async def _reply_rich(
        self: Message,
        html: str,
        disable_notification: bool | None = None,
        protect_content: bool | Default | None = None,
        message_effect_id: str | None = None,
        reply_markup: ReplyMarkupUnion | None = None,
        allow_sending_without_reply: bool | None = None,
        **kwargs: Any,
    ):
    assert self.chat is not None, "This method can be used only if chat is present in the message."

    patched_html, media_list = richMessage.prepareRichMedia(html)
    rich_msg = InputRichMessage(html=patched_html, media=media_list)

    return await self.bot.send_rich_message(
        chat_id=self.chat.id,
        message_thread_id=self.message_thread_id if self.is_topic_message else None,
        business_connection_id=self.business_connection_id,
        reply_parameters=self.as_reply_parameters(),
        rich_message=rich_msg,
        disable_notification=disable_notification,
        protect_content=protect_content,
        message_effect_id=message_effect_id,
        reply_markup=reply_markup,
        **kwargs,
    )

def _edit_text(
        self,
        text: str | None = None,
        inline_message_id: str | None = None,
        parse_mode: str | Default | None = Default("parse_mode"),
        entities: list[MessageEntity] | None = None,
        link_preview_options: LinkPreviewOptions | Default | None = Default("link_preview"),
        reply_markup: InlineKeyboardMarkup | None = None,
        rich_message: InputRichMessage | None = None,
        disable_web_page_preview: bool | Default | None = Default("link_preview_is_disabled"),
        **kwargs: Any,
    ) -> EditMessageText:
    assert self.chat is not None, (
        "This method can be used only if chat is present in the message."
    )

    if richMessage.detectHtmlFormat(text) == "rich":

        patched_html, media_list = richMessage.prepareRichMedia(text)
        rich_msg = InputRichMessage(html=patched_html, media=media_list)
        return EditMessageText(
            chat_id=self.chat.id,
            message_id=self.message_id,
            business_connection_id=self.business_connection_id,
            text=text,
            inline_message_id=inline_message_id,
            parse_mode=parse_mode,
            entities=entities,
            link_preview_options=link_preview_options,
            reply_markup=reply_markup,
            rich_message=rich_msg,
            disable_web_page_preview=disable_web_page_preview,
            **kwargs,
        ).as_(self._bot)

    return EditMessageText(
        chat_id=self.chat.id,
        message_id=self.message_id,
        business_connection_id=self.business_connection_id,
        text=text,
        inline_message_id=inline_message_id,
        parse_mode=parse_mode,
        entities=entities,
        link_preview_options=link_preview_options,
        reply_markup=reply_markup,
        rich_message=rich_message,
        disable_web_page_preview=disable_web_page_preview,
        **kwargs,
    ).as_(self._bot)

def _get_html_text(self) -> str:
    if self.rich_message:
        text = richMessage.richToHtml(self.rich_message)
        return text
    elif self.html_text:
        return self.html_text
    else:
        return None

async def _send_message(
        self,
        chat_id: ChatIdUnion,
        text: str,
        business_connection_id: str | None = None,
        message_thread_id: int | None = None,
        direct_messages_topic_id: int | None = None,
        parse_mode: str | Default | None = Default("parse_mode"),
        entities: list[MessageEntity] | None = None,
        link_preview_options: LinkPreviewOptions | Default | None = Default("link_preview"),
        disable_notification: bool | None = None,
        protect_content: bool | Default | None = Default("protect_content"),
        allow_paid_broadcast: bool | None = None,
        message_effect_id: str | None = None,
        suggested_post_parameters: SuggestedPostParameters | None = None,
        reply_parameters: ReplyParameters | None = None,
        reply_markup: ReplyMarkupUnion | None = None,
        receiver_user_id: int | None = None,
        callback_query_id: str | None = None,
        allow_sending_without_reply: bool | None = None,
        disable_web_page_preview: bool | Default | None = Default("link_preview_is_disabled"),
        reply_to_message_id: int | None = None,
        request_timeout: int | None = None,
    ) -> Message:
    
    if richMessage.detectHtmlFormat(text) == "rich":
        patched_html, media_list = richMessage.prepareRichMedia(text)
        rich_msg = InputRichMessage(html=patched_html, media=media_list)
        p_content = None if isinstance(protect_content, Default) else protect_content

        
        return await self.send_rich_message(
                chat_id=chat_id,
                message_thread_id=message_thread_id,
                business_connection_id=business_connection_id,
                reply_parameters=reply_parameters,
                rich_message=rich_msg,
                disable_notification=disable_notification,
                protect_content=p_content,
                message_effect_id=message_effect_id,
                reply_markup=reply_markup,
            )

    call = SendMessage(
        chat_id=chat_id,
        text=text,
        business_connection_id=business_connection_id,
        message_thread_id=message_thread_id,
        direct_messages_topic_id=direct_messages_topic_id,
        parse_mode=parse_mode,
        entities=entities,
        link_preview_options=link_preview_options,
        disable_notification=disable_notification,
        protect_content=protect_content,
        allow_paid_broadcast=allow_paid_broadcast,
        message_effect_id=message_effect_id,
        suggested_post_parameters=suggested_post_parameters,
        reply_parameters=reply_parameters,
        reply_markup=reply_markup,
        receiver_user_id=receiver_user_id,
        callback_query_id=callback_query_id,
        allow_sending_without_reply=allow_sending_without_reply,
        disable_web_page_preview=disable_web_page_preview,
        reply_to_message_id=reply_to_message_id,
    )
    return await self(call, request_timeout=request_timeout)

async def _edit_message_text(
        self,
        text: str | None = None,
        business_connection_id: str | None = None,
        chat_id: ChatIdUnion | None = None,
        message_id: int | None = None,
        inline_message_id: str | None = None,
        parse_mode: str | Default | None = Default("parse_mode"),
        entities: list[MessageEntity] | None = None,
        link_preview_options: LinkPreviewOptions | Default | None = Default("link_preview"),
        reply_markup: InlineKeyboardMarkup | None = None,
        rich_message: InputRichMessage | None = None,
        disable_web_page_preview: bool | Default | None = Default("link_preview_is_disabled"),
        request_timeout: int | None = None,
    ) -> Message | bool:

    if richMessage.detectHtmlFormat(text) == "rich":
        patched_html, media_list = richMessage.prepareRichMedia(text)
        rich_msg = InputRichMessage(html=patched_html, media=media_list)

        
        call = EditMessageText(
            text=text,
            business_connection_id=business_connection_id,
            chat_id=chat_id,
            message_id=message_id,
            inline_message_id=inline_message_id,
            parse_mode=parse_mode,
            entities=entities,
            link_preview_options=link_preview_options,
            reply_markup=reply_markup,
            rich_message=rich_msg,
            disable_web_page_preview=disable_web_page_preview,
        )
        return await self(call, request_timeout=request_timeout)

    call = EditMessageText(
        text=text,
        business_connection_id=business_connection_id,
        chat_id=chat_id,
        message_id=message_id,
        inline_message_id=inline_message_id,
        parse_mode=parse_mode,
        entities=entities,
        link_preview_options=link_preview_options,
        reply_markup=reply_markup,
        rich_message=rich_message,
        disable_web_page_preview=disable_web_page_preview,
    )
    return await self(call, request_timeout=request_timeout)

def init():
    Message.edit_text = _edit_text
    Message.reply = _reply
    Message.reply_rich = _reply_rich
    Message.get_html_text = _get_html_text
    Bot.send_message = _send_message
    Bot.edit_message_text = _edit_message_text