import html
import re
import random
from urllib.parse import urlparse, parse_qs
from aiogram.types import InputRichMessageMedia, InputMediaPhoto, InputMediaVideo, InputMediaAudio

def detectHtmlFormat(html_content: str) -> str:
    """
    - "rich" (расширенный формат для Rich Messages)
    - "standard" (стандартный Telegram HTML)
    - "plain" (текст без специфических тегов)
    """
    if not html_content:
        return "plain"

    rich_indicators = [
        r'<h[1-6]',
        r'<(?:ul|ol|li|hr|p|footer|aside|figure|figcaption|details|summary|table|tr|th|td|caption|cite|mark|sub|sup)\b',
        r'<tg-(?:collage|slideshow|map|math-block|button|button-row|reference|thinking|document)',
        r'<input\s+type=["\']checkbox["\']',
        r'<(?:video|audio|img)\b',
    ]

    for pattern in rich_indicators:
        if re.search(pattern, html_content, re.IGNORECASE):
            return "rich"

    if re.search(r'<(?:img|video|audio)\s+src=["\']https?://', html_content, re.IGNORECASE):
        return "rich"

    standard_indicators = [
        r'</?[bisu]>', r'</?(?:strong|em|ins|strike|del|code|pre)>',
        r'<a\s+href=', r'<tg-spoiler>', r'<span\s+class=["\']tg-spoiler["\']>',
        r'<tg-emoji>', r'<tg-time>', r'<tg-math>'
    ]

    for pattern in standard_indicators:
        if re.search(pattern, html_content, re.IGNORECASE):
            return "standard"

    return "plain"

def isRichText(text) -> str:
    import html
    if isinstance(text, str):
        return html.escape(text)
    if isinstance(text, list):
        return "".join(isRichText(t) for t in text)
    if text is None:
        return ""

    raw_text = getattr(text, "text", "")
    if isinstance(raw_text, list):
        escaped_text = "".join(isRichText(t) for t in raw_text)
    else:
        escaped_text = html.escape(str(raw_text)) if raw_text else ""

    t_type = getattr(text, "type", None)

    if t_type == "bold":
        return f"<b>{isRichText(text.text)}</b>"
    elif t_type == "italic":
        return f"<i>{isRichText(text.text)}</i>"
    elif t_type == "underline":
        return f"<u>{isRichText(text.text)}</u>"
    elif t_type == "strikethrough":
        return f"<s>{isRichText(text.text)}</s>"
    elif t_type == "spoiler":
        return f"<tg-spoiler>{isRichText(text.text)}</tg-spoiler>"
    elif t_type == "code":
        return f"<code>{escaped_text}</code>"
    elif t_type == "subscript":
        return f"<sub>{escaped_text}</sub>"
    elif t_type == "superscript":
        return f"<sup>{escaped_text}</sup>"
    elif t_type == "url":
        return f'<a href="{text.url}">{isRichText(text.text)}</a>'
    elif t_type == "mathematical_expression":
        return f"<tg-math>{text.expression}</tg-math>"
    elif t_type == "date_time":
        return f'<tg-time unix="{text.unix_time}" format="{text.date_time_format}">{escaped_text}</tg-time>'
    elif t_type == "custom_emoji":
        emoji_id = getattr(text, "custom_emoji_id", "")
        return f'<tg-emoji emoji-id="{emoji_id}">{escaped_text}</tg-emoji>'
    
    return escaped_text

def listItemLogic(item) -> str:
    content = "".join(richToHtmlHandler(b) for b in getattr(item, "blocks", []))
    
    if getattr(item, "has_checkbox", False):
        checked = ' checked' if getattr(item, "is_checked", False) else ''
        return f'<li><input type="checkbox"{checked}>{content}</li>'
    
    attrs = []
    if getattr(item, "value", None) is not None:
        attrs.append(f'value="{item.value}"')
    if getattr(item, "type", None) is not None:
        attrs.append(f'type="{item.type}"')
    
    attr_str = f" {' '.join(attrs)}" if attrs else ""
    return f"<li{attr_str}>{content}</li>"

def tableRowLogic(cells) -> str:
    row_html = "<tr>"
    for cell in cells:
        tag = "th" if getattr(cell, "is_header", False) else "td"
        attrs = []
        if getattr(cell, "colspan", None):
            attrs.append(f'colspan="{cell.colspan}"')
        if getattr(cell, "rowspan", None):
            attrs.append(f'rowspan="{cell.rowspan}"')
        if getattr(cell, "align", None):
            attrs.append(f'align="{cell.align}"')
        if getattr(cell, "valign", None):
            attrs.append(f'valign="{cell.valign}"')
        
        attr_str = f" {' '.join(attrs)}" if attrs else ""
        row_html += f"<{tag}{attr_str}>{isRichText(cell.text)}</{tag}>"
    return row_html + "</tr>"

def getBestPhotoUrl(photo_list) -> str:
    if not photo_list:
        return ""
    best = photo_list[-1]
    file_id = getattr(best, "file_id", "")
    return f"tg://photo?id={file_id}"

def handleMediaElement(element) -> str:
    e_type = type(element).__name__
    
    if e_type == "RichBlockPhoto":
        photos = getattr(element, "photo", [])
        url = getBestPhotoUrl(photos)
        spoiler = ' tg-spoiler' if getattr(element, "has_spoiler", False) else ''
        return f'<img src="{url}"{spoiler}/>'
        
    elif e_type == "RichBlockVideo":
        video = getattr(element, "video", None)
        url = f"tg://video?id={video.file_id}" if video and getattr(video, "file_id", None) else ""
        spoiler = ' tg-spoiler' if getattr(element, "has_spoiler", False) else ''
        return f'<video src="{url}"{spoiler}></video>'
        
    elif e_type == "RichBlockAudio":
        audio = getattr(element, "audio", None)
        url = f"tg://audio?id={audio.file_id}" if audio and getattr(audio, "file_id", None) else ""
        return f'<audio src="{url}"></audio>'
        
    return ""

def handleCaption(caption_obj) -> str:
    import html
    if not caption_obj:
        return ""
    text_content = isRichText(getattr(caption_obj, "text", ""))
    credit = getattr(caption_obj, "credit", None)
    credit_html = f"<cite>{html.escape(credit)}</cite>" if credit else ""
    return f"<figcaption>{text_content}{credit_html}</figcaption>"

def richToHtmlHandler(block) -> str:
    import html
    b_type = type(block).__name__

    if b_type == "RichBlockParagraph":
        return f"<p>{isRichText(block.text)}</p>"
    
    elif b_type == "RichBlockSectionHeading":
        return f"<h{block.size}>{isRichText(block.text)}</h{block.size}>"
    
    elif b_type == "RichBlockPreformatted":
        lang = getattr(block, "language", None)
        if lang:
            return f'<pre><code class="language-{lang}">{html.escape(block.text)}</code></pre>'
        return f"<pre>{html.escape(block.text)}</pre>"
    
    elif b_type == "RichBlockFooter":
        return f"<footer>{isRichText(block.text)}</footer>"
    
    elif b_type == "RichBlockDivider":
        return "<hr/>"
    
    elif b_type == "RichBlockMathematicalExpression":
        expr = getattr(block, "expression", getattr(block, "source", ""))
        return f"<tg-math-block>{expr}</tg-math-block>"
    
    elif b_type == "RichBlockAnchor":
        return f'<a name="{block.name}"></a>'
    
    elif b_type == "RichBlockList":
        is_ordered = any(getattr(i, "value", None) is not None or getattr(i, "type", None) is not None for i in block.items)
        tag = "ol" if is_ordered else "ul"
        items_html = "".join(listItemLogic(i) for i in block.items)
        return f"<{tag}>{items_html}</{tag}>"
    
    elif b_type == "RichBlockBlockQuotation":
        inner = "".join(richToHtmlHandler(b) for b in block.blocks)
        credit = f"<cite>{html.escape(block.credit)}</cite>" if getattr(block, "credit", None) else ""
        return f"<blockquote>{inner}{credit}</blockquote>"
    
    elif b_type == "RichBlockPullQuotation":
        credit = f"<cite>{html.escape(block.credit)}</cite>" if getattr(block, "credit", None) else ""
        return f"<aside>{isRichText(block.text)}{credit}</aside>"
    
    elif b_type == "RichBlockTable":
        bordered = ' bordered' if getattr(block, "is_bordered", False) else ''
        striped = ' striped' if getattr(block, "is_striped", False) else ''
        caption = f"<caption>{isRichText(block.caption)}</caption>" if getattr(block, "caption", None) else ""
        rows = "".join(tableRowLogic(row) for row in block.cells)
        return f"<table{bordered}{striped}>{caption}{rows}</table>"
    
    elif b_type == "RichBlockDetails":
        open_attr = ' open' if getattr(block, "is_open", False) else ''
        summary = f"<summary>{isRichText(block.summary)}</summary>"
        content = "".join(richToHtmlHandler(x) for x in block.blocks)
        return f"<details{open_attr}>{summary}{content}</details>"
    
    elif b_type == "RichBlockMap":
        lat = getattr(block, "lat", getattr(block.location, "latitude", 0))
        lon = getattr(block, "long", getattr(block.location, "longitude", 0))
        zoom = getattr(block, "zoom", 14)
        map_tag = f'<tg-map lat="{lat}" long="{lon}" zoom="{zoom}"/>'
        caption_obj = getattr(block, "caption", None)
        if caption_obj:
            return f"<figure>{map_tag}{handleCaption(caption_obj)}</figure>"
        return map_tag

    elif b_type in ("RichBlockPhoto", "RichBlockVideo", "RichBlockAudio"):
        media_html = handleMediaElement(block)
        caption_obj = getattr(block, "caption", None)
        if caption_obj:
            return f"<figure>{media_html}{handleCaption(caption_obj)}</figure>"
        return media_html

    elif b_type in ("RichBlockCollage", "RichBlockSlideshow"):
        tag_name = "tg-collage" if b_type == "RichBlockCollage" else "tg-slideshow"
        inner_media = "".join(handleMediaElement(b) for b in getattr(block, "blocks", []))
        caption_obj = getattr(block, "caption", None)
        
        if caption_obj:
            return f"<{tag_name}>{inner_media}{handleCaption(caption_obj)}</{tag_name}>"
        return f"<{tag_name}>{inner_media}</{tag_name}>"
    
    elif b_type == "RichBlockThinking":
        return f"<tg-thinking>{isRichText(block.text)}</tg-thinking>"

    return ""

def richToHtml(rich_message) -> str:
    blocks = getattr(rich_message, "blocks", [])
    return "".join(richToHtmlHandler(block) for block in blocks)

def prepareRichMedia(html_content: str) -> tuple[str, list[InputRichMessageMedia] | None]:
    if not html_content:
        return "", None

    media_list = []
    counter = {"photo": 0, "video": 0, "audio": 0}
    
    pattern = r'(src|href)=["\'](tg://(photo|video|audio)\?id=([^"\']+))["\']'
    
    def replace_and_collect(match):
        attr = match.group(1)
        m_type = match.group(3)
        real_file_id = match.group(4).strip()
        
        counter[m_type] += 1
        short_id = f"{m_type}_{counter[m_type]}"
        
        if m_type == "photo":
            media_obj = InputMediaPhoto(media=real_file_id)
        elif m_type == "video":
            media_obj = InputMediaVideo(media=real_file_id)
        elif m_type == "audio":
            media_obj = InputMediaAudio(media=real_file_id)
        else:
            return match.group(0)
            
        media_list.append(InputRichMessageMedia(id=short_id, media=media_obj))
        
        return f'{attr}="tg://{m_type}?id={short_id}"'

    patched_html = re.sub(pattern, replace_and_collect, html_content)
    
    return patched_html, (media_list if media_list else None)

def richToMessage(rich_message: str) -> str:
    if not isinstance(rich_message, str):
        return str(rich_message)

    html = rich_message
    html = re.sub(r'<h[1-6][^>]*>(.*?)</h[1-6]>', r'<b>\1</b>\n\n', html, flags=re.DOTALL)

    html = re.sub(r'<p[^>]*>', '', html)
    html = re.sub(r'</p[^>]*>', '\n', html)

    def clean_table(match):
        table_html = match.group(1)
        caption_m = re.search(r'<caption[^>]*>(.*?)<caption>', table_html, flags=re.DOTALL | re.IGNORECASE)
        if not caption_m:
            caption_m = re.search(r'<caption[^>]*>(.*?)</caption>', table_html, flags=re.DOTALL | re.IGNORECASE)
        
        caption_text = f"<b>{caption_m.group(1).strip()}</b>\n" if caption_m else ""
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', table_html, flags=re.DOTALL)
        parsed_rows = []

        for row in rows:
            cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, flags=re.DOTALL)
            clean_cells = [re.sub(r'<[^>]+>', '', cell).strip() for cell in cells]
            if clean_cells:
                parsed_rows.append(clean_cells)

        if not parsed_rows:
            return ""

        col_widths = []
        for row in parsed_rows:
            for i, cell in enumerate(row):
                if i >= len(col_widths):
                    col_widths.append(len(cell))
                else:
                    col_widths[i] = max(col_widths[i], len(cell))

        table_lines = []
        for row in parsed_rows:
            formatted_cells = [cell.ljust(col_widths[i]) for i, cell in enumerate(row)]
            table_lines.append(" | ".join(formatted_cells))

        table_body = "\n".join(table_lines)
        return f"{caption_text}<pre>{table_body}</pre>\n"

    html = re.sub(r'<table[^>]*>(.*?)</table>', clean_table, html, flags=re.DOTALL)

    def clean_ul(match):
        items = re.findall(r'<li[^>]*>(.*?)</li>', match.group(1), flags=re.DOTALL)
        return "\n".join(f"• {item.strip()}" for item in items) + "\n\n"

    def clean_ol(match):
        items = re.findall(r'<li[^>]*>(.*?)</li>', match.group(1), flags=re.DOTALL)
        return "\n".join(f"{idx}. {item.strip()}" for idx, item in enumerate(items, start=1)) + "\n\n"

    html = re.sub(r'<ul[^>]*>(.*?)</ul>', clean_ul, html, flags=re.DOTALL)
    html = re.sub(r'<ol[^>]*>(.*?)</ol>', clean_ol, html, flags=re.DOTALL)

    def replace_checkbox(match):
        input_tag = match.group(0)
        if re.search(r'checked', input_tag, re.IGNORECASE):
            return "▣ "
        return "□ "

    html = re.sub(r'<input[^>]*>', replace_checkbox, html)

    def clean_details(match):
        content = match.group(1)
        summary_m = re.search(r'<summary>(.*?)</summary>', content, flags=re.DOTALL)
        summary_text = summary_m.group(1) if summary_m else "Details"
        body_text = re.sub(r'<summary>.*?</summary>', '', content, flags=re.DOTALL).strip()
        return f"<blockquote>{body_text}</blockquote>"

    html = re.sub(r'<details[^>]*>(.*?)</details>', clean_details, html, flags=re.DOTALL)

    unsupported_blocks = [
        r'<figure[^>]*>.*?</figure>',
        r'<tg-slideshow[^>]*>.*?</tg-slideshow>',
        r'<tg-collage[^>]*>.*?</tg-collage>',
        r'<audio[^>]*>.*?</audio>',
        r'<video[^>]*>.*?</video>',
        r'<img[^>]*>',
        r'<tg-map[^>]*>',
        r'<footer[^>]*>.*?</footer>',
        r'<aside[^>]*>.*?</aside>',
        r'<cite[^>]*>.*?</cite>',
        r'<tg-thinking[^>]*>.*?</tg-thinking>',
        r'<hr/>'
    ]
    for pattern in unsupported_blocks:
        html = re.sub(pattern, '', html, flags=re.DOTALL)

    html = re.sub(r'<mark[^>]*>(.*?)</mark>', r'\1', html, flags=re.DOTALL)
    html = re.sub(r'<sub[^>]*>(.*?)</sub>', r'₍\1₎', html, flags=re.DOTALL)
    html = re.sub(r'<sup[^>]*>(.*?)</sup>', r'⁰\1', html, flags=re.DOTALL)

    html = re.sub(r'<(blockquote|pre)[^>]*>\s*\n+', r'<\1>', html, flags=re.IGNORECASE)
    html = re.sub(r'\s*\n+</(blockquote|pre)>', r'</\1>', html, flags=re.IGNORECASE)
    html = re.sub(r'</blockquote>\s*\n*\s*<blockquote', r'</blockquote>\n<blockquote', html, flags=re.IGNORECASE)

    html = re.sub(r'\n{3,}', '\n\n', html)
    return html.strip()

"""
detectHtmlFormat - Определяет формат HTML-содержимого: "rich", "standard" или "plain".
isRichText - Рекурсивно обрабатывает RichText объекты и возвращает их HTML-представление.
listItemLogic - Обрабатывает элементы списка (RichBlockListItem) и возвращает HTML
tableRowLogic - Обрабатывает строки таблицы (RichBlockTableRow) и возвращает HTML
getBestPhotoUrl - Получает URL лучшего качества фотографии из списка фотографий.
handleMediaElement - Обрабатывает медиа-элементы (фото, видео, аудио) и возвращает соответствующий HTML.
handleCaption - Обрабатывает подписи к медиа-элементам и возвращает HTML.
richToHtmlHandler - Рекурсивно обрабатывает RichBlock объекты и возвращает их HTML-представление.
richToHtml - Преобразует RichMessage в HTML-строку, объединяя все блоки.
prepareRichMedia - Подготавливает HTML-контент для Rich Messages, заменяя tg:// ссылки на уникальные идентификаторы и собирая медиа-объекты.
richToMessage - Преобразует RichMessage в текстовое представление, удаляя неподдерживаемые теги и форматируя содержимое для стандартного отображения в Telegram.
"""
"""
Для использования нужны только функции richToHtml, prepareRichMedia и richToMessage.


Пример для richToHtml:
from richMessage import richToHtml

@router.message(Command("rsource"))
async def getRichSourceHtmlCmd(message: Message):
    if not message.reply_to_message:
        return await message.answer("Answer to a message to get its HTML source code.")

    text = richToHtml(message.reply_to_message.rich_message)
    await message.answer(
        f"{html.quote(text)}"
    )

@router.message(Command("rich"))
async def sendRich(message: Message, bot: Bot):
    raw_html = message.text[5:].strip()

    await message.reply(raw_html) (тут у меня кастом функция для обработки обычного текста и рича, поэтому тут тебе нужно будет уже вручную посдставлять код и текст)


Пример для prepareRichMedia:
from richMessage import prepareRichMedia
html_content = "<p>Some content with media</p><img src='tg://photo?id=12345'/>"
patched_html, media_list = prepareRichMedia(html_content)

тут дальше твой код отправки, у меня он свой.


Пример для richToMessage:
from richMessage import richToMessage

richToMessage("<h1>Title</h1><p>This is a <b>bold</b> paragraph.</p><ul><li>Item 1</li><li>Item 2</li></ul>"), убирает теги которые работают только в ричах
    
"""