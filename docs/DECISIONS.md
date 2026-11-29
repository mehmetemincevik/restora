# Tasarım kararları

Projede verilen başlıca kararlar ve gerekçeleri. Mevzuat çerçevesi için `RESTORA_regulasyon_ve_kisitlar.pdf`, iş modeli için `RESTORA_monetizasyon.pdf`.

## Ürün

- **Kapsam:** kagir anıtsal yapılar ve geleneksel ahşap/karma sivil mimari. Tek çekirdek, iki kural modülü (`data/rules/typologies.json`).
- **Yapısal güvenlik:** sistem güvenlik beyanı vermez, statik hesap yapmaz. Gözlemleri ve deprem bağlamını birleştirip bir öncelik seviyesi (düşük, orta, yüksek, acil) verir ve inşaat mühendisi değerlendirmesini zorunlu adım olarak ekler.
- **Sorumluluk:** iki insan onayı (hasar listesi, senaryo), iz kaydı ve her çıktıda feragat notu. Onaylanmamış belge TASLAK damgası taşır.
- **Kurul:** çıktılar koruma bölge kurulunun beklediği biçime yakın tutulur (müdahale paftası, ölçekli rölöve işlemesi, antet ve imza kutuları), ama hepsi müellif imzası bekleyen taslaktır.

## Senaryo üretimi

- **İskelet kuraldan, metin modelden.** A/B/C senaryolarının adımları bilgi grafiğinden (`data/graph/graph.json`: hasar, neden, müdahale, malzeme, kaynak) kural motoruyla çıkar. Model yalnızca açıklamayı zenginleştirir ve öneri ekler. Böylece model malzeme ya da kaynak uyduramaz.
- **Eleştirmen.** Her senaryo önce kural tabanlı kontrollerden (katalog dışı malzeme, çimento, mühendis adımı eksikliği, ilke uyumu) geçer, sonra isteğe bağlı model eleştirisinden. İhlal varsa en çok iki tur yeniden planlanır. Yasak malzemenin sökülmesini öneren adım ihlal sayılmaz.
- **Kaynaklar.** 15 kaynak resmî metinlerle karşılaştırıldı (`verified_ref`). PDF'te numaralı atıf kullanılır; bilgi tabanında olmayan kaynak "bulunamadı" diye yazılır.

## Veri ve bağlam

- **Deprem:** öncelik AFAD TDTH değerleridir. AFAD sitesine erişilemediği için Hatay demo konumuna ESHM20 (EFEHR, CC BY 4.0) referans değerleri grafikten okunarak girildi. Bu değerler her yerde "resmî değil" olarak ayrı gösterilir, AFAD alanına yazılmaz, tasarım için kullanılmaz.
- **İklim:** Open-Meteo arşivinden don günü, don-çözülme ve yağış.
- **Maliyet bantları:** 2026 resmî birim maliyetlerinden türetilen TL/m² ve süre aralıkları. Dar kapsam bandı varsayımdır; uzman teyidi gerekir.

## Teknik

- **Monorepo:** `mobile`, `api`, `agent`, `data`. Veri sözleşmesi `agent/restora_agent/schemas.py`; `mobile/src/types.ts` bunu aynalar.
- **Agent:** FastAPI ve LangGraph. Onaylar LangGraph interrupt ile beklenir. Çalışma durumu SQLite'ta tutulur; agent yeniden başlasa da onay bekleyen analizler sürer, ilerleme olayları `events.jsonl` dosyasından geri yüklenir.
- **Model erişimi:** OpenRouter. Varsayılan `google/gemini-4-argon` (görüntü anlamada güçlü). Model adları sürüm olarak sabitlenir; "latest" takma adları kullanılmaz, çünkü model ve fiyat habersiz değişebilir. Testler için `LLM_MODE=mock` internetsiz çalışır.
- **Şema uyumu:** bazı sağlayıcılar JSON şemasında tuple ve serbest anahtarlı nesneyi reddettiği için şemalar liste olarak yazıldı; şema reddedilirse şema mesaja gömülerek yeniden denenir.
- **API:** NestJS ve TypeORM. Postgres'te şema göçlerle yönetilir; yerel geliştirmede sql.js (native derleme gerektirmez).
- **Kimlik doğrulama:** JWT, scrypt parola özeti, roller (`admin`, `mimar`, `izleyici`). Onaylayan kişinin adı istemciden değil oturumdan alınır. Başarısız girişte geçici kilit.
- **Proje yetkisi:** projeyi açan sahip olur, e-postayla üye ekler. Üye olmayan için proje ve ona bağlı her şey 404 döner; projenin varlığı da belli olmaz.
- **Agent erişimi:** agent'a yalnız API ulaşır, paylaşılan anahtarla (`AGENT_TOKEN`).
- **Kişisel veri:** YuNet ile yüz, PP-OCRv3 metin algılayıcı ve biçim süzgeciyle plaka bulanıklaştırılır. Modele ve PDF'e yalnız bulanık kopya gider; özgün dosya değişmez.
- **Rölöve işleme:** fotoğraf ve DXF üzerinde mimarın işaretlediği dört nokta çiftinden homografi hesaplanır, onaylı hasar kutuları çizim koordinatlarına taşınır. Çıktı: özgün çizim korunarak `RESTORA_*` katmanları eklenmiş DXF ve gerçek ölçekli A1 PDF. Analizden sonra yüklenen DXF de yeni analiz gerekmeden kullanılabilir.
- **Mobil:** Expo ve Expo Router. Oturum anahtarı `expo-secure-store`'da tutulur. Android dosya seçicisinden gelen dosyalar `content://` adresinden okunur ve doğru uzantıyla gönderilir.
- **Docker:** veritabanı ve agent dışarıya port açmaz; servislerde sağlık kontrolü var.
