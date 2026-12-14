"""Uji otomatis perhitungan. Jalankan:  python test_kapasitas.py   (atau: pytest)

Berguna sebagai bukti validasi di laporan: hasil program dibandingkan dengan hitungan manual.
"""
import io

import pandas as pd

import ui
from analisis import (
    BATAS_INPUT,
    CONTOH_KASUS,
    DEFAULT_INPUT,
    NAMA_KUSTOM,
    baris_daftar,
    contoh_survei,
    daftar_dari_csv,
    daftar_ke_csv,
    input_dari_param,
    interpretasi,
    jam_puncak,
    lebar_minimum,
    proyeksi,
    sesuaikan_param,
    simpan_ke_daftar,
    skala_maks,
    skenario_perbaikan,
    ubah_skenario,
)
from berkas import baca_tabel, samakan_kolom
from kapasitas import UKURAN_KOTA_OPSI, hitung_batch, hitung_kapasitas, nilai_emp
from rute import (analisis_rute, bandingkan_arah, baca_gpx, baca_rute, contoh_rute, jarak_haversine, kelas_landai,
                  nama_arah, ringkas_rute, segmentasi, siapkan_rute, sudut_arah)
from faktor_lain import (dampak_per_faktor, faktor_baris, faktor_gabungan, faktor_ketinggian,
                         matriks_cuaca_permukaan, rekomendasi_faktor, terapkan, toleransi)
from lanjutan import cadangan, kategori_prioritas, peta_panas, rekomendasi, sensitivitas

KASUS = dict(tipe="2/2 TT", lebar_total=7, split=50, jenis_hs="bahu", kelas_hs="Sedang",
             lebar_hs=1.0, ukuran_kota_juta=2.0, kr=600, kb=80, sm=1200)


# ---------- perhitungan inti ----------
def test_hitungan_manual():
    # C = 2900 x 1,00 x 1,00 x 0,92 x 1,00 = 2668 ; Q = 600 + 80x1,2 + 1200x0,25 = 996
    h = hitung_kapasitas(**KASUS)
    assert abs(h["C"] - 2668) < 0.01
    assert abs(h["Q"] - 996) < 0.01
    assert abs(h["DJ"] - 996 / 2668) < 1e-9


def test_input_salah_ditolak():
    for salah in (dict(lebar_total=-5), dict(split=120), dict(kr=-1), dict(kelas_hs="Tidak ada")):
        try:
            hitung_kapasitas(**{**KASUS, **salah})
        except ValueError:
            continue
        raise AssertionError(f"input salah tidak terdeteksi: {salah}")


def test_batch_baris_salah_tidak_menghentikan_yang_lain():
    df = pd.DataFrame([
        ["A", "2/2 TT", 7, 50, "bahu", "Sedang", 1.0, 0.3, 600, 80, 1200],
        ["B", "9/9 X", 7, 50, "bahu", "Sedang", 1.0, 0.3, 600, 80, 1200],
    ], columns=["nama_ruas", "tipe", "lebar_total", "split", "jenis_hs", "kelas_hs",
                "lebar_hs", "ukuran_kota_juta", "KR", "KB", "SM"])
    hasil = hitung_batch(df)
    assert hasil.loc[0, "Status"] in ("Memenuhi", "Tidak memenuhi")
    assert hasil.loc[1, "Status"].startswith("Galat")


# ---------- validasi dan emp ----------
def test_input_tidak_wajar_ditolak():
    for salah in (dict(kr=float("nan")), dict(sm=float("inf")), dict(lebar_hs=float("nan")),
                  dict(jenis_hs="parkir"), dict(ukuran_kota_juta=-1), dict(tipe="9/9 X")):
        try:
            hitung_kapasitas(**{**KASUS, **salah})
        except ValueError:
            continue
        raise AssertionError(f"input tidak wajar lolos: {salah}")


def test_emp_ambang_arus():
    assert nilai_emp("2/2 TT", 1799, 7) == (1.3, 0.40) and nilai_emp("2/2 TT", 1800, 7) == (1.2, 0.25)
    assert nilai_emp("2/2 TT", 1000, 6) == (1.3, 0.50) and nilai_emp("2/2 TT", 2000, 6) == (1.2, 0.35)
    assert nilai_emp("4/2 TT", 3699, 14) == (1.3, 0.40) and nilai_emp("4/2 TT", 3700, 14) == (1.2, 0.25)
    # 4/2 T: ambang 1050 kend/jam PER LAJUR, jadi 4200 kend/jam total (4 lajur)
    assert nilai_emp("4/2 T", 4199, 14) == (1.3, 0.40) and nilai_emp("4/2 T", 4200, 14) == (1.2, 0.25)


# ---------- penyesuaian input untuk widget ----------
def test_sesuaikan_param_dan_input_dari_param_dalam_rentang():
    liar = {**KASUS, "split": 40, "lebar_total": 55, "lebar_hs": 12}
    p, catatan = sesuaikan_param(liar)
    assert p["split"] == 60 and p["lebar_total"] == 40.0 and p["lebar_hs"] == 10.0 and len(catatan) == 3
    nilai = input_dari_param("x", liar)
    assert nilai["in_split"] == 60.0 and nilai["in_lebar"] == 40.0 and nilai["in_lebar_hs"] == 10.0
    for k, kunci in (("lebar_total", "in_lebar"), ("split", "in_split"), ("lebar_hs", "in_lebar_hs")):
        assert BATAS_INPUT[k][0] <= nilai[kunci] <= BATAS_INPUT[k][1]
    p2, c2 = sesuaikan_param(KASUS)
    assert c2 == [] and p2 == dict(KASUS)


# ---------- volume maksimum eksak ----------
def test_skala_maks_eksak_di_sekitar_ambang():
    import numpy as np
    for kr, kb, sm in ((600, 40, 1000), (300, 30, 1200), (900, 90, 1500), (50, 0, 100)):
        p = {**KASUS, "kr": kr, "kb": kb, "sm": sm}
        s = skala_maks(p)
        di = lambda x: hitung_kapasitas(**{**p, **{k: p[k] * x for k in ("kr", "kb", "sm")}})["DJ"]
        assert di(s * 0.9999) <= 0.85 + 1e-9
        grid = np.linspace(0.01, max(6.0, s * 1.5), 4000)
        layak = [x for x in grid if di(x) <= 0.85]
        assert abs(max(layak) - s) <= (grid[1] - grid[0]) * 1.5
    assert skala_maks({**KASUS, "kr": 0, "kb": 0, "sm": 0}) is None
    c = cadangan({**KASUS, "kr": 400, "kb": 40, "sm": 1000})  # 1440 kend/jam, di bawah ambang 1800
    assert c["faktor"] > 1.25  # naik 25% masih di bawah ambang; hitungan linear lama akan meleset di sini


# ---------- pembaca CSV / Excel ----------
def test_baca_tabel_format_indonesia_dan_nama_kolom():
    csv_id = ("\ufeffNama_Ruas;Tipe;lebar_total;split;jenis_hs;kelas_hs;lebar_hs;ukuran_kota_juta;kr;kb;sm\n"
              "Jl. A;2/2 tt;7,0;50;bahu;sedang;1,0;0,3;600;80;1200\n").encode("utf-8")
    df = samakan_kolom(baca_tabel("data.csv", csv_id), ["nama_ruas", "tipe", "lebar_total", "split", "jenis_hs",
                                                         "kelas_hs", "lebar_hs", "ukuran_kota_juta", "KR", "KB", "SM"])
    assert df.loc[0, "lebar_total"] == 7.0 and df.loc[0, "ukuran_kota_juta"] == 0.3
    hasil = hitung_batch(df)
    assert hasil.loc[0, "Status"] in ("Memenuhi", "Tidak memenuhi"), hasil.loc[0, "Status"]
    # koma sebagai pemisah kolom dengan titik desimal tetap benar
    df2 = baca_tabel("x.csv", b"a,b\n1.5,2\n")
    assert df2.loc[0, "a"] == 1.5
    # Excel
    import io
    buf = io.BytesIO()
    pd.DataFrame({"a": [1.5], "b": [2]}).to_excel(buf, index=False)
    assert baca_tabel("x.xlsx", buf.getvalue()).loc[0, "a"] == 1.5
    for buruk in (b"", b"a,b\n"):
        try:
            baca_tabel("x.csv", buruk)
        except ValueError:
            continue
        raise AssertionError("berkas kosong tidak ditolak")
    try:
        baca_tabel("x.csv", b"a\n" + b"1\n" * (11 * 1024 * 1024 // 2))
    except ValueError as e:
        assert "terlalu besar" in str(e)
    else:
        raise AssertionError("berkas besar tidak ditolak")


def test_batch_nilai_bukan_angka_dilaporkan():
    df = pd.DataFrame([["A", "2/2 TT", "tujuh", 50, "bahu", "Sedang", 1.0, 0.3, 600, 80, 1200]],
                      columns=["nama_ruas", "tipe", "lebar_total", "split", "jenis_hs", "kelas_hs",
                               "lebar_hs", "ukuran_kota_juta", "KR", "KB", "SM"])
    assert hitung_batch(df).loc[0, "Status"].startswith("Galat")


# ---------- skenario, lebar minimum, proyeksi ----------
def test_skenario_tidak_memperburuk():
    df = skenario_perbaikan(KASUS)
    assert (df["DJ"] <= df.iloc[0]["DJ"] + 1e-9).all()


def test_skenario_kustom():
    kustom = ubah_skenario(KASUS, d_lebar=1.0, d_bahu=0.5, kelas_hs="Rendah", d_volume_persen=-10)
    df = skenario_perbaikan(KASUS, kustom)
    assert df.iloc[-1]["Skenario"] == NAMA_KUSTOM
    assert df.iloc[-1]["DJ"] < df.iloc[0]["DJ"]
    # tanpa perubahan apa pun, skenario kustom sama dengan kondisi eksisting
    tanpa = skenario_perbaikan(KASUS, ubah_skenario(KASUS))
    assert abs(tanpa.iloc[-1]["DJ"] - tanpa.iloc[0]["DJ"]) < 1e-9


def test_lebar_minimum_memenuhi_batas():
    berat = {**KASUS, "kr": 1500, "kb": 200, "sm": 3000}
    w = lebar_minimum(berat)
    assert w is not None
    assert hitung_kapasitas(**{**berat, "lebar_total": w})["DJ"] <= 0.85
    assert hitung_kapasitas(**{**berat, "lebar_total": w - 0.1})["DJ"] > 0.85


def test_proyeksi():
    df, tahun = proyeksi(KASUS, 5, 30)
    assert df["DJ"].is_monotonic_increasing
    assert tahun is not None
    assert df.loc[df["Tahun ke-"] == tahun, "DJ"].iloc[0] > 0.85
    assert df.loc[df["Tahun ke-"] == tahun - 1, "DJ"].iloc[0] <= 0.85
    _, tidak_jenuh = proyeksi(KASUS, 0, 10)
    assert tidak_jenuh is None


def test_proyeksi_laju_per_jenis_sama_dengan_laju_tunggal():
    a, ta = proyeksi(KASUS, 4, 15)
    b, tb = proyeksi(KASUS, {"kr": 4, "kb": 4, "sm": 4}, 15)
    assert ta == tb and (a["DJ"] - b["DJ"]).abs().max() < 1e-12
    cepat, _ = proyeksi(KASUS, {"kr": 4, "kb": 4, "sm": 12}, 15)
    assert cepat["DJ"].iloc[-1] > a["DJ"].iloc[-1]


# ---------- jam puncak ----------
def test_jam_puncak():
    res = jam_puncak(contoh_survei())
    assert res["waktu_awal"] == "06:30"
    assert abs(res["total"] - (640 + 79 + 2060)) < 1e-9
    assert 0 < res["PHF"] <= 1


# ---------- contoh kasus, interpretasi, daftar ruas ----------
def test_contoh_kasus_valid_dan_bervariasi():
    los = []
    for c in CONTOH_KASUS.values():
        h = hitung_kapasitas(**c["param"])
        assert h["C"] > 0 and not h["peringatan"]
        los.append(h["DJ"] <= 0.85)
    assert True in los and False in los  # ada yang memenuhi dan ada yang tidak


def test_input_dari_param_float_dan_opsi_valid():
    for c in list(CONTOH_KASUS.values()) + [{"nama": "x", "param": KASUS}]:
        nilai = input_dari_param(c["nama"], c["param"])
        assert nilai["in_kota"] in UKURAN_KOTA_OPSI
        for k in ("in_lebar", "in_split", "in_lebar_hs", "in_kr", "in_kb", "in_sm"):
            assert isinstance(nilai[k], float)
    assert set(DEFAULT_INPUT) == set(input_dari_param("x", KASUS))


def test_interpretasi_menyebut_status():
    ok = interpretasi(KASUS, hitung_kapasitas(**KASUS))
    assert any("masih dapat bertambah" in k for k in ok)
    berat = {**KASUS, "kr": 3000, "kb": 400, "sm": 6000}
    tidak = interpretasi(berat, hitung_kapasitas(**berat))
    assert any("kapasitas perlu naik" in k for k in tidak)


def test_daftar_simpan_ekspor_impor():
    p = CONTOH_KASUS["Arteri padat (4/2 T)"]["param"]
    daftar = simpan_ke_daftar([], baris_daftar("A", p))
    daftar = simpan_ke_daftar(daftar, baris_daftar("B", p))
    daftar = simpan_ke_daftar(daftar, baris_daftar("A", p))  # nama sama: diganti, bukan ganda
    assert [r["Ruas"] for r in daftar] == ["B", "A"]
    kembali, gagal = daftar_dari_csv(pd.read_csv(io.BytesIO(daftar_ke_csv(daftar))))
    assert gagal == 0 and [r["Ruas"] for r in kembali] == ["B", "A"]
    assert abs(kembali[0]["DJ"] - daftar[0]["DJ"]) < 1e-9
    rusak, gagal = daftar_dari_csv(pd.DataFrame({"Ruas": ["x"], "param": ["{bukan json"]}))
    assert rusak == [] and gagal == 1


# ---------- komponen tampilan ----------
def test_html_komponen_satu_baris_dan_berisi_angka():
    h = hitung_kapasitas(**KASUS)
    for html in (ui.kartu_hasil(h), ui.lencana_status(h["DJ"]), ui.meter_dj(h["DJ"]), ui.batang_faktor(h),
                 ui.css(), ui.hero("Judul", "Sub", ["a"])):
        assert "\n" not in html  # satu baris agar Markdown tidak menganggapnya blok kode
    assert "0,373" in ui.kartu_hasil(h)
    assert "MEMENUHI" in ui.lencana_status(0.5) and "TIDAK MEMENUHI" in ui.lencana_status(1.2)


def test_komponen_ui_baru_satu_baris():
    h = hitung_kapasitas(**KASUS)
    for html in (ui.ringkasan_bar("Jl. A", "2/2 TT", h), ui.panduan([("a", "b")]), ui.kosong("x", "j", "t"),
                 ui.legenda_los(), ui.grid_kartu([("L", "1", "m", ui.BIRU, "sub")]), ui.judul_seksi("T", 2)):
        assert "\n" not in html
    assert "Jl. A" in ui.ringkasan_bar("Jl. A", "2/2 TT", h)
    assert "<script" not in ui.kartu("<script>x</script>", "1")  # teks pengguna di-escape


def test_legenda_los_sama_dengan_perhitungan():
    from kapasitas import tingkat_pelayanan
    for huruf, atas, *_ in ui.SEGMEN_LOS[:-1]:
        assert tingkat_pelayanan(atas) == huruf
        assert tingkat_pelayanan(atas + 0.001) != huruf
    assert tingkat_pelayanan(1.5) == "F"


def test_tabel_status_berwarna():
    from tampilan import styler_status
    df = pd.DataFrame({"Ruas": ["a", "b"], "Status": ["Memenuhi", "Tidak memenuhi"]})
    html = styler_status(df).to_html()
    assert "#e9f6e9" in html and "#fbeaea" in html
    assert styler_status(pd.DataFrame({"x": [1]})).equals(pd.DataFrame({"x": [1]}))  # tanpa kolom Status


# ---------- analisis lanjutan ----------
def test_cadangan_dan_volume_maksimum():
    h = hitung_kapasitas(**KASUS)
    c = cadangan(KASUS, h)
    assert abs(c["q_maks"] - 0.85 * h["C"]) < 1e-9
    pada_batas = {**KASUS, "kr": c["kr"], "kb": c["kb"], "sm": c["sm"]}
    assert abs(hitung_kapasitas(**pada_batas)["DJ"] - 0.85) < 1e-9
    assert cadangan({**KASUS, "kr": 0, "kb": 0, "sm": 0})["persen"] is None


def test_sensitivitas():
    df, dj0 = sensitivitas(KASUS)
    assert abs(dj0 - hitung_kapasitas(**KASUS)["DJ"]) < 1e-12
    assert {"Volume lalu lintas", "Lebar jalur", "Kelas hambatan samping"} <= set(df["Variabel"])
    assert df["Ayunan"].is_monotonic_decreasing
    v = df[df["Variabel"] == "Volume lalu lintas"].iloc[0]
    # DJ tidak selalu berbanding lurus dengan volume: emp berubah mendadak di ambang arus (KASUS = 1880 kend/jam
    # berada tepat di atas ambang 1800, sehingga -10% jatuh ke emp yang lebih besar). Bandingkan dengan hitungan langsung.
    langsung = lambda f: hitung_kapasitas(**{**KASUS, **{k: KASUS[k] * f for k in ("kr", "kb", "sm")}})["DJ"]
    assert abs(v["DJ A"] - langsung(0.9)) < 1e-12 and abs(v["DJ B"] - langsung(1.1)) < 1e-12
    rendah = {**KASUS, "kr": 300, "kb": 40, "sm": 600}  # jauh di bawah ambang: DJ berbanding lurus
    df2, dj2 = sensitivitas(rendah)
    v2 = df2[df2["Variabel"] == "Volume lalu lintas"].iloc[0]
    assert abs(v2["DJ A"] - dj2 * 0.9) < 1e-9 and abs(v2["DJ B"] - dj2 * 1.1) < 1e-9
    hs = df[df["Variabel"] == "Kelas hambatan samping"].iloc[0]
    assert hs["DJ A"] <= dj0 <= hs["DJ B"]  # kelas lebih tinggi -> DJ naik (urutan KELAS_HS benar)


def test_peta_panas():
    g = peta_panas(KASUS)
    assert g.shape[0] == 7 and g.notna().all().all()
    assert (g.diff().dropna() >= -1e-12).all().all()            # volume naik -> DJ naik
    assert (g.diff(axis=1).dropna(axis=1) <= 1e-12).all().all()  # lebar naik -> DJ turun atau tetap


def test_prioritas_dan_rekomendasi():
    assert [kategori_prioritas(x) for x in (0.3, 0.8, 0.9, 1.1)] == ["Aman", "Pantau", "Perlu perbaikan", "Mendesak"]
    h = hitung_kapasitas(**KASUS)
    s, _ = sensitivitas(KASUS)
    assert any("masih memenuhi" in k for k in rekomendasi(KASUS, h, s))
    berat = {**KASUS, "kr": 1500, "kb": 200, "sm": 3000}
    hb = hitung_kapasitas(**berat)
    sb, _ = sensitivitas(berat)
    assert any("melebihi" in k for k in rekomendasi(berat, hb, sb, lebar_minimum(berat)))


def test_komponen_ui_lanjutan():
    for html in (ui.cincin(0.5, "C"), ui.panel_status(0.5, "C"), ui.panel_status(1.2, "F"),
                 ui.rekomendasi(["a"]), ui.ringkasan_prioritas({"Aman": 2})):
        assert "\n" not in html
    assert "<script" not in ui.rekomendasi(["<script>x</script>"])
    assert "MEMENUHI" in ui.panel_status(0.5, "C") and "LOS B" in ui.cincin(0.3, "B")


def test_gauge_dan_komponen_sidebar():
    h = hitung_kapasitas(**KASUS)
    for html in (ui.gauge_dj(0.5, "C"), ui.gauge_dj(2.0, "F"), ui.brand("A", "b"), ui.footer("x", ["a"]),
                 ui.ringkasan_bar("Jl. A", "2/2 TT", h)):
        assert "\n" not in html
    assert "rotate(-90.00deg)" in ui.gauge_dj(0.0, "A")   # jarum di ujung kiri
    assert "rotate(90.00deg)" in ui.gauge_dj(5.0, "F")    # jarum dibatasi di ujung kanan
    assert "<script" not in ui.brand("<script>x</script>", "y")


def test_grafik_lanjutan_dan_pdf():
    import matplotlib.pyplot as plt
    from tampilan import grafik_peta_panas, grafik_sensitivitas, laporan_pdf
    h = hitung_kapasitas(**KASUS)
    s, dj0 = sensitivitas(KASUS)
    for fig in (grafik_sensitivitas(s, dj0), grafik_peta_panas(peta_panas(KASUS), KASUS, h)):
        assert fig is not None
        plt.close(fig)
    pdf = laporan_pdf("Uji | 000", KASUS, h, "Jl. Uji")
    assert pdf.startswith(b"%PDF") and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 3


def test_tabel_prioritas_berwarna():
    from tampilan import styler_status
    df = pd.DataFrame({"Status": ["Memenuhi", "Tidak memenuhi"], "Prioritas": ["Aman", "Mendesak"]})
    html = styler_status(df).to_html()
    assert "#fdf0e6" not in html and "#e9f6e9" in html and "#fbeaea" in html


# ---------- rute, arah, elevasi ----------
def _lereng(persen, panjang=1000.0):
    return siapkan_rute(pd.DataFrame({"jarak": [0.0, panjang], "elevasi": [100.0, 100.0 + persen / 100 * panjang]}))


def test_geometri_rute():
    assert abs(jarak_haversine(0, 0, 1, 0) - 111195) < 200     # 1 derajat lintang
    assert abs(sudut_arah(0, 0, 1, 0) - 0) < 1e-6              # utara
    assert abs(sudut_arah(0, 0, 0, 1) - 90) < 1e-6             # timur
    assert [nama_arah(x) for x in (0, 45, 90, 225, 359)] == ["Utara", "Timur Laut", "Timur", "Barat Daya", "Utara"]
    assert [kelas_landai(x) for x in (0, 3, 7, 12)] == ["Datar", "Landai", "Sedang", "Curam"]


def test_baca_rute_gpx_dan_csv():
    gpx = (b'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
           b'<trkpt lat="-7.0" lon="110.0"><ele>100</ele></trkpt><trkpt lat="-7.0" lon="110.01"><ele>110</ele></trkpt>'
           b'<trkpt lat="-7.0" lon="110.02"><ele>125</ele></trkpt></trkseg></trk></gpx>')
    r = siapkan_rute(baca_gpx(gpx))
    assert len(r) == 3 and r["jarak"].iloc[-1] > 2000 and r["elevasi"].iloc[-1] == 125
    csv = "jarak;elevasi\n0;100\n500;110\n1000;120\n".encode()
    assert abs(baca_rute("x.csv", csv)["jarak"].iloc[-1] - 1000) < 1e-9
    for buruk in (b'<!DOCTYPE x [<!ENTITY a "b">]><gpx/>', b"bukan xml"):
        try:
            baca_gpx(buruk)
        except ValueError:
            continue
        raise AssertionError("GPX buruk tidak ditolak")
    try:
        siapkan_rute(pd.DataFrame({"jarak": [0, 1]}))
    except ValueError:
        pass
    else:
        raise AssertionError("kolom elevasi hilang tidak terdeteksi")


def test_segmentasi_kelandaian():
    seg = segmentasi(_lereng(5.0), interval=100, jendela=1)
    assert len(seg) == 10 and abs(seg["Panjang (m)"].sum() - 1000) < 1e-9
    assert (abs(seg["Kelandaian (%)"] - 5.0) < 1e-9).all()
    datar = segmentasi(_lereng(0.0), interval=250)
    assert (datar["Kelandaian (%)"].abs() < 1e-12).all()


def test_dj_rute_dan_arah_dominan():
    p = {**KASUS, "split": 70}
    datar = analisis_rute(p, segmentasi(_lereng(0.0), 100), True)
    assert abs(datar["DJ"] - hitung_kapasitas(**p)["DJ"]).max() < 1e-12      # tanpa tanjakan = DJ biasa
    naik = segmentasi(_lereng(8.0), 100, 1)
    ab, ba = analisis_rute(p, naik, True), analisis_rute(p, naik, False)
    assert (ab["DJ"] > datar["DJ"]).all()                                    # tanjakan menaikkan DJ
    assert (ab["DJ"] >= ba["DJ"] - 1e-12).all() and (ab["DJ"] > ba["DJ"]).any()  # dominan di tanjakan lebih buruk
    turun = analisis_rute(p, segmentasi(_lereng(-8.0), 100, 1), True)        # A->B menurun = B->A yang menanjak
    assert abs(turun["DJ"] - ba["DJ"]).max() < 1e-12
    sama = analisis_rute({**KASUS, "split": 50}, naik, True)["DJ"]
    assert abs(sama - analisis_rute({**KASUS, "split": 50}, naik, False)["DJ"]).max() < 1e-12
    cmp = bandingkan_arah(p, naik)
    assert list(cmp["Arah dominan"]) == ["A → B", "B → A"] and cmp.loc[0, "DJ maks"] > cmp.loc[1, "DJ maks"]


def test_contoh_rute_dan_ringkasan():
    seg = segmentasi(siapkan_rute(contoh_rute()), 100, 3)
    assert (seg["Kelandaian (%)"] > 3).any() and (seg["Kelandaian (%)"] < -3).any()
    rg = ringkas_rute(analisis_rute(KASUS, seg, True))
    assert rg["nama_ab"] == "Timur Laut" and rg["kelokan"] >= 1.0
    assert rg["naik_total"] > 80 and rg["turun_total"] > 50 and rg["g_maks_naik"] > 0 > rg["g_maks_turun"]
    assert abs(rg["arah_ba"] - (rg["arah_ab"] + 180) % 360) < 1e-9


def test_kompas_dan_grafik_rute():
    import matplotlib.pyplot as plt
    from tampilan import grafik_peta_rute, grafik_profil_rute
    html = ui.kompas(45.0, "Timur Laut", 225.0, "Barat Daya")
    assert "\n" not in html and "rotate(45.0deg)" in html and "Timur Laut" in html
    assert "<script" not in ui.kompas(0.0, "<script>", 180.0, "x")
    hasil = analisis_rute(KASUS, segmentasi(siapkan_rute(contoh_rute()), 100, 3), True)
    for fig in (grafik_profil_rute(hasil), grafik_peta_rute(hasil, True), grafik_peta_rute(hasil, False)):
        assert fig is not None
        plt.close(fig)
    tanpa = analisis_rute(KASUS, segmentasi(_lereng(4.0), 100), True)
    assert grafik_peta_rute(tanpa) is None


# ---------- faktor lingkungan ----------
def test_faktor_netral_sama_dengan_dasar():
    df = faktor_baris({})
    assert abs(faktor_gabungan(df) - 1.0) < 1e-12
    r = terapkan(KASUS, 1.0)
    assert abs(r["DJ1"] - r["DJ0"]) < 1e-12 and r["LOS0"] == r["LOS1"]


def test_faktor_menurunkan_kapasitas():
    df = faktor_baris({"Cuaca": "Hujan lebat"})
    f = faktor_gabungan(df)
    assert f < 1
    r = terapkan(KASUS, f)
    assert abs(r["C1"] - r["C0"] * f) < 1e-9 and abs(r["DJ1"] - r["DJ0"] / f) < 1e-9
    ubah = faktor_baris({"Cuaca": "Hujan lebat"}, {"Cuaca": 0.9})
    assert abs(faktor_gabungan(ubah) - 0.9) < 1e-12  # nilai buatan pengguna menimpa bawaan


def test_faktor_ketinggian():
    assert faktor_ketinggian(0) == 1.0 and faktor_ketinggian(1000) == 1.0
    assert abs(faktor_ketinggian(2000, 0.5) - 0.95) < 1e-12
    assert faktor_ketinggian(2000, 0.0) == 1.0


def test_faktor_input_salah_ditolak():
    for salah in (lambda: faktor_baris({"Cuaca": "Badai"}), lambda: faktor_baris({}, {"Cuaca": 0.0}),
                  lambda: faktor_ketinggian(-5)):
        try:
            salah()
        except ValueError:
            continue
        raise AssertionError("input salah tidak terdeteksi")


def test_toleransi_dan_dampak():
    tol = toleransi(KASUS)
    pas = terapkan(KASUS, tol["f_min"])
    assert abs(pas["DJ1"] - 0.85) < 1e-9
    df = faktor_baris({"Cuaca": "Hujan lebat", "Permukaan jalan": "Rusak / berlubang"})
    d = dampak_per_faktor(KASUS, df)
    assert d.iloc[0]["Faktor"].startswith("Kondisi dasar") and d.iloc[-1]["Faktor"] == "Semua faktor"
    assert abs(d.iloc[-1]["Pengali C"] - faktor_gabungan(df)) < 1e-12
    assert (d["DJ"] >= d.iloc[0]["DJ"] - 1e-12).all()
    assert rekomendasi_faktor(KASUS, terapkan(KASUS, faktor_gabungan(df)), tol)


def test_matriks_cuaca_permukaan():
    g = matriks_cuaca_permukaan(KASUS, faktor_baris({}))
    assert g.shape == (3, 3) and g.notna().all().all()
    assert (g.diff().dropna() >= 0).all().all() and (g.diff(axis=1).dropna(axis=1) >= 0).all().all()
    assert abs(g.iloc[0, 0] - hitung_kapasitas(**KASUS)["DJ"]) < 1e-12


def test_rute_dengan_faktor_c():
    datar = segmentasi(_lereng(0.0), 100)
    dasar = analisis_rute(KASUS, datar, True)
    f = 0.8
    kena = analisis_rute(KASUS, datar, True, None, f)
    assert (abs(kena["DJ"] - dasar["DJ"] / f) < 1e-9).all() and abs(kena["C (smp/jam)"].iloc[0] - dasar["C (smp/jam)"].iloc[0] * f) < 1e-9
    try:
        analisis_rute(KASUS, datar, True, None, 0.0)
    except ValueError:
        pass
    else:
        raise AssertionError("faktor_c nol harus ditolak")
    assert bandingkan_arah(KASUS, datar, None, f)["DJ maks"].min() > bandingkan_arah(KASUS, datar)["DJ maks"].min()


def test_grafik_faktor():
    import matplotlib.pyplot as plt
    from tampilan import grafik_dampak_faktor, grafik_matriks_kondisi
    df = faktor_baris({"Cuaca": "Hujan ringan"})
    for fig in (grafik_dampak_faktor(dampak_per_faktor(KASUS, df)),
                grafik_matriks_kondisi(matriks_cuaca_permukaan(KASUS, df))):
        assert fig is not None
        plt.close(fig)


if __name__ == "__main__":
    for nama, fungsi in sorted(globals().items()):
        if nama.startswith("test_"):
            fungsi()
            print("LULUS:", nama)
    print("Semua uji lulus.")
