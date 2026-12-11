"""Planlama iş mantığının birim testleri (MCP ve LLM gerekmez).

    python -m pytest tests/test_planlayici.py -v

server/planlayici.py fonksiyonları doğrudan çağrılır; MCP katmanı tests/test_sistem.py'de test edilir.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import planlayici as p  # noqa: E402
from server.planlayici import PlanHatasi  # noqa: E402


def _gunler(plan: dict) -> dict[str, int]:
    return {k["sehir"]: k["gun"] for k in plan["konaklama"]}


def _sorun_turleri(plan_id: str, **kwargs) -> list[str]:
    return [s["tur"] for s in p.plan_dogrula(plan_id, **kwargs)["sorunlar"]]


class SehirAdiTestleri(unittest.TestCase):
    def test_buyuk_harf_ve_turkce_karakter(self):
        self.assertEqual(p.sehir_anahtari("İSTANBUL"), "istanbul")
        self.assertEqual(p.sehir_anahtari("  izmir "), "izmir")

    def test_es_anlamlilar(self):
        self.assertEqual(p.sehir_anahtari("Nevşehir"), "kapadokya")
        self.assertEqual(p.sehir_anahtari("Fethiye"), "mugla")
        self.assertEqual(p.sehir_anahtari("Kapadokya (Nevşehir)"), "kapadokya")

    def test_bilinmeyen_ve_bos_sehir(self):
        with self.assertRaises(PlanHatasi) as ctx:
            p.sehir_anahtari("Paris")
        self.assertIn("Desteklenen şehirler", str(ctx.exception))
        with self.assertRaises(PlanHatasi):
            p.sehir_anahtari("  ")


class RotaTestleri(unittest.TestCase):
    def test_gun_toplami_istenen_gune_esit(self):
        for gun in (3, 5, 8, 12):
            plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir", "Kapadokya"], gun)
            self.assertEqual(plan["toplam_gun"], gun)
            self.assertTrue(all(g >= 1 for g in _gunler(plan).values()))

    def test_tekrarli_duraklar_ve_baslangic_temizlenir(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "antalya", "İstanbul", "İzmir"], 4)
        self.assertEqual(len(plan["konaklama"]), 2)
        self.assertEqual(set(_gunler(plan)), {"Antalya", "İzmir"})

    def test_sadece_baslangic_sehri_durak_olamaz(self):
        with self.assertRaises(PlanHatasi):
            p.rota_olustur("İstanbul", ["istanbul"], 3)

    def test_donussuz_rota(self):
        donuslu = p.rota_olustur("Ankara", ["Konya"], 2)
        donussuz = p.rota_olustur("Ankara", ["Konya"], 2, donus_dahil=False)
        self.assertEqual(len(donuslu["ulasim"]), 2)
        self.assertEqual(len(donussuz["ulasim"]), 1)
        self.assertEqual(donussuz["rota"], "Ankara → Konya")


class SehirGunleriTestleri(unittest.TestCase):
    def test_sabit_gun_korunur_kalan_dagitilir(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, sehir_gunleri={"Antalya": 3})
        self.assertEqual(_gunler(plan), {"Antalya": 3, "İzmir": 2})

    def test_uc_sehirde_kalan_gunler_dagitilir(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir", "Kapadokya"], 7,
                              sehir_gunleri={"antalya": 4})  # anahtar da normalize edilir
        gunler = _gunler(plan)
        self.assertEqual(gunler["Antalya"], 4)
        self.assertEqual(plan["toplam_gun"], 7)
        self.assertTrue(all(g >= 1 for g in gunler.values()))

    def test_es_anlamli_sehir_adi_kabul_edilir(self):
        plan = p.rota_olustur("Ankara", ["Kapadokya", "Konya"], 4, sehir_gunleri={"Nevşehir": 3})
        self.assertEqual(_gunler(plan)["Kapadokya (Nevşehir)"], 3)

    def test_durakta_olmayan_sehir(self):
        with self.assertRaises(PlanHatasi) as ctx:
            p.rota_olustur("İstanbul", ["Antalya"], 3, sehir_gunleri={"Bursa": 1})
        self.assertIn("durak listesinde yok", str(ctx.exception))

    def test_baslangic_sehrine_gun_verilemez(self):
        with self.assertRaises(PlanHatasi):
            p.rota_olustur("İstanbul", ["Antalya"], 3, sehir_gunleri={"İstanbul": 1})

    def test_birden_kucuk_veya_tam_sayi_olmayan_gun(self):
        for gun in (0, -2, 1.5, "3", True):
            with self.subTest(gun=gun), self.assertRaises(PlanHatasi):
                p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, sehir_gunleri={"Antalya": gun})

    def test_toplami_asan_gunler(self):
        with self.assertRaises(PlanHatasi) as ctx:
            p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, sehir_gunleri={"Antalya": 4, "İzmir": 2})
        self.assertIn("aşıyor", str(ctx.exception))

    def test_tum_sehirler_sabit_ama_toplam_eksik(self):
        with self.assertRaises(PlanHatasi):
            p.rota_olustur("İstanbul", ["Antalya"], 5, sehir_gunleri={"Antalya": 3})

    def test_ayni_sehir_iki_kez(self):
        with self.assertRaises(PlanHatasi):
            p.rota_olustur("Ankara", ["Kapadokya"], 3, sehir_gunleri={"Kapadokya": 1, "Nevşehir": 2})


class ButceTestleri(unittest.TestCase):
    def test_kalemler_toplama_esit(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, kisi_sayisi=2)
        b = p.butce_hesapla(plan["plan_id"])
        self.assertEqual(b["ulasim_tl"] + b["konaklama_tl"] + b["gunluk_harcama_tl"], b["toplam_tl"])
        self.assertEqual(sum(b["konaklama_detay"].values()), b["konaklama_tl"])
        self.assertEqual(b["kisi_basi_tl"], round(b["toplam_tl"] / 2))

    def test_oda_sayisi(self):
        for kisi, oda in ((1, 1), (2, 1), (3, 2), (4, 2), (5, 3)):
            plan = p.rota_olustur("Ankara", ["Konya"], 2, kisi_sayisi=kisi)
            self.assertEqual(p.butce_hesapla(plan["plan_id"])["oda_sayisi"], oda)

    def test_olmayan_plan(self):
        with self.assertRaises(PlanHatasi):
            p.butce_hesapla("P-YOK")


class DogrulamaTestleri(unittest.TestCase):
    def test_gecerli_plan(self):
        plan = p.rota_olustur("Ankara", ["İzmir"], 4, kisi_sayisi=2)
        sonuc = p.plan_dogrula(plan["plan_id"])
        self.assertTrue(sonuc["gecerli"])
        self.assertIsNone(sonuc["hesaplanan_toplam_tl"])  # bütçe verilmedi

    def test_dolu_otel(self):
        plan = p.rota_olustur("İstanbul", ["Kapadokya"], 3, otel_seviyesi="orta")
        self.assertEqual(_sorun_turleri(plan["plan_id"]), ["otel_dolu"])

    def test_butce_asimi(self):
        plan = p.rota_olustur("Ankara", ["İzmir"], 4, kisi_sayisi=2)
        sonuc = p.plan_dogrula(plan["plan_id"], butce_tl=1000)
        self.assertIn("butce_asimi", [s["tur"] for s in sonuc["sorunlar"]])
        self.assertGreater(sonuc["hesaplanan_toplam_tl"], 1000)

    def test_uzun_yolculuk(self):
        # İstanbul–Trabzon en ucuz seçenek otobüs: 8 saati aşar.
        plan = p.rota_olustur("İstanbul", ["Trabzon"], 3, ulasim_tercihi="en_ucuz")
        self.assertIn("uzun_yolculuk", _sorun_turleri(plan["plan_id"]))

    def test_gun_yetersiz_sehir_sayisindan_az_gun(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir", "Bursa"], 2)
        self.assertIn("gun_yetersiz", _sorun_turleri(plan["plan_id"]))

    def test_gun_yetersiz_sehir_gunleri_tasmasi(self):
        # Antalya tüm 5 günü aldı, İzmir'e yine 1 gün verildi → plan 6 gün.
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, sehir_gunleri={"Antalya": 5})
        self.assertEqual(plan["toplam_gun"], 6)
        self.assertIn("gun_yetersiz", _sorun_turleri(plan["plan_id"]))

    def test_yeterli_gunde_gun_sorunu_yok(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, sehir_gunleri={"Antalya": 3})
        self.assertNotIn("gun_yetersiz", _sorun_turleri(plan["plan_id"]))


class AlternatifTestleri(unittest.TestCase):
    def test_ucuz_konaklama_maliyeti_dusurur(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, kisi_sayisi=2, otel_seviyesi="luks")
        alt = p.alternatif_bul(plan["plan_id"], "ucuz_konaklama")
        self.assertLess(alt["yeni_toplam_tl"], alt["eski_toplam_tl"])
        self.assertLess(alt["fark_tl"], 0)
        self.assertNotEqual(alt["yeni_plan_id"], plan["plan_id"])
        self.assertTrue(alt["degisiklikler"])

    def test_kisa_yolculuk_uzun_bacagi_duzeltir(self):
        plan = p.rota_olustur("İstanbul", ["Trabzon"], 3, ulasim_tercihi="en_ucuz")
        alt = p.alternatif_bul(plan["plan_id"], "kisa_yolculuk")
        self.assertNotIn("uzun_yolculuk", _sorun_turleri(alt["yeni_plan_id"]))
        self.assertTrue(all(b["arac"] == "ucak" for b in alt["yeni_plan"]["ulasim"]))

    def test_musait_otel_dolu_oteli_degistirir(self):
        plan = p.rota_olustur("İstanbul", ["Kapadokya"], 3, otel_seviyesi="orta")
        alt = p.alternatif_bul(plan["plan_id"], "musait_otel")
        self.assertNotIn("otel_dolu", _sorun_turleri(alt["yeni_plan_id"]))

    def test_sehir_gunleri_alternatifte_korunur(self):
        plan = p.rota_olustur("İstanbul", ["Antalya", "İzmir"], 5, otel_seviyesi="luks",
                              sehir_gunleri={"Antalya": 3})
        alt = p.alternatif_bul(plan["plan_id"], "ucuz_konaklama")
        self.assertEqual(_gunler(alt["yeni_plan"])["Antalya"], 3)

    def test_iyilestirme_yoksa_hata(self):
        plan = p.rota_olustur("İstanbul", ["Antalya"], 3, otel_seviyesi="ekonomik")
        with self.assertRaises(PlanHatasi) as ctx:
            p.alternatif_bul(plan["plan_id"], "ucuz_konaklama")
        self.assertIn("iyileştirme yapılamadı", str(ctx.exception))

    def test_gecersiz_strateji(self):
        plan = p.rota_olustur("İstanbul", ["Antalya"], 3)
        with self.assertRaises(PlanHatasi) as ctx:
            p.alternatif_bul(plan["plan_id"], "bedava")
        self.assertIn("Geçerli stratejiler", str(ctx.exception))


class UlasimKarsilastirTestleri(unittest.TestCase):
    def test_siralama_ve_isaretler(self):
        sonuc = p.ulasim_karsilastir("İstanbul", "Trabzon")
        secenekler = sonuc["secenekler"]
        fiyatlar = [s["kisi_basi_tl"] for s in secenekler]
        self.assertEqual(fiyatlar, sorted(fiyatlar))
        self.assertEqual({s["arac"] for s in secenekler}, {"otobus", "ucak"})  # tren hattı yok
        ucuz = [s["arac"] for s in secenekler if s["en_ucuz"]]
        hizli = [s["arac"] for s in secenekler if s["en_hizli"]]
        self.assertEqual(ucuz, ["otobus"])
        self.assertEqual(hizli, ["ucak"])

    def test_uc_arac_ve_ayni_secenek_hem_ucuz_hem_hizli(self):
        sonuc = p.ulasim_karsilastir("istanbul", "ANKARA")
        self.assertEqual({s["arac"] for s in sonuc["secenekler"]}, {"otobus", "tren", "ucak"})
        self.assertEqual(sonuc["nereden"], "İstanbul")
        en_ucuz = min(sonuc["secenekler"], key=lambda s: s["kisi_basi_tl"])
        en_hizli = min(sonuc["secenekler"], key=lambda s: s["sure_saat"])
        self.assertTrue(en_ucuz["en_ucuz"])
        self.assertTrue(en_hizli["en_hizli"])

    def test_yakin_sehirde_ucak_yok(self):
        sonuc = p.ulasim_karsilastir("Ankara", "Kapadokya")  # 300 km altı
        self.assertNotIn("ucak", {s["arac"] for s in sonuc["secenekler"]})

    def test_ayni_sehir_hata(self):
        with self.assertRaises(PlanHatasi):
            p.ulasim_karsilastir("Nevşehir", "Kapadokya")

    def test_bilinmeyen_sehir_hata(self):
        with self.assertRaises(PlanHatasi):
            p.ulasim_karsilastir("İstanbul", "Paris")


class OtelListeleTestleri(unittest.TestCase):
    def test_tum_oteller_ucuzdan_pahaliya(self):
        sonuc = p.otel_listele("Kapadokya")
        fiyatlar = [o["gecelik_tl"] for o in sonuc["oteller"]]
        self.assertEqual(sonuc["otel_sayisi"], 3)
        self.assertEqual(fiyatlar, sorted(fiyatlar))
        self.assertEqual(set(sonuc["oteller"][0]), {"ad", "seviye", "gecelik_tl", "puan", "musait"})

    def test_sadece_musait(self):
        sonuc = p.otel_listele("Kapadokya", sadece_musait=True)
        self.assertEqual(sonuc["otel_sayisi"], 2)
        self.assertTrue(all(o["musait"] for o in sonuc["oteller"]))

    def test_fiyat_siniri(self):
        sonuc = p.otel_listele("Antalya", max_gecelik_tl=3000)
        self.assertTrue(all(o["gecelik_tl"] <= 3000 for o in sonuc["oteller"]))
        self.assertEqual(sonuc["otel_sayisi"], 2)

    def test_uygun_otel_yoksa_en_ucuz_fiyati_soyler(self):
        with self.assertRaises(PlanHatasi) as ctx:
            p.otel_listele("Kapadokya", max_gecelik_tl=500)
        self.assertIn("1,300", str(ctx.exception))  # Göreme Taş Ev

    def test_gecersiz_parametreler(self):
        with self.assertRaises(PlanHatasi):
            p.otel_listele("Paris")
        with self.assertRaises(PlanHatasi):
            p.otel_listele("Antalya", max_gecelik_tl=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
