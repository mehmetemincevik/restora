"""Fotoğraf üzerine hasar kutuları ve müdahale numaraları çizer (PDF ve mobil için)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .schemas import Damage

_COLORS = {1: (46, 125, 50), 2: (249, 168, 37), 3: (230, 81, 0), 4: (198, 40, 40)}
_FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
               "C:/Windows/Fonts/arialbd.ttf", "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def _font(size: int) -> ImageFont.ImageFont:
    for p in _FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_overlay(image_path: str, damages: list[Damage], out_path: Path, max_side: int = 1600) -> Path:
    from .privacy import safe_image_path  # PDF'e yüzü bulanık kopya girer

    with Image.open(safe_image_path(image_path)) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        draw = ImageDraw.Draw(im, "RGBA")
        w, h = im.size
        font = _font(max(14, w // 60))
        for i, d in enumerate(damages, start=1):
            if not d.bbox or d.review.status == "rejected":
                continue
            x, y, bw, bh = d.bbox
            box = [x * w, y * h, (x + bw) * w, (y + bh) * h]
            c = _COLORS.get(d.severity, (230, 81, 0))
            draw.rectangle(box, outline=c + (255,), width=max(3, w // 300), fill=c + (40,))
            tag = f"{i} {d.label[:28]}"
            tb = draw.textbbox((box[0], box[1]), tag, font=font)
            draw.rectangle([tb[0] - 2, tb[1] - 2, tb[2] + 4, tb[3] + 2], fill=c + (230,))
            draw.text((box[0] + 1, box[1]), tag, fill=(255, 255, 255), font=font)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(out_path, format="PNG")
    return out_path
