"""Temsili önce/sonra görseli.

Model çıktısı tek başına dolaşıma girmesin diye: (1) "TEMSİLİ" damgası görselin İÇİNE basılır, (2) solda özgün fotoğrafın
yüz/plaka bulanık kopyası, sağda temsili görünüm olacak şekilde tek bir önce/sonra paneli üretilir.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .privacy import safe_image_path

_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf", "/Library/Fonts/Arial Bold.ttf"]


def _font(size: int) -> ImageFont.ImageFont:
    for f in _FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _label(im: Image.Image, text: str, color: tuple[int, int, int]) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    f = _font(max(18, im.height // 28))
    pad = max(8, im.height // 90)
    tw = d.textlength(text, font=f)
    d.rectangle([0, 0, tw + 2 * pad, f.size + 2 * pad], fill=color + (225,))
    d.text((pad, pad - 2), text, font=f, fill=(255, 255, 255))


def compose(original_path: str, generated: bytes, out_path: Path, height: int = 900) -> Path:
    with Image.open(safe_image_path(original_path)) as o, Image.open(io.BytesIO(generated)) as g:
        before = o.convert("RGB")
        after = g.convert("RGB")
        before = before.resize((max(1, int(before.width * height / before.height)), height))
        after = after.resize((max(1, int(after.width * height / after.height)), height))
    # damga sonradan kırpılamasın diye çapraz ve yarı saydam, ayrıca köşe etiketi
    stamp = Image.new("RGBA", after.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sf = _font(max(40, after.width // 7))
    sd.text((after.width // 2, after.height // 2), "TEMSİLİ", font=sf, fill=(255, 255, 255, 70), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 70))
    after = Image.alpha_composite(after.convert("RGBA"), stamp.rotate(25, resample=Image.BICUBIC)).convert("RGB")
    _label(before, "ÖNCE — mevcut durum", (62, 58, 53))
    _label(after, "SONRA — TEMSİLİ, yapay zekâ", (163, 80, 46))
    gap = 16
    panel = Image.new("RGB", (before.width + after.width + gap, height), (246, 241, 233))
    panel.paste(before, (0, 0))
    panel.paste(after, (before.width + gap, 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path = out_path.with_suffix(".png")
    panel.save(out_path, format="PNG")
    return out_path
