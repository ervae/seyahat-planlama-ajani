"""Otomatik testler (API anahtarı gerekmez).

    python -m pytest tests -v      veya      python -m unittest discover tests -v

1) MCP araç testleri: araçlar gerçek MCP protokolü (stdio) üzerinden çağrılır.
2) Ajan döngüsü testleri: gerçek MCP Server + kural tabanlı sahte LLM ile uçtan uca.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import anyio

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.ajan import SeyahatAjani  # noqa: E402
from agent.mcp_istemci import MCPIstemcisi  # noqa: E402
from tests.sahte_llm import SahteLLM  # noqa: E402


def calistir(coro_fn):
    return anyio.run(coro_fn)


class MCPAracTestleri(unittest.TestCase):
    def test_arac_kesfi(self):
        async def t():
            async with MCPIstemcisi() as mcp:
                return {a.name for a in mcp.araclar}, mcp.openai_arac_tanimlari()
        adlar, tanimlar = calistir(t)
        self.assertEqual(adlar, {"sehirleri_listele", "rota_olustur", "butce_hesapla",
                                 "plan_dogrula", "alternatif_bul", "ulasim_karsilastir", "otel_listele"})
        for t_ in tanimlar:  # şemalar sağlayıcı uyumlu sadeleştirilmiş olmalı
            self.assertNotIn("title", t_["function"]["parameters"])

    def test_rota_butce_dogrula_alternatif(self):
        async def t():
            async with MCPIstemcisi() as mcp:
                rota = await mcp.cagir("rota_olustur", {"baslangic": "İstanbul", "duraklar": ["Kapadokya"],
                                                        "gun_sayisi": 3, "kisi_sayisi": 2})
                pid = rota.veri["plan_id"]
                butce = await mcp.cagir("butce_hesapla", {"plan_id": pid})
                dogru = await mcp.cagir("plan_dogrula", {"plan_id": pid})
                alt = await mcp.cagir("alternatif_bul", {"plan_id": pid, "strateji": "musait_otel"})
                dogru2 = await mcp.cagir("plan_dogrula", {"plan_id": alt.veri["yeni_plan_id"]})
                return rota, butce, dogru, alt, dogru2
        rota, butce, dogru, alt, dogru2 = calistir(t)
        self.assertTrue(rota.basarili)
        self.assertGreater(butce.veri["toplam_tl"], 0)
        self.assertFalse(dogru.veri["gecerli"])                      # Kapadokya orta otel dolu
        self.assertEqual(dogru.veri["sorunlar"][0]["tur"], "otel_dolu")
        self.assertTrue(alt.basarili)
        self.assertTrue(dogru2.veri["gecerli"])

    def test_hatali_istekler(self):
        async def t():
            async with MCPIstemcisi() as mcp:
                return (await mcp.cagir("rota_olustur", {"baslangic": "Paris", "duraklar": ["Antalya"], "gun_sayisi": 3}),
                        await mcp.cagir("butce_hesapla", {"plan_id": "P-YOK"}),
                        await mcp.cagir("rota_olustur", {"baslangic": "Ankara"}),          # eksik argüman
                        await mcp.cagir("alternatif_bul", {"plan_id": "x", "strateji": "bedava"}))
        for sonuc in calistir(t):
            self.assertFalse(sonuc.basarili)
            self.assertTrue(sonuc.icerik)


class AjanDongusuTestleri(unittest.TestCase):
    def _ajan_calistir(self, istek, llm):
        olaylar = []

        async def t():
            async with MCPIstemcisi() as mcp:
                ajan = SeyahatAjani(llm, mcp, olay=lambda tur, v: olaylar.append((tur, v)))
                return await ajan.calistir(istek)
        return calistir(t), olaylar

    def test_arac_gerektirmeyen_istek(self):
        durum, _ = self._ajan_calistir("Merhaba, ne yapabiliyorsun?", SahteLLM())
        self.assertEqual(durum.durum, "tamamlandi")
        self.assertEqual(durum.arac_gecmisi, [])

    def test_sadece_ulasim_sorgusu(self):
        llm = SahteLLM(
            bilgi_araci="ulasim_karsilastir",
            bilgi_argumanlari={
                "nereden": "İstanbul",
                "nereye": "Ankara"
            }
        )

        durum, _ = self._ajan_calistir(
            "İstanbul'dan Ankara'ya nasıl gidebilirim?",
            llm
        )

        self.assertEqual(durum.durum, "tamamlandi")
        self.assertEqual(
            durum.cagrilan_araclar(),
            ["ulasim_karsilastir"]
        )
        self.assertTrue(durum.arac_gecmisi[0].basarili)

    def test_sadece_otel_sorgusu(self):
        llm = SahteLLM(
            bilgi_araci="otel_listele",
            bilgi_argumanlari={
                "sehir": "Antalya",
                "sadece_musait": True,
                "max_gecelik_tl": 3000
            }
        )

        durum, _ = self._ajan_calistir(
            "Antalya'da geceliği en fazla 3000 TL olan müsait otelleri listele.",
            llm
        )

        self.assertEqual(durum.durum, "tamamlandi")
        self.assertEqual(
            durum.cagrilan_araclar(),
            ["otel_listele"]
        )
        self.assertTrue(durum.arac_gecmisi[0].basarili)

    def test_tek_alternatifle_duzelen_plan(self):
        llm = SahteLLM({"baslangic": "Ankara", "duraklar": ["Kapadokya"], "gun_sayisi": 2})
        durum, _ = self._ajan_calistir("Ankara'dan 2 günlük Kapadokya", llm)
        self.assertEqual(durum.durum, "tamamlandi")
        self.assertEqual(durum.cagrilan_araclar(),
                         ["rota_olustur", "plan_dogrula", "alternatif_bul", "plan_dogrula"])
        self.assertTrue(durum.planlar[durum.son_plan_id]["gecerli"])

    def test_butce_asiminda_coklu_karar(self):
        llm = SahteLLM({"baslangic": "İstanbul", "duraklar": ["Antalya", "İzmir"], "gun_sayisi": 5,
                        "kisi_sayisi": 2, "otel_seviyesi": "luks"}, butce_tl=40000)
        durum, _ = self._ajan_calistir("Lüks ama 40 bin TL bütçeli tatil", llm)
        self.assertEqual(durum.durum, "tamamlandi")
        self.assertGreaterEqual(durum.cagrilan_araclar().count("alternatif_bul"), 2)
        self.assertTrue(durum.planlar[durum.son_plan_id]["gecerli"])

    def test_gecersiz_sehir_hata_yonetimi(self):
        llm = SahteLLM({"baslangic": "Paris", "duraklar": ["Antalya"], "gun_sayisi": 3})
        durum, _ = self._ajan_calistir("Paris'ten Antalya'ya", llm)
        self.assertEqual(durum.cagrilan_araclar(), ["rota_olustur", "sehirleri_listele"])
        self.assertFalse(durum.arac_gecmisi[0].basarili)
        self.assertEqual(durum.durum, "tamamlandi")

    def test_imkansiz_butce(self):
        llm = SahteLLM({"baslangic": "İstanbul", "duraklar": ["Trabzon", "Antalya"], "gun_sayisi": 6,
                        "kisi_sayisi": 2}, butce_tl=5000)
        durum, _ = self._ajan_calistir("6 gün 2 kişi 5 bin TL", llm)
        self.assertFalse(durum.planlar[durum.son_plan_id]["gecerli"])
        self.assertIn("bulunamadı", durum.nihai_cevap)
        self.assertEqual(durum.durum, "tamamlandi")        # iterasyon sınırına değil, karara ulaştı
        # Ajan, birbirini bozan stratejiler arasında sonsuz döngüye girmemeli.
        self.assertLessEqual(durum.cagrilan_araclar().count("alternatif_bul"), 6)


    def test_maksimum_iterasyon_siniri(self):
        llm = SahteLLM({
            "baslangic": "Ankara",
            "duraklar": ["Kapadokya"],
            "gun_sayisi": 2
        })

        async def t():
            async with MCPIstemcisi() as mcp:
                ajan = SeyahatAjani(llm, mcp, max_iterasyon=1)
                return await ajan.calistir("Ankara'dan 2 günlük Kapadokya")

        durum = calistir(t)

        self.assertEqual(durum.durum, "limit")
        self.assertEqual(durum.iterasyon, 1)
        self.assertTrue(durum.nihai_cevap)



if __name__ == "__main__":
    unittest.main(verbosity=2)
