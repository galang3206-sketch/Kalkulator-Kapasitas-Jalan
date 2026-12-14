"""Analisis lanjutan (logika murni, tanpa Streamlit sehingga mudah diuji).

Isi: cadangan kapasitas, sensitivitas (diagram tornado), peta panas DJ (lebar jalur x volume),
kategori prioritas penanganan, dan rekomendasi otomatis.
Semua perhitungan memakai hitung_kapasitas() dari kapasitas.py, jadi otomatis ikut bila tabel PKJI diubah.
"""
import numpy as np
import pandas as pd

from analisis import BATAS_DJ, rentang_lebar, skala_maks
from kapasitas import KELAS_HS, hitung_kapasitas

# Urutan dari paling mendesak ke paling aman
PRIORITAS = [("Mendesak", "DJ > 1,00"), ("Perlu perbaikan", "0,85 < DJ ≤ 1,00"),
             ("Pantau", "0,74 < DJ ≤ 0,85"), ("Aman", "DJ ≤ 0,74")]


def kategori_prioritas(dj):
    if dj > 1.0:
        return "Mendesak"
    if dj > BATAS_DJ:
        return "Perlu perbaikan"
    if dj > 0.74:
        return "Pantau"
    return "Aman"


def _dj(param):
    try:
        return float(hitung_kapasitas(**param)["DJ"])
    except ValueError:
        return float("nan")


# ------------------------------------------------------------
# Cadangan kapasitas dan volume maksimum
# ------------------------------------------------------------
def cadangan(param, h=None):
    """Berapa arus lagi yang masih tertampung sebelum DJ mencapai batas (bernilai negatif bila sudah lewat).

    q_maks dan selisih dalam smp/jam; faktor, persen, kr, kb, sm dalam kend/jam bila ketiganya
    naik atau turun dengan perbandingan sama.
    """
    h = h or hitung_kapasitas(**param)
    q_maks = BATAS_DJ * h["C"]
    faktor = skala_maks(param) if h["Q"] > 0 else None  # eksak: emp berubah mendadak di ambang arus
    out = {"q_maks": q_maks, "selisih": q_maks - h["Q"], "faktor": faktor,
           "persen": (faktor - 1) * 100 if faktor is not None else None}
    for k in ("kr", "kb", "sm"):  # volume tiap jenis bila semuanya diskalakan sama
        out[k] = param[k] * faktor if faktor is not None else None
    return out


# ------------------------------------------------------------
# Sensitivitas
# ------------------------------------------------------------
def _geser_kelas(kelas, langkah):
    i = min(max(KELAS_HS.index(kelas) + langkah, 0), len(KELAS_HS) - 1)
    return KELAS_HS[i]


def sensitivitas(param, persen=10.0, d_bahu=0.5, d_split=10.0):
    """Pengaruh perubahan satu variabel (variabel lain tetap) terhadap DJ.

    Mengembalikan (tabel, DJ dasar). Kolom: Variabel, Perubahan A, DJ A, Perubahan B, DJ B, Ayunan.
    A = variabel diturunkan satu langkah, B = dinaikkan satu langkah. Diurutkan dari ayunan DJ terbesar.
    """
    f = persen / 100.0
    p = param
    kasus = [
        ("Volume lalu lintas", f"-{persen:.0f}%", {k: p[k] * (1 - f) for k in ("kr", "kb", "sm")},
         f"+{persen:.0f}%", {k: p[k] * (1 + f) for k in ("kr", "kb", "sm")}),
        ("Lebar jalur", f"-{persen:.0f}%", {"lebar_total": max(p["lebar_total"] * (1 - f), 0.1)},
         f"+{persen:.0f}%", {"lebar_total": p["lebar_total"] * (1 + f)}),
        ("Lebar bahu / jarak kereb", f"-{d_bahu:g} m", {"lebar_hs": max(p["lebar_hs"] - d_bahu, 0.0)},
         f"+{d_bahu:g} m", {"lebar_hs": p["lebar_hs"] + d_bahu}),
        ("Arus arah terbesar", f"-{d_split:g} poin", {"split": max(p["split"] - d_split, 50.0)},
         f"+{d_split:g} poin", {"split": min(p["split"] + d_split, 100.0)}),
        ("Kelas hambatan samping", "1 kelas lebih rendah", {"kelas_hs": _geser_kelas(p["kelas_hs"], -1)},
         "1 kelas lebih tinggi", {"kelas_hs": _geser_kelas(p["kelas_hs"], +1)}),
    ]
    dj0 = _dj(p)
    baris = []
    for nama, ta, ua, tb, ub in kasus:
        a, b = _dj({**p, **ua}), _dj({**p, **ub})
        ayun = np.nanmax([a, b, dj0]) - np.nanmin([a, b, dj0])
        baris.append([nama, ta, a, tb, b, ayun])
    df = pd.DataFrame(baris, columns=["Variabel", "Perubahan A", "DJ A", "Perubahan B", "DJ B", "Ayunan"])
    return df.sort_values("Ayunan", ascending=False).reset_index(drop=True), dj0


# ------------------------------------------------------------
# Peta panas: lebar jalur x skala volume
# ------------------------------------------------------------
def peta_panas(param, n_lebar=9, skala=(0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)):
    """DataFrame DJ; baris = skala volume terhadap eksisting, kolom = lebar jalur total (m)."""
    awal, akhir = rentang_lebar(param["tipe"])
    lebar = np.round(np.linspace(awal, akhir, n_lebar), 2)
    grid = []
    for s in skala:
        baris = []
        for w in lebar:
            baris.append(_dj({**param, "lebar_total": float(w),
                              **{k: param[k] * s for k in ("kr", "kb", "sm")}}))
        grid.append(baris)
    return pd.DataFrame(grid, index=list(skala), columns=list(lebar))


# ------------------------------------------------------------
# Rekomendasi otomatis
# ------------------------------------------------------------
def rekomendasi(param, h, sens, w_min=None):
    """Daftar kalimat saran berdasarkan hasil, sensitivitas, dan lebar minimum."""
    def fi(v, nd=0):
        s = f"{v:,.{nd}f}"
        return s.replace(",", "\0").replace(".", ",").replace("\0", ".")

    out = []
    cad = cadangan(param, h)
    if h["DJ"] <= BATAS_DJ:
        if cad["persen"] is not None:
            out.append(f"Jalan masih memenuhi. Arus dapat naik sekitar {fi(cad['persen'])}% "
                       f"(hingga {fi(cad['q_maks'])} smp/jam) sebelum DJ mencapai 0,85.")
        if h["DJ"] > 0.74:
            out.append(f"DJ sudah dekat batas (tingkat pelayanan {h['LOS']}). Mulai rencanakan penanganan dan pantau volume.")
    else:
        out.append(f"Arus melebihi batas sekitar {fi(-cad['persen'])}%. Perlu menurunkan arus "
                   f"atau menaikkan kapasitas.")
        if w_min is not None and w_min > param["lebar_total"] + 1e-9:
            out.append(f"Pelebaran jalur menjadi {fi(w_min, 2)} m (tambah {fi(w_min - param['lebar_total'], 2)} m) "
                       f"cukup untuk membuat DJ ≤ 0,85.")
        elif w_min is None:
            out.append("Pelebaran dalam rentang tabel belum cukup. Pertimbangkan menambah lajur "
                       "atau manajemen lalu lintas.")
    if len(sens) and sens.iloc[0]["Ayunan"] > 1e-9:
        t = sens.iloc[0]
        out.append(f"Variabel paling berpengaruh pada DJ: {t['Variabel'].lower()} "
                   f"(ayunan DJ {fi(t['Ayunan'], 3)} pada perubahan yang diuji).")
    if h["FC_HS"] < 0.9:
        out.append("Hambatan samping memotong kapasitas cukup besar. Penertiban parkir tepi jalan atau "
                   "pedagang kaki lima dapat menaikkan C tanpa pelebaran.")
    return out
