"""Seyahat planlama iş mantığı.

MCP'den bağımsız, saf Python fonksiyonlarıdır; MCP Server bu fonksiyonları araç olarak sunar.
Beklenen hatalar PlanHatasi ile bildirilir; server bunları MCP araç hatasına (is_error) çevirir.
"""

from __future__ import annotations

import math
import uuid
from copy import deepcopy

from . import veri


class PlanHatasi(Exception):
    """Kullanıcıya/ajana anlamlı bir mesajla bildirilecek beklenen hata."""


# Oluşturulan planlar bellekte tutulur (sunucu çalıştığı sürece).
PLANLAR: dict[str, dict] = {}


# --------------------------------------------------------------------------- yardımcılar

_TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜ", "cgiosuaiuCGIOSU")


def sehir_anahtari(ad: str) -> str:
    """'İstanbul', 'istanbul ', 'Nevşehir' gibi girdileri veri anahtarına çevirir."""
    if not isinstance(ad, str) or not ad.strip():
        raise PlanHatasi("Şehir adı boş olamaz.")
    anahtar = ad.strip().translate(_TR).lower().split("(")[0].strip()
    anahtar = veri.ES_ANLAMLI.get(anahtar, anahtar)
    if anahtar not in veri.SEHIRLER:
        desteklenen = ", ".join(s["ad"] for s in veri.SEHIRLER.values())
        raise PlanHatasi(
            f"'{ad}' şehri sistemde bulunamadı. Desteklenen şehirler: {desteklenen}. "
            "Kullanıcıya en yakın desteklenen şehri önerebilirsin."
        )
    return anahtar


def _mesafe_km(a: str, b: str) -> float:
    (lat1, lon1), (lat2, lon2) = veri.SEHIRLER[a]["konum"], veri.SEHIRLER[b]["konum"]
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    kus_ucusu = 2 * 6371 * math.asin(math.sqrt(h))
    return round(kus_ucusu * veri.YOL_KATSAYISI)


def ulasim_secenekleri(a: str, b: str) -> list[dict]:
    """İki şehir arasındaki tüm ulaşım seçenekleri (kişi başı fiyat, saat)."""
    km = _mesafe_km(a, b)
    secenekler = [{
        "arac": "otobus", "km": km,
        "fiyat": round(km * veri.OTOBUS_TL_KM, -1),
        "sure_saat": round(km / veri.OTOBUS_KMSA, 1),
    }]
    if frozenset({a, b}) in veri.TREN_HATLARI:
        secenekler.append({
            "arac": "tren", "km": km,
            "fiyat": round(km * veri.TREN_TL_KM, -1),
            "sure_saat": round(km / veri.TREN_KMSA, 1),
        })
    if a in veri.HAVALIMANI and b in veri.HAVALIMANI and km > 300:
        secenekler.append({
            "arac": "ucak", "km": km,
            "fiyat": round(veri.UCAK_SABIT_TL + km * veri.UCAK_TL_KM, -1),
            "sure_saat": round(km / veri.UCAK_UCUS_KMSA + veri.UCAK_EK_SURE_SA, 1),
        })
    return secenekler


def _ulasim_sec(a: str, b: str, tercih: str) -> dict:
    secenekler = ulasim_secenekleri(a, b)
    if tercih == "en_ucuz":
        return min(secenekler, key=lambda s: s["fiyat"])
    if tercih == "en_hizli":
        return min(secenekler, key=lambda s: s["sure_saat"])
    # dengeli: 6 saati geçmeyenlerin en ucuzu, yoksa en hızlısı
    makul = [s for s in secenekler if s["sure_saat"] <= 6]
    return min(makul, key=lambda s: s["fiyat"]) if makul else min(secenekler, key=lambda s: s["sure_saat"])


def _otel_sec(sehir: str, seviye: str) -> dict:
    """İstenen seviyedeki oteli döndürür (müsait olmasa bile; doğrulama bunu yakalar)."""
    for otel in veri.OTELLER[sehir]:
        if otel["seviye"] == seviye:
            return dict(otel)
    raise PlanHatasi(f"Geçersiz otel seviyesi: {seviye}")


def _sirayi_optimize_et(baslangic: str, duraklar: list[str]) -> list[str]:
    """En yakın komşu sezgiseliyle durakları sıralar."""
    kalan, sira, simdiki = list(duraklar), [], baslangic
    while kalan:
        en_yakin = min(kalan, key=lambda s: _mesafe_km(simdiki, s))
        sira.append(en_yakin)
        kalan.remove(en_yakin)
        simdiki = en_yakin
    return sira


def _gunleri_dagit(duraklar: list[str], gun_sayisi: int) -> dict[str, int]:
    """Toplam günü şehirlerin önerilen gün ağırlığına göre dağıtır (her şehre en az 1 gün)."""
    if gun_sayisi < len(duraklar):
        # Yine de herkese 1 gün ver; doğrulama aracı bu çelişkiyi raporlar.
        return {s: 1 for s in duraklar}
    agirlik = {s: veri.SEHIRLER[s]["onerilen_gun"] for s in duraklar}
    toplam = sum(agirlik.values())
    dagilim = {s: max(1, math.floor(gun_sayisi * w / toplam)) for s, w in agirlik.items()}
    # Artan/eksik günleri en yüksek ağırlıklı şehirlerden başlayarak düzelt.
    sirali = sorted(duraklar, key=lambda s: -agirlik[s])
    i = 0
    while sum(dagilim.values()) < gun_sayisi:
        dagilim[sirali[i % len(sirali)]] += 1
        i += 1
    while sum(dagilim.values()) > gun_sayisi:
        aday = max((s for s in sirali if dagilim[s] > 1), key=lambda s: dagilim[s])
        dagilim[aday] -= 1
    return dagilim


def _plan_getir(plan_id: str) -> dict:
    plan = PLANLAR.get(plan_id)
    if plan is None:
        raise PlanHatasi(
            f"'{plan_id}' kimlikli plan bulunamadı. Önce rota_olustur ile plan oluşturmalısın."
        )
    return plan


def _yeni_plan_id() -> str:
    return "P-" + uuid.uuid4().hex[:6].upper()


def _plan_ozeti(plan: dict) -> dict:
    """Ajana döndürülecek okunabilir plan özeti."""
    return {
        "plan_id": plan["plan_id"],
        "rota": " → ".join(veri.SEHIRLER[s]["ad"] for s in plan["guzergah"]),
        "kisi_sayisi": plan["kisi_sayisi"],
        "toplam_gun": sum(plan["gunler"].values()),
        "konaklama": [
            {"sehir": veri.SEHIRLER[s]["ad"], "gun": plan["gunler"][s],
             "otel": plan["oteller"][s]["ad"], "seviye": plan["oteller"][s]["seviye"],
             "gecelik_tl": plan["oteller"][s]["gecelik"]}
            for s in plan["duraklar"]
        ],
        "ulasim": [
            {"nereden": veri.SEHIRLER[b["nereden"]]["ad"], "nereye": veri.SEHIRLER[b["nereye"]]["ad"],
             "arac": b["arac"], "sure_saat": b["sure_saat"], "kisi_basi_tl": b["fiyat"]}
            for b in plan["bacaklar"]
        ],
        "gezilecek_yerler": {veri.SEHIRLER[s]["ad"]: veri.SEHIRLER[s]["gezilecek"][:3] for s in plan["duraklar"]},
    }


def _bacaklari_kur(guzergah: list[str], tercih: str) -> list[dict]:
    bacaklar = []
    for a, b in zip(guzergah, guzergah[1:]):
        secim = _ulasim_sec(a, b, tercih)
        bacaklar.append({"nereden": a, "nereye": b, **secim})
    return bacaklar


# --------------------------------------------------------------------------- araçlar

def sehirleri_listele() -> dict:
    return {
        "sehirler": [
            {"ad": s["ad"], "onerilen_gun": s["onerilen_gun"],
             "havalimani": k in veri.HAVALIMANI, "one_cikanlar": s["gezilecek"][:3]}
            for k, s in veri.SEHIRLER.items()
        ]
    }


def rota_olustur(baslangic: str, duraklar: list[str], gun_sayisi: int, kisi_sayisi: int = 1,
                 ulasim_tercihi: str = "dengeli", otel_seviyesi: str = "orta",
                 donus_dahil: bool = True, sirayi_optimize_et: bool = True) -> dict:
    if not duraklar:
        raise PlanHatasi("En az bir durak (gidilecek şehir) belirtilmelidir.")
    if gun_sayisi < 1 or gun_sayisi > 30:
        raise PlanHatasi("Gün sayısı 1 ile 30 arasında olmalıdır.")
    if kisi_sayisi < 1 or kisi_sayisi > 20:
        raise PlanHatasi("Kişi sayısı 1 ile 20 arasında olmalıdır.")
    if ulasim_tercihi not in ("en_ucuz", "en_hizli", "dengeli"):
        raise PlanHatasi("ulasim_tercihi 'en_ucuz', 'en_hizli' veya 'dengeli' olmalıdır.")
    if otel_seviyesi not in veri.SEVIYELER:
        raise PlanHatasi("otel_seviyesi 'ekonomik', 'orta' veya 'luks' olmalıdır.")

    bas = sehir_anahtari(baslangic)
    dur = []
    for d in duraklar:
        k = sehir_anahtari(d)
        if k != bas and k not in dur:
            dur.append(k)
    if not dur:
        raise PlanHatasi("Duraklar başlangıç şehrinden farklı olmalıdır.")
    if sirayi_optimize_et:
        dur = _sirayi_optimize_et(bas, dur)

    guzergah = [bas, *dur] + ([bas] if donus_dahil else [])
    plan = {
        "plan_id": _yeni_plan_id(),
        "baslangic": bas, "duraklar": dur, "guzergah": guzergah,
        "kisi_sayisi": kisi_sayisi, "ulasim_tercihi": ulasim_tercihi,
        "gunler": _gunleri_dagit(dur, gun_sayisi),
        "istenen_gun": gun_sayisi,
        "oteller": {s: _otel_sec(s, otel_seviyesi) for s in dur},
        "bacaklar": _bacaklari_kur(guzergah, ulasim_tercihi),
        "turetildigi_plan": None,
    }
    PLANLAR[plan["plan_id"]] = plan
    return _plan_ozeti(plan)


def butce_hesapla(plan_id: str) -> dict:
    plan = _plan_getir(plan_id)
    kisi = plan["kisi_sayisi"]
    oda = math.ceil(kisi / 2)  # iki kişilik oda varsayımı

    ulasim = sum(b["fiyat"] for b in plan["bacaklar"]) * kisi
    konaklama_detay = {
        veri.SEHIRLER[s]["ad"]: plan["oteller"][s]["gecelik"] * plan["gunler"][s] * oda
        for s in plan["duraklar"]
    }
    harcama_detay = {
        veri.SEHIRLER[s]["ad"]: veri.SEHIRLER[s]["gunluk_harcama"] * plan["gunler"][s] * kisi
        for s in plan["duraklar"]
    }
    konaklama, harcama = sum(konaklama_detay.values()), sum(harcama_detay.values())
    toplam = ulasim + konaklama + harcama
    plan["son_butce"] = toplam
    return {
        "plan_id": plan_id,
        "kisi_sayisi": kisi,
        "oda_sayisi": oda,
        "ulasim_tl": round(ulasim),
        "konaklama_tl": round(konaklama),
        "gunluk_harcama_tl": round(harcama),
        "toplam_tl": round(toplam),
        "kisi_basi_tl": round(toplam / kisi),
        "konaklama_detay": konaklama_detay,
        "en_pahali_kalem": max(
            [("ulasim", ulasim), ("konaklama", konaklama), ("gunluk_harcama", harcama)],
            key=lambda x: x[1],
        )[0],
    }


def plan_dogrula(plan_id: str, butce_tl: float | None = None, max_gunluk_yolculuk_saat: float = 8) -> dict:
    plan = _plan_getir(plan_id)
    sorunlar, uyarilar = [], []

    if plan["istenen_gun"] < len(plan["duraklar"]):
        sorunlar.append({
            "tur": "gun_yetersiz",
            "mesaj": f"{plan['istenen_gun']} gün, {len(plan['duraklar'])} şehir için yetersiz "
                     "(her şehre en az 1 gün gerekir).",
            "oneri": "Gün sayısını artır veya şehir sayısını azalt.",
        })

    for s in plan["duraklar"]:
        otel = plan["oteller"][s]
        if not otel["musait"]:
            sorunlar.append({
                "tur": "otel_dolu",
                "mesaj": f"{veri.SEHIRLER[s]['ad']} için seçilen '{otel['ad']}' bu tarihlerde dolu.",
                "oneri": "alternatif_bul aracını 'musait_otel' stratejisiyle çağır.",
            })

    for b in plan["bacaklar"]:
        if b["sure_saat"] > max_gunluk_yolculuk_saat:
            sorunlar.append({
                "tur": "uzun_yolculuk",
                "mesaj": f"{veri.SEHIRLER[b['nereden']]['ad']} → {veri.SEHIRLER[b['nereye']]['ad']} "
                         f"{b['arac']} ile {b['sure_saat']} saat sürüyor (sınır {max_gunluk_yolculuk_saat} saat).",
                "oneri": "alternatif_bul aracını 'kisa_yolculuk' stratejisiyle çağır.",
            })
        elif b["sure_saat"] > 6:
            uyarilar.append(f"{veri.SEHIRLER[b['nereden']]['ad']} → {veri.SEHIRLER[b['nereye']]['ad']} "
                            f"yolculuğu {b['sure_saat']} saat; o gün gezi için az zaman kalır.")

    toplam = None
    if butce_tl is not None:
        toplam = butce_hesapla(plan_id)["toplam_tl"]
        if toplam > butce_tl:
            sorunlar.append({
                "tur": "butce_asimi",
                "mesaj": f"Plan maliyeti {toplam:,.0f} TL, bütçe {butce_tl:,.0f} TL "
                         f"({toplam - butce_tl:,.0f} TL aşım).",
                "oneri": "alternatif_bul aracını 'ucuz_konaklama' veya 'ucuz_ulasim' stratejisiyle çağır.",
            })
        elif toplam > butce_tl * 0.9:
            uyarilar.append("Plan bütçenin %90'ından fazlasını kullanıyor; beklenmedik harcamalara az pay kalıyor.")

    return {
        "plan_id": plan_id,
        "gecerli": not sorunlar,
        "sorunlar": sorunlar,
        "uyarilar": uyarilar,
        "hesaplanan_toplam_tl": toplam,
    }


STRATEJILER = ("ucuz_konaklama", "ucuz_ulasim", "kisa_yolculuk", "musait_otel")


def alternatif_bul(plan_id: str, strateji: str) -> dict:
    if strateji not in STRATEJILER:
        raise PlanHatasi(f"Geçersiz strateji '{strateji}'. Geçerli stratejiler: {', '.join(STRATEJILER)}.")
    eski = _plan_getir(plan_id)
    yeni = deepcopy(eski)
    yeni["plan_id"] = _yeni_plan_id()
    yeni["turetildigi_plan"] = plan_id
    degisiklikler = []

    if strateji in ("ucuz_konaklama", "musait_otel"):
        for s in yeni["duraklar"]:
            mevcut = yeni["oteller"][s]
            if strateji == "musait_otel" and mevcut["musait"]:
                continue
            adaylar = [o for o in veri.OTELLER[s] if o["musait"] and o["ad"] != mevcut["ad"]]
            if strateji == "ucuz_konaklama":
                adaylar = [o for o in adaylar if o["gecelik"] < mevcut["gecelik"]]
                secilen = max(adaylar, key=lambda o: o["gecelik"], default=None)  # bir alt seviye
            else:
                secilen = min(adaylar, key=lambda o: abs(o["gecelik"] - mevcut["gecelik"]), default=None)
            if secilen:
                yeni["oteller"][s] = dict(secilen)
                degisiklikler.append(
                    f"{veri.SEHIRLER[s]['ad']}: {mevcut['ad']} ({mevcut['gecelik']} TL) → "
                    f"{secilen['ad']} ({secilen['gecelik']} TL)"
                )
    else:
        tercih = "en_ucuz" if strateji == "ucuz_ulasim" else "en_hizli"
        yeni["ulasim_tercihi"] = tercih
        yeni["bacaklar"] = _bacaklari_kur(yeni["guzergah"], tercih)
        for e, y in zip(eski["bacaklar"], yeni["bacaklar"]):
            if e["arac"] != y["arac"]:
                degisiklikler.append(
                    f"{veri.SEHIRLER[e['nereden']]['ad']} → {veri.SEHIRLER[e['nereye']]['ad']}: "
                    f"{e['arac']} ({e['fiyat']} TL, {e['sure_saat']} sa) → "
                    f"{y['arac']} ({y['fiyat']} TL, {y['sure_saat']} sa)"
                )

    if not degisiklikler:
        raise PlanHatasi(
            f"'{strateji}' stratejisiyle plan {plan_id} üzerinde iyileştirme yapılamadı "
            "(zaten en uygun seçenekler kullanılıyor). Başka bir strateji dene veya kullanıcıya "
            "gün/şehir sayısını azaltmayı öner."
        )

    PLANLAR[yeni["plan_id"]] = yeni
    eski_toplam = butce_hesapla(plan_id)["toplam_tl"]
    yeni_toplam = butce_hesapla(yeni["plan_id"])["toplam_tl"]
    return {
        "yeni_plan_id": yeni["plan_id"],
        "eski_plan_id": plan_id,
        "strateji": strateji,
        "degisiklikler": degisiklikler,
        "eski_toplam_tl": eski_toplam,
        "yeni_toplam_tl": yeni_toplam,
        "fark_tl": yeni_toplam - eski_toplam,
        "yeni_plan": _plan_ozeti(yeni),
    }
