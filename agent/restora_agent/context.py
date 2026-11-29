"""Saha bağlamı: AFAD tablosu ve Open-Meteo iklim verisi."""
from __future__ import annotations

import logging
from datetime import date

import httpx

from .config import get_settings
from .knowledge import get_knowledge
from .schemas import Climate, Hazard, ProjectInput, ReferenceHazard, SiteContext

log = logging.getLogger(__name__)
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def reference_for(lat: float, lon: float) -> ReferenceHazard | None:
    """AFAD yoksa resmî olmayan bölgesel model (ESHM20). Asla AFAD olarak etiketlenmez."""
    ref = get_knowledge().nearest_ref(lat, lon)
    if ref is None:
        return None
    return ReferenceHazard(model=ref["model"], location_id=ref["id"], pga=ref.get("pga"), sa_0_2=ref.get("sa_0_2"), sa_1_0=ref.get("sa_1_0"),
                           return_period_years=ref.get("return_period_years", 475), site=ref.get("site", "kaya (referans)"),
                           license=ref.get("license"), retrieved_on=ref.get("retrieved_on"))


def hazard_for(lat: float, lon: float) -> Hazard:
    loc = get_knowledge().nearest_afad(lat, lon)
    if loc is None:
        return Hazard(source="AFAD TDTH", note="Bu konum için AFAD değeri tabloda yok. tdth.afad.gov.tr'den alınıp data/context/afad_hazard.json'a eklenmeli.",
                      reference=reference_for(lat, lon))
    if loc.get("pga_dd2") is None:
        return Hazard(source="AFAD TDTH", location_id=loc["id"], note="AFAD değeri girilmemiş (tablo boş). Tahmin yürütülmedi.",
                      reference=reference_for(lat, lon))
    return Hazard(source="AFAD TDTH", location_id=loc["id"], pga_dd2=loc["pga_dd2"], ss_dd2=loc.get("ss_dd2"), s1_dd2=loc.get("s1_dd2"),
                  note=f"Değerler {loc.get('retrieved_on') or 'tarih belirtilmemiş'} tarihinde haritadan alındı.")


def climate_for(lat: float, lon: float) -> Climate:
    s = get_settings()
    if s.llm_mode == "mock" or not s.climate_live:
        return Climate(source="örnek (mock)", period="—", mean_tmin_c=9.0, mean_tmax_c=18.5, annual_precip_mm=820.0,
                       frost_days_per_year=12.0, freeze_thaw_cycles_per_year=10.0, note="Mock modda canlı iklim verisi çekilmez.")
    y = date.today().year - 1
    params = {"latitude": lat, "longitude": lon, "start_date": f"{y - 4}-01-01", "end_date": f"{y}-12-31",
              "daily": "temperature_2m_min,temperature_2m_max,precipitation_sum", "timezone": "auto"}
    try:
        r = httpx.get(ARCHIVE_URL, params=params, timeout=30)
        r.raise_for_status()
        d = r.json()["daily"]
    except Exception as e:
        log.warning("Open-Meteo hatası: %s", e)
        return Climate(source="Open-Meteo", note=f"İklim verisi alınamadı: {e}")
    tmin = [v for v in d["temperature_2m_min"] if v is not None]
    tmax = [v for v in d["temperature_2m_max"] if v is not None]
    pr = [v for v in d["precipitation_sum"] if v is not None]
    years = 5
    frost = sum(1 for v in tmin if v < 0) / years
    ft = sum(1 for lo, hi in zip(d["temperature_2m_min"], d["temperature_2m_max"]) if lo is not None and hi is not None and lo < 0 < hi) / years
    return Climate(source="Open-Meteo (ERA5 arşivi)", period=f"{y - 4}–{y}",
                   mean_tmin_c=round(sum(tmin) / len(tmin), 1) if tmin else None,
                   mean_tmax_c=round(sum(tmax) / len(tmax), 1) if tmax else None,
                   annual_precip_mm=round(sum(pr) / years, 0) if pr else None,
                   frost_days_per_year=round(frost, 1), freeze_thaw_cycles_per_year=round(ft, 1))


def build_context(project: ProjectInput) -> SiteContext:
    lat, lon = project.location.lat, project.location.lon
    hz, cl = hazard_for(lat, lon), climate_for(lat, lon)
    notes: list[str] = []
    if cl.freeze_thaw_cycles_per_year and cl.freeze_thaw_cycles_per_year >= 20:
        notes.append("Don-çözülme döngüsü sık: derz ve yüzey onarımlarında don dönemi dışında uygulama ve geçirgen malzeme önemli.")
    if project.coastal:
        notes.append("Kıyıya yakın: tuz etkisi yüksek; tuz yönetimi (kurban sıva, ölçüm) öncelikli.")
    if hz.pga_dd2 is None and hz.reference and hz.reference.pga is not None:
        notes.append(f"AFAD değeri yok; resmî olmayan bölgesel model ({hz.reference.model}) PGA ≈ {hz.reference.pga} g (475 yıl, kaya). "
                     "TBDY değerlendirmesi için AFAD TDTH değeri mühendisçe alınmalı.")
    elif hz.pga_dd2 is None:
        notes.append("Deprem tehlike değeri eksik; yapısal öncelik yalnızca gözleme dayanıyor.")
    return SiteContext(hazard=hz, climate=cl, coastal=project.coastal, notes=notes)
