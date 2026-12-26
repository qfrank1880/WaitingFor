"""Offline Chinese OCR used only for an editable contact suggestion."""
import asyncio
from dataclasses import dataclass
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


@dataclass(frozen=True)
class Line:
    text: str
    x: float
    y: float


def clean(text):
    text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", text.strip())
    return re.sub(r"\s*([：，。？！；、])\s*", r"\1", text)


async def _read(image, engine):
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    from winrt.windows.storage.streams import DataWriter
    image = image.convertToFormat(QImage.Format_RGB32)
    writer = DataWriter()
    try:
        writer.write_bytes(bytes(image.constBits()))
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                        image.width(), image.height())
        try:
            result = await engine.recognize_async(bitmap)
            lines = []
            for line in result.lines:
                words = line.words
                if words:
                    r = words[0].bounding_rect
                    lines.append(Line(clean(line.text), r.x/image.width(), r.y/image.height()))
            return lines
        finally:
            bitmap.close()
    finally:
        writer.close()


def read_lines(image):
    from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
    from winrt.windows.media.ocr import OcrEngine
    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        from winrt.windows.globalization import Language
        engine = OcrEngine.try_create_from_language(Language("zh-Hans-CN"))
        if engine is None:
            return []
        limit = OcrEngine.max_image_dimension
        if max(image.width(), image.height()) > limit:
            image = image.scaled(limit, limit, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return asyncio.run(asyncio.wait_for(_read(image, engine), timeout=12))
    finally:
        uninit_apartment()


def chinese_available():
    try:
        from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.globalization import Language
        init_apartment(ApartmentType.MULTI_THREADED)
        try:
            return OcrEngine.try_create_from_language(Language("zh-Hans-CN")) is not None
        finally:
            uninit_apartment()
    except Exception:
        return False


_CONTACT = re.compile(r"^(?:聊天对象|联系人|收件人|发件人|对方|等谁|From|To)\s*[:：]\s*(.+)$", re.I)
_UI = {"微信", "WeChat", "文件传输助手", "聊天", "通讯录", "收藏", "搜索", "发送", "取消", "更多", "返回", "消息", "聊天信息"}


def _name(text):
    text = re.split(r"[<（(]", text.strip(), 1)[0].strip(" ：:、，,")
    if not (1 <= len(text) <= 28) or text in _UI or re.search(r"https?://|[。！？!?]|^\d+$", text):
        return ""
    return text


def extract(lines, title=""):
    lines = [line for line in lines if line.text]
    for index, line in enumerate(lines):
        match = _CONTACT.match(line.text)
        if match and (name := _name(match[1])):
            return name
        if re.fullmatch(r"(?:联系人|收件人|发件人|聊天对象)[:：]?", line.text) and index+1 < len(lines):
            if name := _name(lines[index+1].text):
                return name
    match = re.match(r"(?:与\s*)?(.{1,28}?)(?:的聊天|聊天记录|的对话|\s*[-–—|]\s*(?:微信|WeChat))", title, re.I)
    if match and (name := _name(match[1])):
        return name
    if re.search(r"微信|WeChat", title, re.I):
        return next((name for line in lines if .22 <= line.x < .84 and .015 <= line.y < .15
                     if (name := _name(line.text)) and len(name) <= 16), "")
    return ""


def note_sender(lines, title=""):
    """A visible sender label or chat header only. Never infer from body text."""
    rows=[Line(clean(line.text),line.x,line.y) for line in lines if line.text.strip()]
    explicit=set()
    for i,row in enumerate(rows):
        label=re.fullmatch(r'(?:聊天对象|联系人|发件人|发送人|对方|From)\s*[:：]\s*(.+)',row.text,re.I)
        if label:
            explicit.add(_name(label[1]))
        elif re.fullmatch(r'(?:聊天对象|联系人|发件人|发送人)[:：]?',row.text) and i+1<len(rows):
            nxt=rows[i+1]
            if abs(nxt.y-row.y)<.07:
                explicit.add(_name(nxt.text))
    explicit.discard('')
    if explicit:
        return next(iter(explicit)) if len(explicit)==1 else ''
    # Window metadata selects a layout, never supplies an unobserved name.
    if re.search(r'微信|WeChat|QQ|企业微信|飞书|钉钉',title,re.I):
        possible={_name(line.text) for line in rows if .20<=line.x<.82 and .01<=line.y<.145
                  and not re.search(r'[:：]|^QQ$|^飞书$|^钉钉$|^企业微信$',line.text,re.I)}
        possible={s for s in possible if 2<=len(s)<=28}
        if len(possible)==1:
            return next(iter(possible))
    return ''
