"""Kalkulator Kapasitas Jalan Perkotaan (PKJI) - aplikasi web Streamlit.

Jalankan di komputer sendiri:  streamlit run app.py

Berkas pendukung:
  kapasitas.py  data tabel dan rumus      analisis.py  skenario, proyeksi, jam puncak, daftar ruas
  tampilan.py   grafik dan laporan PDF    ui.py        gaya dan kartu HTML
  lanjutan.py   cadangan kapasitas, sensitivitas, peta panas, rekomendasi
  rute.py       rute GPX/CSV, arah, elevasi, kelandaian, DJ per segmen
"""
import io
import json

import pandas as pd
import streamlit as st

import ui
from berkas import baca_tabel, samakan_kolom
from analisis import (
    BATAS_DJ,
    BATAS_INPUT,
    CONTOH_KASUS,
    DEFAULT_INPUT,
    DESKRIPSI_LOS,
    KOLOM_SURVEI,
    KUNCI_PARAM,
    baris_daftar,
    contoh_survei,
    daftar_dari_csv,
    daftar_ke_csv,
    input_dari_param,
    interpretasi,
    jam_puncak,
    langkah_perhitungan,
    lebar_minimum,
    param_dari_batch,
    proyeksi,
    rentang_lebar,
    sesuaikan_param,
    simpan_ke_daftar,
    skenario_perbaikan,
    ubah_skenario,
)
from kapasitas import (
    KELAS_HS,
    KOLOM_BATCH,
    TIPE_JALAN,
    UKURAN_KOTA_OPSI,
    hitung_batch,
    hitung_kapasitas,
    kelas_hambatan_samping,
)
from faktor_lain import (
    FAKTOR_MAKS,
    FAKTOR_MIN,
    KATEGORI,
    TURUN_PER_100M_BAWAAN,
    dampak_per_faktor,
    faktor_baris,
    faktor_gabungan,
    matriks_cuaca_permukaan,
    rekomendasi_faktor,
    terapkan,
    toleransi,
)
from lanjutan import PRIORITAS, cadangan, kategori_prioritas, peta_panas, rekomendasi, sensitivitas
from rute import EMP_TAMBAH_BAWAAN, analisis_rute, bandingkan_arah, baca_rute, contoh_rute, ringkas_rute, segmentasi, siapkan_rute
from tampilan import (
    buat_grafik,
    fmt_id,
    format_df,
    format_rincian,
    grafik_jam_puncak,
    grafik_dampak_faktor,
    grafik_matriks_kondisi,
    grafik_perbandingan,
    grafik_peta_panas,
    grafik_peta_rute,
    grafik_profil_rute,
    grafik_proyeksi,
    grafik_sensitivitas,
    grafik_skenario,
    laporan_pdf,
    styler_status,
)

# ---- Identitas bawaan (bisa juga diubah dari kolom di sidebar) ----
IDENTITAS_BAWAAN = "Nama Anda | NIM | Program Studi Teknik Sipil"

st.set_page_config(page_title="Kalkulator Kapasitas Jalan", page_icon="🛣️", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(ui.css(), unsafe_allow_html=True)

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# ------------------------------------------------------------
# Nilai awal widget (harus ada sebelum widget dibuat)
# ------------------------------------------------------------
for _k, _v in DEFAULT_INPUT.items():
    st.session_state.setdefault(_k, _v)
st.session_state.setdefault("fb", 250.0)
st.session_state.setdefault("daftar", [])
st.session_state.setdefault("identitas", IDENTITAS_BAWAAN)
st.session_state.setdefault("skenario_ubah", None)


# ------------------------------------------------------------
# Callback tombol (dijalankan sebelum halaman digambar ulang)
# ------------------------------------------------------------
def terapkan_input(nilai):
    for k, v in nilai.items():
        st.session_state[k] = v


def muat_contoh(nama):
    c = CONTOH_KASUS[nama]
    terapkan_input(input_dari_param(c["nama"], c["param"]))
    st.toast(f"Contoh dimuat: {nama}")


def atur_ulang():
    terapkan_input(DEFAULT_INPUT)
    st.toast("Input dikembalikan ke nilai awal")


def muat_kasus():
    """Muat kasus dari file JSON hasil 'Simpan kasus'. Input divalidasi sebelum dipakai."""
    berkas = st.session_state.get("unggah_kasus")
    if berkas is None:
        return
    try:
        if berkas.size > 1_000_000:
            raise ValueError("file terlalu besar untuk file kasus")
        data = json.load(berkas)
        param = data["param"]
        kurang = [k for k in KUNCI_PARAM if k not in param]
        if kurang:
            raise ValueError("kolom param hilang: " + ", ".join(kurang))
        param, catatan = sesuaikan_param({k: param[k] for k in KUNCI_PARAM})
        hitung_kapasitas(**param)
        terapkan_input(input_dari_param(str(data.get("nama", "Kasus dimuat")), param))
        st.toast("Kasus dimuat dari file" + (" (" + " ".join(catatan) + ")" if catatan else ""))
    except Exception as e:
        st.toast(f"File kasus tidak valid: {e}")


def pakai_kelas_hs():
    st.session_state["in_kelas"] = kelas_hambatan_samping(st.session_state["fb"])


def simpan_ruas():
    r = st.session_state.get("hasil")
    if r:
        st.session_state["daftar"] = simpan_ke_daftar(st.session_state["daftar"],
                                                      baris_daftar(r["nama"], r["param"]))
        st.toast(f"'{r['nama']}' disimpan ke daftar perbandingan")


def muat_ruas():
    nama = st.session_state.get("pil_ruas")
    for r in st.session_state["daftar"]:
        if r["Ruas"] == nama:
            terapkan_input(input_dari_param(nama, json.loads(r["param"])))
            st.toast(f"'{nama}' dimuat ke Kalkulator")
            return


def hapus_ruas():
    nama = st.session_state.get("pil_ruas")
    st.session_state["daftar"] = [r for r in st.session_state["daftar"] if r["Ruas"] != nama]
    st.session_state.pop("pil_ruas", None)


def kosongkan_daftar():
    st.session_state["daftar"] = []
    st.session_state.pop("pil_ruas", None)


def gabung_impor(baris):
    daftar = st.session_state["daftar"]
    for r in baris:
        daftar = simpan_ke_daftar(daftar, r)
    st.session_state["daftar"] = daftar
    st.toast(f"{len(baris)} ruas digabungkan ke daftar")


def kirim_survei(kr, kb, sm):
    terapkan_input({"in_kr": float(kr), "in_kb": float(kb), "in_sm": float(sm)})
    st.toast("Volume jam puncak dikirim ke Kalkulator")


def tambah_batch(data):
    n, gagal = 0, 0
    daftar = st.session_state["daftar"]
    for _, r in samakan_kolom(data, KOLOM_BATCH).iterrows():
        try:
            daftar = simpan_ke_daftar(daftar, baris_daftar(r["nama_ruas"], param_dari_batch(r)))
            n += 1
        except Exception:
            gagal += 1
    st.session_state["daftar"] = daftar
    st.toast(f"{n} ruas ditambahkan ke daftar perbandingan" + (f"; {gagal} baris dilewati karena tidak valid" if gagal else ""))


# ------------------------------------------------------------
# Fungsi bantu dan cache (hasil yang sama tidak dihitung ulang)
# ------------------------------------------------------------
def pj(obj):
    return json.dumps(obj, sort_keys=True)


@st.cache_data(show_spinner=False)
def c_pdf(identitas, nama, param_json):
    param = json.loads(param_json)
    return laporan_pdf(identitas, param, hitung_kapasitas(**param), nama)


@st.cache_data(show_spinner=False)
def c_skenario(param_json, kustom_json):
    return skenario_perbaikan(json.loads(param_json), json.loads(kustom_json) if kustom_json else None)


@st.cache_data(show_spinner=False)
def c_lebar_min(param_json):
    return lebar_minimum(json.loads(param_json))


@st.cache_data(show_spinner=False)
def c_proyeksi(param_json, tumbuh_json, tahun):
    return proyeksi(json.loads(param_json), json.loads(tumbuh_json), tahun)


@st.cache_data(show_spinner=False)
def c_sens(param_json, persen):
    return sensitivitas(json.loads(param_json), persen)


@st.cache_data(show_spinner=False)
def c_peta(param_json):
    return peta_panas(json.loads(param_json))


def tampilkan_grafik(fig):
    st.pyplot(fig)  # Figure bukan dari pyplot: tidak ada status global yang perlu ditutup


def excel_bytes(**lembar):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for nama, df in lembar.items():
            df.to_excel(xw, sheet_name=nama[:31], index=False)
    return buf.getvalue()


def baca_berkas(berkas):
    """CSV (koma atau titik koma, desimal titik atau koma) maupun Excel. Galat berupa ValueError."""
    return baca_tabel(berkas.name, berkas.getvalue())


# download_button dengan data berupa fungsi (dibuat hanya saat diklik) tersedia di Streamlit yang lebih baru
DOWNLOAD_MALAS = "callable" in (st.download_button.__doc__ or "")


def siapkan_pdf(kunci):
    st.session_state["pdf_kunci"] = kunci


def tombol_pdf(identitas, nama, param):
    """Laporan PDF dibuat hanya saat dibutuhkan, bukan setiap kali angka di kolom isian berubah."""
    pjson = pj(param)
    buat = lambda: c_pdf(identitas, nama, pjson)
    if DOWNLOAD_MALAS:
        st.download_button("⬇ Laporan (PDF)", data=buat, file_name="laporan_kapasitas_jalan.pdf",
                           mime="application/pdf", key="dl_pdf")
        return
    kunci = pj([identitas, nama, param])
    if st.session_state.get("pdf_kunci") == kunci:
        st.download_button("⬇ Laporan (PDF)", data=buat(), file_name="laporan_kapasitas_jalan.pdf",
                           mime="application/pdf", key="dl_pdf")
    else:
        st.button("📄 Siapkan laporan PDF", on_click=siapkan_pdf, args=(kunci,), key="btn_pdf")


def seksi(teks, nomor=None):
    st.markdown(ui.judul_seksi(teks, nomor), unsafe_allow_html=True)


def kartu(*items):
    """Deretan kartu angka seragam: kartu(("Label", "nilai", "satuan", warna[, "keterangan"]), ...)."""
    st.markdown(ui.grid_kartu(list(items)), unsafe_allow_html=True)


def belum_hitung():
    st.markdown(ui.kosong("🧮", "Belum ada hasil",
                          "Isi data di tab Kalkulator terlebih dahulu. Hasilnya dipakai oleh tab ini."),
                unsafe_allow_html=True)


# ------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------
with st.sidebar:
    st.markdown(ui.brand("Kapasitas Jalan", "Acuan PKJI · jalan perkotaan"), unsafe_allow_html=True)
    st.text_input("Identitas untuk laporan", key="identitas",
                  help="Nama, NIM, dan program studi. Tampil di header dan laporan PDF.")
    seksi("Contoh kasus")
    st.caption("Muat data contoh dengan satu klik.")
    for _nama in CONTOH_KASUS:
        st.button(_nama, on_click=muat_contoh, args=(_nama,), key=f"contoh_{_nama}")
    st.button("↺ Atur ulang input", on_click=atur_ulang, key="btn_reset")
    seksi("Muat kasus")
    st.file_uploader("File kasus (JSON)", type=["json"], key="unggah_kasus", on_change=muat_kasus,
                     help="File hasil tombol 'Simpan kasus' di tab Kalkulator. Berguna untuk melanjutkan pekerjaan nanti.")
    seksi("Tingkat pelayanan (LOS)")
    st.markdown(ui.legenda_los(), unsafe_allow_html=True)
    st.caption("Batas kinerja yang disyaratkan: DJ ≤ 0,85.")

IDENTITAS = st.session_state["identitas"].strip() or IDENTITAS_BAWAAN

# ------------------------------------------------------------
# Header dan tab
# ------------------------------------------------------------
st.markdown(ui.hero("Kalkulator Kapasitas Jalan Perkotaan",
                    "Hitung kapasitas, derajat kejenuhan, dan tingkat pelayanan, lalu uji skenario "
                    "perbaikan dan proyeksi lalu lintas.",
                    ["Acuan PKJI", "Mata Kuliah Aplikasi Komputer", IDENTITAS]), unsafe_allow_html=True)
ringkas = st.empty()  # bilah ringkasan ruas aktif, diisi setelah perhitungan di tab Kalkulator

(tab_hitung, tab_skenario, tab_proyeksi, tab_lanjut, tab_faktor, tab_rute, tab_banding,
 tab_survei, tab_batch, tab_teori) = st.tabs([
    "🧮 Kalkulator", "🛠️ Skenario perbaikan", "📈 Proyeksi", "🔬 Analisis lanjutan", "🌦️ Faktor lingkungan", "🧭 Rute & elevasi",
    "🗂️ Perbandingan ruas",
    "⏱️ Jam puncak", "📑 Banyak ruas", "📘 Teori",
])

# ============================================================
# TAB 1 - Kalkulator (hasil langsung, tanpa tombol hitung)
# ============================================================
with tab_hitung:
    with st.expander("Panduan singkat", expanded=True):
        st.markdown(ui.panduan([
            ("Isi data", "Isi kolom kiri, atau klik salah satu contoh kasus di sidebar."),
            ("Lihat hasil", "Kartu, meter DJ, dan interpretasi di kanan berubah langsung saat Anda mengetik."),
            ("Uji solusi dan laporkan", "Coba tab Skenario dan Proyeksi, lalu unduh laporan PDF atau simpan ruas untuk dibandingkan."),
        ]), unsafe_allow_html=True)

    kiri, kanan = st.columns([4, 6], gap="large")

    with kiri:
        with st.container(border=True):
            seksi("Data geometrik", 1)
            st.text_input("Nama ruas / lokasi", key="in_nama")
            tipe = st.selectbox("Tipe jalan", list(TIPE_JALAN.keys()), key="in_tipe",
                                format_func=lambda k: f"{k} · {TIPE_JALAN[k]['nama']}")
            lebar = st.number_input("Lebar jalur efektif total (m)", min_value=BATAS_INPUT["lebar_total"][0],
                                    max_value=BATAS_INPUT["lebar_total"][1],
                                    step=0.25, format="%.2f", key="in_lebar")
            _awal, _akhir = rentang_lebar(tipe)
            st.caption(f"Rentang tabel PKJI untuk {tipe}: {fmt_id(_awal, 1)} - {fmt_id(_akhir, 1)} m "
                       "(lebar total). Di luar rentang, nilai dibatasi pada ujung tabel.")
            split = st.number_input("Arus pada arah terbesar (%)", min_value=BATAS_INPUT["split"][0],
                                    max_value=BATAS_INPUT["split"][1],
                                    step=5.0, format="%.0f", key="in_split")

        with st.container(border=True):
            seksi("Tepi jalan dan lingkungan", 2)
            jenis = st.radio("Tepi jalan", ["bahu", "kereb"], horizontal=True, key="in_jenis",
                             format_func=lambda k: "Jalan berbahu" if k == "bahu" else "Jalan berkereb")
            lebar_hs = st.number_input("Lebar bahu / jarak kereb ke penghalang (m)", min_value=BATAS_INPUT["lebar_hs"][0],
                                       max_value=BATAS_INPUT["lebar_hs"][1], step=0.25, format="%.2f", key="in_lebar_hs")
            kelas = st.selectbox("Kelas hambatan samping", KELAS_HS, key="in_kelas")
            with st.expander("Bantu tentukan kelas hambatan samping"):
                st.number_input("Frekuensi berbobot kejadian per 200 m per jam", min_value=0.0,
                                step=10.0, format="%.0f", key="fb")
                st.caption(f"Kelas hasil survei: **{kelas_hambatan_samping(st.session_state['fb'])}**")
                st.button("Pakai kelas ini", on_click=pakai_kelas_hs, key="btn_pakai_hs")
            kota = st.selectbox("Ukuran kota", list(UKURAN_KOTA_OPSI.keys()), key="in_kota")

        with st.container(border=True):
            seksi("Volume lalu lintas (dua arah, jam puncak)", 3)
            kr = st.number_input("Kendaraan ringan, KR (kend/jam)", min_value=0.0, step=10.0,
                                 format="%.0f", key="in_kr")
            kb = st.number_input("Kendaraan berat, KB (kend/jam)", min_value=0.0, step=10.0,
                                 format="%.0f", key="in_kb")
            sm = st.number_input("Sepeda motor, SM (kend/jam)", min_value=0.0, step=10.0,
                                 format="%.0f", key="in_sm")
            st.caption("Tidak punya volume jam puncak? Hitung dari data survei di tab **Jam puncak**.")

    nama = (st.session_state["in_nama"] or "").strip() or "Ruas tanpa nama"
    param = dict(tipe=tipe, lebar_total=float(lebar), split=float(split), jenis_hs=jenis, kelas_hs=kelas,
                 lebar_hs=float(lebar_hs), ukuran_kota_juta=UKURAN_KOTA_OPSI[kota],
                 kr=float(kr), kb=float(kb), sm=float(sm))

    with kanan:
        try:
            h = hitung_kapasitas(**param)
        except ValueError as e:
            st.session_state.pop("hasil", None)
            ringkas.empty()
            st.error(f"Input tidak valid: {e}")
        else:
            st.session_state["hasil"] = {"param": param, "hasil": h, "nama": nama}
            ringkas.markdown(ui.ringkasan_bar(nama, tipe, h), unsafe_allow_html=True)

            seksi(f"Hasil · {nama}")
            st.markdown(ui.kartu_hasil(h), unsafe_allow_html=True)
            st.markdown(ui.panel_status(h["DJ"], h["LOS"]), unsafe_allow_html=True)
            st.markdown(ui.meter_dj(h["DJ"]), unsafe_allow_html=True)
            cad = cadangan(param, h)
            if cad["persen"] is not None:
                lebih = cad["selisih"] < 0
                tanda = "−" if cad["persen"] < 0 else "+"
                kartu(("Arus maksimum (DJ = 0,85)", fmt_id(cad["q_maks"]), "smp/jam", ui.BIRU),
                      ("Kelebihan arus" if lebih else "Cadangan kapasitas", fmt_id(abs(cad["selisih"])), "smp/jam",
                       ui.MERAH if lebih else ui.HIJAU, f"{tanda}{fmt_id(abs(cad['persen']), 1)}% dari arus saat ini"))
            for p in h["peringatan"]:
                st.warning(p)
            st.markdown(ui.catatan(interpretasi(param, h)), unsafe_allow_html=True)

            seksi("Faktor penyesuaian kapasitas")
            st.markdown(ui.batang_faktor(h), unsafe_allow_html=True)

            with st.expander("Rincian dan langkah perhitungan"):
                st.dataframe(format_rincian(h["rincian"]), hide_index=True)
                for judul, rumus in langkah_perhitungan(param, h):
                    st.markdown(f"**{judul}**")
                    st.latex(rumus)

            with st.container(border=True):
                tampilkan_grafik(buat_grafik(h, param))

            a, b, k, c = st.columns(4)
            with a:
                tombol_pdf(IDENTITAS, nama, param)
            with b:
                _in = pd.DataFrame([(k, str(v)) for k, v in param.items()], columns=["Input", "Nilai"])
                st.download_button("⬇ Hasil (Excel)",
                                   data=excel_bytes(Input=_in, Hasil=h["rincian"].astype({"Nilai": object})),
                                   file_name="hasil_kapasitas_jalan.xlsx", mime=MIME_XLSX, key="dl_hasil_xlsx")
            with k:
                st.download_button("⬇ Simpan kasus (JSON)",
                                   data=json.dumps({"nama": nama, "param": param}, ensure_ascii=False, indent=2).encode("utf-8"),
                                   file_name="kasus_kapasitas_jalan.json", mime="application/json", key="dl_kasus",
                                   help="Simpan semua input ruas ini. Muat lagi lewat sidebar kapan saja.")
            with c:
                st.button("＋ Simpan ke perbandingan", on_click=simpan_ruas, key="btn_simpan")

# ============================================================
# TAB 2 - Skenario perbaikan
# ============================================================
with tab_skenario:
    st.session_state["skenario_ubah"] = None
    if "hasil" not in st.session_state:
        belum_hitung()
    else:
        param = st.session_state["hasil"]["param"]
        h = st.session_state["hasil"]["hasil"]
        nama = st.session_state["hasil"]["nama"]
        seksi(f"Skenario perbaikan · {nama}")
        st.write("Seberapa besar kinerja jalan membaik bila geometrik diperlebar, hambatan samping "
                 "dikurangi, atau arus diturunkan? Tabel di bawah memuat skenario siap pakai dan skenario buatan Anda.")

        with st.container(border=True):
            seksi("Buat skenario sendiri")
            s1, s2, s3, s4 = st.columns(4)
            with s1:
                d_lebar = st.slider("Tambah lebar jalur (m)", 0.0, 6.0, 0.0, 0.25, key="sk_lebar")
            with s2:
                d_bahu = st.slider("Tambah bahu / jarak kereb (m)", 0.0, 2.0, 0.0, 0.25, key="sk_bahu")
            with s3:
                kelas_sk = st.selectbox("Kelas hambatan samping", ["Tidak diubah"] + KELAS_HS, key="sk_kelas")
            with s4:
                d_vol = st.slider("Perubahan arus (%)", -50, 50, 0, 5, key="sk_vol",
                                  help="Negatif = arus turun (mis. manajemen lalu lintas, jalan alternatif).")
            aktif = d_lebar > 0 or d_bahu > 0 or kelas_sk != "Tidak diubah" or d_vol != 0
            kustom = ubah_skenario(param, d_lebar, d_bahu, None if kelas_sk == "Tidak diubah" else kelas_sk,
                                   d_vol) if aktif else None
            st.session_state["skenario_ubah"] = kustom
            if not aktif:
                st.caption("Geser salah satu pengaturan di atas untuk menambahkan baris 'Skenario Anda'. "
                           "Skenario ini juga dipakai di tab Proyeksi.")

        df_s = c_skenario(pj(param), pj(kustom) if kustom else "")
        tabel_s = format_df(df_s, {"Lebar (m)": 2, "C (smp/jam)": 0, "Q (smp/jam)": 0, "DJ": 3})
        if (tabel_s["Catatan"] == "").all():
            tabel_s = tabel_s.drop(columns=["Catatan"])
        st.dataframe(styler_status(tabel_s), hide_index=True)
        with st.container(border=True):
            tampilkan_grafik(grafik_skenario(df_s))

        memenuhi = df_s[(df_s["Skenario"] != "Kondisi eksisting") & (df_s["DJ"] <= BATAS_DJ)]
        if h["DJ"] <= BATAS_DJ:
            st.success("Kondisi eksisting sudah memenuhi (DJ ≤ 0,85). Skenario di atas menunjukkan "
                       "seberapa besar cadangan kapasitas yang bisa diperoleh.")
        elif len(memenuhi):
            st.success(f"Skenario pertama yang membuat DJ ≤ 0,85: **{memenuhi.iloc[0]['Skenario']}** "
                       f"(DJ = {fmt_id(memenuhi.iloc[0]['DJ'], 3)}).")
        else:
            st.warning("Tidak ada skenario di atas yang membuat DJ ≤ 0,85. Pertimbangkan menambah lajur "
                       "atau mengurangi arus lewat manajemen lalu lintas.")

        seksi("Lebar jalur minimum")
        awal, akhir = rentang_lebar(param["tipe"])
        w = c_lebar_min(pj(param))
        if w is None:
            st.warning(f"Pada rentang lebar tabel PKJI ({fmt_id(awal, 2)} - {fmt_id(akhir, 2)} m), "
                       "DJ ≤ 0,85 tidak tercapai. Pertimbangkan menambah lajur.")
        else:
            kartu(("Lebar total minimum", fmt_id(w, 2), "m", ui.BIRU, "agar DJ ≤ 0,85"),
                  ("Lebar eksisting", fmt_id(param["lebar_total"], 2), "m", ui.ORANYE),
                  ("Tambahan lebar", fmt_id(max(w - param["lebar_total"], 0), 2), "m", "#52514e"))
            if w <= awal + 1e-9:
                st.caption("Nilai ini berada di batas bawah rentang tabel, jadi jalan sudah memenuhi "
                           "pada lebar terkecil yang tercakup tabel.")
        st.download_button("⬇ Tabel skenario (Excel)", data=excel_bytes(Skenario=df_s),
                           file_name="skenario_perbaikan.xlsx", mime=MIME_XLSX, key="dl_skenario")

# ============================================================
# TAB 3 - Proyeksi lalu lintas
# ============================================================
with tab_proyeksi:
    if "hasil" not in st.session_state:
        belum_hitung()
    else:
        param = st.session_state["hasil"]["param"]
        seksi(f"Proyeksi lalu lintas · {st.session_state['hasil']['nama']}")
        st.write("Volume tumbuh geometrik: Qn = Q0 × (1 + i)ⁿ. Kapasitas dianggap tetap, sehingga terlihat "
                 "kapan jalan mulai jenuh.")
        with st.container(border=True):
            c1, c2 = st.columns(2)
            with c1:
                tumbuh = st.slider("Pertumbuhan lalu lintas per tahun (%)", 0.0, 15.0, 5.0, 0.5, key="pj_tumbuh")
            with c2:
                umur = st.slider("Umur rencana (tahun)", 5, 40, 20, key="pj_umur")
            beda = st.checkbox("Laju pertumbuhan berbeda tiap jenis kendaraan", key="pj_beda")
            laju = tumbuh
            if beda:
                d1, d2, d3 = st.columns(3)
                with d1:
                    g_kr = st.slider("KR (%/tahun)", 0.0, 15.0, 4.0, 0.5, key="pj_kr")
                with d2:
                    g_kb = st.slider("KB (%/tahun)", 0.0, 15.0, 3.0, 0.5, key="pj_kb")
                with d3:
                    g_sm = st.slider("SM (%/tahun)", 0.0, 15.0, 8.0, 0.5, key="pj_sm")
                laju = {"kr": g_kr, "kb": g_kb, "sm": g_sm}

        df_p, tahun_jenuh = c_proyeksi(pj(param), pj(laju), umur)
        kustom = st.session_state.get("skenario_ubah")
        df2 = th2 = None
        if kustom:
            df2, th2 = c_proyeksi(pj({**param, **kustom}), pj(laju), umur)

        if (df_p["DJ"].diff().dropna() < -1e-9).any():
            st.caption("Catatan: DJ bisa turun sesaat ketika arus melewati ambang emp pada tabel PKJI "
                       "(emp KB dan SM lebih kecil di arus tinggi). Ini sifat tabel, bukan galat hitung.")
        akhir = df_p.iloc[-1]
        kartu(("DJ saat ini", fmt_id(df_p.iloc[0]["DJ"], 3), "", ui.BIRU),
              (f"DJ tahun ke-{umur}", fmt_id(akhir["DJ"], 3), "", ui.ORANYE),
              ("Mulai jenuh", "Belum jenuh" if tahun_jenuh is None else f"Tahun {tahun_jenuh}", "",
               ui.HIJAU if tahun_jenuh is None else ui.MERAH, "DJ > 0,85"))

        if tahun_jenuh is None:
            st.success(f"Sampai tahun ke-{umur}, DJ tetap ≤ 0,85.")
        elif tahun_jenuh == 0:
            st.error("Pada kondisi sekarang DJ sudah melewati 0,85.")
        else:
            st.warning(f"DJ melewati 0,85 pada tahun ke-{tahun_jenuh}. Perbaikan perlu direncanakan "
                       f"sebelum tahun tersebut.")

        if kustom:
            ket1 = "Belum jenuh" if tahun_jenuh is None else f"tahun ke-{tahun_jenuh}"
            ket2 = "belum jenuh" if th2 is None else f"tahun ke-{th2}"
            if th2 is None and tahun_jenuh is not None:
                st.success(f"Dengan **Skenario Anda** jalan tidak jenuh sampai tahun ke-{umur} (tanpa skenario: {ket1}).")
            elif th2 is not None and tahun_jenuh is not None and th2 > tahun_jenuh:
                st.success(f"Dengan **Skenario Anda**, jalan mulai jenuh pada tahun ke-{th2}, "
                           f"yaitu {th2 - tahun_jenuh} tahun lebih lama.")
            else:
                st.info(f"Dengan **Skenario Anda**: {ket2}; tanpa skenario: {ket1.lower()}.")
        else:
            st.caption("Tip: atur 'Skenario Anda' di tab Skenario perbaikan untuk membandingkan "
                       "umur jalan sebelum dan sesudah perbaikan.")

        with st.container(border=True):
            tampilkan_grafik(grafik_proyeksi(df_p, tahun_jenuh, df2, th2))
        with st.expander("Tabel proyeksi per tahun"):
            st.dataframe(format_df(df_p, {"Q (smp/jam)": 0, "C (smp/jam)": 0, "DJ": 3}), hide_index=True)
        st.download_button("⬇ Tabel proyeksi (Excel)", data=excel_bytes(Proyeksi=df_p),
                           file_name="proyeksi_lalu_lintas.xlsx", mime=MIME_XLSX, key="dl_proyeksi")

# ============================================================
# TAB 4 - Analisis lanjutan
# ============================================================
with tab_lanjut:
    if "hasil" not in st.session_state:
        belum_hitung()
    else:
        param = st.session_state["hasil"]["param"]
        h = st.session_state["hasil"]["hasil"]
        nama = st.session_state["hasil"]["nama"]
        seksi(f"Analisis lanjutan · {nama}")
        slot_rek = st.empty()  # rekomendasi, diisi setelah semua analisis selesai

        seksi("Cadangan kapasitas", 1)
        cad = cadangan(param, h)
        if cad["persen"] is None:
            st.info("Arus saat ini nol, jadi cadangan kapasitas tidak dihitung.")
        else:
            lebih = cad["selisih"] < 0
            kartu(("Arus maksimum (DJ = 0,85)", fmt_id(cad["q_maks"]), "smp/jam", ui.BIRU),
                  ("Arus saat ini", fmt_id(h["Q"]), "smp/jam", ui.ORANYE),
                  ("Kelebihan arus" if lebih else "Cadangan", fmt_id(abs(cad["selisih"])), "smp/jam",
                   ui.MERAH if lebih else ui.HIJAU, f"{'−' if cad['persen'] < 0 else '+'}{fmt_id(abs(cad['persen']), 1)}%"))
            st.dataframe(pd.DataFrame({
                "Jenis kendaraan": ["Kendaraan ringan (KR)", "Kendaraan berat (KB)", "Sepeda motor (SM)"],
                "Saat ini (kend/jam)": [fmt_id(param[k]) for k in ("kr", "kb", "sm")],
                "Maksimum (kend/jam)": [fmt_id(cad[k]) for k in ("kr", "kb", "sm")],
            }), hide_index=True)
            st.caption("Volume maksimum dihitung bila KR, KB, dan SM naik atau turun dengan perbandingan yang sama.")

        seksi("Sensitivitas: variabel mana yang paling berpengaruh?", 2)
        with st.container(border=True):
            persen_s = st.slider("Besar perubahan volume dan lebar jalur (%)", 5, 30, 10, 5, key="sn_persen",
                                 help="Tiap variabel diubah sendiri-sendiri, variabel lain tetap.")
        sens, dj0 = c_sens(pj(param), persen_s)
        with st.container(border=True):
            tampilkan_grafik(grafik_sensitivitas(sens, dj0))
        with st.expander("Tabel sensitivitas"):
            st.dataframe(format_df(sens, {"DJ A": 3, "DJ B": 3, "Ayunan": 3}), hide_index=True)

        seksi("Peta panas: lebar jalur dan volume", 3)
        st.write("Setiap kotak adalah DJ untuk satu kombinasi lebar jalur dan volume. Warna mengikuti tingkat pelayanan; "
                 "garis tebal memisahkan daerah yang memenuhi (DJ ≤ 0,85) dari yang tidak.")
        grid = c_peta(pj(param))
        with st.container(border=True):
            tampilkan_grafik(grafik_peta_panas(grid, param, h))

        w_min = c_lebar_min(pj(param))
        slot_rek.markdown(ui.rekomendasi(rekomendasi(param, h, sens, w_min)), unsafe_allow_html=True)
        st.download_button("⬇ Analisis lanjutan (Excel)",
                           data=excel_bytes(Sensitivitas=sens,
                                            PetaPanas=grid.rename_axis("Volume (x eksisting)").reset_index()),
                           file_name="analisis_lanjutan.xlsx", mime=MIME_XLSX, key="dl_lanjut")

# ============================================================
# TAB 4b - Faktor lingkungan (cuaca, permukaan, tikungan, pencahayaan, ketinggian)
# ============================================================
with tab_faktor:
    if "hasil" not in st.session_state:
        st.session_state["faktor_lain_c"] = 1.0
        belum_hitung()
    else:
        param = st.session_state["hasil"]["param"]
        nama = st.session_state["hasil"]["nama"]
        seksi(f"Faktor lingkungan · {nama}")
        st.info("PKJI jalan perkotaan hanya memuat faktor lebar jalur, pemisahan arah, hambatan samping, dan ukuran kota. "
                "Cuaca, permukaan, tikungan, pencahayaan, dan ketinggian di tab ini adalah **asumsi what-if** (pengali kapasitas) "
                "yang bisa Anda ubah, bukan angka PKJI. Pengaruh kelandaian dan arah ada di tab *Rute & elevasi*.")
        with st.container(border=True):
            seksi("Kondisi yang diuji", 1)
            pilihan, ubah = {}, {}
            kol = st.columns(2)
            for i, (kat, opsi) in enumerate(KATEGORI.items()):
                with kol[i % 2]:
                    pilihan[kat] = st.selectbox(kat, list(opsi), key=f"fl_pil_{kat}")
                    ubah[kat] = st.number_input(f"Pengali kapasitas · {kat}", FAKTOR_MIN, FAKTOR_MAKS,
                                                float(opsi[pilihan[kat]]), 0.01, key=f"fl_val_{kat}_{pilihan[kat]}",
                                                help="1,00 = tanpa pengaruh. Nilai bawaan adalah asumsi; ganti sesuai acuan atau data lokal.")
            k1, k2 = st.columns(2)
            with k1:
                mdpl = st.number_input("Ketinggian lokasi (mdpl)", 0, 4000, 0, 50, key="fl_mdpl")
            with k2:
                turun = st.number_input("Penurunan kapasitas per 100 m di atas 1.000 mdpl (%)", 0.0, 5.0,
                                        TURUN_PER_100M_BAWAAN, 0.1, key="fl_turun",
                                        help="Asumsi. Metode standar tidak memuat pengaruh ketinggian.")
        df_f = faktor_baris(pilihan, ubah, mdpl, turun)
        f_gab = faktor_gabungan(df_f)
        st.session_state["faktor_lain_c"] = f_gab  # dipakai tab Rute & elevasi
        r = terapkan(param, f_gab)
        tol = toleransi(param)

        seksi("Hasil dengan faktor lingkungan", 2)
        st.markdown(ui.panel_status(r["DJ1"], r["LOS1"]), unsafe_allow_html=True)
        selisih = r["DJ1"] - r["DJ0"]
        kartu(("DJ dasar (PKJI)", fmt_id(r["DJ0"], 3), "", ui.BIRU, f"LOS {r['LOS0']}"),
              ("DJ dengan faktor", fmt_id(r["DJ1"], 3), "", ui.MERAH if r["DJ1"] > BATAS_DJ else ui.HIJAU,
               f"LOS {r['LOS1']} · {'+' if selisih >= 0 else '−'}{fmt_id(abs(selisih), 3)}"),
              ("Kapasitas C", fmt_id(r["C1"]), "smp/jam", ui.ORANYE, f"dasar {fmt_id(r['C0'])}"),
              ("Pengali gabungan", fmt_id(f_gab, 3), "", ui.BIRU, f"arus maks {fmt_id(r['q_maks1'])} smp/jam"))
        st.markdown(ui.rekomendasi(rekomendasi_faktor(param, r, tol), judul="🧭 Ringkasan"), unsafe_allow_html=True)

        seksi("Pengaruh tiap faktor", 3)
        dampak = dampak_per_faktor(param, df_f)
        with st.container(border=True):
            tampilkan_grafik(grafik_dampak_faktor(dampak))
        with st.expander("Tabel faktor dan dampaknya"):
            st.dataframe(format_df(dampak, {"Pengali C": 3, "C (smp/jam)": 0, "DJ": 3, "Selisih DJ": 3}), hide_index=True)

        seksi("Cuaca dan permukaan jalan", 4)
        st.write("DJ untuk tiap kombinasi cuaca dan kondisi permukaan (nilai bawaan tabel). Kotak bergaris tebal tidak memenuhi (DJ > 0,85). "
                 "Faktor lain mengikuti pilihan di atas.")
        grid_f = matriks_cuaca_permukaan(param, df_f)
        with st.container(border=True):
            tampilkan_grafik(grafik_matriks_kondisi(grid_f))
        st.caption(f"Toleransi: ruas ini tetap memenuhi selama pengali kapasitas gabungan ≥ {fmt_id(tol['f_min'], 2)} "
                   f"(penurunan maksimum sekitar {fmt_id(tol['turun_maks_persen'], 0)}%)." if tol["f_min"] <= 1 else
                   "Ruas ini sudah tidak memenuhi pada kondisi dasar.")
        if abs(f_gab - 1.0) > 1e-9:
            st.caption("Pengali gabungan ini ikut diterapkan pada kapasitas di tab Rute & elevasi.")
        st.download_button("⬇ Faktor lingkungan (Excel)",
                           data=excel_bytes(Faktor=df_f, Dampak=dampak,
                                            CuacaPermukaan=grid_f.rename_axis("Cuaca").reset_index()),
                           file_name="faktor_lingkungan.xlsx", mime=MIME_XLSX, key="dl_faktor")

# ============================================================
# TAB 5 - Rute, arah, dan elevasi
# ============================================================
with tab_rute:
    if "hasil" not in st.session_state:
        belum_hitung()
    else:
        param = st.session_state["hasil"]["param"]
        nama = st.session_state["hasil"]["nama"]
        seksi(f"Rute, arah, dan elevasi · {nama}")
        st.write("Bagaimana tanjakan, turunan, dan arah arus dominan memengaruhi derajat kejenuhan sepanjang rute? "
                 "Data rute dibagi menjadi segmen, lalu tiap segmen dihitung dengan data jalan dari tab Kalkulator.")

        with st.container(border=True):
            seksi("Data rute", 1)
            sumber = st.radio("Sumber data rute", ["Rute contoh", "Unggah GPX / CSV", "Isi manual"], horizontal=True,
                              key="rt_sumber")
            rute, pesan = None, None
            if sumber == "Rute contoh":
                rute = siapkan_rute(contoh_rute())
                st.caption("Rute buatan untuk mencoba fitur ini. Bukan jalan nyata.")
            elif sumber == "Unggah GPX / CSV":
                st.caption("GPX: titik trkpt atau rtept dengan elevasi. CSV: kolom lat, lon, elevasi; atau jarak (meter dari A), elevasi.")
                berkas_r = st.file_uploader("File rute", type=["gpx", "csv"], key="rt_berkas")
                if berkas_r is None:
                    pesan = "Unggah file GPX atau CSV untuk mulai."
                else:
                    try:
                        rute = baca_rute(berkas_r.name, berkas_r.getvalue())
                    except ValueError as e:
                        pesan = str(e)
            else:
                st.caption("Isi jarak dari titik A dan elevasi di tiap titik. Tambah baris dengan tombol + di bawah tabel.")
                tabel_m = st.data_editor(
                    pd.DataFrame({"jarak": [0.0, 250.0, 500.0, 750.0, 1000.0, 1250.0, 1500.0],
                                  "elevasi": [100.0, 104.0, 112.0, 121.0, 125.0, 123.0, 118.0]}),
                    num_rows="dynamic", hide_index=True, key="rt_manual",
                    column_config={"jarak": st.column_config.NumberColumn("Jarak dari A (m)", min_value=0.0),
                                   "elevasi": st.column_config.NumberColumn("Elevasi (m)")})
                try:
                    rute = siapkan_rute(tabel_m)
                except ValueError as e:
                    pesan = str(e)
            if pesan:
                st.info(pesan)

        if rute is not None:
            with st.container(border=True):
                seksi("Pengaturan analisis", 2)
                p1, p2, p3 = st.columns(3)
                with p1:
                    interval = st.select_slider("Panjang segmen (m)", [25, 50, 100, 200, 500], value=100, key="rt_interval")
                with p2:
                    jendela = st.slider("Penghalusan elevasi (titik)", 1, 9, 3, 2, key="rt_jendela",
                                        help="Rata-rata bergerak. Elevasi GPS berderau, jadi 1 = tanpa penghalusan.")
                with p3:
                    searah = st.radio("Arah arus dominan", ["A → B", "B → A"], key="rt_arah",
                                      help=f"Arah dengan arus terbesar ({fmt_id(param['split'], 0)}% dari volume).") == "A → B"
                with st.expander("Pengaruh tanjakan pada kendaraan berat (asumsi yang bisa diubah)"):
                    st.caption("PKJI jalan perkotaan tidak memuat faktor kelandaian. Nilai di bawah adalah asumsi awal, "
                               "bukan angka PKJI: tambahan emp KB pada arah yang menanjak. Sesuaikan dengan acuan Anda.")
                    e1, e2, e3 = st.columns(3)
                    with e1:
                        t_landai = st.number_input("Landai (3 - 6%)", 0.0, 3.0, EMP_TAMBAH_BAWAAN["Landai"], 0.05, key="rt_e_landai")
                    with e2:
                        t_sedang = st.number_input("Sedang (6 - 9%)", 0.0, 3.0, EMP_TAMBAH_BAWAAN["Sedang"], 0.05, key="rt_e_sedang")
                    with e3:
                        t_curam = st.number_input("Curam (≥ 9%)", 0.0, 3.0, EMP_TAMBAH_BAWAAN["Curam"], 0.05, key="rt_e_curam")
                emp_t = {"Landai": t_landai, "Sedang": t_sedang, "Curam": t_curam}
                faktor_c = float(st.session_state.get("faktor_lain_c", 1.0))
                if abs(faktor_c - 1.0) > 1e-9:
                    st.info(f"Faktor lingkungan dari tab Faktor lingkungan ikut diterapkan: kapasitas C × {fmt_id(faktor_c, 3)}.")

            try:
                seg = segmentasi(rute, interval, jendela)
                hasil_r = analisis_rute(param, seg, searah, emp_t, faktor_c)
            except ValueError as e:
                st.error(f"Rute tidak bisa dianalisis: {e}")
            else:
                rg = ringkas_rute(hasil_r)
                seksi("Ringkasan rute", 3)
                kol_k, kol_c = st.columns([3, 2], gap="large")
                with kol_k:
                    kartu(("Panjang rute", fmt_id(rg["panjang"] / 1000, 2), "km", ui.BIRU),
                          ("Beda tinggi", fmt_id(rg["beda_tinggi"], 0), "m", ui.ORANYE,
                           f"{fmt_id(rg['z_min'], 0)} - {fmt_id(rg['z_maks'], 0)} m"),
                          ("Tanjakan A → B", fmt_id(rg["naik_total"], 0), "m", "#52514e",
                           f"turunan {fmt_id(rg['turun_total'], 0)} m"),
                          ("Kelandaian maks", fmt_id(max(rg["g_maks_naik"], -rg["g_maks_turun"]), 1), "%",
                           ui.MERAH if max(rg["g_maks_naik"], -rg["g_maks_turun"]) >= 9 else ui.BIRU,
                           f"rata-rata {fmt_id(rg['g_rata_abs'], 1)}%"))
                with kol_c:
                    if rg["arah_ab"] is not None:
                        st.markdown(ui.kompas(rg["arah_ab"], rg["nama_ab"], rg["arah_ba"], rg["nama_ba"]), unsafe_allow_html=True)
                        if rg["kelokan"] is not None and rg["kelokan"] > 1.05:
                            st.caption(f"Rute berkelok: panjang jalur {fmt_id(rg['kelokan'], 2)}× jarak lurus A-B.")
                    else:
                        st.caption("Arah mata angin tersedia bila data memuat koordinat (lat, lon).")

                kartu(("DJ maksimum", fmt_id(rg["dj_maks"], 3), "", ui.MERAH if rg["dj_maks"] > BATAS_DJ else ui.HIJAU,
                       f"km {fmt_id(rg['kritis_dari'], 2)} - {fmt_id(rg['kritis_sampai'], 2)}"),
                      ("Panjang tidak memenuhi", fmt_id(rg["tidak_m"], 0), "m",
                       ui.MERAH if rg["tidak_m"] > 0 else ui.HIJAU, f"{fmt_id(rg['tidak_persen'], 0)}% dari rute"))
                if rg["tidak_m"] == 0:
                    st.success("Seluruh segmen memenuhi (DJ ≤ 0,85) pada pengaturan ini.")
                else:
                    st.warning(f"{fmt_id(rg['tidak_persen'], 0)}% panjang rute melewati DJ 0,85. Segmen paling kritis "
                               f"berada di km {fmt_id(rg['kritis_dari'], 2)} - {fmt_id(rg['kritis_sampai'], 2)}.")

                seksi("Profil elevasi dan DJ per segmen", 4)
                with st.container(border=True):
                    tampilkan_grafik(grafik_profil_rute(hasil_r))
                fig_peta = grafik_peta_rute(hasil_r, searah)
                if fig_peta is not None:
                    seksi("Denah jalur", 5)
                    with st.container(border=True):
                        tampilkan_grafik(fig_peta)

                seksi("Pengaruh arah arus dominan", 6)
                banding_a = bandingkan_arah(param, seg, emp_t, faktor_c)
                st.dataframe(format_df(banding_a, {"DJ maks": 3, "DJ rata-rata": 3, "Tidak memenuhi (m)": 0,
                                                   "Tidak memenuhi (%)": 0}), hide_index=True)
                if param["split"] <= 50.0 or param["kb"] == 0:
                    st.caption("Arus dua arah sama besar (atau tanpa KB), jadi pilihan arah dominan tidak berpengaruh.")
                else:
                    lebih = banding_a.sort_values("DJ maks").iloc[0]["Arah dominan"]
                    st.caption(f"Pada data ini, arus dominan **{lebih}** memberi DJ maksimum lebih rendah, karena KB "
                               "arah dominan lebih sedikit berada di tanjakan.")

                with st.expander("Tabel segmen"):
                    tampil = hasil_r.drop(columns=["lat0", "lon0", "lat1", "lon1"])
                    st.dataframe(styler_status(format_df(tampil, {
                        "Dari (km)": 2, "Sampai (km)": 2, "Panjang (m)": 0, "Elevasi awal (m)": 1, "Elevasi akhir (m)": 1,
                        "Kelandaian (%)": 1, "Arah (°)": 0, "KB di tanjakan (kend/jam)": 0, "Q (smp/jam)": 0,
                        "C (smp/jam)": 0, "DJ": 3})), hide_index=True)
                st.download_button("⬇ Tabel segmen (Excel)",
                                   data=excel_bytes(Segmen=hasil_r.drop(columns=["lat0", "lon0", "lat1", "lon1"]),
                                                    Arah=banding_a),
                                   file_name="analisis_rute.xlsx", mime=MIME_XLSX, key="dl_rute")
                st.caption("Kapasitas C tidak dikoreksi untuk tanjakan; hanya arus ekivalen KB yang ditambah pada arah menanjak. "
                           "Hasil bersifat indikatif.")

# ============================================================
# TAB 6 - Perbandingan ruas
# ============================================================
with tab_banding:
    seksi("Perbandingan beberapa ruas")
    daftar = st.session_state["daftar"]
    if not daftar:
        st.markdown(ui.kosong("🗂️", "Belum ada ruas tersimpan",
                              "Isi data di tab Kalkulator, lalu klik Simpan ke perbandingan. Ulangi dengan nama "
                              "ruas yang berbeda, atau muat daftar dari file CSV di bawah."), unsafe_allow_html=True)
    else:
        df_d = pd.DataFrame(daftar).drop(columns=["param"])
        df_d["Prioritas"] = df_d["DJ"].map(kategori_prioritas)
        urut = st.checkbox("Urutkan dari DJ tertinggi (paling mendesak lebih dulu)", value=True, key="urut_dj")
        df_tampil = df_d.sort_values("DJ", ascending=False) if urut else df_d
        st.dataframe(styler_status(format_df(df_tampil, {"Lebar (m)": 2, "C (smp/jam)": 0, "Q (smp/jam)": 0, "DJ": 3})),
                     hide_index=True)
        n_tidak = int((df_d["DJ"] > BATAS_DJ).sum())
        kartu(("Ruas dibandingkan", len(df_d), "", ui.BIRU),
              ("Memenuhi", len(df_d) - n_tidak, "", ui.HIJAU),
              ("Tidak memenuhi", n_tidak, "", ui.MERAH))
        st.markdown(ui.ringkasan_prioritas(df_d["Prioritas"].value_counts().to_dict()), unsafe_allow_html=True)
        st.caption("Prioritas penanganan: " + " · ".join(f"{k} ({b})" for k, b in PRIORITAS) + ".")
        with st.container(border=True):
            tampilkan_grafik(grafik_perbandingan(df_d))

        with st.container(border=True):
            seksi("Kelola ruas")
            st.selectbox("Pilih ruas", list(df_d["Ruas"]), key="pil_ruas")
            k1, k2, k3 = st.columns(3)
            with k1:
                st.button("Muat ke Kalkulator", on_click=muat_ruas, key="btn_muat")
            with k2:
                st.button("Hapus ruas ini", on_click=hapus_ruas, key="btn_hapus")
            with k3:
                st.button("Kosongkan daftar", on_click=kosongkan_daftar, key="btn_kosong")

        e1, e2 = st.columns(2)
        with e1:
            st.download_button("⬇ Simpan daftar (CSV)", data=daftar_ke_csv(daftar),
                               file_name="daftar_ruas.csv", mime="text/csv", key="dl_daftar_csv",
                               help="Simpan agar daftar bisa dimuat lagi nanti. Daftar hilang bila halaman dimuat ulang.")
        with e2:
            st.download_button("⬇ Perbandingan (Excel)", data=excel_bytes(Perbandingan=df_d),
                               file_name="perbandingan_ruas.xlsx", mime=MIME_XLSX, key="dl_banding_xlsx")

    with st.container(border=True):
        seksi("Muat daftar dari file")
        st.caption("Pilih file CSV hasil 'Simpan daftar (CSV)'. Hasil dihitung ulang dari parameter di dalam file.")
        berkas_d = st.file_uploader("File daftar ruas (CSV)", type=["csv"], key="impor_daftar")
        if berkas_d is not None:
            try:
                baris_impor, gagal = daftar_dari_csv(pd.read_csv(berkas_d))
            except Exception as e:
                st.error(f"File tidak bisa dibaca: {e}")
            else:
                st.write(f"Terbaca **{len(baris_impor)}** ruas" + (f", {gagal} baris dilewati karena tidak valid." if gagal else "."))
                if baris_impor:
                    st.button("Gabungkan ke daftar", on_click=gabung_impor, args=(baris_impor,), key="btn_gabung")

# ============================================================
# TAB 7 - Jam puncak
# ============================================================
with tab_survei:
    seksi("Jam puncak dan PHF dari data survei")
    st.write("Unggah hasil survei volume per **15 menit** (berurutan menurut waktu). Aplikasi mencari 4 interval "
             "berurutan dengan volume terbesar, lalu menghitung Peak Hour Factor (PHF).")
    st.code(", ".join(KOLOM_SURVEI))
    st.caption("waktu = jam mulai interval (mis. 06:00). KR, KB, SM = jumlah kendaraan pada interval itu (bukan per jam).")
    st.download_button("⬇ Template CSV", data=contoh_survei().to_csv(index=False).encode("utf-8"),
                       file_name="template_survei.csv", mime="text/csv", key="dl_tpl_survei")

    berkas_s = st.file_uploader("Unggah file survei", type=["csv", "xlsx"], key="unggah_survei")
    data_s = contoh_survei()
    if berkas_s is not None:
        try:
            data_s = samakan_kolom(baca_berkas(berkas_s), KOLOM_SURVEI)
        except Exception as e:
            st.error(f"File tidak bisa dibaca: {e}")
            data_s = None
    else:
        st.caption("Menampilkan contoh data. Unggah file sendiri untuk menggantinya.")

    if data_s is not None:
        try:
            res = jam_puncak(data_s)
        except ValueError as e:
            st.error(str(e))
        else:
            kartu(("Jam puncak mulai", res["waktu_awal"], "", ui.BIRU),
                  ("Volume jam puncak", fmt_id(res["total"]), "kend/jam", ui.ORANYE),
                  ("Volume 15 menit maks", fmt_id(res["v15_maks"]), "kend", ui.BIRU),
                  ("PHF", fmt_id(res["PHF"], 2), "", "#52514e"))
            st.caption("PHF = V jam puncak / (4 × V 15 menit maksimum). Makin mendekati 1, arus makin merata.")
            with st.container(border=True):
                seksi("Komposisi jam puncak")
                st.dataframe(pd.DataFrame({
                    "Jenis": ["Kendaraan ringan (KR)", "Kendaraan berat (KB)", "Sepeda motor (SM)"],
                    "kend/jam": [fmt_id(res["KR"]), fmt_id(res["KB"]), fmt_id(res["SM"])],
                }), hide_index=True)
                st.button("➜ Pakai volume ini di Kalkulator", on_click=kirim_survei,
                          args=(res["KR"], res["KB"], res["SM"]), key="btn_kirim_survei")
            with st.container(border=True):
                tampilkan_grafik(grafik_jam_puncak(res))
            with st.expander("Tabel data survei"):
                st.dataframe(format_df(res["tabel"], {"KR": 0, "KB": 0, "SM": 0, "Total": 0}), hide_index=True)

# ============================================================
# TAB 8 - Banyak ruas sekaligus
# ============================================================
with tab_batch:
    seksi("Hitung banyak ruas sekaligus")
    st.write("Siapkan file **CSV atau Excel** dengan kolom berikut:")
    st.code(", ".join(KOLOM_BATCH))

    contoh = pd.DataFrame([
        ["Jl. Contoh A", "2/2 TT", 7.0, 50, "bahu", "Sedang", 1.0, 0.3, 600, 80, 1200],
        ["Jl. Contoh B", "4/2 TT", 12.0, 60, "kereb", "Tinggi", 1.0, 0.3, 900, 120, 2000],
        ["Jl. Contoh C", "4/2 T", 14.0, 50, "kereb", "Rendah", 1.5, 0.3, 1500, 300, 3000],
    ], columns=KOLOM_BATCH)

    st.caption("Isian yang valid: tipe = 2/2 TT, 4/2 TT, 4/2 T | jenis_hs = bahu atau kereb | "
               "kelas_hs = " + ", ".join(KELAS_HS) + ". CSV dari Excel Indonesia (pemisah titik koma, "
               "desimal koma) dikenali otomatis; nama kolom tidak peka huruf besar/kecil.")
    st.download_button("⬇ Template CSV", data=contoh.to_csv(index=False).encode("utf-8"),
                       file_name="template_banyak_ruas.csv", mime="text/csv", key="dl_tpl_batch")

    berkas = st.file_uploader("Unggah file data ruas", type=["csv", "xlsx"], key="unggah_batch")
    data_b = contoh
    if berkas is not None:
        try:
            data_b = samakan_kolom(baca_berkas(berkas), KOLOM_BATCH)
        except Exception as e:
            st.error(f"File tidak bisa dibaca: {e}")
            data_b = None
    else:
        st.caption("Menampilkan contoh dari data template. Unggah file sendiri untuk menggantinya.")

    if data_b is not None:
        kurang = [k for k in KOLOM_BATCH if k not in data_b.columns]
        if kurang:
            st.error("Kolom belum lengkap: " + ", ".join(kurang))
        else:
            hasil_batch = hitung_batch(data_b)
            st.dataframe(styler_status(hasil_batch), hide_index=True)
            valid = hasil_batch[hasil_batch["DJ"].notna()]
            if len(valid) < len(hasil_batch):
                st.warning(f"{len(hasil_batch) - len(valid)} baris gagal dihitung (lihat kolom Status).")
            if len(valid):
                with st.container(border=True):
                    tampilkan_grafik(grafik_perbandingan(valid))
            b1, b2 = st.columns(2)
            with b1:
                st.download_button("⬇ Hasil (Excel)", data=excel_bytes(Hasil=hasil_batch),
                                   file_name="hasil_banyak_ruas.xlsx", mime=MIME_XLSX, key="dl_batch_xlsx")
            with b2:
                st.button("＋ Tambahkan ke Perbandingan ruas", on_click=tambah_batch, args=(data_b,),
                          key="btn_tambah_batch")

# ============================================================
# TAB 9 - Teori
# ============================================================
with tab_teori:
    seksi("Kapasitas jalan perkotaan")
    st.write("Menurut Pedoman Kapasitas Jalan Indonesia (PKJI), kapasitas dihitung dengan:")
    st.latex(r"C = C_0 \times FC_{LJ} \times FC_{PA} \times FC_{HS} \times FC_{UK}")
    st.markdown(
        "| Simbol | Keterangan |\n|---|---|\n"
        "| C₀ | Kapasitas dasar menurut tipe jalan |\n"
        "| FC_LJ | Faktor penyesuaian lebar jalur lalu lintas |\n"
        "| FC_PA | Faktor penyesuaian pemisahan arah (jalan tak-terbagi) |\n"
        "| FC_HS | Faktor penyesuaian hambatan samping (bahu atau kereb) |\n"
        "| FC_UK | Faktor penyesuaian ukuran kota |"
    )
    st.write("Arus lalu lintas dikonversi ke satuan mobil penumpang (smp):")
    st.latex(r"Q = KR \times 1{,}0 + KB \times emp_{KB} + SM \times emp_{SM}")
    st.write("Kinerja jalan dinilai dari derajat kejenuhan; jalan memenuhi bila **DJ ≤ 0,85**:")
    st.latex(r"DJ = \dfrac{Q}{C}")

    seksi("Rumus analisis lanjutan")
    st.write("Proyeksi lalu lintas (pertumbuhan geometrik, i = laju per tahun, n = tahun):")
    st.latex(r"Q_n = Q_0 \times (1 + i)^n")
    st.write("Faktor jam puncak dari survei per 15 menit:")
    st.latex(r"PHF = \dfrac{V_{jam\ puncak}}{4 \times V_{15\ maks}}")

    st.write("Arus maksimum agar jalan masih memenuhi, dan cadangan kapasitasnya:")
    st.latex(r"Q_{maks} = 0{,}85 \times C \qquad \Delta Q = Q_{maks} - Q")
    st.write("Kelandaian segmen rute, dan arus ekivalen dengan tambahan emp KB pada arah menanjak (asumsi):")
    st.latex(r"g = \dfrac{\Delta z}{L} \times 100\% \qquad Q_{seg} = Q + KB_{tanjak} \times \Delta emp(g)")
    st.write("Faktor lingkungan di luar PKJI (cuaca, permukaan, tikungan, pencahayaan, ketinggian) dimodelkan sebagai pengali kapasitas (asumsi):")
    st.latex(r"C_{lingk} = C \times \prod_i f_i \qquad DJ_{lingk} = \dfrac{Q}{C_{lingk}}")
    seksi("Tingkat pelayanan (LOS)")
    st.markdown(ui.legenda_los(DESKRIPSI_LOS), unsafe_allow_html=True)

    seksi("Cakupan dan keterbatasan")
    st.markdown(
        "- Mencakup jalan perkotaan tipe 2/2 TT, 4/2 TT, dan 4/2 T.\n"
        "- Tambahan emp KB pada tanjakan (tab Rute & elevasi) adalah asumsi pengguna, bukan nilai PKJI jalan perkotaan.\n"
        "- Pengali faktor lingkungan (tab Faktor lingkungan) adalah asumsi what-if yang bisa diubah, bukan nilai PKJI.\n"
        "- Jalan luar kota, jalan bebas hambatan, 6/2 T, dan jalan satu arah belum tercakup.\n"
        "- Nilai tabel pada `kapasitas.py` (C₀, faktor, emp, batas LOS) perlu dicocokkan dengan edisi PKJI yang dipakai.\n"
        "- Ambang emp: 2/2 TT 1.800 kend/jam (total dua arah), 4/2 TT 3.700 kend/jam (total dua arah), 4/2 T 1.050 kend/jam per lajur. "
        "Karena emp berubah mendadak di ambang, DJ tidak selalu naik/turun mulus terhadap volume.\n"
        "- Syarat kinerja DJ ≤ 0,85 berada di dalam tingkat pelayanan E (0,85 - 1,00 pada legenda); DJ 0,84 - 0,85 tetap tergolong memenuhi.\n"
        "- Skenario dan proyeksi bersifat indikatif: volume dianggap tumbuh geometrik dan kapasitas tetap.\n"
        "- Hasil aplikasi ini untuk pembelajaran, bukan pengganti analisis perencanaan resmi."
    )
    st.caption("Sumber: Pedoman Kapasitas Jalan Indonesia (PKJI), Kementerian Pekerjaan Umum.")

st.markdown(ui.footer("Kalkulator Kapasitas Jalan Perkotaan · Untuk pembelajaran, bukan pengganti analisis perencanaan resmi.",
                      ["PKJI", "DJ ≤ 0,85", IDENTITAS]), unsafe_allow_html=True)
