
"""Terminal çıktısı: ajanın planını, çağırdığı MCP araçlarını ve dönen sonuçları renkli gösterir."""

from __future__ import annotations

import json
import os
import sys

_RENK = sys.stdout.isatty() and os.getenv("NO_COLOR") is None

if os.name == "nt":
    os.system("")  # Windows terminalinde ANSI renklerini etkinleştirir

for _akis in (sys.stdout, sys.stderr):
    try:  # Windows konsolunda emoji/Türkçe karakter hatasını önler
        _akis.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def _r(kod: str, metin: str) -> str:
    return f"\033[{kod}m{metin}\033[0m" if _RENK else metin


GRI, MAVI, YESIL, KIRMIZI, SARI, MOR, KALIN = "90", "36", "32", "31", "33", "35", "1"


class TerminalGorunumu:
    def __init__(self, ayrinti: bool = False):
        self.ayrinti = ayrinti  # True ise araç sonuçlarının tamamı yazdırılır

    def __call__(self, tur: str, veri: dict) -> None:
        getattr(self, f"_{tur}", lambda v: None)(veri)

    def _kesif(self, v):
        print(_r(MOR, "\n" + "═" * 70))
        print(_r(KALIN, "                 SEYAHAT PLANLAMA AJANI"))
        print(_r(GRI, "              MCP tabanlı akıllı seyahat asistanı"))
        print(_r(MOR, "═" * 70))
        print(_r(GRI, f"\n🔎 MCP araç keşfi: {', '.join(v['araclar'])}"))

    def _plan(self, v):
        print(
            _r(MOR, "\n🧭 PLAN")
            + _r(GRI, f"  (araç gerekli: {'evet' if v['arac_gerekli'] else 'hayır'})")
        )
        for adim in v["adimlar"]:
            print(_r(MOR, f"   {adim}"))
        if v.get("eksik_bilgi"):
            print(_r(SARI, f"   eksik bilgi: {v['eksik_bilgi']}"))

    def _dusunce(self, v):
        print(_r(GRI, f"\n💭 {v['metin'].strip()[:400]}"))

    def _arac_cagrisi(self, v):
        args = json.dumps(v["argumanlar"], ensure_ascii=False)
        print(_r(MAVI, f"\n🔧 [{v['adim']}] {v['arac']}") + _r(GRI, f" {args}"))

    def _arac_sonucu(self, v):
        if v["basarili"]:
            print(_r(YESIL, f"   ✔ {v['ozet']}"))
        else:
            print(_r(KIRMIZI, f"   ✘ {v['ozet']}"))
        if self.ayrinti:
            print(_r(GRI, "   " + v["icerik"].replace("\n", "\n   ")[:3000]))

    def _yeniden_deneme(self, v):
        print(_r(SARI, f"   ↻ {v['arac']} geçici hata nedeniyle yeniden deneniyor"))

    def _kontrol(self, v):
        if v["tamamlandi"]:
            print(_r(YESIL, f"\n✅ Görev kontrolü: tamamlandı — {v['gerekce']}"))
        else:
            print(_r(SARI, f"\n🔁 Görev kontrolü: tamamlanmadı — {v['gerekce']}"))

    def _hata(self, v):
        print(_r(KIRMIZI, f"\n⚠ {v['mesaj']}"))

    def _bitti(self, v):
        durumlar = {
            "tamamlandi": ("✅ TAMAMLANDI", YESIL),
            "basarisiz": ("❌ BAŞARISIZ", KIRMIZI),
            "limit": ("⚠ ADIM SINIRINA ULAŞILDI", SARI),
        }
        etiket, renk = durumlar.get(v["durum"], (v["durum"].upper(), GRI))

        print(_r(KALIN, "\n" + "─" * 70))
        print(v["cevap"])
        print(_r(renk, f"\n[SONUÇ: {etiket}]"))
        print(
            _r(
                GRI,
                f"[İterasyon: {v['iterasyon']} · Çağrılan araçlar: "
                f"{', '.join(v['araclar']) or '-'}]",
            )
        )
        print(_r(KALIN, "─" * 70))
