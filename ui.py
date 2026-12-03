"""Komponen tampilan berupa HTML/CSS (tanpa Streamlit, jadi mudah diuji).

Semua kartu memakai warna eksplisit sehingga tetap terbaca di tema terang maupun gelap.
Warna: biru #2a78d6 (seri 1), oranye #eb6834 (seri 2), status hijau/merah dengan ikon dan teks.
Aturan CSS untuk widget bawaan Streamlit sengaja ringan (warna, sudut, bayangan) agar tidak merusak tata letak.
"""
from html import escape

BIRU = "#2a78d6"
ORANYE = "#eb6834"
HIJAU = "#0ca30c"
MERAH = "#d03b3b"

# Rentang DJ untuk meter dan legenda: (huruf LOS, batas atas, warna latar, warna teks, label rentang)
SEGMEN_LOS = [
    ("A", 0.20, "#dbe8f8", "#0b0b0b", "≤ 0,20"),
    ("B", 0.44, "#b5d1f2", "#0b0b0b", "0,21 - 0,44"),
    ("C", 0.74, "#8db8ec", "#0b0b0b", "0,45 - 0,74"),
    ("D", 0.84, "#5b97e0", "#ffffff", "0,75 - 0,84"),
    ("E", 1.00, "#2a78d6", "#ffffff", "0,85 - 1,00"),
    ("F", 1.20, "#1b4f94", "#ffffff", "> 1,00"),
]
DJ_MAKS_METER = 1.20


def _id(x, nd=0):
    """Angka berformat Indonesia: titik ribuan, koma desimal."""
    s = f"{x:,.{nd}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".")


def _satu_baris(html):
    """Hilangkan baris baru dan indentasi agar Markdown tidak menganggapnya blok kode."""
    return " ".join(baris.strip() for baris in html.splitlines() if baris.strip())


# ------------------------------------------------------------
# CSS
# ------------------------------------------------------------
def css():
    return _satu_baris("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
.block-container{padding-top:1.1rem;padding-bottom:2.5rem;max-width:1280px}
header[data-testid="stHeader"]{background:transparent}
section[data-testid="stSidebar"]{background:#fff;border-right:1px solid #e1e0d9}
section[data-testid="stSidebar"] .stButton>button{width:100%;justify-content:flex-start;text-align:left}

/* ---- widget bawaan Streamlit: gaya ringan ---- */
.stTabs [data-baseweb="tab-list"]{gap:4px;flex-wrap:wrap;background:#e6ebf2;padding:5px;border-radius:14px;border-bottom:none}
.stTabs [data-baseweb="tab"]{height:auto;padding:8px 14px;border-radius:10px;background:transparent}
.stTabs [data-baseweb="tab"] p{font-weight:600;color:#3d3c39}
.stTabs [data-baseweb="tab"][aria-selected="true"]{background:#fff;box-shadow:0 1px 4px rgba(15,61,122,.22)}
.stTabs [data-baseweb="tab"][aria-selected="true"] p{color:#0f3d7a}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none}
.stButton>button,.stDownloadButton>button{border-radius:10px;font-weight:600;border:1px solid #cdd5e0;transition:all .15s ease}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:#2a78d6;color:#2a78d6;box-shadow:0 2px 10px rgba(42,120,214,.18)}
.stDownloadButton>button{background:#f1f6fd;border-color:#cfe0f6;color:#0f3d7a}
[data-testid="stMetric"]{background:#fff;border:1px solid #e1e0d9;border-radius:12px;padding:10px 14px}
[data-testid="stExpander"] details{border-radius:12px;border:1px solid #e1e0d9;background:#fff}
[data-testid="stDataFrame"]{border:1px solid #e1e0d9;border-radius:12px;overflow:hidden}
[data-testid="stAlert"]{border-radius:12px}

/* ---- header ---- */
.kj-hero{position:relative;overflow:hidden;color:#fff;border-radius:18px;margin:0 0 14px 0;
 background:radial-gradient(circle at 90% 15%,rgba(255,255,255,.22) 0,rgba(255,255,255,0) 36%),
 radial-gradient(circle at 72% 125%,rgba(235,104,52,.38) 0,rgba(235,104,52,0) 46%),
 linear-gradient(120deg,#0b2f63 0%,#1d5fb8 60%,#2a78d6 100%);box-shadow:0 8px 24px rgba(15,61,122,.22)}
.kj-hero-in{display:flex;align-items:center;gap:18px;padding:26px 30px 24px 30px}
.kj-ikon{flex:none;width:60px;height:60px;border-radius:16px;background:rgba(255,255,255,.16);
 border:1px solid rgba(255,255,255,.3);display:flex;align-items:center;justify-content:center;font-size:30px}
.kj-hero .t{font-size:1.75rem;font-weight:780;line-height:1.2;letter-spacing:-.01em}
.kj-hero .s{font-size:1rem;opacity:.92;margin-top:6px;max-width:760px}
.kj-chips{margin-top:14px;display:flex;flex-wrap:wrap;gap:8px}
.kj-chip{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.34);color:#fff;
 border-radius:999px;padding:3px 12px;font-size:.8rem}
.kj-road{position:relative;height:16px;background:#14233a}
.kj-road i{position:absolute;left:0;right:0;top:7px;height:3px;
 background:repeating-linear-gradient(90deg,#f6c445 0 26px,transparent 26px 52px)}

/* ---- bilah ringkasan ---- */
.kj-bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px 22px;background:#fff;border:1px solid #e1e0d9;
 border-radius:14px;padding:10px 18px;margin:0 0 14px 0;color:#0b0b0b;box-shadow:0 1px 3px rgba(15,61,122,.06)}
.kj-bar .it{display:flex;flex-direction:column;line-height:1.2;padding-right:22px;border-right:1px solid #e1e0d9}
.kj-bar .it:last-of-type{border-right:none;padding-right:0}
.kj-bar .lb{font-size:.68rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6b6a66}
.kj-bar b{font-size:1.05rem;font-variant-numeric:tabular-nums}
.kj-bar .u{font-size:.74rem;font-weight:500;color:#52514e;margin-left:3px}
.kj-pill{margin-left:auto;border-radius:999px;padding:5px 14px;font-weight:700;font-size:.85rem;border:1px solid}
.kj-pill.ok{background:#e9f6e9;color:#006300;border-color:#9fd49f}
.kj-pill.no{background:#fbeaea;color:#a82727;border-color:#e5a3a3}

/* ---- judul seksi, kartu, lencana ---- */
.kj-sec{display:flex;align-items:center;gap:8px;font-size:.8rem;font-weight:700;letter-spacing:.05em;
 text-transform:uppercase;color:#3d3c39;margin:2px 0 10px 0}
.kj-sec .no{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;
 background:#2a78d6;color:#fff;font-size:.74rem;letter-spacing:0}
.kj-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:10px;margin:6px 0 14px 0}
.kj-card{background:#fff;border:1px solid #e1e0d9;border-left:5px solid #2a78d6;border-radius:14px;
 padding:12px 14px;color:#0b0b0b;box-shadow:0 1px 3px rgba(15,61,122,.06);transition:transform .15s ease,box-shadow .15s ease}
.kj-card:hover{transform:translateY(-2px);box-shadow:0 8px 18px rgba(15,61,122,.12)}
.kj-card .l{font-size:.72rem;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#52514e}
.kj-card .v{font-size:1.6rem;font-weight:760;line-height:1.25;margin-top:2px}
.kj-card .u{font-size:.8rem;color:#52514e;font-weight:500;margin-left:4px}
.kj-card .sub{font-size:.76rem;color:#52514e;margin-top:2px}
.kj-badge{display:flex;align-items:center;gap:12px;border-radius:14px;padding:12px 16px;margin:6px 0 14px 0;
 font-weight:700;font-size:1.02rem;border:1px solid}
.kj-badge.ok{background:#e9f6e9;color:#006300;border-color:#9fd49f}
.kj-badge.no{background:#fbeaea;color:#a82727;border-color:#e5a3a3}
.kj-badge .i{flex:none;display:flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:50%;
 font-size:1.1rem;line-height:1;background:rgba(255,255,255,.75)}
.kj-badge .d{font-weight:500;font-size:.88rem;opacity:.95}

/* ---- meter DJ ---- */
.kj-meter{background:#fff;border:1px solid #e1e0d9;border-radius:14px;padding:14px 16px 12px 16px;margin:6px 0 14px 0;
 color:#0b0b0b;box-shadow:0 1px 3px rgba(15,61,122,.06)}
.kj-meter .h{display:flex;justify-content:space-between;align-items:baseline;font-size:.85rem;color:#52514e;margin-bottom:34px}
.kj-meter .h b{color:#0b0b0b;font-size:1rem}
.kj-track{position:relative;display:flex;height:30px;border-radius:8px;overflow:visible;margin:0 6px}
.kj-track .seg{display:flex;align-items:center;justify-content:center;font-size:.78rem;font-weight:700}
.kj-track .seg:first-child{border-radius:8px 0 0 8px}
.kj-track .seg:last-child{border-radius:0 8px 8px 0}
.kj-mark{position:absolute;top:-8px;height:46px;width:4px;background:#0b0b0b;border-radius:2px;
 box-shadow:0 0 0 2px #fff;transform:translateX(-2px)}
.kj-mark .tag{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);margin-bottom:4px;
 background:#0b0b0b;color:#fff;font-size:.74rem;font-weight:700;padding:2px 8px;border-radius:6px;white-space:nowrap}
.kj-limit{position:absolute;top:-4px;height:38px;border-left:2px dashed #52514e}
.kj-scale{position:relative;height:34px;margin:4px 6px 0 6px;font-size:.72rem;color:#52514e}
.kj-scale .t{position:absolute;top:0;transform:translateX(-50%);white-space:nowrap}
.kj-scale .lim{position:absolute;top:15px;transform:translateX(-50%);white-space:nowrap;font-weight:650;color:#0b0b0b}

/* ---- faktor, catatan, panduan, keadaan kosong, legenda ---- */
.kj-fak{background:#fff;border:1px solid #e1e0d9;border-radius:14px;padding:12px 16px;margin:6px 0 14px 0;color:#0b0b0b;
 box-shadow:0 1px 3px rgba(15,61,122,.06)}
.kj-fak .r{display:grid;grid-template-columns:minmax(120px,1.3fr) 3fr 56px;align-items:center;gap:10px;padding:4px 0;font-size:.86rem}
.kj-fak .bar{position:relative;height:10px;background:#eeede8;border-radius:6px}
.kj-fak .bar i{display:block;height:100%;border-radius:6px;background:#2a78d6}
.kj-fak .bar i.min{background:#eb6834}
.kj-fak .bar .tk{position:absolute;top:-3px;height:16px;border-left:2px solid #52514e}
.kj-fak .n{color:#0b0b0b}
.kj-fak .n em{color:#52514e;font-style:normal}
.kj-fak b{text-align:right;font-variant-numeric:tabular-nums}
.kj-fak .note{font-size:.76rem;color:#52514e;margin-top:6px}
.kj-note{background:#f1f6fd;border:1px solid #cfe0f6;border-left:5px solid #2a78d6;border-radius:14px;padding:12px 16px;
 margin:6px 0 14px 0;color:#0b0b0b;font-size:.92rem}
.kj-note ul{margin:6px 0 0 0;padding-left:18px}
.kj-note li{margin:3px 0}
.kj-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin:4px 0 8px 0}
.kj-step{background:#fff;border:1px solid #e1e0d9;border-radius:14px;padding:12px 14px;color:#0b0b0b;font-size:.9rem}
.kj-step .no{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;
 background:#2a78d6;color:#fff;font-weight:700;font-size:.8rem;margin-bottom:6px}
.kj-step b{display:block;margin-bottom:2px}
.kj-empty{background:#fff;border:1.5px dashed #c3c2b7;border-radius:16px;padding:28px 20px;text-align:center;color:#0b0b0b;margin:6px 0 14px 0}
.kj-empty .ik{font-size:2rem;line-height:1}
.kj-empty b{display:block;margin-top:8px;font-size:1.02rem}
.kj-empty p{margin:4px auto 0 auto;max-width:520px;color:#52514e;font-size:.9rem}
.kj-los{display:flex;flex-direction:column;gap:6px;margin:4px 0 8px 0}
.kj-los .r{display:flex;align-items:center;gap:10px;font-size:.84rem;color:#0b0b0b}
.kj-los .c{flex:none;width:28px;height:24px;border-radius:7px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.78rem}
.kj-los .g{flex:none;min-width:118px;color:#3d3c39;font-variant-numeric:tabular-nums}
.kj-los .k{color:#52514e}
.kj-foot{margin-top:28px;padding-top:12px;border-top:1px solid #e1e0d9;font-size:.78rem;color:#52514e;text-align:center}

/* ---- cincin status ---- */
.kj-status{display:flex;align-items:center;gap:16px;margin:6px 0 14px 0}
.kj-status .kj-badge{flex:1;margin:0}
.kj-ring{flex:none;position:relative;width:104px;height:104px;border-radius:50%}
.kj-ring .in{position:absolute;inset:11px;border-radius:50%;background:#fff;display:flex;flex-direction:column;
 align-items:center;justify-content:center;color:#0b0b0b;line-height:1.1}
.kj-ring .in b{font-size:1.25rem;font-variant-numeric:tabular-nums}
.kj-ring .in span{font-size:.7rem;font-weight:700;letter-spacing:.05em;color:#52514e;text-transform:uppercase;margin-top:2px}
/* ---- kartu rekomendasi dan label prioritas ---- */
.kj-rek{background:#fff8ef;border:1px solid #f3d6b8;border-left:5px solid #eb6834;border-radius:14px;padding:12px 16px;
 margin:6px 0 14px 0;color:#0b0b0b;font-size:.92rem}
.kj-rek ul{margin:6px 0 0 0;padding-left:18px}.kj-rek li{margin:3px 0}
.kj-prio{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:4px 0 10px 0}
.kj-prio .p{border-radius:12px;padding:8px 12px;font-size:.8rem;border:1px solid}
.kj-prio .p b{display:block;font-size:1.3rem;line-height:1.2}
@media (max-width:640px){.kj-status{flex-direction:column;align-items:stretch}.kj-ring{align-self:center}}

@media (max-width:640px){
.kj-hero-in{padding:20px 18px;gap:12px}.kj-ikon{width:46px;height:46px;font-size:23px;border-radius:12px}
.kj-hero .t{font-size:1.3rem}.kj-card .v{font-size:1.4rem}
.kj-bar .it{padding-right:10px;border-right:none}.kj-pill{margin-left:0}
.kj-fak .r{grid-template-columns:1fr 56px;grid-template-areas:"n v" "b b";row-gap:4px;padding:6px 0}
.kj-fak .r .n{grid-area:n}.kj-fak .r .bar{grid-area:b}.kj-fak .r b{grid-area:v}}

/* ---- v2: font, gerak, gauge, sidebar, cetak ---- */
.stApp{font-family:'Inter',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}
:focus-visible{outline:2px solid #2a78d6;outline-offset:2px}
.stButton>button:active,.stDownloadButton>button:active{transform:scale(.98)}
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#eef4fc 0,#fff 260px)}
.kj-brand{display:flex;align-items:center;gap:12px;margin:2px 0 14px 0}
.kj-brand .lg{flex:none;width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:22px;
 background:linear-gradient(135deg,#0b2f63,#2a78d6);box-shadow:0 4px 12px rgba(15,61,122,.3)}
.kj-brand b{display:block;font-size:1.02rem;color:#0b2f63;line-height:1.2}
.kj-brand span{font-size:.74rem;color:#52514e}
.kj-hero{box-shadow:0 14px 34px rgba(15,61,122,.26)}
.kj-hero::after{content:"";position:absolute;right:-70px;top:-80px;width:280px;height:280px;border-radius:50%;
 border:42px solid rgba(255,255,255,.07);pointer-events:none}
.kj-road{overflow:hidden}
.kj-road i{background:linear-gradient(90deg,#f6c445 0 26px,transparent 26px 52px) 0 0/52px 3px repeat-x;animation:kj-jalan 1.1s linear infinite}
.kj-road::after{content:"🚗";position:absolute;top:-3px;left:-40px;font-size:15px;transform:scaleX(-1);animation:kj-mobil 11s linear infinite}
.kj-sec::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,#cfd7e3,transparent)}
.kj-card{animation:kj-naik .45s ease both}
.kj-grid .kj-card:nth-child(2){animation-delay:.06s}.kj-grid .kj-card:nth-child(3){animation-delay:.12s}
.kj-grid .kj-card:nth-child(4){animation-delay:.18s}
.kj-meter,.kj-fak,.kj-note,.kj-rek,.kj-badge,.kj-gauge{animation:kj-naik .45s ease both}
.kj-mark{animation:kj-geser .8s cubic-bezier(.2,.8,.2,1) both}
.kj-fak .bar i{animation:kj-tumbuh .8s cubic-bezier(.2,.8,.2,1) both;transform-origin:left}
.kj-bar .mini{margin-top:4px;height:4px;width:100%;min-width:64px;background:#e6e5df;border-radius:3px;overflow:hidden}
.kj-bar .mini i{display:block;height:100%;border-radius:3px}
.kj-gauge{flex:none;background:#fff;border:1px solid #e1e0d9;border-radius:14px;padding:12px 16px 10px 16px;color:#0b0b0b;
 box-shadow:0 1px 3px rgba(15,61,122,.06);display:flex;flex-direction:column;align-items:center}
.kj-gauge .gw{position:relative;width:220px;height:118px;overflow:hidden}
.kj-gauge .arc{position:absolute;left:0;top:0;width:220px;height:220px;border-radius:50%}
.kj-gauge .hole{position:absolute;left:22px;top:22px;width:176px;height:176px;border-radius:50%;background:#fff}
.kj-gauge .lim,.kj-gauge .nd{position:absolute;bottom:8px;transform-origin:50% 100%}
.kj-gauge .lim{left:109px;width:2px;height:110px;background:linear-gradient(to top,transparent 0 86px,#0b0b0b 86px)}
.kj-gauge .nd{left:108.5px;width:3px;height:84px;background:#0b0b0b;border-radius:3px 3px 0 0;animation:kj-jarum 1s cubic-bezier(.2,.8,.2,1) both}
.kj-gauge .hub{position:absolute;left:102px;top:102px;width:16px;height:16px;border-radius:50%;background:#0b0b0b;box-shadow:0 0 0 3px #fff}
.kj-gauge .gv{text-align:center;line-height:1.15;margin-top:2px}
.kj-gauge .gv b{display:block;font-size:1.5rem;font-variant-numeric:tabular-nums}
.kj-gauge .gv span{font-size:.72rem;font-weight:700;letter-spacing:.05em;color:#52514e;text-transform:uppercase}
.kj-foot .ch{display:inline-block;margin:0 3px;padding:1px 9px;border-radius:999px;background:#eaf1fb;color:#0f3d7a;font-weight:600}
@keyframes kj-naik{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes kj-jalan{to{background-position:-52px 0}}
@keyframes kj-mobil{from{left:-40px}to{left:100%}}
@keyframes kj-geser{from{left:0}}
@keyframes kj-tumbuh{from{transform:scaleX(0)}}
@keyframes kj-jarum{from{transform:rotate(-90deg)}}
@media (prefers-reduced-motion:reduce){.kj-card,.kj-meter,.kj-fak,.kj-note,.kj-rek,.kj-badge,.kj-gauge,.kj-mark,.kj-fak .bar i,
.kj-gauge .nd,.kj-road i,.kj-road::after{animation:none!important}}
@media print{section[data-testid="stSidebar"],header[data-testid="stHeader"],.stTabs [data-baseweb="tab-list"],
.stDownloadButton,.stButton,[data-testid="stFileUploader"]{display:none!important}
.kj-card,.kj-meter,.kj-fak,.kj-gauge,.kj-note,.kj-rek{break-inside:avoid;box-shadow:none}.kj-road::after{display:none}}
@media (max-width:640px){.kj-gauge{width:auto}.kj-gauge .gw{transform:scale(.9);transform-origin:top center;margin-bottom:-10px}}

/* ---- kompas arah ---- */
.kj-kompas{display:flex;align-items:center;gap:16px;background:#fff;border:1px solid #e1e0d9;border-radius:14px;padding:12px 16px;
 margin:6px 0 14px 0;color:#0b0b0b;box-shadow:0 1px 3px rgba(15,61,122,.06);animation:kj-naik .45s ease both}
.kj-kompas .cp{position:relative;flex:none;width:104px;height:104px;border-radius:50%;border:3px solid #cfd7e3;background:#f8fafd}
.kj-kompas .cp i{position:absolute;font-style:normal;font-size:.72rem;font-weight:700;color:#52514e}
.kj-kompas .cp i.n{left:50%;top:3px;transform:translateX(-50%);color:#d03b3b}
.kj-kompas .cp i.s{left:50%;bottom:3px;transform:translateX(-50%)}
.kj-kompas .cp i.t{right:6px;top:50%;transform:translateY(-50%)}
.kj-kompas .cp i.b{left:6px;top:50%;transform:translateY(-50%)}
.kj-kompas .jr{position:absolute;left:calc(50% - 6px);top:calc(50% - 36px);width:12px;height:72px;
 background:linear-gradient(to bottom,#d03b3b 0 50%,#8a8984 50% 100%);clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%);
 animation:kj-putar 1s cubic-bezier(.2,.8,.2,1) both}
.kj-kompas .hb{position:absolute;left:calc(50% - 4px);top:calc(50% - 4px);width:8px;height:8px;border-radius:50%;background:#0b0b0b}
.kj-kompas .kt{line-height:1.35;font-size:.84rem;color:#52514e}
.kj-kompas .kt b{display:block;font-size:1.15rem;color:#0b0b0b}
@keyframes kj-putar{from{transform:rotate(0deg)}}
</style>""")


# ------------------------------------------------------------
# Komponen
# ------------------------------------------------------------
def hero(judul, subjudul, chips, ikon="🛣️"):
    isi = "".join(f'<span class="kj-chip">{escape(c)}</span>' for c in chips if c)
    return _satu_baris(f"""
<div class="kj-hero"><div class="kj-hero-in"><div class="kj-ikon">{ikon}</div>
<div><div class="t">{escape(judul)}</div><div class="s">{escape(subjudul)}</div>
<div class="kj-chips">{isi}</div></div></div><div class="kj-road"><i></i></div></div>""")


def judul_seksi(teks, nomor=None):
    no = f'<span class="no">{nomor}</span>' if nomor is not None else ""
    return f'<div class="kj-sec">{no}<span>{escape(teks)}</span></div>'


def kartu(label, nilai, satuan="", aksen=BIRU, sub=""):
    u = f'<span class="u">{escape(satuan)}</span>' if satuan else ""
    s = f'<div class="sub">{escape(sub)}</div>' if sub else ""
    return (f'<div class="kj-card" style="border-left-color:{aksen}"><div class="l">{escape(label)}</div>'
            f'<div class="v">{escape(str(nilai))}{u}</div>{s}</div>')


def grid_kartu(items):
    """items: daftar (label, nilai, satuan, aksen) atau (label, nilai, satuan, aksen, sub)."""
    return f'<div class="kj-grid">{"".join(kartu(*i) for i in items)}</div>'


def kartu_hasil(h):
    """Empat kartu utama: C, Q, DJ, LOS."""
    ok = h["DJ"] <= 0.85
    aksen_status = HIJAU if ok else MERAH
    return grid_kartu([
        ("Kapasitas C", _id(h["C"]), "smp/jam", BIRU),
        ("Arus Q", _id(h["Q"]), "smp/jam", ORANYE),
        ("Derajat kejenuhan DJ", _id(h["DJ"], 3), "", aksen_status),
        ("Tingkat pelayanan", h["LOS"], "", aksen_status),
    ])


def ringkasan_bar(nama, tipe, h):
    """Bilah ringkas ruas aktif; dipasang di atas tab agar terlihat di semua tab."""
    ok = h["DJ"] <= 0.85
    pil = ('<span class="kj-pill ok">✔ Memenuhi</span>' if ok
           else '<span class="kj-pill no">✖ Tidak memenuhi</span>')

    def it(lb, nilai, u=""):
        satuan = f'<span class="u">{u}</span>' if u else ""
        return f'<div class="it"><span class="lb">{lb}</span><b>{nilai}{satuan}</b></div>'

    def dj_item(dj):
        warna = HIJAU if dj <= 0.85 else MERAH
        lebar = min(max(dj, 0.0), 1.2) / 1.2 * 100
        return (f'<div class="it"><span class="lb">DJ</span><b>{_id(dj, 3)}</b>'
                f'<div class="mini"><i style="width:{lebar:.1f}%;background:{warna}"></i></div></div>')

    return _satu_baris(
        '<div class="kj-bar">'
        + it("Ruas aktif", escape(nama)) + it("Tipe", escape(tipe))
        + it("Kapasitas C", _id(h["C"]), "smp/jam") + it("Arus Q", _id(h["Q"]), "smp/jam")
        + dj_item(h["DJ"]) + it("LOS", h["LOS"]) + pil + "</div>")


def lencana_status(dj, batas=0.85):
    if dj <= batas:
        return _satu_baris(f"""
<div class="kj-badge ok"><span class="i">✔</span><span>MEMENUHI<br><span class="d">DJ {_id(dj, 3)} ≤ {_id(batas, 2)}: arus
masih di bawah batas kapasitas yang disyaratkan</span></span></div>""")
    return _satu_baris(f"""
<div class="kj-badge no"><span class="i">✖</span><span>TIDAK MEMENUHI<br><span class="d">DJ {_id(dj, 3)} &gt; {_id(batas, 2)}:
arus melewati batas kapasitas yang disyaratkan</span></span></div>""")


def cincin(dj, los, batas=0.85):
    """Cincin pemakaian kapasitas: terisi sebesar DJ (penuh pada DJ = 1,00); hijau bila memenuhi, merah bila tidak."""
    warna = HIJAU if dj <= batas else MERAH
    isi = min(max(dj, 0.0), 1.0) * 100
    return _satu_baris(f"""
<div class="kj-ring" style="background:conic-gradient({warna} 0 {isi:.1f}%,#e6e5df {isi:.1f}% 100%)">
<div class="in"><b>{_id(dj, 2)}</b><span>DJ · LOS {escape(str(los))}</span></div></div>""")


def gauge_dj(dj, los, batas=0.85):
    """Speedometer setengah lingkaran 0 - 1,20 berwarna menurut LOS, dengan jarum DJ dan garis batas."""
    stop, sebelum = [], 0.0
    for _, atas, bg, _, _ in SEGMEN_LOS:
        stop.append(f"{bg} {sebelum / DJ_MAKS_METER * 180:.2f}deg {atas / DJ_MAKS_METER * 180:.2f}deg")
        sebelum = atas
    sudut = lambda v: min(max(v, 0.0), DJ_MAKS_METER) / DJ_MAKS_METER * 180 - 90
    return _satu_baris(f"""
<div class="kj-gauge"><div class="gw"><div class="arc" style="background:conic-gradient(from -90deg,{','.join(stop)},transparent 180deg)"></div>
<div class="hole"></div><div class="lim" style="transform:rotate({sudut(batas):.2f}deg)"></div>
<div class="nd" style="transform:rotate({sudut(dj):.2f}deg)"></div><div class="hub"></div></div>
<div class="gv"><b>{_id(dj, 3)}</b><span>DJ · LOS {escape(str(los))}</span></div></div>""")


def panel_status(dj, los, batas=0.85):
    """Gauge DJ di kiri dan lencana status di kanan, dalam satu baris."""
    return f'<div class="kj-status">{gauge_dj(dj, los, batas)}{lencana_status(dj, batas)}</div>'


def brand(judul, sub):
    """Kepala sidebar: logo kecil, judul, dan subjudul."""
    return (f'<div class="kj-brand"><div class="lg">🛣️</div><div><b>{escape(judul)}</b>'
            f'<span>{escape(sub)}</span></div></div>')


def kompas(derajat_ab, nama_ab, derajat_ba, nama_ba):
    """Kompas CSS: jarum menunjuk arah lurus A -> B; teks memuat arah A -> B dan B -> A."""
    return _satu_baris(f"""
<div class="kj-kompas"><div class="cp"><i class="n">U</i><i class="t">T</i><i class="s">S</i><i class="b">B</i>
<div class="jr" style="transform:rotate({derajat_ab % 360:.1f}deg)"></div><div class="hb"></div></div>
<div class="kt"><b>{escape(str(nama_ab))}</b>A → B · {_id(derajat_ab)}°<br>B → A · {_id(derajat_ba)}° {escape(str(nama_ba))}</div></div>""")


def rekomendasi(daftar_kalimat, judul="🧭 Rekomendasi"):
    butir = "".join(f"<li>{escape(k)}</li>" for k in daftar_kalimat)
    return f'<div class="kj-rek"><b>{escape(judul)}</b><ul>{butir}</ul></div>'


def ringkasan_prioritas(jumlah):
    """jumlah: dict kategori -> banyak ruas. Empat kotak berwarna menurut tingkat kemendesakan."""
    gaya = {"Mendesak": ("#fbeaea", "#a82727", "#e5a3a3"), "Perlu perbaikan": ("#fdf0e6", "#9a4a12", "#f0c8a4"),
            "Pantau": ("#fff8e1", "#7a5b00", "#ecd58a"), "Aman": ("#e9f6e9", "#006300", "#9fd49f")}
    isi = "".join(f'<div class="p" style="background:{bg};color:{fg};border-color:{bd}"><b>{jumlah.get(k, 0)}</b>{k}</div>'
                  for k, (bg, fg, bd) in gaya.items())
    return f'<div class="kj-prio">{isi}</div>'


def meter_dj(dj, batas=0.85):
    """Meter horizontal 0 - 1,20 dengan segmen LOS A-F, penanda DJ, dan garis batas."""
    lebar_prev, segmen = 0.0, []
    for huruf, atas, bg, fg, _ in SEGMEN_LOS:
        persen = (atas - lebar_prev) / DJ_MAKS_METER * 100
        segmen.append(f'<div class="seg" style="width:{persen:.3f}%;background:{bg};color:{fg}">{huruf}</div>')
        lebar_prev = atas
    pos = min(max(dj, 0.0), DJ_MAKS_METER) / DJ_MAKS_METER * 100
    pos_batas = batas / DJ_MAKS_METER * 100
    tanda = "".join(
        f'<span class="t" style="left:{v / DJ_MAKS_METER * 100:.2f}%">{_id(v, 2)}</span>'
        for v in (0.0, 0.2, 0.44, 0.74, 1.0, 1.2))
    return _satu_baris(f"""
<div class="kj-meter"><div class="h"><span>Posisi DJ pada skala tingkat pelayanan (LOS)</span>
<b>DJ = {_id(dj, 3)}</b></div>
<div class="kj-track">{''.join(segmen)}
<div class="kj-limit" style="left:{pos_batas:.2f}%"></div>
<div class="kj-mark" style="left:{pos:.2f}%"><span class="tag">DJ {_id(dj, 3)}</span></div></div>
<div class="kj-scale">{tanda}<span class="lim" style="left:{pos_batas:.2f}%">▲ batas {_id(batas, 2)}</span></div></div>""")


def batang_faktor(h):
    """Batang kecil tiap faktor penyesuaian; faktor terendah yang bisa diperbaiki disorot oranye."""
    baris = [("FC_LJ", "Lebar jalur", h["FC_LJ"], True), ("FC_PA", "Pemisahan arah", h["FC_PA"], False),
             ("FC_HS", "Hambatan samping", h["FC_HS"], True), ("FC_UK", "Ukuran kota", h["FC_UK"], False)]
    bisa = {k: v for k, _, v, b in baris if b}
    terendah = min(bisa, key=bisa.get) if min(bisa.values()) < 0.98 else None
    skala = max(1.1, max(v for _, _, v, _ in baris) * 1.02)
    isi = []
    for kode, nama, v, b in baris:
        kelas = "min" if kode == terendah else ""
        isi.append(
            f'<div class="r"><span class="n">{kode} <em>· {nama}</em></span>'
            f'<div class="bar"><i class="{kelas}" style="width:{v / skala * 100:.2f}%"></i>'
            f'<span class="tk" style="left:{1.0 / skala * 100:.2f}%"></span></div><b>{_id(v, 3)}</b></div>')
    catatan = ('<div class="note">Garis tegak menandai faktor = 1,000 (tanpa pengurangan kapasitas). '
               'Oranye = faktor terendah yang masih bisa diperbaiki.</div>')
    return f'<div class="kj-fak">{"".join(isi)}{catatan}</div>'


def catatan(daftar_kalimat, judul="💡 Interpretasi hasil"):
    butir = "".join(f"<li>{escape(k)}</li>" for k in daftar_kalimat)
    return f'<div class="kj-note"><b>{escape(judul)}</b><ul>{butir}</ul></div>'


def panduan(langkah):
    """langkah: daftar (judul, keterangan). Kartu bernomor."""
    isi = "".join(f'<div class="kj-step"><span class="no">{i}</span><b>{escape(j)}</b>{escape(k)}</div>'
                  for i, (j, k) in enumerate(langkah, 1))
    return f'<div class="kj-steps">{isi}</div>'


def kosong(ikon, judul, teks):
    """Keadaan kosong: kotak putus-putus dengan ikon dan petunjuk."""
    return (f'<div class="kj-empty"><div class="ik">{ikon}</div><b>{escape(judul)}</b>'
            f'<p>{escape(teks)}</p></div>')


def legenda_los(deskripsi=None):
    """Daftar LOS A-F dengan chip berwarna sama seperti meter. deskripsi: dict huruf -> keterangan."""
    baris = []
    for huruf, _, bg, fg, rentang in SEGMEN_LOS:
        ket = f'<span class="k">{escape(deskripsi[huruf])}</span>' if deskripsi and huruf in deskripsi else ""
        baris.append(f'<div class="r"><span class="c" style="background:{bg};color:{fg}">{huruf}</span>'
                     f'<span class="g">DJ {rentang}</span>{ket}</div>')
    return f'<div class="kj-los">{"".join(baris)}</div>'


def footer(teks, chips=()):
    ch = "".join(f'<span class="ch">{escape(c)}</span>' for c in chips)
    return f'<div class="kj-foot">{ch}<div style="margin-top:6px">{escape(teks)}</div></div>'
