"""OpenRouter duman testi: gerçek anahtarla tek bir yapı analizi + hasar tespiti çağrısı yapar.

Kullanım (agent/ klasöründe, agent/.env içinde LLM_MODE=openrouter ve OPENROUTER_API_KEY dolu):
    python scripts/smoke_openrouter.py yol/cephe.jpg

Başarılıysa BuildingProfile ve hasar taslaklarını yazdırır.
"""
import sys

from restora_agent.config import get_settings
from restora_agent.knowledge import get_knowledge
from restora_agent.llm import ImageIn, LLMClient
from restora_agent.schemas import Location, ProjectInput


def main() -> None:
    s = get_settings()
    if s.llm_mode != "openrouter":
        sys.exit("agent/.env içinde LLM_MODE=openrouter olmalı")
    img = sys.argv[1] if len(sys.argv) > 1 else sys.exit("Kullanım: python scripts/smoke_openrouter.py <fotoğraf>")
    llm = LLMClient()
    p = ProjectInput(project_id="smoke", name="Duman testi", location=Location(lat=41.01, lon=28.97), target_use="butik otel")
    print(f"Model: {s.model_reasoning} / {s.model_fast}")
    prof = llm.analyze_building(p, [ImageIn(file_id="f1", path=img)], [])
    print("YAPI:", prof.model_dump_json(indent=2))
    k = get_knowledge()
    causes = [n for n in k.nodes.values() if n["type"] == "cause"]
    drafts = llm.detect_damages(ImageIn(file_id="f1", path=img), 0, prof.typology, k.damage_types(prof.typology), causes, [])
    print(f"HASAR ({len(drafts)}):")
    for d in drafts:
        print(" ", d.model_dump_json())


if __name__ == "__main__":
    main()
