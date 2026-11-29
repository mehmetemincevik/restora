# RESTORA

Tescilli tarihi yapıların restorasyonunda mimara yardımcı olan bir karar destek uygulaması.

Mimar sahada telefonla cephe ve hasar fotoğrafı çeker, varsa rölöveyi (DXF) yükler. RESTORA yapıyı ve hasarları tanır, bölgenin deprem ve iklim bilgisini ekler, restorasyon ilkelerine uygun üç senaryo çıkarır. Mimarın onayladığı senaryo malzeme listesi, uygulama adımları ve kaynaklarıyla birlikte PDF şablona, hasarlar da ölçekli rölöve paftasına işlenir.

Kapsam: kagir anıtsal yapılar (han, hamam, cami, medrese) ve geleneksel ahşap/karma sivil mimari.

> RESTORA öneri üretir, karar vermez. Çıktılar yetkili proje müellifi, inşaat mühendisi ve koruma bölge kurulu onayı olmadan uygulanamaz.

## Temel ilkeler

- **Yapısal güvenlik beyanı yok.** Sistem "yapı güvenli" ya da "güçlendirme gerekmez" demez, statik hesap yapmaz. Yalnızca gözlem, öncelik seviyesi ve "inşaat mühendisi değerlendirmesi" adımı verir.
- **Kaynak uydurmak yok.** Atıflar yalnızca `data/knowledge/sources.json` içindeki doğrulanmış kaynaklardan yapılır.
- **Katalog dışı malzeme yok.** Malzemeler `data/catalog/materials.json` içinden seçilir; tarihi kagirde çimento esaslı harç önerilmez.
- **İki insan onayı.** Hasar listesi ve senaryo seçimi mimar tarafından onaylanır. Onaysız çıktı PDF'e TASLAK damgasıyla çıkar. Her onay iz kaydına yazılır.
- **Kişisel veri.** Fotoğraflardaki yüzler ve araç plakaları modele gitmeden ve PDF'e girmeden bulanıklaştırılır.
- **Temsili görseller etiketlidir.** Yapay zekâyla üretilen "sonra" görseli TEMSİLİ damgası taşır.

## Mimari

```
mobile/  (Expo, React Native)   --HTTP/SSE-->   api/  (NestJS, TypeORM)
                                                   |
                                                   v
                                    agent/  (FastAPI, LangGraph)
                                                   |
                                OpenRouter (Gemini), Open-Meteo, AFAD tablosu
```

| Klasör | İçerik |
|---|---|
| `mobile/` | Proje oluşturma, kamera ve çizim yükleme, canlı ilerleme, onay ekranları, rölöve eşleme, PDF açma |
| `api/` | Kullanıcılar ve roller, projeler, dosyalar, analiz yönetimi, iz kaydı, agent'a köprü |
| `agent/` | Analiz akışı, eleştirmen, onay noktaları, PDF ve pafta üretimi |
| `data/` | Malzeme kataloğu, bilgi grafiği, kaynaklar, yapı tipi kuralları, deprem tablosu, maliyet bantları |
| `docs/` | Tasarım kararları, mevzuat ve kısıtlar, iş modeli |

Analiz akışı:

```
dosyalar -> yapı analizi -> hasar tespiti -> saha bağlamı -> [Onay 1: hasarlar]
  -> senaryolar <-> eleştirmen (en çok 2 tur) -> [Onay 2: senaryo] -> şablon, PDF, pafta
```

Mobil uygulama yalnızca API ile konuşur. Agent dışarıya açık değildir; API ile paylaşılan bir anahtarla korunur.

## Kurulum (Windows)

Gerekenler: Node.js 20+, Python 3.11+, telefonda Expo Go.

### 1. Ortam dosyaları

```powershell
copy agent\.env.example agent\.env
copy api\.env.example api\.env
```

- `agent/.env`: `LLM_MODE=openrouter` ve `OPENROUTER_API_KEY` doldurulur. Anahtar yalnızca bu dosyada durur.
- `api/.env`: yerel çalışma için `DB_TYPE=sqlite`, `SQLITE_PATH=../storage/restora.sqlite`. `JWT_SECRET` (en az 32 karakter), `ADMIN_EMAIL`, `ADMIN_PASSWORD` (en az 10 karakter) doldurulur. `AGENT_TOKEN` iki dosyada aynı olmalı.

### 2. Agent (port 8001)

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn restora_agent.main:app --port 8001
```

### 3. API (port 3000)

```powershell
cd api
npm install
npm run build
npm start
```

İlk açılışta `ADMIN_EMAIL` ile yönetici hesabı oluşur. Diğer kullanıcılar uygulamadaki Kullanıcılar ekranından eklenir.

### 4. Mobil

```powershell
cd mobile
npm install
npx expo start
```

QR kodu Expo Go ile okutun. Uygulamanın Ayarlar ekranında API adresi olarak bilgisayarın yerel ağ IP'sini girin (ör. `http://192.168.1.20:3000`).

### Docker

```powershell
docker compose up -d --build
```

Veritabanı Postgres olur; şema göçlerle kurulur. Dışarıya yalnızca API (3000) açılır.

## Kullanım

1. Yeni proje: ad, konum, tescil grubu, mevcut ve hedef işlev, isteğe bağlı alan (m²).
2. Cephe ve hasar fotoğraflarını çekin; varsa rölöveyi (DXF) yükleyin.
3. Analizi başlatın. Adımlar ekranda canlı ilerler.
4. **Onay 1:** hasarları kabul edin, reddedin, şiddetini düzeltin ya da fotoğrafa kutu çizip eksik hasar ekleyin.
5. **Onay 2:** eleştirmenin incelediği üç senaryodan birini seçin.
6. PDF şablonu ve A3 müdahale paftasını açın.
7. **Rölöveye işleme:** fotoğrafta ve rölövede aynı dört köşeyi aynı sırayla (sol-alt, sağ-alt, sağ-üst, sol-üst) işaretleyin. Hasarlar katmanlı DXF ve gerçek ölçekli A1 PDF olarak rölöveye işlenir.

Proje ekibi proje ekranından yönetilir: projeyi açan kişi sahibidir ve e-postayla üye ekleyebilir. Üye olmayan kişi projeyi göremez.

## Roller

| Rol | Yetki |
|---|---|
| `admin` | Her şey, kullanıcı yönetimi, tüm projeler |
| `mimar` | Proje açma, yükleme, analiz, onaylar, rölöve (üyesi olduğu projelerde) |
| `izleyici` | Üyesi olduğu projeleri yalnızca görüntüleme |

## Testler

Testler internetsiz çalışır (`LLM_MODE=mock`), model kredisi harcamaz.

```powershell
python scripts\validate_data.py
cd agent; pytest
cd api; npm test
cd mobile; npm run typecheck
```

Gerçek sistemde uçtan uca deneme için: `scripts\e2e_api.ps1 -Photo C:\yol\hasar.jpg -Email ... -Password ...`

## Ortam değişkenleri (agent)

| Değişken | Açıklama |
|---|---|
| `LLM_MODE` | `mock` (sabit örnek cevaplar) veya `openrouter` |
| `MODEL_REASONING`, `MODEL_FAST` | Analiz modelleri; varsayılan `google/gemini-4-argon` |
| `MODEL_IMAGE` | Temsili önce/sonra görseli; boşsa üretilmez |
| `LLM_CRITIC` | `false` ise yalnız kural tabanlı eleştirmen çalışır |
| `PRIVACY_BLUR` | Yüz ve plaka bulanıklaştırma; açık kalmalı |
| `AGENT_TOKEN` | API ile paylaşılan anahtar |

## Bilinen sınırlar

- Deprem değerleri: AFAD TDTH değerleri girilmediğinde PDF'te resmî olmayan ESHM20 bölgesel referansı gösterilir ve AFAD olarak etiketlenmez. Proje konumu için AFAD değeri `data/context/afad_hazard.json` dosyasına girilmelidir.
- Maliyet ve süre bantları resmî birim fiyatlardan türetilmiş kaba göstergelerdir; keşif ve yaklaşık maliyet yerine geçmez.
- Rölöve işleme işaretlenen bölgeyi tek düzlem kabul eder ve lens bozulmasını düzeltmez. Ölçek yalnızca DXF'te birim tanımlıysa yazılır.
- Plaka algılama çok eğik veya uzak plakaları kaçırabilir.
- Proje içinde ince yetki yoktur (sahip ve üye).

## Lisanslar

Paketlenen ONNX modelleri ve lisansları: `agent/restora_agent/models/README.md`.
