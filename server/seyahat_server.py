"""Seyahat Planlama MCP Server.

Planlama fonksiyonlarını MCP araçları (tools) olarak sunar. Ajan bu araçları
doğrudan fonksiyon çağrısıyla değil, MCP protokolü (stdio) üzerinden keşfeder ve çağırır.

Çalıştırma (genelde ajan bunu kendisi başlatır):
    python -m server.seyahat_server
"""

from __future__ import annotations

from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import planlayici as p

mcp = MCPServer(
    name="seyahat-planlama",
    log_level="WARNING",
    instructions=(
        "Türkiye içi seyahat planlama araçları. Önce rota_olustur ile plan kur, dönen plan_id ile "
        "butce_hesapla ve plan_dogrula çağır. Doğrulama sorun bildirirse alternatif_bul ile yeni "
        "plan üret ve yeniden doğrula."
    ),
)


def _calistir(fonksiyon, *args, **kwargs):
    """Beklenen hataları MCP araç hatasına çevirir (is_error=True, mesaj LLM'e gider)."""
    try:
        return fonksiyon(*args, **kwargs)
    except p.PlanHatasi as hata:
        raise ToolError(str(hata)) from None


@mcp.tool()
def sehirleri_listele() -> dict:
    """Sistemde desteklenen şehirleri, önerilen kalış sürelerini ve öne çıkan yerleri listeler.
    Kullanıcının istediği şehir bulunamazsa veya şehir önerisi istenirse kullan."""
    return _calistir(p.sehirleri_listele)


@mcp.tool()
def rota_olustur(
    baslangic: str,
    duraklar: list[str],
    gun_sayisi: int,
    kisi_sayisi: int = 1,
    ulasim_tercihi: Literal["en_ucuz", "en_hizli", "dengeli"] = "dengeli",
    otel_seviyesi: Literal["ekonomik", "orta", "luks"] = "orta",
    donus_dahil: bool = True,
    sirayi_optimize_et: bool = True,
) -> dict:
    """Başlangıç şehrinden duraklara giden çok şehirli bir seyahat planı oluşturur.
    Günleri şehirlere dağıtır, her şehir için otel ve her bacak için ulaşım aracı seçer.
    Dönen plan_id diğer araçlarda kullanılır.

    Args:
        baslangic: Yolculuğun başladığı şehir (ör. "İstanbul").
        duraklar: Gezilecek şehirler listesi (ör. ["Kapadokya", "Antalya"]).
        gun_sayisi: Toplam gün (gece) sayısı.
        kisi_sayisi: Seyahat eden kişi sayısı.
        ulasim_tercihi: en_ucuz, en_hizli veya dengeli.
        otel_seviyesi: ekonomik, orta veya luks.
        donus_dahil: Başlangıç şehrine dönüş planlansın mı.
        sirayi_optimize_et: Duraklar en kısa güzergâha göre yeniden sıralansın mı.
    """
    return _calistir(
        p.rota_olustur, baslangic, duraklar, gun_sayisi, kisi_sayisi,
        ulasim_tercihi, otel_seviyesi, donus_dahil, sirayi_optimize_et,
    )


@mcp.tool()
def butce_hesapla(plan_id: str) -> dict:
    """Bir planın toplam maliyetini ulaşım, konaklama ve günlük harcama olarak hesaplar.

    Args:
        plan_id: rota_olustur veya alternatif_bul tarafından dönen plan kimliği.
    """
    return _calistir(p.butce_hesapla, plan_id)


@mcp.tool()
def plan_dogrula(plan_id: str, butce_tl: float | None = None, max_gunluk_yolculuk_saat: float = 8) -> dict:
    """Planı kontrol eder: bütçe aşımı, dolu otel, çok uzun yolculuk ve yetersiz gün sayısı.
    'gecerli' false ise 'sorunlar' listesindeki önerilere göre alternatif_bul çağrılmalıdır.

    Args:
        plan_id: Doğrulanacak plan kimliği.
        butce_tl: Kullanıcının toplam bütçesi (TL). Belirtilmediyse bütçe kontrolü yapılmaz.
        max_gunluk_yolculuk_saat: Tek seferde kabul edilebilir en uzun yolculuk süresi.
    """
    return _calistir(p.plan_dogrula, plan_id, butce_tl, max_gunluk_yolculuk_saat)


@mcp.tool()
def alternatif_bul(
    plan_id: str,
    strateji: Literal["ucuz_konaklama", "ucuz_ulasim", "kisa_yolculuk", "musait_otel"],
) -> dict:
    """Mevcut plandan, seçilen stratejiye göre değiştirilmiş yeni bir plan türetir.
    Eski ve yeni toplam maliyeti ve yapılan değişiklikleri döndürür. Yeni plan ayrıca doğrulanmalıdır.

    Args:
        plan_id: Değiştirilecek plan kimliği.
        strateji: ucuz_konaklama (bir alt seviye otel), ucuz_ulasim (en ucuz araç),
            kisa_yolculuk (en hızlı araç) veya musait_otel (dolu otellerin yerine müsait otel).
    """
    return _calistir(p.alternatif_bul, plan_id, strateji)


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
