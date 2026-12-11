# Seyahat Planlama Ajanı (MCP Tabanlı Agentic AI)

BYM452 Doğal Dil İşleme dersi projesi. Kullanıcının doğal dille anlattığı Türkiye içi seyahat isteğini
anlayan, kendi geliştirdiğimiz bir **MCP Server**'daki araçları **MCP protokolü** üzerinden keşfedip
çağıran ve araç sonuçlarına göre planı kendi kendine düzelten bir yapay zekâ ajanı.

Örnek: *"İstanbul'dan Antalya ve İzmir'e 5 günlük tatil, 2 kişiyiz, lüks otel olsun ama bütçemiz 40 bin TL"*

```
🧭 PLAN  1. rota oluştur  2. bütçeyle doğrula  3. aşım varsa alternatif bul
🔧 [1] rota_olustur     ✔ P-1A2B3C: İstanbul → İzmir → Antalya → İstanbul (5 gün)
🔧 [2] plan_dogrula     ✔ P-1A2B3C: GEÇERSİZ → butce_asimi
🔧 [3] alternatif_bul   ✔ P-1A2B3C → P-4D5E6F (ucuz_konaklama): 67,840 → 42,940 TL
🔧 [4] plan_dogrula     ✔ P-4D5E6F: GEÇERSİZ → butce_asimi
🔧 [5] alternatif_bul   ✔ P-4D5E6F → P-7A8B9C (ucuz_konaklama): 42,940 → 34,540 TL
🔧 [6] plan_dogrula     ✔ P-7A8B9C: GEÇERLİ
✅ Görev kontrolü: tamamlandı
```

## Mimari

```
Kullanıcı isteği
   │
   ▼
Ajan (agent/ajan.py) ── 1. Planlama: LLM'den JSON adım planı
   │                    2. Döngü: LLM araç seçer → MCP Client → MCP Server → gözlem → LLM ...
   │                    3. Tamamlanma kontrolü: kural tabanlı + LLM öz değerlendirmesi
   │                       (tamamlanmadıysa döngüye geri döner)
   ▼
MCP Client (agent/mcp_istemci.py) ── stdio üzerinden tools/list (keşif) ve tools/call
   │
   ▼
MCP Server (server/seyahat_server.py) ── 5 araç, iş mantığı server/planlayici.py
```

| Bileşen | Dosya | Görev |
|---|---|---|
| MCP Server | `server/seyahat_server.py` | Araçları MCP protokolüyle sunar (MCP Python SDK, `MCPServer`) |
| İş mantığı | `server/planlayici.py`, `server/veri.py` | Rota, bütçe, doğrulama, alternatif; simülasyon verisi |
| MCP Client | `agent/mcp_istemci.py` | Sunucuyu başlatır, araçları keşfeder, çağırır, zaman aşımı yönetir |
| Ajan | `agent/ajan.py` | Planlama, ajan döngüsü, durum yönetimi, hata yönetimi, sonlandırma |
| LLM istemcisi | `agent/llm.py` | OpenAI uyumlu API (Gemini, Groq, OpenAI, Ollama...) |
| Arayüz | `main.py`, `agent/gorunum.py` | Terminal uygulaması; çağrılan araçları ve sonuçları gösterir |

## MCP araçları

| Araç | Ne yapar |
|---|---|
| `sehirleri_listele` | Desteklenen 10 şehri, önerilen kalış süresini ve öne çıkan yerleri listeler |
| `rota_olustur` | Başlangıç + duraklardan plan kurar: güzergâh sırası, gün dağılımı, otel ve ulaşım seçimi. İsteğe bağlı `sehir_gunleri` (ör. `{"Antalya": 3}`) verilen şehirlerin gününü sabitler, kalan günleri diğer duraklara dağıtır |
| `butce_hesapla` | Ulaşım, konaklama ve günlük harcama dökümüyle toplam maliyeti hesaplar |
| `plan_dogrula` | Bütçe aşımı, dolu otel, 8 saati aşan yolculuk, yetersiz gün kontrolleri |
| `alternatif_bul` | Stratejiye göre yeni plan türetir: `ucuz_konaklama`, `ucuz_ulasim`, `kisa_yolculuk`, `musait_otel` |
| `ulasim_karsilastir` | İki şehir arasındaki otobüs, tren ve uçak seçeneklerini kişi başı fiyat ve süreyle, ucuzdan pahalıya listeler; en ucuz ve en hızlı seçeneği işaretler |
| `otel_listele` | Bir şehrin otellerini seviye, gecelik fiyat, puan ve müsaitlikle ucuzdan pahalıya listeler; `sadece_musait` ve `max_gecelik_tl` ile filtrelenebilir |

Veriler simülasyondur (internet erişimi gerekmez). Demoda ajanın karar vermesini tetiklemek için bazı
durumlar bilerek konmuştur: Kapadokya'daki orta seviye otel ve Fethiye'deki lüks otel doludur,
İstanbul–Trabzon gibi uzun hatlar otobüsle 8 saati aşar.

## Kurulum

Python 3.10 veya üzeri gerekir.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

`.env.example` dosyasını `.env` olarak kopyalayıp LLM bilgilerini girin. Ücretsiz seçenek olarak Google AI
Studio'dan Gemini API anahtarı veya Groq anahtarı alınabilir; yerel çalıştırmak için Ollama da kullanılabilir.

```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-flash-latest
LLM_API_KEY=...
```

## Çalıştırma

```bash
python main.py                      # etkileşimli sohbet (önceki mesajları hatırlar)
python main.py "Ankara'dan 3 günlük Kapadokya gezisi, 2 kişi"
python main.py --ayrinti            # araçlardan dönen JSON'un tamamını da gösterir
python senaryolar.py                # 8 test senaryosunu çalıştırır, sonuclar/sonuc_tablosu.md üretir
```

Her çalışmanın ayrıntılı izi (plan, araç çağrıları, durum) `loglar/` klasörüne JSON olarak kaydedilir.

## Testler

API anahtarı gerektirmeyen otomatik testler: araçlar gerçek MCP protokolü üzerinden çağrılır, ajan döngüsü
ise önceki araç sonucuna göre karar veren kural tabanlı sahte bir modelle uçtan uca test edilir.

```bash
python -m pytest tests -v
```

## Hata yönetimi

- Araç hataları (geçersiz şehir, olmayan plan, hatalı parametre) MCP `is_error` olarak döner; ajan mesajı
  LLM'e iletir, LLM parametreyi düzeltir veya başka araç seçer.
- Bozuk JSON argüman, var olmayan araç adı ve aynı hatalı çağrının tekrarı ajan tarafından yakalanır.
- MCP zaman aşımı / bağlantı hatasında bir kez yeniden denenir.
- 4 ardışık hata, 15 iterasyon ve 5 alternatif denemesi sınırları sonsuz döngüyü önler; sınırda ajan
  eldeki en iyi sonucu açıklar.
- LLM API'si 429/5xx dönerse artan beklemeyle 3 kez denenir.

## Kullanılan teknolojiler

Python, MCP Python SDK (`mcp`, stdio taşıma), OpenAI uyumlu Chat Completions API (function calling),
anyio, pytest. Ajan döngüsü bir çatı (LangChain vb.) kullanılmadan elle yazılmıştır.
