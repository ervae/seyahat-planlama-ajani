"""Seyahat Planlama Ajanı: planlama, dinamik araç seçimi, durum yönetimi, ajan döngüsü,
tamamlanma kontrolü ve hata yönetimi.

Akış (proje dokümanındaki Şekil 1 ile aynı):
    Kullanıcı isteği → Planlama → [LLM araç seçer → MCP Client → MCP Server → Gözlem]* →
    Görev tamamlandı mı? (Hayır → döngüye dön) → Nihai cevap
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Callable

from .llm import LLMHatasi, LLMIstemcisi
from .mcp_istemci import MCPIstemcisi

SISTEM_ISTEMI = """Sen Türkiye içi seyahat planlayan bir yapay zekâ ajanısın. Kullanıcıyla Türkçe konuşursun.
Elindeki araçlar bir MCP Server üzerinden sunuluyor; fiyat, süre, otel ve rota bilgisini ASLA uydurma,
her zaman araçlardan al.

Çalışma kuralları:
1. Seyahat planı istenirse önce rota_olustur ile plan kur. Başlangıç şehri, gidilecek şehirler veya gün sayısı
   belirtilmemişse ve makul bir varsayım yapamıyorsan araç çağırmadan kullanıcıya sor.
2. Plan oluşturduktan sonra MUTLAKA plan_dogrula çağır (kullanıcı bütçe verdiyse butce_tl ile).
3. Doğrulama 'gecerli: false' dönerse sorunları oku ve uygun stratejiyle alternatif_bul çağır:
   otel_dolu → musait_otel, butce_asimi → önce ucuz_konaklama sonra ucuz_ulasim,
   uzun_yolculuk → kisa_yolculuk. Birden fazla sorun varsa en kritik olanla başla.
4. alternatif_bul'dan dönen YENİ plan_id'yi tekrar plan_dogrula ile kontrol et. Geçerli olana kadar
   (en fazla 4 alternatif denemesi) bu döngüyü sürdür. Hiçbir alternatif yetmezse kullanıcıya
   gün veya şehir sayısını azaltmayı öner.
5. Bir araç hata döndürürse hata mesajını oku: parametreyi düzelt, başka bir araç dene (ör. şehir
   bulunamadıysa sehirleri_listele) veya kullanıcıya açıkla. Aynı hatalı çağrıyı tekrarlama.
6. Araç gerektirmeyen sorulara (selamlaşma, genel seyahat tavsiyesi, sistemin ne yaptığı) araç
   çağırmadan doğrudan cevap ver.
7. Nihai cevapta: rota, şehir başına gün ve otel, ulaşım bacakları, maliyet dökümü, toplam tutar,
   yapılan değişiklikler ve nedenleri, kısa gezi önerileri. Kısa ve düzenli yaz; en son geçerli planın
      plan_id'sini belirt.
8. Kullanıcı yalnızca iki şehir arasındaki ulaşımı soruyorsa (ör. "İstanbul'dan Trabzon'a nasıl
   gidebilirim?") plan kurma, ulasim_karsilastir çağır. Yalnızca bir şehirdeki otelleri soruyorsa
   otel_listele çağır (bütçe sınırı varsa max_gecelik_tl, sadece boş oteller isteniyorsa
   sadece_musait kullan). Bunlar bilgi araçlarıdır: sonucu doğrudan özetle, rota_olustur ve
      doğrulama döngüsüne sokma.
9. Kullanıcının verdiği bütçeyi, gün sayısını ve plan_dogrula'daki max_gunluk_yolculuk_saat
   değerini (varsayılan 8) kendi başına gevşetme. Bu kısıtlarla geçerli plan bulunamazsa
   hangi kısıtın gevşetilmesi gerektiğini kullanıcıya öner ve onayını bekle."""

PLANLAMA_ISTEMI = """Aşağıdaki kullanıcı isteği için bir eylem planı çıkar. Kullanabileceğin araçlar:
{araclar}

Sadece şu JSON biçiminde cevap ver:
{{"arac_gerekli": true/false,
  "adimlar": ["1. adım ...", "2. adım ..."],
  "eksik_bilgi": "kullanıcıya sorulması gereken bilgi varsa yaz, yoksa null"}}

Kullanıcı isteği: {istek}"""

KONTROL_ISTEMI = """Bir seyahat planlama ajanının bir görevi tamamlayıp tamamlamadığını değerlendiriyorsun.

Kullanıcı isteği: {istek}
Ajanın planı: {plan}
Araç çağrı geçmişi:
{gecmis}

Ajanın vermek üzere olduğu nihai cevap:
{cevap}

Görev tamamlandı mı? Kullanıcının istediği her şey (bütçe, gün, şehirler, kısıtlar) karşılandı mı veya
karşılanamıyorsa nedeni kullanıcıya açıklandı mı? Kullanıcıdan eksik bilgi istemek de geçerli bir
tamamlanmadır. Sadece JSON ver:
{{"tamamlandi": true/false, "gerekce": "...", "eksik": "tamamlanmadıysa ne yapılmalı, yoksa null"}}"""


@dataclass
class AracKaydi:
    adim: int
    arac: str
    argumanlar: dict
    basarili: bool
    ozet: str
    sure_sn: float


@dataclass
class AjanDurumu:
    """Görevin o anki durumu (State Management)."""
    istek: str
    plan: list[str] = field(default_factory=list)
    arac_gerekli: bool = True
    arac_gecmisi: list[AracKaydi] = field(default_factory=list)
    planlar: dict[str, dict] = field(default_factory=dict)  # plan_id → {gecerli, toplam_tl}
    son_plan_id: str | None = None
    iterasyon: int = 0
    ardisik_hata: int = 0
    kontrol_sayisi: int = 0
    durum: str = "devam"   # devam | tamamlandi | limit | basarisiz
    nihai_cevap: str = ""

    def gecmis_ozeti(self) -> str:
        if not self.arac_gecmisi:
            return "(hiç araç çağrılmadı)"
        return "\n".join(
            f"{k.adim}. {k.arac}({json.dumps(k.argumanlar, ensure_ascii=False)}) → "
            f"{'OK' if k.basarili else 'HATA'}: {k.ozet}" for k in self.arac_gecmisi
        )

    def cagrilan_araclar(self) -> list[str]:
        return [k.arac for k in self.arac_gecmisi]

    def sozluk(self) -> dict:
        return asdict(self)


class SeyahatAjani:
    def __init__(self, llm: LLMIstemcisi, mcp: MCPIstemcisi, max_iterasyon: int = 15,
                 max_ardisik_hata: int = 4, max_kontrol: int = 2, max_alternatif: int = 5,
                 olay: Callable[[str, dict], None] | None = None):
        self.llm = llm
        self.mcp = mcp
        self.max_iterasyon = max_iterasyon
        self.max_alternatif = max_alternatif
        self.max_ardisik_hata = max_ardisik_hata
        self.max_kontrol = max_kontrol
        self.olay = olay or (lambda tur, veri: None)
        self.sohbet_gecmisi: list[dict] = []  # önceki turların kullanıcı/nihai cevap mesajları

    # ------------------------------------------------------------------ ana giriş
    async def calistir(self, istek: str) -> AjanDurumu:
        durum = AjanDurumu(istek=istek)
        araclar = self.mcp.openai_arac_tanimlari()
        self.olay("kesif", {"araclar": [a["function"]["name"] for a in araclar]})

        try:
            self._planla(durum, araclar)
            await self._dongu(durum, araclar)
        except LLMHatasi as e:
            durum.durum = "basarisiz"
            durum.nihai_cevap = f"Dil modeline ulaşılamadı, isteği tamamlayamadım. ({e})"
            self.olay("hata", {"mesaj": str(e)})

        self.sohbet_gecmisi += [{"role": "user", "content": istek},
                                {"role": "assistant", "content": durum.nihai_cevap}]
        self.olay("bitti", {"durum": durum.durum, "cevap": durum.nihai_cevap,
                            "araclar": durum.cagrilan_araclar(), "iterasyon": durum.iterasyon})
        return durum

    # ------------------------------------------------------------------ planlama
    def _planla(self, durum: AjanDurumu, araclar: list[dict]) -> None:
        arac_listesi = "\n".join(f"- {a['function']['name']}: {a['function']['description'].splitlines()[0]}"
                                 for a in araclar)
        mesajlar = [*self.sohbet_gecmisi,
                    {"role": "user", "content": PLANLAMA_ISTEMI.format(araclar=arac_listesi, istek=durum.istek)}]
        veri = self._json_iste(mesajlar)
        if veri:
            durum.plan = [str(a) for a in veri.get("adimlar") or []]
            durum.arac_gerekli = bool(veri.get("arac_gerekli", True))
        self.olay("plan", {"adimlar": durum.plan, "arac_gerekli": durum.arac_gerekli,
                           "eksik_bilgi": (veri or {}).get("eksik_bilgi")})

    # ------------------------------------------------------------------ ajan döngüsü
    async def _dongu(self, durum: AjanDurumu, araclar: list[dict]) -> None:
        plan_metni = "\n".join(durum.plan) or "(plan yok)"
        mesajlar: list[dict] = [
            {"role": "system", "content": SISTEM_ISTEMI + f"\n\nBu görev için çıkardığın plan:\n{plan_metni}"},
            *self.sohbet_gecmisi,
            {"role": "user", "content": durum.istek},
        ]
        basarisiz_cagrilar: set[str] = set()

        while durum.iterasyon < self.max_iterasyon:
            durum.iterasyon += 1
            cevap = self.llm.sohbet(mesajlar, araclar)

            # --- LLM araç çağırmak istiyor (Dynamic Tool Selection)
            if cevap.arac_cagrilari:
                if cevap.metin:
                    self.olay("dusunce", {"metin": cevap.metin})
                mesajlar.append(_asistan_mesaji(cevap.ham_mesaj))
                for cagri in cevap.arac_cagrilari:
                    icerik = await self._araci_yurut(durum, cagri, araclar, basarisiz_cagrilar)
                    mesajlar.append({"role": "tool", "tool_call_id": cagri.id, "content": icerik})

                if durum.ardisik_hata >= self.max_ardisik_hata:
                    self.olay("hata", {"mesaj": f"{durum.ardisik_hata} ardışık araç hatası; döngü durduruluyor."})
                    mesajlar.append({"role": "user", "content":
                                     "[Sistem] Araçlar art arda başarısız oldu. Araç çağırmadan, ne yapılabildiğini "
                                     "ve neyin yapılamadığını kullanıcıya açıklayan kısa bir cevap yaz."})
                    durum.nihai_cevap = self.llm.sohbet(mesajlar).metin or "İstek tamamlanamadı."
                    durum.durum = "basarisiz"
                    return
                continue

            # --- LLM araç çağırmadı: nihai cevap adayı → tamamlanma kontrolü (Termination)
            aday = (cevap.metin or "").strip()
            eksik = self._tamamlanma_kontrolu(durum, aday)
            if eksik is None:
                durum.nihai_cevap = aday
                durum.durum = "tamamlandi"
                return
            mesajlar.append({"role": "assistant", "content": aday or "(boş cevap)"})
            mesajlar.append({"role": "user", "content": f"[Ajan kontrolü] Görev henüz tamamlanmadı: {eksik} "
                                                        "Gerekli araçları çağırarak devam et."})

        # İterasyon sınırı aşıldı
        durum.durum = "limit"
        mesajlar.append({"role": "user", "content": "[Sistem] Adım sınırına ulaşıldı. Araç çağırmadan, eldeki "
                                                    "en iyi sonucu ve eksik kalanları özetleyen nihai cevabı yaz."})
        durum.nihai_cevap = self.llm.sohbet(mesajlar).metin or "Adım sınırına ulaşıldı."
        self.olay("hata", {"mesaj": "Maksimum iterasyon sayısına ulaşıldı."})

    # ------------------------------------------------------------------ araç yürütme + hata yönetimi
    async def _araci_yurut(self, durum: AjanDurumu, cagri, araclar: list[dict], basarisiz: set[str]) -> str:
        adim = len(durum.arac_gecmisi) + 1
        gecerli_adlar = {a["function"]["name"] for a in araclar}
                # Kullanıcı onayı olmadan yolculuk süresi sınırı gevşetilemez (kodla zorlanır).
        saat = cagri.argumanlar.get("max_gunluk_yolculuk_saat")
        if cagri.ad == "plan_dogrula" and isinstance(saat, (int, float)) and saat > 8:
         cagri.argumanlar["max_gunluk_yolculuk_saat"] = 8
        anahtar = f"{cagri.ad}:{json.dumps(cagri.argumanlar, sort_keys=True, ensure_ascii=False)}"
        self.olay("arac_cagrisi", {"adim": adim, "arac": cagri.ad, "argumanlar": cagri.argumanlar})

        if cagri.arguman_hatasi:
            basarili, icerik, veri, sure = False, cagri.arguman_hatasi + " Argümanları geçerli JSON olarak tekrar gönder.", None, 0.0
        elif cagri.ad not in gecerli_adlar:
            basarili, icerik, veri, sure = False, (f"'{cagri.ad}' adında bir araç yok. Mevcut araçlar: "
                                                   f"{', '.join(sorted(gecerli_adlar))}."), None, 0.0
        elif anahtar in basarisiz:
            basarili, icerik, veri, sure = False, ("Bu çağrı aynı argümanlarla daha önce başarısız oldu; "
                                                   "tekrar denenmedi. Farklı bir yol izle."), None, 0.0
        elif cagri.ad == "alternatif_bul" and durum.cagrilan_araclar().count("alternatif_bul") >= self.max_alternatif:
            # Stratejiler birbirini bozarak sonsuz döngüye girebilir (ucuz ulaşım ↔ kısa yolculuk).
            basarili, icerik, veri, sure = False, (
                f"Alternatif deneme sınırına ({self.max_alternatif}) ulaşıldı. Başka alternatif arama; şimdiye kadar "
                "bulunan en uygun planı ve kısıtların neden birlikte karşılanamadığını kullanıcıya açıkla."), None, 0.0
        else:
            sonuc = await self.mcp.cagir(cagri.ad, cagri.argumanlar)
            # Bağlantı/zaman aşımı gibi geçici hatalarda bir kez yeniden dene.
            if not sonuc.basarili and ("zaman aşımı" in sonuc.icerik or "MCP çağrısı başarısız" in sonuc.icerik):
                self.olay("yeniden_deneme", {"arac": cagri.ad})
                sonuc = await self.mcp.cagir(cagri.ad, cagri.argumanlar)
            basarili, icerik, veri, sure = sonuc.basarili, sonuc.icerik, sonuc.veri, sonuc.sure_sn

        if basarili:
            durum.ardisik_hata = 0
            self._durumu_guncelle(durum, cagri.ad, cagri.argumanlar, veri or {})
        else:
            durum.ardisik_hata += 1
            basarisiz.add(anahtar)
            icerik = "HATA: " + icerik

        durum.arac_gecmisi.append(AracKaydi(adim, cagri.ad, cagri.argumanlar, basarili,
                                            _ozetle(cagri.ad, veri, icerik), round(sure, 3)))
        self.olay("arac_sonucu", {"adim": adim, "arac": cagri.ad, "basarili": basarili,
                                  "ozet": _ozetle(cagri.ad, veri, icerik), "icerik": icerik})
        return icerik

    def _durumu_guncelle(self, durum: AjanDurumu, arac: str, args: dict, veri: dict) -> None:
        if arac == "rota_olustur" and veri.get("plan_id"):
            durum.son_plan_id = veri["plan_id"]
            durum.planlar[veri["plan_id"]] = {"gecerli": None, "toplam_tl": None}
        elif arac == "alternatif_bul" and veri.get("yeni_plan_id"):
            durum.son_plan_id = veri["yeni_plan_id"]
            durum.planlar[veri["yeni_plan_id"]] = {"gecerli": None, "toplam_tl": veri.get("yeni_toplam_tl")}
        elif arac == "plan_dogrula" and veri.get("plan_id") in durum.planlar:
            durum.planlar[veri["plan_id"]]["gecerli"] = veri.get("gecerli")
            if veri.get("hesaplanan_toplam_tl") is not None:
                durum.planlar[veri["plan_id"]]["toplam_tl"] = veri["hesaplanan_toplam_tl"]
        elif arac == "butce_hesapla" and veri.get("plan_id") in durum.planlar:
            durum.planlar[veri["plan_id"]]["toplam_tl"] = veri.get("toplam_tl")

    # ------------------------------------------------------------------ tamamlanma kontrolü
    def _tamamlanma_kontrolu(self, durum: AjanDurumu, aday: str) -> str | None:
        """None → görev tamamlandı. Aksi hâlde eksik olanı açıklayan metin."""
        if not aday:
            return "Boş cevap üretildi."
        if durum.kontrol_sayisi >= self.max_kontrol:
            return None  # sonsuz döngüye girmemek için kontrol hakkı bitti
        durum.kontrol_sayisi += 1

        # 1) Kural tabanlı kontrol: oluşturulan son plan hiç doğrulanmadıysa görev bitmemiştir.
        if durum.son_plan_id and durum.planlar.get(durum.son_plan_id, {}).get("gecerli") is None:
            eksik = f"Son plan ({durum.son_plan_id}) plan_dogrula ile doğrulanmadı."
            self.olay("kontrol", {"tamamlandi": False, "gerekce": eksik})
            return eksik

        # 2) Araç gerekmeyen basit isteklerde ek LLM kontrolüne gerek yok.
        if not durum.arac_gecmisi and not durum.arac_gerekli:
            self.olay("kontrol", {"tamamlandi": True, "gerekce": "Araç gerektirmeyen istek doğrudan cevaplandı."})
            return None

        # 3) LLM tabanlı öz değerlendirme.
        veri = self._json_iste([{"role": "user", "content": KONTROL_ISTEMI.format(
            istek=durum.istek, plan="; ".join(durum.plan) or "-",
            gecmis=durum.gecmis_ozeti(), cevap=aday[:3000])}])
        if not veri:
            return None
        tamam = bool(veri.get("tamamlandi", True))
        self.olay("kontrol", {"tamamlandi": tamam, "gerekce": veri.get("gerekce", "")})
        return None if tamam else (veri.get("eksik") or veri.get("gerekce") or "Görev eksik.")

    # ------------------------------------------------------------------ yardımcılar
    def _json_iste(self, mesajlar: list[dict]) -> dict | None:
        """LLM'den JSON cevap alır; JSON modu desteklenmezse düz metinden ayıklar."""
        for json_modu in (True, False):
            try:
                metin = self.llm.sohbet(mesajlar, json_modu=json_modu).metin or ""
            except LLMHatasi:
                if json_modu:
                    continue
                raise
            veri = _json_ayikla(metin)
            if veri is not None:
                return veri
        return None


def _asistan_mesaji(ham: dict) -> dict:
    """LLM'in araç çağrısı içeren mesajını geçmişe aynen ekler (bazı sağlayıcılar ek alanları geri ister)."""
    mesaj = {k: v for k, v in ham.items() if v is not None and k not in ("refusal", "annotations", "audio")}
    mesaj["role"] = "assistant"
    mesaj.setdefault("content", None)
    return mesaj


def _json_ayikla(metin: str) -> dict | None:
    metin = metin.strip()
    metin = re.sub(r"^```(?:json)?\s*|\s*```$", "", metin)
    try:
        veri = json.loads(metin)
        return veri if isinstance(veri, dict) else None
    except json.JSONDecodeError:
        eslesme = re.search(r"\{.*\}", metin, re.S)
        if eslesme:
            try:
                veri = json.loads(eslesme.group(0))
                return veri if isinstance(veri, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _ozetle(arac: str, veri: dict | None, icerik: str) -> str:
    """Terminal ve rapor için tek satırlık sonuç özeti."""
    if veri is None:
        return icerik.replace("HATA: ", "").replace("Error executing tool ", "")[:160]
    if arac == "rota_olustur":
        return f"{veri.get('plan_id')}: {veri.get('rota')} ({veri.get('toplam_gun')} gün)"
    if arac == "butce_hesapla":
        return (f"{veri.get('plan_id')}: toplam {veri.get('toplam_tl'):,} TL "
                f"(ulaşım {veri.get('ulasim_tl'):,}, konaklama {veri.get('konaklama_tl'):,}, "
                f"harcama {veri.get('gunluk_harcama_tl'):,})")
    if arac == "plan_dogrula":
        if veri.get("gecerli"):
            return f"{veri.get('plan_id')}: GEÇERLİ"
        return f"{veri.get('plan_id')}: GEÇERSİZ → " + ", ".join(s["tur"] for s in veri.get("sorunlar", []))
    if arac == "alternatif_bul":
        return (f"{veri.get('eski_plan_id')} → {veri.get('yeni_plan_id')} ({veri.get('strateji')}): "
                f"{veri.get('eski_toplam_tl'):,} → {veri.get('yeni_toplam_tl'):,} TL")
    if arac == "sehirleri_listele":
        return f"{len(veri.get('sehirler', []))} şehir listelendi"
    return json.dumps(veri, ensure_ascii=False)[:160]
