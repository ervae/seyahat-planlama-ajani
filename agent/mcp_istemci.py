"""MCP Client: MCP Server'ı alt süreç olarak başlatır, araçları keşfeder ve MCP protokolüyle çağırır."""

from __future__ import annotations

import json
import sys
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path

import anyio
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

PROJE_KOKU = Path(__file__).resolve().parent.parent


@dataclass
class AracSonucu:
    basarili: bool
    icerik: str          # LLM'e geri verilecek metin
    veri: dict | None    # JSON olarak çözülebildiyse yapısal sonuç
    sure_sn: float


class MCPIstemcisi:
    def __init__(self, komut: str | None = None, argumanlar: list[str] | None = None,
                 zaman_asimi_sn: float = 30):
        self.parametreler = StdioServerParameters(
            command=komut or sys.executable,
            args=argumanlar or ["-m", "server.seyahat_server"],
            cwd=str(PROJE_KOKU),
        )
        self.zaman_asimi_sn = zaman_asimi_sn
        self._yigin = AsyncExitStack()
        self.oturum: ClientSession | None = None
        self.araclar: list = []
        self.sunucu_adi = ""

    async def __aenter__(self) -> "MCPIstemcisi":
        okuma, yazma = await self._yigin.enter_async_context(stdio_client(self.parametreler))
        self.oturum = await self._yigin.enter_async_context(ClientSession(okuma, yazma))
        sonuc = await self.oturum.initialize()
        bilgi = getattr(sonuc, "server_info", None) or getattr(sonuc, "serverInfo", None)
        self.sunucu_adi = getattr(bilgi, "name", "") if bilgi else ""
        await self.araclari_kesfet()
        return self

    async def __aexit__(self, *exc) -> None:
        await self._yigin.aclose()

    async def araclari_kesfet(self) -> list:
        """tools/list isteğiyle sunucudaki araçları keşfeder (Tool Discovery)."""
        assert self.oturum is not None
        self.araclar = (await self.oturum.list_tools()).tools
        return self.araclar

    def openai_arac_tanimlari(self) -> list[dict]:
        """MCP araç tanımlarını LLM'in anladığı 'function calling' biçimine çevirir."""
        tanimlar = []
        for arac in self.araclar:
            sema = getattr(arac, "input_schema", None) or getattr(arac, "inputSchema", None) or {}
            tanimlar.append({
                "type": "function",
                "function": {
                    "name": arac.name,
                    "description": (arac.description or "").strip(),
                    "parameters": _semayi_sadelestir(sema),
                },
            })
        return tanimlar

    async def cagir(self, ad: str, argumanlar: dict) -> AracSonucu:
        """tools/call isteğiyle aracı MCP üzerinden çağırır. Hata olsa da istisna fırlatmaz."""
        assert self.oturum is not None
        baslangic = anyio.current_time()
        try:
            with anyio.fail_after(self.zaman_asimi_sn):
                sonuc = await self.oturum.call_tool(ad, argumanlar)
        except TimeoutError:
            return AracSonucu(False, f"Araç {self.zaman_asimi_sn} saniyede yanıt vermedi (zaman aşımı).",
                              None, anyio.current_time() - baslangic)
        except Exception as e:  # protokol / bağlantı hatası
            return AracSonucu(False, f"MCP çağrısı başarısız: {type(e).__name__}: {e}",
                              None, anyio.current_time() - baslangic)

        metin = "\n".join(getattr(c, "text", "") for c in sonuc.content if getattr(c, "type", "") == "text")
        hata_mi = bool(getattr(sonuc, "is_error", None) or getattr(sonuc, "isError", False))
        veri = getattr(sonuc, "structured_content", None) or getattr(sonuc, "structuredContent", None)
        if veri is None and not hata_mi:
            try:
                veri = json.loads(metin)
            except (json.JSONDecodeError, TypeError):
                veri = None
        if isinstance(veri, dict) and set(veri) == {"result"} and isinstance(veri["result"], dict):
            veri = veri["result"]
        return AracSonucu(not hata_mi, metin, veri if isinstance(veri, dict) else None,
                          anyio.current_time() - baslangic)


def _semayi_sadelestir(sema: dict) -> dict:
    """Pydantic'in ürettiği JSON şemasını tüm sağlayıcıların kabul edeceği sade hâle getirir.
    (Örn. Gemini 'title' alanlarını ve anyOf[..., null] yapısını sevmez.)"""
    if isinstance(sema, list):
        return [_semayi_sadelestir(s) for s in sema]
    if not isinstance(sema, dict):
        return sema
    sema = dict(sema)
    sema.pop("title", None)
    if "anyOf" in sema:
        null_olmayan = [s for s in sema["anyOf"] if s.get("type") != "null"]
        if len(null_olmayan) == 1:
            ek = {k: v for k, v in sema.items() if k != "anyOf"}
            sema = {**null_olmayan[0], **ek}
    if sema.get("default", "yok") is None:
        sema.pop("default")
    for anahtar in ("properties",):
        if anahtar in sema:
            sema[anahtar] = {k: _semayi_sadelestir(v) for k, v in sema[anahtar].items()}
    if "items" in sema:
        sema["items"] = _semayi_sadelestir(sema["items"])
    if sema.get("type") == "object" and "properties" not in sema:
        sema["properties"] = {}
    return sema
