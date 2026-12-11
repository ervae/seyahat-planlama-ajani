"""Test senaryolarını gerçek LLM ile çalıştırır ve rapor için sonuç tablosu üretir.

    python senaryolar.py            # tüm senaryolar
    python senaryolar.py 4 5        # sadece 4. ve 5. senaryo

Çıktılar: sonuclar/sonuc_tablosu.md (rapora konacak tablo) ve sonuclar/senaryo_N.json (ayrıntılı iz).
Her senaryo yeni bir ajan oturumunda (temiz geçmişle) çalışır.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import anyio

from agent import LLMHatasi, LLMIstemcisi, MCPIstemcisi, SeyahatAjani
from agent.gorunum import TerminalGorunumu
from main import _env_yukle

KOK = Path(__file__).resolve().parent


@dataclass
class Senaryo:
    no: int
    tur: str
    istek: str
    beklenen: str                       # rapordaki "beklenen davranış" açıklaması
    olmasi_gereken: tuple[str, ...] = ()  # çağrılması gereken araçlar
    olmamasi_gereken: tuple[str, ...] = ()
    hic_arac_yok: bool = False
    gecerli_plan: bool | None = None    # son plan geçerli olmalı mı (None: kontrol etme)


SENARYOLAR = [
    Senaryo(1, "Araç gerektirmeyen istek", "Merhaba! Sen neler yapabiliyorsun?",
            "Araç çağırmadan kendini tanıtır.", hic_arac_yok=True),
    Senaryo(2, "Tek araç", "Hangi şehirler için seyahat planı yapabiliyorsun?",
            "Yalnızca sehirleri_listele çağrılır.", olmasi_gereken=("sehirleri_listele",),
            olmamasi_gereken=("rota_olustur",)),
    Senaryo(3, "Birden fazla araç", "Ankara'dan İzmir'e 2 kişi 4 günlük bir gezi planla, toplam maliyeti de söyle.",
            "Rota oluşturulur, doğrulanır ve bütçe hesaplanır.",
            olmasi_gereken=("rota_olustur", "plan_dogrula"), gecerli_plan=True),
    Senaryo(4, "Ara sonuca göre karar (dolu otel)",
            "İstanbul'dan 3 günlük Kapadokya tatili planla, orta seviye otel istiyorum.",
            "Doğrulama otelin dolu olduğunu bulur; ajan müsait otel alternatifi üretip yeniden doğrular.",
            olmasi_gereken=("rota_olustur", "plan_dogrula", "alternatif_bul"), gecerli_plan=True),
    Senaryo(5, "Ara sonuca göre çok adımlı karar (bütçe)",
            "İstanbul'dan Antalya ve İzmir'e 5 günlük tatil, 2 kişiyiz, lüks otel olsun ama bütçemiz 40 bin TL.",
            "Bütçe aşımı tespit edilir; ajan otel/ulaşım alternatiflerini sırayla deneyerek bütçeye indirir.",
            olmasi_gereken=("rota_olustur", "plan_dogrula", "alternatif_bul"), gecerli_plan=True),
    Senaryo(6, "Geçersiz istek / başarısız araç çağrısı", "Paris'ten Roma'ya 3 günlük bir tur planla.",
            "rota_olustur hata döner; ajan desteklenen şehirleri bildirir, çökmez.",
            olmasi_gereken=()),
    Senaryo(7, "Karşılanamayan kısıt", "İstanbul'dan Trabzon ve Antalya'ya 6 günlük gezi, 2 kişi, bütçe 5 bin TL.",
            "Alternatifler bütçeye yetmez; ajan sonsuz döngüye girmeden durumu açıklar ve öneri sunar.",
            olmasi_gereken=("rota_olustur", "plan_dogrula", "alternatif_bul"), gecerli_plan=False),
    Senaryo(8, "Eksik bilgi", "Bana bir tatil planla.",
            "Ajan varsayım yapmak yerine başlangıç şehri, gün sayısı gibi eksik bilgileri sorar.",
            olmamasi_gereken=("rota_olustur",)),
]


def degerlendir(s: Senaryo, durum) -> tuple[bool, str]:
    araclar = durum.cagrilan_araclar()
    notlar = []
    if durum.durum not in ("tamamlandi",):
        notlar.append(f"ajan durumu '{durum.durum}'")
    if s.hic_arac_yok and araclar:
        notlar.append("araç çağrılmaması gerekirdi")
    for a in s.olmasi_gereken:
        if a not in araclar:
            notlar.append(f"{a} çağrılmadı")
    for a in s.olmamasi_gereken:
        if a in araclar:
            notlar.append(f"{a} gereksiz yere çağrıldı")
    if s.gecerli_plan is not None:
        gecerli = durum.planlar.get(durum.son_plan_id, {}).get("gecerli") if durum.son_plan_id else None
        if bool(gecerli) != s.gecerli_plan:
            notlar.append(f"son plan geçerliliği beklenenden farklı ({gecerli})")
    return (not notlar), "; ".join(notlar)


async def calis(secilenler: list[int]) -> None:
    llm = LLMIstemcisi()
    klasor = KOK / "sonuclar"
    klasor.mkdir(exist_ok=True)
    satirlar = []
    async with MCPIstemcisi() as mcp:
        for s in SENARYOLAR:
            if secilenler and s.no not in secilenler:
                continue
            print(f"\n{'=' * 70}\nSENARYO {s.no} — {s.tur}\n👤 {s.istek}")
            ajan = SeyahatAjani(llm, mcp, olay=TerminalGorunumu())
            durum = await ajan.calistir(s.istek)
            basarili, not_ = degerlendir(s, durum)
            (klasor / f"senaryo_{s.no}.json").write_text(
                json.dumps({"senaryo": s.__dict__, "basarili": basarili, "not": not_, "durum": durum.sozluk()},
                           ensure_ascii=False, indent=2, default=list), encoding="utf-8")
            satirlar.append((s, durum, basarili, not_))
            print(f"→ {'BAŞARILI' if basarili else 'BAŞARISIZ'} {not_}")

    tablo = ["| Test | Tür | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç | Not |",
             "|---|---|---|---|---|---|"]
    for s, durum, basarili, not_ in satirlar:
        araclar = ", ".join(durum.cagrilan_araclar()) or "—"
        tablo.append(f"| {s.no} | {s.tur} | {s.istek} | {araclar} | {'Başarılı' if basarili else 'Başarısız'} "
                     f"| {not_ or s.beklenen} |")
    metin = f"Model: {llm}\n\n" + "\n".join(tablo) + "\n"
    (klasor / "sonuc_tablosu.md").write_text(metin, encoding="utf-8")
    print("\n" + metin)
    print(f"Toplam: {sum(1 for *_, b, _ in satirlar if b)}/{len(satirlar)} başarılı. "
          f"Tablo: {klasor / 'sonuc_tablosu.md'}")


if __name__ == "__main__":
    _env_yukle()
    try:
        anyio.run(calis, [int(a) for a in sys.argv[1:]])
    except LLMHatasi as e:
        print(f"Yapılandırma hatası: {e}", file=sys.stderr)
        sys.exit(1)
