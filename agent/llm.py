"""OpenAI uyumlu Chat Completions istemcisi.

Ek kütüphane gerektirmez (yalnızca Python standart kütüphanesi). OpenAI uyumlu uç noktası olan
her sağlayıcıyla çalışır: Google Gemini, Groq, OpenAI, OpenRouter, yerel Ollama vb.
Ayarlar .env dosyasından okunur (bkz. .env.example).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

SAGLAYICILAR = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
}


class LLMHatasi(Exception):
    pass


@dataclass
class AracCagrisi:
    id: str
    ad: str
    argumanlar: dict
    ham_argumanlar: str = ""
    arguman_hatasi: str | None = None


@dataclass
class LLMCevabi:
    metin: str | None
    arac_cagrilari: list[AracCagrisi] = field(default_factory=list)
    ham_mesaj: dict = field(default_factory=dict)


class LLMIstemcisi:
    def __init__(self, saglayici: str | None = None, model: str | None = None,
                 api_key: str | None = None, base_url: str | None = None,
                 sicaklik: float = 0.2, zaman_asimi: int = 60, deneme: int = 3):
        self.saglayici = (saglayici or os.getenv("LLM_PROVIDER", "gemini")).lower()
        self.model = model or os.getenv("LLM_MODEL")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or SAGLAYICILAR.get(self.saglayici, "")).rstrip("/")
        self.sicaklik = sicaklik
        self.zaman_asimi = zaman_asimi
        self.deneme = deneme
        if not self.model:
            raise LLMHatasi("LLM_MODEL tanımlı değil. .env dosyasını kontrol et.")
        if not self.base_url:
            raise LLMHatasi(f"Bilinmeyen sağlayıcı '{self.saglayici}'. LLM_BASE_URL ver.")
        if not self.api_key and self.saglayici != "ollama":
            raise LLMHatasi("LLM_API_KEY tanımlı değil. .env dosyasını kontrol et.")

    def __str__(self) -> str:
        return f"{self.saglayici}/{self.model}"

    def sohbet(self, mesajlar: list[dict], araclar: list[dict] | None = None,
               json_modu: bool = False) -> LLMCevabi:
        govde: dict = {"model": self.model, "messages": mesajlar, "temperature": self.sicaklik}
        if araclar:
            govde["tools"] = araclar
            govde["tool_choice"] = "auto"
        if json_modu:
            govde["response_format"] = {"type": "json_object"}

        veri = self._istek_gonder(govde)
        try:
            mesaj = veri["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMHatasi(f"Beklenmeyen LLM yanıtı: {str(veri)[:300]}")

        cagrilar = []
        for i, tc in enumerate(mesaj.get("tool_calls") or []):
            ham = tc.get("function", {}).get("arguments") or "{}"
            try:
                args = json.loads(ham) if isinstance(ham, str) else dict(ham)
                hata = None
            except json.JSONDecodeError as e:
                args, hata = {}, f"Argümanlar geçerli JSON değil: {e}"
            cagrilar.append(AracCagrisi(
                id=tc.get("id") or f"cagri_{i}", ad=tc["function"]["name"],
                argumanlar=args, ham_argumanlar=ham if isinstance(ham, str) else json.dumps(ham),
                arguman_hatasi=hata,
            ))
        return LLMCevabi(metin=mesaj.get("content"), arac_cagrilari=cagrilar, ham_mesaj=mesaj)

    def _istek_gonder(self, govde: dict) -> dict:
        istek = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(govde).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        son_hata = None
        for deneme in range(self.deneme):
            try:
                with urllib.request.urlopen(istek, timeout=self.zaman_asimi) as yanit:
                    return json.loads(yanit.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                icerik = e.read().decode("utf-8", "replace")[:500]
                son_hata = f"HTTP {e.code}: {icerik}"
                # 429 (kota) ve 5xx geçici olabilir: bekleyip tekrar dene. Diğerleri kalıcıdır.
                if e.code != 429 and e.code < 500:
                    break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                son_hata = str(e)
            time.sleep(2 * (deneme + 1))
        raise LLMHatasi(f"LLM isteği başarısız: {son_hata}")
