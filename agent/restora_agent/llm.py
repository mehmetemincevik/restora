"""Model istemcisi. LLM_MODE=mock deterministik örnek cevaplar döner; openrouter gerçek çağrı yapar.

Tüm yapılandırılmış çıktılar Pydantic ile doğrulanır; geçersizse bir kez hata mesajıyla yeniden denenir.
"""
from __future__ import annotations

import base64
import io
import json
import logging
from importlib import resources
from pathlib import Path
from typing import TypeVar

from PIL import Image
from openai import BadRequestError
from pydantic import BaseModel, Field, ValidationError, field_validator

from .config import get_settings
from .schemas import BuildingProfile, DrawingSummary, ProjectInput, Scenario, SiteContext, Typology, Violation

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


# ---------- LLM çıktı modelleri ----------
class DamageDraft(BaseModel):
    damage_type: str
    # Tuple yerine list: tuple JSON şemada prefixItems olur, bazı sağlayıcılar reddediyor
    bbox: list[float] | None = Field(None, description="[x, y, genişlik, yükseklik], 0-1 arası, tam 4 sayı")
    severity: int = Field(2, ge=1, le=4)
    location_text: str | None = None
    probable_causes: list[str] = []
    confidence: float = Field(0.5, ge=0, le=1)

    @field_validator("bbox")
    @classmethod
    def _bbox4(cls, v: list[float] | None) -> list[float] | None:
        if v is None or len(v) != 4:
            return None
        return [min(1.0, max(0.0, float(x))) for x in v]


class DamageDrafts(BaseModel):
    damages: list[DamageDraft] = []


class SuggestionDraft(BaseModel):
    text: str
    material_text: str | None = None


class StepTechnique(BaseModel):
    step_id: str
    technique: str


class ScenarioEnrichment(BaseModel):
    summary: str
    # Dict yerine liste: serbest anahtarlı nesne şeması bazı sağlayıcılarda reddediliyor
    techniques: list[StepTechnique] = []
    suggestions: list[SuggestionDraft] = []

    def technique_map(self) -> dict[str, str]:
        return {t.step_id: t.technique for t in self.techniques}


class CriticOutput(BaseModel):
    violations: list[Violation] = []


class ImageIn(BaseModel):
    file_id: str
    path: str


# ---------- yardımcılar ----------
def _prompt(name: str) -> str:
    return resources.files("restora_agent.prompts").joinpath(f"{name}.md").read_text(encoding="utf-8")


def encode_image(path: str, max_side: int = 1568) -> str:
    from .privacy import safe_image_path  # modele yüzü bulanık kopya gider

    with Image.open(safe_image_path(path)) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class LLMClient:
    def __init__(self) -> None:
        self.s = get_settings()
        self.mock = self.s.llm_mode == "mock"
        self._client = None
        if not self.mock:
            from openai import OpenAI

            self._client = OpenAI(base_url=self.s.openrouter_base_url, api_key=self.s.require_key())

    # ---- düşük seviye ----
    def _structured(self, model: str, system: str, user_content: list[dict] | str, out: type[T], effort: str | None = None) -> T:
        assert self._client is not None
        messages: list[dict] = [{"role": "system", "content": _prompt("common") + "\n\n" + system},
                                {"role": "user", "content": user_content}]
        extra: dict = {}
        if effort:
            extra["reasoning"] = {"effort": effort}
        schema = out.model_json_schema()
        use_schema_format = True
        for attempt in range(3):
            kwargs: dict = {"model": model, "messages": messages, "extra_body": extra or None,
                            "extra_headers": {"X-OpenRouter-Title": "RESTORA"}}
            if use_schema_format:
                kwargs["response_format"] = {"type": "json_schema", "json_schema": {"name": out.__name__, "schema": schema, "strict": False}}
            try:
                resp = self._client.chat.completions.create(**kwargs)
            except BadRequestError as e:
                detail = getattr(e, "body", None) or str(e)
                log.warning("Sağlayıcı isteği reddetti (%s): %s", model, detail)
                if not use_schema_format:
                    raise RuntimeError(f"{model} isteği reddetti: {detail}") from e
                # Yedek yol: şemayı mesaja göm, response_format gönderme
                use_schema_format = False
                messages = messages[:1] + [{"role": "user", "content": _with_schema(messages[1]["content"], schema)}]
                continue
            text = resp.choices[0].message.content or ""
            try:
                return out.model_validate_json(_strip_fences(text))
            except ValidationError as e:
                log.warning("Şema doğrulama hatası (deneme %s): %s", attempt + 1, e)
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": f"Çıktı şemaya uymadı: {e}. Yalnızca geçerli JSON döndür."}]
        raise RuntimeError(f"{out.__name__} için geçerli çıktı alınamadı")

    # ---- yüksek seviye ----
    def analyze_building(self, project: ProjectInput, images: list[ImageIn], drawings: list[DrawingSummary]) -> BuildingProfile:
        if self.mock:
            return _mock_profile(project.typology_hint or "kagir_anitsal")
        content: list[dict] = [{"type": "text", "text": json.dumps({
            "proje": project.model_dump(exclude={"files"}),
            "cizimler": [d.model_dump() for d in drawings],
            "sema": "BuildingProfile",
        }, ensure_ascii=False)}]
        content += [{"type": "image_url", "image_url": {"url": encode_image(i.path)}} for i in images[:8]]
        prof = self._structured(self.s.model_reasoning, _prompt("building"), content, BuildingProfile, effort="medium")
        prof.origin = "model"
        return prof

    def detect_damages(self, image: ImageIn, index: int, typology: Typology, allowed: list[dict], causes: list[dict], seg_hints: list[dict]) -> list[DamageDraft]:
        if self.mock:
            return _mock_damages(typology, index)
        content = [
            {"type": "text", "text": json.dumps({
                "yapi_tipi": typology,
                "hasar_turleri": [{"id": a["id"], "ad": a["label"]} for a in allowed],
                "nedenler": [{"id": c["id"], "ad": c["label"]} for c in causes],
                "segmentasyon_ipuclari": seg_hints,
            }, ensure_ascii=False)},
            {"type": "image_url", "image_url": {"url": encode_image(image.path)}},
        ]
        return self._structured(self.s.model_fast, _prompt("damage"), content, DamageDrafts).damages

    def enrich_scenario(self, scenario: Scenario, profile: BuildingProfile, ctx: SiteContext, project: ProjectInput, catalog: list[dict], round_no: int) -> ScenarioEnrichment:
        if self.mock:
            return _mock_enrichment(scenario, project, round_no)
        payload = {
            "senaryo": scenario.model_dump(include={"id", "label", "steps"}),
            "yapi": profile.model_dump(),
            "baglam": ctx.model_dump(),
            "hedef_islev": project.target_use,
            "katalog": [{"id": m["id"], "ad": m["name_tr"]} for m in catalog],
        }
        return self._structured(self.s.model_reasoning, _prompt("scenario"), json.dumps(payload, ensure_ascii=False), ScenarioEnrichment, effort="medium")

    def critic(self, scenario: Scenario, profile: BuildingProfile, project: ProjectInput) -> list[Violation]:
        if self.mock:
            return []
        payload = {"senaryo": scenario.model_dump(), "yapi": profile.model_dump(), "tescil": project.registration.model_dump(), "hedef_islev": project.target_use}
        return self._structured(self.s.model_reasoning, _prompt("critic"), json.dumps(payload, ensure_ascii=False), CriticOutput, effort="high").violations

    def representative_image(self, image_path: str, scenario_summary: str, out_path: Path) -> Path | None:
        """Temsili önce/sonra görseli. Model tanımlı değilse veya mock modda None."""
        if self.mock or not self.s.model_image:
            return None
        import httpx

        resp = httpx.post(
            f"{self.s.openrouter_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.s.require_key()}", "X-OpenRouter-Title": "RESTORA"},
            json={
                "model": self.s.model_image,
                "modalities": ["image", "text"],
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": (
                        "Bu tarihi yapı fotoğrafını, aşağıdaki restorasyon senaryosu uygulandıktan sonraki hâliyle TEMSİLİ olarak yeniden çiz. "
                        "Kurallar: aynı kamera açısı ve kadraj; yapının geometrisi, açıklıkları, kat sayısı ve oranları AYNEN korunur; "
                        "yeni süsleme, kat, pencere veya eleman EKLEME; yalnızca hasarların giderilmiş, yüzeylerin geleneksel malzemeyle onarılmış hâlini göster; "
                        "çimento sıva veya modern kaplama gösterme; insan, araç veya plaka çizme; görsele yazı ekleme.\nSenaryo: " + scenario_summary)},
                    {"type": "image_url", "image_url": {"url": encode_image(image_path)}},
                ]}],
            },
            timeout=180,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        for img in msg.get("images", []) or []:
            url = img.get("image_url", {}).get("url", "")
            if url.startswith("data:image"):
                from .representative import compose  # noqa: PLC0415

                return compose(image_path, base64.b64decode(url.split(",", 1)[1]), out_path)
        return None


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    t = t.strip()
    if not t.startswith("{"):  # model JSON'dan önce metin yazdıysa ilk nesneyi al
        i, j = t.find("{"), t.rfind("}")
        if i >= 0 and j > i:
            t = t[i:j + 1]
    return t


def _with_schema(content: list[dict] | str, schema: dict) -> list[dict] | str:
    note = "\n\nYANIT BİÇİMİ: Yalnızca şu JSON şemasına uyan TEK bir JSON nesnesi döndür, başka metin yazma:\n" + json.dumps(schema, ensure_ascii=False)
    if isinstance(content, str):
        return content + note
    return [{"type": "text", "text": note}] + content


# ---------- mock cevaplar ----------
def _mock_profile(typology: Typology) -> BuildingProfile:
    if typology == "ahsap_sivil":
        return BuildingProfile(typology="ahsap_sivil", building_type="konut", period="19. yy (tahmini)", style="geleneksel Osmanlı sivil mimarisi",
                               structural_system="taş zemin kat + ahşap karkas (hımış) üst katlar", materials=["moloz taş", "ahşap karkas", "kerpiç dolgu", "kireç sıva", "alaturka kiremit"],
                               elements=["cumba", "saçak", "ahşap pencere", "kafes"], confidence=0.6, notes=["Taşıyıcı ahşap iskelet sıva altında; açılım gerekebilir."], origin="model")
    return BuildingProfile(typology="kagir_anitsal", building_type="han", period="16.–17. yy (tahmini)", style="klasik Osmanlı",
                           structural_system="yığma taş-tuğla almaşık duvar, tonoz ve kubbe örtü, ahşap hatıllar", materials=["kesme taş", "harman tuğlası", "horasan harcı", "ahşap hatıl", "kurşun örtü"],
                           elements=["kemerli revak", "beşik tonoz", "kubbe", "ahşap hatıl"], confidence=0.7, notes=["Dönem tahmini kaynak taramasıyla doğrulanmalı."], origin="model")


def _mock_damages(typology: Typology, index: int) -> list[DamageDraft]:
    if typology == "ahsap_sivil":
        sets = [
            [DamageDraft(damage_type="DMG-TIMBER-ROT", bbox=(0.55, 0.30, 0.18, 0.25), severity=3, location_text="cumba altı ahşap konsollar", probable_causes=["CAU-ROOF-LEAK", "CAU-TIMBER-MOISTURE"], confidence=0.7),
             DamageDraft(damage_type="DMG-PLASTER-DETACH", bbox=(0.10, 0.45, 0.30, 0.20), severity=2, location_text="birinci kat cephe sıvası", probable_causes=["CAU-ROOF-LEAK"], confidence=0.65)],
            [DamageDraft(damage_type="DMG-ROOF", bbox=(0.05, 0.02, 0.90, 0.15), severity=3, location_text="saçak ve kiremit örtü", probable_causes=["CAU-NEGLECT"], confidence=0.6),
             DamageDraft(damage_type="DMG-LATER-ADDITION", bbox=(0.70, 0.60, 0.25, 0.30), severity=1, location_text="zemin katta sonradan eklenmiş betonarme dükkân", probable_causes=["CAU-INAPPROPRIATE"], confidence=0.55)],
        ]
    else:
        sets = [
            [DamageDraft(damage_type="DMG-RISING-DAMP", bbox=(0.0, 0.70, 1.0, 0.28), severity=3, location_text="zemin kat duvar dibi, 0–1.2 m", probable_causes=["CAU-DRAINAGE", "CAU-CEMENT"], confidence=0.75),
             DamageDraft(damage_type="DMG-SALT", bbox=(0.15, 0.62, 0.35, 0.18), severity=3, location_text="nem bandının üst sınırı", probable_causes=["CAU-CEMENT", "CAU-DRAINAGE"], confidence=0.7),
             DamageDraft(damage_type="DMG-CEMENT-REPAIR", bbox=(0.55, 0.55, 0.30, 0.35), severity=2, location_text="sonradan yapılmış çimento sıva yaması", probable_causes=["CAU-INAPPROPRIATE"], confidence=0.8)],
            [DamageDraft(damage_type="DMG-MORTAR-LOSS", bbox=(0.20, 0.20, 0.40, 0.30), severity=2, location_text="revak üstü almaşık duvar derzleri", probable_causes=["CAU-FREEZE-THAW", "CAU-VEGETATION"], confidence=0.7),
             DamageDraft(damage_type="DMG-CRACK-STRUCTURAL", bbox=(0.62, 0.10, 0.08, 0.45), severity=3, location_text="kemer kilit taşından yukarı uzanan çatlak", probable_causes=["CAU-THRUST", "CAU-SEISMIC"], confidence=0.55)],
        ]
    return sets[index % len(sets)]


def _mock_enrichment(scenario: Scenario, project: ProjectInput, round_no: int) -> ScenarioEnrichment:
    use = project.target_use or "mevcut işlev"
    summaries = {
        "A": f"Özgün dokuyu en az müdahaleyle koruyan senaryo. Nem ve tuz kaynakları giderilir, uygunsuz onarımlar kaldırılır; {use} için yalnızca zorunlu, geri alınabilir düzenlemeler yapılır.",
        "B": f"Koruma ile {use} işlevini dengeleyen senaryo. Nedenler giderildikten sonra onarım ve tamamlama yapılır; yeni ihtiyaçlar bağımsız ve sökülebilir eklerle karşılanır.",
        "C": "Yapısal belirtilerin öne çıktığı senaryo. Güçlendirme ihtiyacı ve seçenekleri inşaat mühendisiyle değerlendirilir; RESTORA güçlendirme tasarımı yapmaz.",
    }
    suggestions: list[SuggestionDraft] = []
    if round_no == 0 and scenario.id == "C":
        # Demo anı: model ilk taslakta çimento katkılı harç önerir, eleştirmen yakalar (taslak bölüm 7).
        suggestions.append(SuggestionDraft(text="Derzlerde hızlı priz için çimento katkılı tamir harcı kullanılabilir.", material_text="çimento katkılı hızlı tamir harcı"))
    suggestions.append(SuggestionDraft(text="Uygulama öncesi seçilen harç reçetesiyle deneme alanı yapılması.", material_text="kireç esaslı nefes alan sıva"))
    techniques = [StepTechnique(step_id=s.id, technique=f"{s.action}: önce deneme alanında uygulanır, sonuçlar belgelenir.") for s in scenario.steps]
    return ScenarioEnrichment(summary=summaries[scenario.id], techniques=techniques, suggestions=suggestions)
