"""Kullanıcıya görünen metinde iç kimlikleri okunur adlara çevirir.

Model ve kural motoru izlenebilirlik için MAT-*, SRC-*, DMG-* gibi kimlikler yazar; ekranda ve PDF'te bunların
Türkçe adları görünür. Kimlikler yapılandırılmış alanlarda (materials, sources, addresses) korunur.
"""
from __future__ import annotations

import re

from .knowledge import Knowledge
from .schemas import Scenario, Violation

_ID = re.compile(r"\b(?:MAT|FORBID|SRC|DMG|CAU|INT)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")

CODE_TR = {
    "ZORUNLU_ADIM_EKSIK": "Zorunlu adım eksik", "KATALOG_DISI": "Katalog dışı malzeme", "YASAK_MALZEME": "Yasak malzeme",
    "KAYNAKSIZ": "Kaynaksız adım", "BILINMEYEN_KAYNAK": "Bilinmeyen kaynak", "R1_GUVENLIK_BEYANI": "Yapısal güvenlik beyanı (R1)",
    "R1_MUHENDIS_YOK": "Mühendis değerlendirmesi eksik (R1)", "GRUP_I_DIKKAT": "I. grup yapı — dikkat", "MINIMUM_MUDAHALE": "Minimum müdahale",
    "TEMSILI_GORSEL": "Temsili görsel", "PAFTA": "Pafta",
}
_TR = str.maketrans({"I": "ı"})


def id_label(k: Knowledge, i: str) -> str:
    if i in k.nodes:
        return k.nodes[i]["label"]
    if i in k.materials:
        return k.materials[i]["name_tr"]
    if i in k.forbidden:
        return k.forbidden[i]["name_tr"]
    if i in k.sources:
        return k.sources[i]["title"]
    return i


def text(k: Knowledge, s: str | None) -> str | None:
    if not s:
        return s
    return _ID.sub(lambda m: id_label(k, m.group(0)), s)


def code_title(code: str) -> str:
    if code in CODE_TR:
        return CODE_TR[code]
    words = code.replace("-", "_").split("_")
    t = " ".join(w.lower() for w in words if w)
    return t[:1].upper() + t[1:]


def violation(k: Knowledge, v: Violation) -> Violation:
    return v.model_copy(update={"message": text(k, v.message), "title": v.title or code_title(v.code)})


def scenario(k: Knowledge, sc: Scenario) -> Scenario:
    steps = [s.model_copy(update={"action": text(k, s.action), "technique": text(k, s.technique)}) for s in sc.steps]
    return sc.model_copy(update={"summary": text(k, sc.summary), "steps": steps, "violations": [violation(k, v) for v in sc.violations]})
