"""Membaca tabel unggahan (CSV atau Excel) dengan toleran terhadap kebiasaan di Indonesia.

Excel berbahasa Indonesia menyimpan CSV dengan pemisah titik koma dan koma desimal, serta sering menambahkan
BOM UTF-8. Modul ini mengenali pemisah otomatis, memperlakukan koma sebagai desimal bila pemisah kolom bukan
koma, dan menyamakan nama kolom (huruf besar/kecil dan spasi tidak dipersoalkan). Tanpa Streamlit.
"""
import io

import pandas as pd

BATAS_UKURAN = 10 * 1024 * 1024
BATAS_BARIS = 20_000


def _decode(isi):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return isi.decode(enc)
        except UnicodeDecodeError:
            continue
    return isi.decode("latin-1")


def _pemisah(teks):
    """Pemisah kolom yang paling sering muncul pada baris pertama yang tidak kosong."""
    baris = next((b for b in teks.splitlines() if b.strip()), "")
    hitung = {sep: baris.count(sep) for sep in (",", ";", "\t")}
    sep = max(hitung, key=hitung.get)
    return sep if hitung[sep] else ","


def baca_tabel(nama_berkas, isi):
    """Baca CSV atau XLSX (bytes) menjadi DataFrame. Galat dilaporkan sebagai ValueError berbahasa Indonesia."""
    if len(isi) > BATAS_UKURAN:
        raise ValueError("Berkas terlalu besar (maksimum 10 MB).")
    nama = str(nama_berkas).lower()
    try:
        if nama.endswith((".xlsx", ".xlsm")):
            df = pd.read_excel(io.BytesIO(isi))
        else:
            teks = _decode(isi)
            sep = _pemisah(teks)
            df = pd.read_csv(io.StringIO(teks), sep=sep, decimal="," if sep != "," else ".",
                             skip_blank_lines=True)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"Berkas tidak bisa dibaca: {e}") from e
    if df.empty:
        raise ValueError("Berkas tidak memuat baris data.")
    if len(df) > BATAS_BARIS:
        raise ValueError(f"Baris terlalu banyak (maksimum {BATAS_BARIS:,}).".replace(",", "."))
    return df


def samakan_kolom(df, kolom_baku):
    """Ganti nama kolom agar cocok dengan kolom_baku tanpa memedulikan huruf besar/kecil dan spasi di tepi."""
    peta = {k.strip().lower(): k for k in kolom_baku}
    out = df.copy()
    out.columns = [peta.get(str(c).strip().lower(), str(c).strip()) for c in out.columns]
    return out
