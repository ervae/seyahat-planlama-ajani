"""Seyahat ajanının kullandığı simülasyon verisi.

Fiyatlar ve süreler gerçek değil; proje demosu için makul tahminlerdir (TL, 2026).
İnternet erişimi gerektirmemesi için tüm veri burada sabit tutulur.
"""

# Şehirler: koordinat (mesafe hesabı için), önerilen gün sayısı,
# kişi başı günlük harcama (yemek + gezi + şehir içi ulaşım, TL) ve öne çıkan yerler.
SEHIRLER = {
    "istanbul": {
        "ad": "İstanbul", "konum": (41.01, 28.98), "onerilen_gun": 3,
        "gunluk_harcama": 2200,
        "gezilecek": ["Ayasofya", "Topkapı Sarayı", "Kapalıçarşı", "Galata Kulesi", "Boğaz turu"],
    },
    "ankara": {
        "ad": "Ankara", "konum": (39.93, 32.86), "onerilen_gun": 2,
        "gunluk_harcama": 1500,
        "gezilecek": ["Anıtkabir", "Anadolu Medeniyetleri Müzesi", "Ankara Kalesi", "Hamamönü"],
    },
    "izmir": {
        "ad": "İzmir", "konum": (38.42, 27.14), "onerilen_gun": 2,
        "gunluk_harcama": 1700,
        "gezilecek": ["Kordon", "Kemeraltı", "Saat Kulesi", "Efes Antik Kenti (günübirlik)"],
    },
    "antalya": {
        "ad": "Antalya", "konum": (36.90, 30.70), "onerilen_gun": 3,
        "gunluk_harcama": 1900,
        "gezilecek": ["Kaleiçi", "Düden Şelalesi", "Konyaaltı Plajı", "Aspendos"],
    },
    "kapadokya": {
        "ad": "Kapadokya (Nevşehir)", "konum": (38.64, 34.83), "onerilen_gun": 2,
        "gunluk_harcama": 1800,
        "gezilecek": ["Göreme Açık Hava Müzesi", "Peri Bacaları", "Derinkuyu Yeraltı Şehri", "Uçhisar Kalesi"],
    },
    "trabzon": {
        "ad": "Trabzon", "konum": (41.00, 39.72), "onerilen_gun": 2,
        "gunluk_harcama": 1400,
        "gezilecek": ["Sümela Manastırı", "Uzungöl", "Boztepe", "Ayasofya Camii"],
    },
    "bursa": {
        "ad": "Bursa", "konum": (40.19, 29.06), "onerilen_gun": 1,
        "gunluk_harcama": 1300,
        "gezilecek": ["Ulu Cami", "Koza Han", "Cumalıkızık", "Uludağ"],
    },
    "konya": {
        "ad": "Konya", "konum": (37.87, 32.48), "onerilen_gun": 1,
        "gunluk_harcama": 1200,
        "gezilecek": ["Mevlana Müzesi", "Alaeddin Tepesi", "Sille"],
    },
    "mugla": {
        "ad": "Muğla (Fethiye)", "konum": (36.62, 29.12), "onerilen_gun": 3,
        "gunluk_harcama": 2000,
        "gezilecek": ["Ölüdeniz", "Kelebekler Vadisi", "Saklıkent Kanyonu", "Likya Yolu"],
    },
    "eskisehir": {
        "ad": "Eskişehir", "konum": (39.78, 30.52), "onerilen_gun": 1,
        "gunluk_harcama": 1200,
        "gezilecek": ["Odunpazarı", "Porsuk Çayı", "Sazova Parkı"],
    },
}

# Yazımı farklı girilebilecek şehir adları için eş anlamlılar.
ES_ANLAMLI = {
    "nevsehir": "kapadokya", "goreme": "kapadokya", "cappadocia": "kapadokya",
    "fethiye": "mugla", "oludeniz": "mugla",
}

# Havalimanı olan şehirler (uçak seferi iki uç da bu listedeyse var sayılır).
HAVALIMANI = {"istanbul", "ankara", "izmir", "antalya", "kapadokya", "trabzon", "konya", "mugla"}

# Hızlı tren (YHT) bağlantıları.
TREN_HATLARI = {
    frozenset({"istanbul", "ankara"}), frozenset({"istanbul", "eskisehir"}),
    frozenset({"ankara", "eskisehir"}), frozenset({"ankara", "konya"}),
    frozenset({"istanbul", "konya"}), frozenset({"eskisehir", "konya"}),
}

# Oteller: her şehirde üç seviye. "musait" False ise o otel o dönem dolu kabul edilir
# (ajanın alternatif aramasını tetiklemek için bilerek konmuş durumlar).
OTELLER = {
    "istanbul": [
        {"ad": "Sultanahmet Hostel", "seviye": "ekonomik", "gecelik": 1400, "puan": 7.6, "musait": True},
        {"ad": "Galata Butik Otel", "seviye": "orta", "gecelik": 3200, "puan": 8.5, "musait": True},
        {"ad": "Boğaz Palace", "seviye": "luks", "gecelik": 9500, "puan": 9.3, "musait": True},
    ],
    "ankara": [
        {"ad": "Kızılay Pansiyon", "seviye": "ekonomik", "gecelik": 1000, "puan": 7.2, "musait": True},
        {"ad": "Çankaya Otel", "seviye": "orta", "gecelik": 2200, "puan": 8.1, "musait": True},
        {"ad": "Başkent Grand", "seviye": "luks", "gecelik": 5500, "puan": 9.0, "musait": True},
    ],
    "izmir": [
        {"ad": "Alsancak Hostel", "seviye": "ekonomik", "gecelik": 1100, "puan": 7.5, "musait": True},
        {"ad": "Kordon Otel", "seviye": "orta", "gecelik": 2600, "puan": 8.4, "musait": True},
        {"ad": "Ege Marina Resort", "seviye": "luks", "gecelik": 6800, "puan": 9.1, "musait": True},
    ],
    "antalya": [
        {"ad": "Kaleiçi Pansiyon", "seviye": "ekonomik", "gecelik": 1200, "puan": 7.8, "musait": True},
        {"ad": "Lara Sahil Otel", "seviye": "orta", "gecelik": 3000, "puan": 8.3, "musait": True},
        {"ad": "Akdeniz Resort & Spa", "seviye": "luks", "gecelik": 8500, "puan": 9.2, "musait": True},
    ],
    "kapadokya": [
        {"ad": "Göreme Taş Ev", "seviye": "ekonomik", "gecelik": 1300, "puan": 8.0, "musait": True},
        {"ad": "Peri Bacası Mağara Otel", "seviye": "orta", "gecelik": 3500, "puan": 8.9, "musait": False},
        {"ad": "Uçhisar Cave Suites", "seviye": "luks", "gecelik": 9000, "puan": 9.5, "musait": True},
    ],
    "trabzon": [
        {"ad": "Meydan Pansiyon", "seviye": "ekonomik", "gecelik": 900, "puan": 7.3, "musait": True},
        {"ad": "Karadeniz Otel", "seviye": "orta", "gecelik": 2000, "puan": 8.2, "musait": True},
        {"ad": "Uzungöl Dağ Evi", "seviye": "luks", "gecelik": 4800, "puan": 9.0, "musait": True},
    ],
    "bursa": [
        {"ad": "Koza Han Pansiyon", "seviye": "ekonomik", "gecelik": 900, "puan": 7.4, "musait": True},
        {"ad": "Yeşil Bursa Otel", "seviye": "orta", "gecelik": 1900, "puan": 8.0, "musait": True},
        {"ad": "Uludağ Termal", "seviye": "luks", "gecelik": 5200, "puan": 8.9, "musait": True},
    ],
    "konya": [
        {"ad": "Mevlana Pansiyon", "seviye": "ekonomik", "gecelik": 850, "puan": 7.5, "musait": True},
        {"ad": "Selçuklu Otel", "seviye": "orta", "gecelik": 1800, "puan": 8.1, "musait": True},
        {"ad": "Konya Grand", "seviye": "luks", "gecelik": 4200, "puan": 8.8, "musait": True},
    ],
    "mugla": [
        {"ad": "Fethiye Kamp & Bungalov", "seviye": "ekonomik", "gecelik": 1100, "puan": 7.7, "musait": True},
        {"ad": "Ölüdeniz Butik", "seviye": "orta", "gecelik": 3400, "puan": 8.6, "musait": True},
        {"ad": "Likya Lagoon Resort", "seviye": "luks", "gecelik": 9800, "puan": 9.4, "musait": False},
    ],
    "eskisehir": [
        {"ad": "Odunpazarı Konuk Evi", "seviye": "ekonomik", "gecelik": 850, "puan": 7.9, "musait": True},
        {"ad": "Porsuk Otel", "seviye": "orta", "gecelik": 1700, "puan": 8.2, "musait": True},
        {"ad": "Anadolu Park Otel", "seviye": "luks", "gecelik": 3900, "puan": 8.7, "musait": True},
    ],
}

SEVIYELER = ["ekonomik", "orta", "luks"]

# Ulaşım fiyat/süre modeli (kişi başı).
OTOBUS_TL_KM = 1.9
OTOBUS_KMSA = 70          # ortalama km/saat (molalar dahil)
TREN_TL_KM = 1.6
TREN_KMSA = 150
UCAK_SABIT_TL = 1200
UCAK_TL_KM = 1.1
UCAK_UCUS_KMSA = 650
UCAK_EK_SURE_SA = 2.5     # havalimanına gidiş, check-in, bekleme
YOL_KATSAYISI = 1.3       # kuş uçuşu mesafeden karayolu mesafesine
