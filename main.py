"""Seyahat Planlama Ajanı — terminal uygulaması.

Kullanım:
    python main.py                          # etkileşimli sohbet
    python main.py "İstanbul'dan 5 günlük Kapadokya ve Antalya turu, 2 kişi, 40 bin TL"
    python main.py --ayrinti                # araç sonuçlarının tamamını göster
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import anyio

from agent import LLMHatasi, LLMIstemcisi, MCPIstemcisi, SeyahatAjani
from agent.gorunum import TerminalGorunumu

KOK = Path(__file__).resolve().parent


def _env_yukle() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(KOK / ".env")
    except ImportError:  # python-dotenv yoksa .env'i elle oku
        dosya = KOK / ".env"
        if dosya.exists():
            import os
            for satir in dosya.read_text(encoding="utf-8").splitlines():
                if "=" in satir and not satir.lstrip().startswith("#"):
                    k, v = satir.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _kaydet(durum) -> Path:
    klasor = KOK / "loglar"
    klasor.mkdir(exist_ok=True)
    yol = klasor / f"calisma_{datetime.now():%Y%m%d_%H%M%S}.json"
    yol.write_text(json.dumps(durum.sozluk(), ensure_ascii=False, indent=2), encoding="utf-8")
    return yol


async def calis(istek: str | None, ayrinti: bool) -> None:
    llm = LLMIstemcisi()
    async with MCPIstemcisi() as mcp:
        print(f"Model: {llm} · MCP Server: {mcp.sunucu_adi} · {len(mcp.araclar)} araç keşfedildi")
        ajan = SeyahatAjani(llm, mcp, olay=TerminalGorunumu(ayrinti))

        if istek:
            _kaydet(await ajan.calistir(istek))
            return

        print("Seyahat Planlama Ajanı. Çıkmak için 'q' yazın.\n")
        while True:
            try:
                istek = input("\n👤 Siz: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if istek.lower() in {"q", "quit", "exit", "çık", "cik"}:
                break
            if istek:
                _kaydet(await ajan.calistir(istek))


def main() -> None:
    _env_yukle()
    ayrac = argparse.ArgumentParser(description="MCP tabanlı Seyahat Planlama Ajanı")
    ayrac.add_argument("istek", nargs="?", help="Tek seferlik istek (verilmezse etkileşimli mod)")
    ayrac.add_argument("--ayrinti", action="store_true", help="Araç sonuçlarının tamamını yazdır")
    args = ayrac.parse_args()
    try:
        anyio.run(calis, args.istek, args.ayrinti)
    except LLMHatasi as e:
        print(f"Yapılandırma hatası: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
