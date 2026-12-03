"""Faktor lingkungan di luar PKJI (skenario what-if; logika murni, tanpa Streamlit).

PKJI jalan perkotaan hanya memuat faktor lebar jalur, pemisahan arah, hambatan samping, dan ukuran kota.
Cuaca, kondisi permukaan, tikungan, pencahayaan, dan ketinggian TIDAK ada di tabel PKJI. Nilai di bawah adalah
ASUMSI INDIKATIF (pengali kapasitas C) yang harus disesuaikan dengan acuan atau data lokal; aplikasi membiarkan
pengguna mengubah semuanya. Pengaruh kelandaian ada di rute.py (tab Rute & elevasi).
"""
import numpy as np
import pandas as pd

from analisis import BATAS_DJ
from kapasitas import hitung_kapasitas, tingkat_pelayanan

# kategori -> {kondisi: pengali kapasitas}. Kondisi pertama = acuan (1,00).
KATEGORI = {
    "Cuaca": {"Cerah / kering": 1.00, "Hujan ringan": 0.93, "Hujan lebat": 0.80},
    "Permukaan jalan": {"Baik": 1.00, "Bergelombang / banyak tambalan": 0.95, "Rusak / berlubang": 0.88},
    "Alinyemen horizontal": {"Lurus": 1.00, "Tikungan landai": 0.98, "Tikungan sedang": 0.95, "Tikungan tajam": 0.90},
    "Pencahayaan": {"Siang hari": 1.00, "Malam, penerangan baik": 0.97, "Malam, tanpa penerangan": 0.90},
}
AMBANG_MDPL = 1000.0
TURUN_PER_100M_BAWAAN = 0.5  # persen per 100 m di atas AMBANG_MDPL (asumsi)
FAKTOR_MIN, FAKTOR_MAKS = 0.30, 1.20


def faktor_ketinggian(mdpl, turun_persen=TURUN_PER_100M_BAWAAN):
    """Pengali kapasitas karena ketinggian: 1,00 sampai ambang, lalu turun linear (asumsi)."""
    if mdpl < 0 or turun_persen < 0:
        raise ValueError("Ketinggian dan penurunan tidak boleh negatif")
    lebih = max(mdpl - AMBANG_MDPL, 0.0) / 100.0
    return max(1.0 - turun_persen / 100.0 * lebih, FAKTOR_MIN)


def faktor_baris(pilihan, nilai_ubah=None, mdpl=0.0, turun_persen=TURUN_PER_100M_BAWAAN):
    """Tabel faktor aktif: Kategori, Kondisi, Faktor. nilai_ubah menimpa nilai bawaan per kategori."""
    nilai_ubah = nilai_ubah or {}
    baris = []
    for kat, opsi in KATEGORI.items():
        kondisi = pilihan.get(kat, next(iter(opsi)))
        if kondisi not in opsi:
            raise ValueError(f"Kondisi '{kondisi}' tidak dikenal untuk {kat}")
        f = float(nilai_ubah.get(kat) if nilai_ubah.get(kat) is not None else opsi[kondisi])
        if not FAKTOR_MIN <= f <= FAKTOR_MAKS:
            raise ValueError(f"Faktor {kat} harus antara {FAKTOR_MIN} dan {FAKTOR_MAKS}")
        baris.append((kat, kondisi, f))
    baris.append(("Ketinggian", f"{mdpl:,.0f} mdpl".replace(",", "."), faktor_ketinggian(mdpl, turun_persen)))
    return pd.DataFrame(baris, columns=["Kategori", "Kondisi", "Faktor"])


def faktor_gabungan(df):
    return float(np.prod(df["Faktor"].values))


def terapkan(param, f):
    """DJ dasar (PKJI) dan DJ setelah kapasitas dikalikan faktor gabungan f."""
    h = hitung_kapasitas(**param)
    c1 = h["C"] * f
    dj1 = h["Q"] / c1
    return {"faktor": f, "C0": h["C"], "C1": c1, "Q": h["Q"], "DJ0": h["DJ"], "DJ1": dj1,
            "LOS0": h["LOS"], "LOS1": tingkat_pelayanan(dj1),
            "q_maks0": BATAS_DJ * h["C"], "q_maks1": BATAS_DJ * c1}


def dampak_per_faktor(param, df):
    """DJ bila hanya satu faktor yang berlaku, lalu semuanya sekaligus."""
    h = hitung_kapasitas(**param)
    def baris(nama, kondisi, f):
        dj = h["Q"] / (h["C"] * f)
        return (nama, kondisi, f, h["C"] * f, dj, dj - h["DJ"])
    out = [baris("Kondisi dasar (PKJI)", "-", 1.0)]
    out += [baris(r.Kategori, r.Kondisi, r.Faktor) for r in df.itertuples()]
    out.append(baris("Semua faktor", "gabungan", faktor_gabungan(df)))
    return pd.DataFrame(out, columns=["Faktor", "Kondisi", "Pengali C", "C (smp/jam)", "DJ", "Selisih DJ"])


def toleransi(param):
    """Pengali C terkecil agar jalan masih memenuhi (DJ <= batas), dan penurunan maksimum yang dapat ditoleransi."""
    h = hitung_kapasitas(**param)
    f_min = h["Q"] / (BATAS_DJ * h["C"])
    return {"f_min": f_min, "turun_maks_persen": (1 - f_min) * 100}


def matriks_cuaca_permukaan(param, df):
    """DJ untuk tiap kombinasi cuaca x permukaan (nilai bawaan tabel), faktor lain mengikuti tabel aktif df."""
    h = hitung_kapasitas(**param)
    lain = float(np.prod(df.loc[~df["Kategori"].isin(["Cuaca", "Permukaan jalan"]), "Faktor"].values))
    cuaca, permukaan = KATEGORI["Cuaca"], KATEGORI["Permukaan jalan"]
    grid = [[h["Q"] / (h["C"] * fc * fp * lain) for fp in permukaan.values()] for fc in cuaca.values()]
    return pd.DataFrame(grid, index=list(cuaca), columns=list(permukaan))


def rekomendasi_faktor(param, r, tol):
    """Kalimat saran dari hasil faktor lingkungan."""
    def fi(v, nd=0):
        return f"{v:,.{nd}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
    out = []
    if r["DJ0"] <= BATAS_DJ < r["DJ1"]:
        out.append(f"Jalan memenuhi pada kondisi dasar (DJ {fi(r['DJ0'], 3)}) tetapi tidak memenuhi dengan faktor yang dipilih "
                   f"(DJ {fi(r['DJ1'], 3)}). Kondisi lingkungan menjadi penentu pada ruas ini.")
    elif r["DJ1"] > BATAS_DJ:
        out.append(f"DJ tetap di atas 0,85 (kondisi dasar {fi(r['DJ0'], 3)}, dengan faktor {fi(r['DJ1'], 3)}).")
    else:
        out.append(f"Jalan masih memenuhi dengan faktor yang dipilih (DJ {fi(r['DJ1'], 3)}).")
    if tol["f_min"] <= 1.0:
        out.append(f"Jalan tetap memenuhi selama kapasitas tidak turun lebih dari sekitar {fi(tol['turun_maks_persen'])}% "
                   f"dari nilai PKJI (pengali gabungan minimal {fi(tol['f_min'], 2)}).")
    else:
        out.append("Pada kondisi dasar pun jalan sudah tidak memenuhi, sehingga faktor lingkungan hanya memperburuk.")
    return out
