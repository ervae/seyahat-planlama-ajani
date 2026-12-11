
"""Ajan yardımcı fonksiyonları için birim testleri."""

import unittest

from agent.ajan import _json_ayikla


class JSONAyiklamaTestleri(unittest.TestCase):

    def test_duz_json(self):
        sonuc = _json_ayikla('{"tamamlandi": true}')
        self.assertEqual(sonuc, {"tamamlandi": True})

    def test_kod_blogu_icindeki_json(self):
        metin = '```json\n{"arac_gerekli": true}\n```'
        sonuc = _json_ayikla(metin)
        self.assertEqual(sonuc, {"arac_gerekli": True})

    def test_aciklama_icindeki_json(self):
        metin = 'Sonuç aşağıdadır: {"durum": "başarılı"} işlemin sonucu.'
        sonuc = _json_ayikla(metin)
        self.assertEqual(sonuc, {"durum": "başarılı"})

    def test_gecersiz_json(self):
        sonuc = _json_ayikla('{"tamamlandi": true')
        self.assertIsNone(sonuc)

    def test_json_dizi_kabul_edilmemeli(self):
        sonuc = _json_ayikla('[1, 2, 3]')
        self.assertIsNone(sonuc)


if __name__ == "__main__":
    unittest.main()
