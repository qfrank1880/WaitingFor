"""Copy a Qt clipboard/drop payload while its source is alive; decode in a worker."""

import base64
import re
from dataclasses import dataclass
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote_to_bytes, urljoin

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl
from PySide6.QtGui import QImage, QImageReader, QPixmap, QTextDocumentFragment


@dataclass(frozen=True)
class Capture:
    text: str = ""
    image: bytes = b""
    image_path: str = ""
    image_url: str = ""
    qimage: QImage | None = None

    @property
    def is_image(self):
        return bool(self.image or self.image_path or self.image_url or self.qimage is not None)


def is_long_text(text: str) -> bool:
    stripped = text.strip()
    return len(stripped) > 80 or len(stripped.splitlines()) > 1


@lru_cache(maxsize=1)
def _extensions():
    formats = {bytes(item).decode("ascii").lower() for item in QImageReader.supportedImageFormats()}
    return formats | {"jfif", "jpe", "dib"}


def _image_name(path):
    return Path(path).suffix.lower().lstrip(".") in _extensions()


def _qt_native_format(name):
    match = re.match(r'application/x-qt-windows-mime;\s*value="([^"]+)"', name, re.I)
    return match.group(1).lower() if match else ""


def accepts_mime(mime) -> bool:
    if mime is None:
        return False
    urls = mime.urls() if mime.hasUrls() else []
    if any(u.isLocalFile() for u in urls):
        return any(u.isLocalFile() and _image_name(u.toLocalFile()) for u in urls) or mime.hasImage()
    if mime.hasImage() or mime.hasText() or mime.hasHtml() or mime.hasUrls():
        return True
    return any(name.startswith("image/") or _qt_native_format(name) in
               {"png", "jfif", "jpeg", "gif", "filecontents"} for name in mime.formats())


class _ImageHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []
        self.has_words = False
        self.base = ""
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("head", "script", "style"):
            self.ignore += 1
        if tag == "base":
            self.base = attrs.get("href") or ""
        if tag == "img" and attrs.get("src"):
            self.images.append(attrs["src"].strip())

    def handle_endtag(self, tag):
        if tag in ("head", "script", "style"):
            self.ignore = max(0, self.ignore - 1)

    def handle_data(self, data):
        if not self.ignore and data.strip():
            self.has_words = True


def _image_source(src):
    url = QUrl(src)
    if url.isLocalFile() and _image_name(url.toLocalFile()):
        return Capture(image_path=url.toLocalFile())
    if src.lower().startswith("data:image/"):
        return Capture(image_url=src)
    if url.isValid() and url.host() and url.scheme().lower() in ("http", "https"):
        return Capture(text=bytes(url.toEncoded()).decode("ascii"))
    return None


def _virtual_images(mime, formats):
    # Shell virtual files expose FILEGROUPDESCRIPTORW names and indexed FileContents.
    descriptor = next((f for f in formats if _qt_native_format(f) == "filegroupdescriptorw"), "")
    if not descriptor:
        return []
    blob = bytes(mime.data(descriptor))
    count = min(int.from_bytes(blob[:4], "little"), (len(blob) - 4) // 592)
    images = []
    for i in range(count):
        offset = 4 + i * 592 + 72
        filename = blob[offset:offset+520].decode("utf-16-le", "replace").split("\0", 1)[0]
        if not _image_name(filename):
            continue
        fmt = f'application/x-qt-windows-mime;value="FileContents";index={i}'
        raw = bytes(mime.data(fmt))
        if not raw and i == 0:
            raw = bytes(mime.data('application/x-qt-windows-mime;value="FileContents"'))
        if raw:
            images.append(Capture(image=raw))
    return images


def read_mime(mime) -> list[Capture]:
    if mime is None:
        return []
    formats = mime.formats()
    urls = mime.urls() if mime.hasUrls() else []
    files = [Capture(image_path=u.toLocalFile()) for u in urls
             if u.isLocalFile() and _image_name(u.toLocalFile())]
    if files:
        return files
    for name in formats:
        if name.startswith("image/") or _qt_native_format(name) in {"png", "jfif", "jpeg", "gif"}:
            raw = bytes(mime.data(name))
            if raw:
                return [Capture(image=raw)]
    if mime.hasImage():
        img = mime.imageData()
        if isinstance(img, QPixmap):
            img = img.toImage()
        if isinstance(img, QImage) and not img.isNull():
            return [Capture(qimage=QImage(img))]
    if any(u.isLocalFile() for u in urls):
        return []
    text = mime.text() if mime.hasText() else ""
    html = mime.html() if mime.hasHtml() else ""
    parsed = _ImageHTML()
    if html:
        try:
            parsed.feed(html)
        except ValueError:
            pass
    if not (parsed.has_words and text.strip()):
        virtual = _virtual_images(mime, formats)
        if virtual:
            return virtual
        if len(parsed.images) == 1 and not parsed.has_words:
            base = parsed.base or (urls[0].toString() if urls else "")
            try:
                img = _image_source(urljoin(base, parsed.images[0]))
            except ValueError:
                img = None
            if img:
                return [img]
        if len(urls) == 1:
            src = urls[0].toString()
            if _image_name(urls[0].path()) or src.lower().startswith("data:image/"):
                img = _image_source(src)
                if img:
                    return [img]
    if not text.strip() and html:
        text = QTextDocumentFragment.fromHtml(html).toPlainText()
    if not text.strip() and urls:
        text = "\n".join(u.toString() for u in urls)
    return [Capture(text=text)] if text.strip() else []


_MAX_IMAGE_BYTES = 24 * 1024 * 1024


def _read_data(src):
    if src.lower().startswith("data:image/"):
        header, separator, payload = src.partition(",")
        if not separator or len(payload) > _MAX_IMAGE_BYTES * 4:
            raise ValueError("图片数据无效或过大")
        data = unquote_to_bytes(payload)
        if ";base64" in header.lower():
            data = base64.b64decode(data)
        if len(data) > _MAX_IMAGE_BYTES:
            raise ValueError("图片过大")
        return data
    raise ValueError("仅接收本地图片数据")


def png(image: QImage) -> bytes:
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(out, "PNG"):
        raise ValueError("无法保存图片")
    return bytes(out.data())


def thumbnail(image: QImage) -> bytes:
    small = image.scaled(128, 96, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    return png(small)


def read_image(capture: Capture) -> QImage:
    """Decode the first frame at its original dimensions."""
    if capture.qimage is not None:
        image = capture.qimage
    else:
        if capture.image_path:
            reader = QImageReader(capture.image_path)
        else:
            raw = capture.image or _read_data(capture.image_url)
            buffer = QBuffer()
            buffer.setData(QByteArray(raw))
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            reader = QImageReader(buffer)
        reader.setDecideFormatFromContent(True)
        reader.setAutoTransform(True)
        image = reader.read()
    if image.isNull():
        raise ValueError("无法读取这张图片")
    return image
