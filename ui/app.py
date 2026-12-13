"""Seyahat Planlama Ajanı - Streamlit arayüzü."""
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anyio
import streamlit as st

from agent import LLMHatasi, LLMIstemcisi, MCPIstemcisi, SeyahatAjani
from main import _env_yukle

_env_yukle()

st.set_page_config(page_title="Seyahat Planlama Ajanı", page_icon="🧭", layout="wide")

st.markdown("""
<style>
/* Sayfa zemini ve ana metin rengi (açık/koyu moddan bağımsız) */
.stApp { background: linear-gradient(180deg, #fff5f6 0%, #fde8ec 50%, #f9d9df 100%); }
header[data-testid="stHeader"] { background: transparent; }
div[data-testid="stMain"] * { color: #2a0a12; }
div[data-testid="stBottom"] > div { background: transparent; }

/* Sol menü */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #3b0a17 0%, #5c1224 55%, #7a1a31 100%);
}
section[data-testid="stSidebar"] * { color: #ffffff !important; }
section[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,0.25); }
section[data-testid="stSidebar"] .stButton button {
    background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.30);
    border-radius: 12px; text-align: left; font-size: 0.85rem;
}
section[data-testid="stSidebar"] .stButton button:hover {
    background: rgba(255,255,255,0.22); border-color: #ffffff;
}

/* Başlık kartı */
.hero {
    background: linear-gradient(135deg, #3b0a17 0%, #6b1428 55%, #8f2740 100%);
    padding: 2rem 2.2rem; border-radius: 20px; margin-bottom: 1.2rem;
    box-shadow: 0 10px 30px rgba(92, 18, 36, 0.40);
}
.hero * { color: #ffffff !important; }
.hero h1 { margin: 0; font-size: 2.2rem; }
.hero p { margin: 0.4rem 0 0 0; font-size: 1.05rem; opacity: 0.92; }
.hero .etiket {
    display: inline-block; background: rgba(255,255,255,0.18); padding: 0.2rem 0.8rem;
    border-radius: 999px; font-size: 0.8rem; margin: 0.9rem 0.4rem 0 0;
}

/* Bilgi kartları */
.kart {
    border: 1px solid rgba(107,20,40,0.25); border-top: 5px solid #6b1428;
    border-radius: 16px; padding: 1.1rem 1.2rem; height: 100%;
    background: linear-gradient(160deg, #ffffff 0%, #fde8ec 100%);
    box-shadow: 0 6px 18px rgba(107,20,40,0.12);
}
.kart h4 { margin: 0 0 0.4rem 0; color: #6b1428 !important; }
.kart p { margin: 0; font-size: 0.92rem; color: #4a2a32 !important; }

/* Araç rozetleri */
.chip {
    display: inline-block; background: linear-gradient(135deg, #5c1224, #8f2740);
    padding: 0.15rem 0.75rem; border-radius: 999px;
    font-size: 0.82rem; margin: 0.15rem 0.3rem 0.15rem 0; font-weight: 600;
}
.chip, div[data-testid="stMain"] .chip { color: #ffffff !important; }

/* Ajan olayları */
.olay { padding: 0.5rem 0.9rem; border-left: 5px solid #8f2740; margin: 0.4rem 0;
    background: rgba(143,39,64,0.09); border-radius: 0 12px 12px 0; font-size: 0.92rem; }
.olay.ok { border-left-color: #5c1224; background: rgba(92,18,36,0.12); }
.olay.hata { border-left-color: #ea580c; background: rgba(234,88,12,0.12); }
.olay.kontrol { border-left-color: #a8324d; background: rgba(168,50,77,0.10); }
.olay code { font-size: 0.8rem; background: rgba(255,255,255,0.75); }

/* Sohbet kutuları */
div[data-testid="stChatMessage"] {
    background: rgba(255,255,255,0.88); border: 1px solid rgba(107,20,40,0.2);
    border-radius: 16px; padding: 1rem 1.2rem; margin-bottom: 0.8rem;
    box-shadow: 0 4px 14px rgba(107,20,40,0.10);
}
div[data-testid="stStatus"] {
    border: 1px solid rgba(107,20,40,0.30); border-radius: 14px; background: rgba(255,255,255,0.75);
}

/* Metrik kutuları */
div[data-testid="stMetric"] {
    background: linear-gradient(135deg, #5c1224 0%, #8f2740 100%);
    border-radius: 14px; padding: 0.8rem 1rem; box-shadow: 0 6px 16px rgba(92,18,36,0.30);
}
div[data-testid="stMetric"] * { color: #ffffff !important; }

/* Yazı kutusu */
div[data-testid="stChatInput"] { border: 2px solid #6b1428; border-radius: 16px; background: #ffffff; }
div[data-testid="stChatInput"] textarea { color: #2a0a12 !important; background: #ffffff; }
</style>
""", unsafe_allow_html=True)

ARAC_IKON = {
    "sehirleri_listele": "🗺️", "ulasim_karsilastir": "🚆", "otel_listele": "🏨",
    "rota_olustur": "🧭", "butce_hesapla": "💰", "plan_dogrula": "✅", "alternatif_bul": "🔄",
}

ORNEKLER = [
    "Ankara'dan İzmir'e nasıl gidebilirim?",
    "İzmir'de gecesi en fazla 3000 TL olan müsait oteller neler?",
    "İstanbul'dan Kapadokya ve Antalya'ya 6 günlük tatil, 2 kişiyiz, orta seviye otel, bütçemiz 60 bin TL",
    "İstanbul'dan Antalya ve İzmir'e 5 günlük tatil, 2 kişiyiz, lüks otel olsun ama bütçemiz 40 bin TL",
    "Merhaba, sen kimsin ve ne yapabilirsin?",
]


def rozet(ad):
    return f'<span class="chip">{ARAC_IKON.get(ad, "🔧")} {html.escape(ad)}</span>'


def meta_goster(meta):
    s1, s2, s3 = st.columns(3)
    s1.metric("İterasyon", meta["iterasyon"])
    s2.metric("Araç çağrısı", len(meta["araclar"]))
    s3.metric("Durum", "Tamamlandı" if meta["durum"] == "tamamlandi" else meta["durum"])
    if meta["araclar"]:
        st.markdown("**Çağrılan araçlar:** " + "".join(rozet(a) for a in meta["araclar"]),
                    unsafe_allow_html=True)


if "mesajlar" not in st.session_state:
    st.session_state.mesajlar = []
    st.session_state.gecmis = []

with st.sidebar:
    st.header("💡 Örnek istekler")
    st.caption("Tek tıkla senaryo çalıştır")
    for ornek in ORNEKLER:
        if st.button(ornek, use_container_width=True):
            st.session_state.bekleyen = ornek
    st.divider()
    if st.button("🗑️ Sohbeti temizle", use_container_width=True):
        st.session_state.mesajlar = []
        st.session_state.gecmis = []
        st.rerun()
    st.divider()
    st.caption("BYM452 · MCP tabanlı Agentic AI")

st.markdown("""
<div class="hero">
  <h1>🧭 Seyahat Planlama Ajanı</h1>
  <p>İsteğini doğal dille yaz; ajan araçları kendisi seçsin, planı kursun ve doğrulasın.</p>
  <span class="etiket">MCP Server</span><span class="etiket">7 araç</span>
  <span class="etiket">Dinamik karar</span><span class="etiket">Gemini</span>
</div>
""", unsafe_allow_html=True)

if not st.session_state.mesajlar:
    k1, k2, k3 = st.columns(3)
    k1.markdown('<div class="kart"><h4>🧠 Planlar</h4><p>İsteği adımlara böler, '
                'hangi aracın gerektiğine kendisi karar verir.</p></div>', unsafe_allow_html=True)
    k2.markdown('<div class="kart"><h4>🔧 Araç kullanır</h4><p>Araçları MCP üzerinden keşfeder '
                've çağırır, sonuçlara göre yön değiştirir.</p></div>', unsafe_allow_html=True)
    k3.markdown('<div class="kart"><h4>🔁 Düzeltir</h4><p>Bütçe aşılırsa veya otel doluysa '
                'alternatif bulup planı yeniden doğrular.</p></div>', unsafe_allow_html=True)
    st.write("")


def olay_yaz(kutu):
    """Ajanın olaylarını canlı olarak ekrana yazar."""
    def yaz(tur, veri):
        if tur == "kesif":
            kutu.markdown('<div class="olay">🔎 <b>MCP araç keşfi</b><br>'
                          + "".join(rozet(a) for a in veri["araclar"]) + "</div>",
                          unsafe_allow_html=True)
        elif tur == "plan":
            adimlar = "".join(f"<li>{html.escape(a)}</li>" for a in veri["adimlar"])
            kutu.markdown(f'<div class="olay">🧭 <b>Plan</b><ul style="margin:0.3rem 0 0 0">{adimlar}</ul></div>',
                          unsafe_allow_html=True)
        elif tur == "arac_cagrisi":
            args = html.escape(json.dumps(veri["argumanlar"], ensure_ascii=False))
            kutu.markdown(f'<div class="olay">🔧 {rozet(veri["arac"])} <code>{args}</code></div>',
                          unsafe_allow_html=True)
        elif tur == "arac_sonucu":
            if not veri["basarili"]:
                kutu.markdown(f'<div class="olay hata">❌ {html.escape(veri["ozet"])}</div>',
                              unsafe_allow_html=True)
            elif veri["ozet"].startswith("{"):
                kutu.markdown(f'<div class="olay ok">✅ {html.escape(veri["arac"])} sonucu alındı</div>',
                              unsafe_allow_html=True)
            else:
                kutu.markdown(f'<div class="olay ok">✅ {html.escape(veri["ozet"])}</div>',
                              unsafe_allow_html=True)
        elif tur == "kontrol":
            simge = "✅" if veri["tamamlandi"] else "🔁"
            kutu.markdown(f'<div class="olay kontrol">{simge} <b>Görev kontrolü:</b> '
                          f'{html.escape(veri["gerekce"])}</div>', unsafe_allow_html=True)
        elif tur == "hata":
            kutu.markdown(f'<div class="olay hata">⚠️ {html.escape(veri["mesaj"])}</div>',
                          unsafe_allow_html=True)
    return yaz


async def ajani_calistir(istek, gecmis, olay):
    llm = LLMIstemcisi()
    async with MCPIstemcisi() as mcp:
        ajan = SeyahatAjani(llm, mcp, olay=olay)
        ajan.sohbet_gecmisi = gecmis
        durum = await ajan.calistir(istek)
        return durum, ajan.sohbet_gecmisi


for m in st.session_state.mesajlar:
    with st.chat_message(m["rol"], avatar="🧑‍💻" if m["rol"] == "user" else "🧭"):
        st.markdown(m["metin"])
        if m.get("meta"):
            meta_goster(m["meta"])

istek = st.chat_input("Seyahat isteğinizi yazın...") or st.session_state.pop("bekleyen", None)
if istek:
    st.session_state.mesajlar.append({"rol": "user", "metin": istek})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(istek)

    with st.chat_message("assistant", avatar="🧭"):
        meta = None
        with st.status("Ajan çalışıyor...", expanded=True) as kutu:
            try:
                durum, gecmis = anyio.run(
                    ajani_calistir, istek, list(st.session_state.gecmis), olay_yaz(kutu)
                )
                st.session_state.gecmis = gecmis
                cevap = durum.nihai_cevap
                meta = {"iterasyon": durum.iterasyon, "durum": durum.durum,
                        "araclar": durum.cagrilan_araclar()}
                kutu.update(
                    label=f"Tamamlandı · {durum.iterasyon} iterasyon · {len(meta['araclar'])} araç çağrısı",
                    state="complete", expanded=False,
                )
            except LLMHatasi as e:
                cevap = f"Yapılandırma hatası: {e}"
                kutu.update(label="Hata", state="error")
        st.markdown(cevap)
        if meta:
            meta_goster(meta)
    st.session_state.mesajlar.append({"rol": "assistant", "metin": cevap, "meta": meta})