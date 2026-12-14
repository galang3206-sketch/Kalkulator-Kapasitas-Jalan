# Kalkulator Kapasitas Jalan Perkotaan (PKJI)

Aplikasi web (Streamlit) untuk menghitung kapasitas (C), derajat kejenuhan (DJ), dan tingkat pelayanan (LOS)
jalan perkotaan tipe 2/2 TT, 4/2 TT, dan 4/2 T berdasarkan Pedoman Kapasitas Jalan Indonesia (PKJI).

Dibuat untuk mata kuliah Aplikasi Komputer, Program Studi Teknik Sipil.

## Fitur

| Tab | Isi |
|---|---|
| Kalkulator | Hitung satu ruas, rincian, langkah perhitungan berangka, grafik, unduh laporan PDF dan Excel, simpan/muat kasus (JSON) |
| Skenario perbaikan | Bandingkan pelebaran jalur, pelebaran bahu, dan penurunan hambatan samping; hitung lebar jalur minimum agar DJ ≤ 0,85 |
| Proyeksi | DJ tahun demi tahun dengan pertumbuhan lalu lintas (laju bisa berbeda tiap jenis kendaraan); tahun jalan mulai jenuh |
| Analisis lanjutan | Cadangan kapasitas dan volume maksimum, sensitivitas (tornado), peta panas lebar jalur × volume, rekomendasi |
| Faktor lingkungan | Cuaca, permukaan, tikungan, pencahayaan, ketinggian sebagai pengali kapasitas (asumsi what-if, bukan angka PKJI) |
| Rute & elevasi | Unggah GPX/CSV, kelandaian, arah mata angin, DJ per segmen dengan tambahan emp KB di tanjakan (asumsi) |
| Perbandingan ruas | Simpan beberapa ruas, bandingkan DJ dan prioritas penanganan, simpan/muat daftar (CSV) |
| Jam puncak | Unggah data survei per 15 menit, cari jam puncak dan PHF |
| Banyak ruas | Hitung banyak ruas sekaligus dari CSV atau Excel |
| Teori | Rumus yang dipakai, cakupan, dan keterbatasan |

## Isi repositori

| File | Fungsi |
|---|---|
| `app.py` | Tampilan web (Streamlit) |
| `kapasitas.py` | Data tabel PKJI, rumus kapasitas, hitung banyak ruas |
| `analisis.py` | Skenario perbaikan, proyeksi, jam puncak, volume maksimum, langkah perhitungan |
| `lanjutan.py` | Cadangan kapasitas, sensitivitas, peta panas, rekomendasi |
| `faktor_lain.py` | Faktor lingkungan (asumsi what-if) |
| `rute.py` | Rute GPX/CSV, kelandaian, arah, DJ per segmen |
| `berkas.py` | Pembaca CSV/Excel (pemisah titik koma, desimal koma, BOM, nama kolom tidak peka huruf) |
| `tampilan.py` | Format angka, grafik (matplotlib `Figure`), laporan PDF |
| `ui.py` | Gaya CSS dan kartu HTML |
| `test_kapasitas.py`, `test_app.py` | Uji otomatis: perhitungan, dan halaman Streamlit end-to-end |
| `.streamlit/config.toml` | Tema (harus berada di folder `.streamlit` agar terbaca) |

## Menjalankan di komputer sendiri

```bash
pip install -r requirements.txt
streamlit run app.py
```

Uji otomatis (bukti validasi untuk laporan):

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Catatan

- Nilai tabel pada `kapasitas.py` (C0, faktor penyesuaian, emp, batas LOS) harus dicocokkan dengan edisi PKJI yang dipakai.
  Ambang emp 4/2 T dibandingkan terhadap arus **per lajur** (1050 kend/jam/lajur); ubah `EMP_BATAS_ARUS`
  dan `EMP_BATAS_PER_LAJUR` bila acuan Anda berbeda.
- Jalan luar kota, bebas hambatan, 6/2 T, dan satu arah belum tercakup.
- emp berubah mendadak di ambang arus, jadi DJ tidak selalu linear terhadap volume. Volume maksimum dan
  sensitivitas dihitung langsung dari rumus, bukan dengan skala linear.
- Skenario dan proyeksi bersifat indikatif: volume dianggap tumbuh seragam dan kapasitas tetap.
