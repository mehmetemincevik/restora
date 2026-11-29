"""Yüz ve plaka bulanıklaştırma.

Fotoğraflar modele gönderilmeden ve PDF'e girmeden önce yüzler (YuNet) ve plakalar bulanıklaştırılır.
Plaka için PP-OCRv3 metin algılayıcının bulduğu kutular biçime göre süzülür: en-boy 2.8-6.5, küçük boyut,
açık zemin üzerinde koyu yazı. Taş üzerindeki kitabeler bu süzgeçten geçmediği için korunur.
Çok eğik, uzak ya da kirli plakalar kaçabilir.

Özgün dosyaya dokunulmaz, bulanık kopya storage/privacy/ altında önbelleklenir. OpenCV yoksa veya
PRIVACY_BLUR=false ise özgün dosya kullanılır; durum /health yanıtında görünür.
"""
from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFilter

from .config import get_settings

log = logging.getLogger("restora.privacy")
MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
TEXT_MODEL = Path(__file__).parent / "models" / "text_detection_en_ppocrv3_2023may.onnx"
_IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


@lru_cache(maxsize=1)
def _cv2():
    try:
        import cv2  # noqa: PLC0415

        return cv2
    except Exception:  # pragma: no cover - ortam bağımlı
        log.warning("OpenCV yok: yüz bulanıklaştırma devre dışı (pip install opencv-python-headless)")
        return None


def status() -> str:
    if not get_settings().privacy_blur:
        return "kapalı (PRIVACY_BLUR=false)"
    if _cv2() is None or not MODEL.exists():
        return "devre dışı (OpenCV veya model yok)"
    return "aktif (yüz + plaka)" if TEXT_MODEL.exists() else "aktif (yüz)"


def detect_faces(img: Image.Image, score: float = 0.75) -> list[tuple[int, int, int, int]]:
    """Piksel cinsinden (x, y, w, h) yüz kutuları. Algılayıcı yoksa boş liste."""
    cv2 = _cv2()
    if cv2 is None or not MODEL.exists():
        return []
    import numpy as np  # noqa: PLC0415  (OpenCV ile gelir)

    rgb = img.convert("RGB")
    scale = min(1.0, 1280 / max(rgb.size))  # büyük fotoğrafta hız için küçült
    small = rgb.resize((max(1, int(rgb.width * scale)), max(1, int(rgb.height * scale)))) if scale < 1 else rgb
    arr = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2BGR)
    det = cv2.FaceDetectorYN.create(str(MODEL), "", (small.width, small.height), score)
    _, faces = det.detect(arr)
    out = []
    for f in [] if faces is None else faces:
        x, y, w, h = (float(v) / scale for v in f[:4])
        out.append((int(x), int(y), int(w), int(h)))
    return out


def detect_plates(img: Image.Image) -> list[tuple[int, int, int, int]]:
    """Plaka biçimli metin kutuları (piksel x, y, w, h). Algılayıcı yoksa boş liste."""
    cv2 = _cv2()
    if cv2 is None or not TEXT_MODEL.exists():
        return []
    import numpy as np  # noqa: PLC0415

    rgb = img.convert("RGB")
    arr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
    h, w = arr.shape[:2]
    size = 960
    m = cv2.dnn_TextDetectionModel_DB(cv2.dnn.readNet(str(TEXT_MODEL)))
    m.setBinaryThreshold(0.3)
    m.setPolygonThreshold(0.5)
    m.setUnclipRatio(2.0)
    m.setMaxCandidates(200)
    m.setInputParams(1.0 / 255.0, (size, size), (123.675, 116.28, 103.53), True)
    boxes, _ = m.detect(cv2.resize(arr, (size, size)))
    gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    out = []
    for b in boxes:
        pts = np.array(b, dtype=float)
        pts[:, 0] *= w / size
        pts[:, 1] *= h / size
        x, y, bw, bh = cv2.boundingRect(pts.astype(np.int32))
        x, y = max(0, x), max(0, y)
        if bh < 8 or bw > 0.35 * w or bh > 0.15 * h:
            continue
        if not 2.8 <= bw / bh <= 6.5:
            continue
        roi = gray[y:y + bh, x:x + bw]
        if roi.size == 0:
            continue
        bright = float((roi > 170).mean())
        dark = float((roi < 90).mean())
        if bright >= 0.35 and 0.05 <= dark <= 0.6:  # açık zemin + koyu karakter
            out.append((x, y, bw, bh))
    return out


def blur_regions(img: Image.Image, boxes: list[tuple[int, int, int, int]], pad: float = 0.25) -> Image.Image:
    im = img.convert("RGB").copy()
    for x, y, w, h in boxes:
        px, py = int(w * pad), int(h * pad)
        box = (max(0, x - px), max(0, y - py), min(im.width, x + w + px), min(im.height, y + h + py))
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        region = im.crop(box)
        radius = max(8, (box[2] - box[0]) // 6)
        im.paste(region.filter(ImageFilter.GaussianBlur(radius)), box)
    return im


def safe_image_path(path: str) -> str:
    """Bulanıklaştırılmış kopyanın yolunu döndürür (yüz yoksa veya kapalıysa özgün yol)."""
    p = Path(path)
    if not get_settings().privacy_blur or p.suffix.lower() not in _IMG_EXT or not p.exists():
        return path
    digest = hashlib.sha256(p.read_bytes()).hexdigest()[:20]
    out_dir = Path(get_settings().storage_dir) / "privacy"
    out = out_dir / f"{digest}.jpg"
    marker = out_dir / f"{digest}.none"
    if out.exists():
        return str(out)
    if marker.exists():
        return path
    try:
        with Image.open(p) as im:
            boxes = detect_faces(im) + detect_plates(im)
            out_dir.mkdir(parents=True, exist_ok=True)
            if not boxes:
                if _cv2() is not None:
                    marker.write_text("")
                return path
            blur_regions(im, boxes).save(out, format="JPEG", quality=90)
            log.info("%s: %d bölge (yüz/plaka) bulanıklaştırıldı", p.name, len(boxes))
            return str(out)
    except Exception as e:  # pragma: no cover - bozuk dosya vb.
        log.warning("bulanıklaştırma başarısız (%s): %s", p.name, e)
        return path
