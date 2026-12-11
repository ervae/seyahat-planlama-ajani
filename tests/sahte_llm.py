
"""Test için gerçek LLM yerine geçen kural tabanlı sahte model."""

from __future__ import annotations

import json

from agent.llm import AracCagrisi, LLMCevabi


class SahteLLM:
    def __init__(
        self,
        rota_argumanlari: dict | None = None,
        butce_tl: float | None = None,
        bilgi_araci: str | None = None,
        bilgi_argumanlari: dict | None = None,
    ):
        self.rota_argumanlari = rota_argumanlari
        self.butce_tl = butce_tl
        self.bilgi_araci = bilgi_araci
        self.bilgi_argumanlari = bilgi_argumanlari or {}
        self.cagri_sayaci = 0
        self.denenen_stratejiler: set[str] = set()

    def __str__(self) -> str:
        return "sahte/kural-tabanli"

    def sohbet(self, mesajlar, araclar=None, json_modu=False) -> LLMCevabi:
        son = mesajlar[-1]["content"] or ""

        if "eylem planı" in son:
            gerekli = (
                self.rota_argumanlari is not None
                or self.bilgi_araci is not None
            )
            return LLMCevabi(json.dumps({
                "arac_gerekli": gerekli,
                "adimlar": ["İstenen bilgi aracını çağır"] if self.bilgi_araci
                else ["1. rota_olustur", "2. plan_dogrula", "3. gerekirse alternatif_bul"]
                if gerekli else [],
                "eksik_bilgi": None
            }))

        if "tamamlayıp tamamlamadığını" in son:
            return LLMCevabi(json.dumps({
                "tamamlandi": True,
                "gerekce": "test",
                "eksik": None
            }))

        if not araclar:
            return LLMCevabi("Özet cevap.")

        return self._karar_ver(mesajlar)

    def _cagri(self, ad: str, args: dict) -> LLMCevabi:
        self.cagri_sayaci += 1
        cid = f"c{self.cagri_sayaci}"
        ham = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": cid,
                "type": "function",
                "function": {
                    "name": ad,
                    "arguments": json.dumps(args)
                }
            }]
        }
        return LLMCevabi(
            None,
            [AracCagrisi(cid, ad, args)],
            ham
        )

    def _karar_ver(self, mesajlar) -> LLMCevabi:
        cagrilar, sonuclar = {}, []

        for m in mesajlar:
            if m["role"] == "assistant" and m.get("tool_calls"):
                for tc in m["tool_calls"]:
                    cagrilar[tc["id"]] = (
                        tc["function"]["name"],
                        json.loads(tc["function"]["arguments"])
                    )
            elif m["role"] == "tool":
                ad, args = cagrilar[m["tool_call_id"]]
                sonuclar.append((ad, args, m["content"]))

        # Ulaşım ve otel bilgi sorguları
        if self.bilgi_araci:
            if not sonuclar:
                return self._cagri(
                    self.bilgi_araci,
                    self.bilgi_argumanlari
                )

            ad, args, icerik = sonuclar[-1]
            if ad == self.bilgi_araci:
                return LLMCevabi(
                    f"{ad} aracı sonucu: {icerik}"
                )

        # Genel soru
        if self.rota_argumanlari is None:
            return LLMCevabi(
                "Merhaba! Size Türkiye içinde seyahat planı hazırlayabilirim."
            )

        if not sonuclar:
            return self._cagri("rota_olustur", self.rota_argumanlari)

        ad, args, icerik = sonuclar[-1]
        hata = icerik.startswith("HATA:")

        if ad == "rota_olustur":
            if hata:
                return self._cagri("sehirleri_listele", {})
            return self._cagri("plan_dogrula", {
                "plan_id": json.loads(icerik)["plan_id"],
                "butce_tl": self.butce_tl
            })

        if ad == "sehirleri_listele":
            return LLMCevabi(
                "İstediğiniz şehir sistemde yok; desteklenen şehirlerden birini seçebilirsiniz."
            )

        if ad == "plan_dogrula":
            sonuc = json.loads(icerik)
            if sonuc["gecerli"]:
                return LLMCevabi(
                    f"Plan hazır. Geçerli plan: {sonuc['plan_id']}."
                )
            return self._alternatif(
                sonuc["plan_id"],
                [s["tur"] for s in sonuc["sorunlar"]]
            )

        if ad == "alternatif_bul":
            if hata and "sınırına" in icerik:
                return LLMCevabi(self.VAZGECME)
            if hata:
                onceki = [
                    s for s in sonuclar if s[0] == "plan_dogrula"
                ][-1]
                sorunlar = [
                    s["tur"] for s in json.loads(onceki[2])["sorunlar"]
                ]
                return self._alternatif(args["plan_id"], sorunlar)

            return self._cagri("plan_dogrula", {
                "plan_id": json.loads(icerik)["yeni_plan_id"],
                "butce_tl": self.butce_tl
            })

        return LLMCevabi("Bitti.")

    def _alternatif(self, plan_id: str, sorunlar: list[str]) -> LLMCevabi:
        eslesme = {
            "otel_dolu": ["musait_otel"],
            "uzun_yolculuk": ["kisa_yolculuk"],
            "butce_asimi": ["ucuz_konaklama", "ucuz_ulasim"]
        }

        for sorun in sorunlar:
            for strateji in eslesme.get(sorun, []):
                anahtar = f"{plan_id}:{strateji}"
                if anahtar not in self.denenen_stratejiler:
                    self.denenen_stratejiler.add(anahtar)
                    return self._cagri("alternatif_bul", {
                        "plan_id": plan_id,
                        "strateji": strateji
                    })

        return LLMCevabi(self.VAZGECME)

    VAZGECME = (
        "Bu bütçe ile geçerli bir plan bulunamadı; "
        "gün veya şehir sayısını azaltmanızı öneririm."
    )
