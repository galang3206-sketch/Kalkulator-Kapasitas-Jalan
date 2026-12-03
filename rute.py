"""Rute, arah, dan elevasi (logika murni, tanpa Streamlit sehingga mudah diuji).

Alur: data rute (GPX, CSV, atau tabel jarak-elevasi) -> profil per segmen (kelandaian, arah mata angin)
-> DJ tiap segmen dengan tambahan ekivalensi kendaraan berat (KB) pada arah yang menanjak.

Catatan penting: PKJI jalan perkotaan tidak memuat faktor kelandaian. Tambahan emp KB di sini adalah ASUMSI
yang bisa diubah pengguna, bukan nilai dari tabel PKJI. Kapasitas C dihitung seperti biasa (tanpa koreksi tanjakan).
"""
import io
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from analisis import BATAS_DJ
from kapasitas import hitung_kapasitas, tingkat_pelayanan

R_BUMI = 6371008.8  # meter
ARAH8 = ["Utara", "Timur Laut", "Timur", "Tenggara", "Selatan", "Barat Daya", "Barat", "Barat Laut"]
# (batas atas |kelandaian| %, nama kelas); kelas ditentukan dengan |g| < batas atas
KELAS_LANDAI = [(3.0, "Datar"), (6.0, "Landai"), (9.0, "Sedang"), (float("inf"), "Curam")]
EMP_TAMBAH_BAWAAN = {"Datar": 0.0, "Landai": 0.3, "Sedang": 0.6, "Curam": 1.0}  # asumsi, bukan nilai PKJI
BATAS_UKURAN = 10 * 1024 * 1024
MAKS_TITIK = 200_000


# ------------------------------------------------------------
# Geometri
# ------------------------------------------------------------
def jarak_haversine(lat1, lon1, lat2, lon2):
    """Jarak lingkaran besar dalam meter (mendukung array)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2) - np.radians(lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_BUMI * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def sudut_arah(lat1, lon1, lat2, lon2):
    """Azimut awal 0-360 derajat (0 = utara, 90 = timur)."""
    p1, p2, dl = np.radians(lat1), np.radians(lat2), np.radians(lon2) - np.radians(lon1)
    y = np.sin(dl) * np.cos(p2)
    x = np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl)
    return (np.degrees(np.arctan2(y, x)) + 360.0) % 360.0


def nama_arah(derajat):
    if derajat is None or derajat != derajat:
        return "-"
    return ARAH8[int(((float(derajat) % 360.0) + 22.5) // 45) % 8]


def kelas_landai(g_abs):
    for batas, nama in KELAS_LANDAI:
        if g_abs < batas:
            return nama
    return KELAS_LANDAI[-1][1]


# ------------------------------------------------------------
# Membaca data rute
# ------------------------------------------------------------
def baca_gpx(isi):
    """Baca titik trkpt/rtept dari berkas GPX (bytes). Berkas dengan DOCTYPE/ENTITY ditolak demi keamanan."""
    if len(isi) > BATAS_UKURAN:
        raise ValueError("Berkas GPX terlalu besar (maksimum 10 MB).")
    rendah = isi.lower()
    if b"<!doctype" in rendah or b"<!entity" in rendah:
        raise ValueError("Berkas GPX ditolak karena memuat DOCTYPE/ENTITY.")
    try:
        akar = ET.fromstring(isi)
    except ET.ParseError as e:
        raise ValueError(f"Berkas GPX tidak bisa dibaca: {e}")
    baris = []
    for el in akar.iter():
        if el.tag.rsplit("}", 1)[-1] not in ("trkpt", "rtept"):
            continue
        try:
            lat, lon = float(el.get("lat")), float(el.get("lon"))
        except (TypeError, ValueError):
            continue
        ele = np.nan
        for anak in el:
            if anak.tag.rsplit("}", 1)[-1] == "ele":
                try:
                    ele = float(anak.text)
                except (TypeError, ValueError):
                    pass
        baris.append((lat, lon, ele))
        if len(baris) > MAKS_TITIK:
            raise ValueError("Titik terlalu banyak (maksimum 200.000).")
    if len(baris) < 2:
        raise ValueError("GPX harus memuat minimal 2 titik (trkpt atau rtept).")
    return pd.DataFrame(baris, columns=["lat", "lon", "elevasi"])


_ALIAS = {
    "lat": ("lat", "latitude", "lintang"),
    "lon": ("lon", "lng", "long", "longitude", "bujur"),
    "ele": ("elevasi", "ele", "elevation", "alt", "altitude", "z", "tinggi"),
    "jarak": ("jarak", "jarak_m", "distance", "dist", "chainage"),
}


def siapkan_rute(df):
    """Bakukan data rute menjadi kolom: jarak (m kumulatif), elevasi (m), serta lat dan lon bila ada."""
    d = df.copy()
    d.columns = [str(c).strip().lower() for c in d.columns]
    pilih = {k: next((c for c in alias if c in d.columns), None) for k, alias in _ALIAS.items()}
    if pilih["ele"] is None:
        raise ValueError("Kolom elevasi tidak ditemukan (nama yang dikenali: elevasi, ele, elevation, alt).")
    if len(d) > MAKS_TITIK:
        raise ValueError("Titik terlalu banyak (maksimum 200.000).")
    ele = pd.to_numeric(d[pilih["ele"]], errors="coerce")
    if pilih["lat"] and pilih["lon"]:
        out = pd.DataFrame({"lat": pd.to_numeric(d[pilih["lat"]], errors="coerce"),
                            "lon": pd.to_numeric(d[pilih["lon"]], errors="coerce"), "elevasi": ele})
        out = out.dropna(subset=["lat", "lon"]).reset_index(drop=True)
        if len(out) and (out["lat"].abs().max() > 90 or out["lon"].abs().max() > 180):
            raise ValueError("Koordinat di luar rentang (lat -90..90, lon -180..180).")
        if len(out) >= 2:
            sel = jarak_haversine(out["lat"].values[:-1], out["lon"].values[:-1],
                                  out["lat"].values[1:], out["lon"].values[1:])
            keep = np.concatenate([[True], sel > 0])  # buang titik kembar berurutan
            out = out[keep].reset_index(drop=True)
            sel = jarak_haversine(out["lat"].values[:-1], out["lon"].values[:-1],
                                  out["lat"].values[1:], out["lon"].values[1:])
            out["jarak"] = np.concatenate([[0.0], np.cumsum(sel)])
    elif pilih["jarak"]:
        out = pd.DataFrame({"jarak": pd.to_numeric(d[pilih["jarak"]], errors="coerce"), "elevasi": ele})
        out = out.dropna(subset=["jarak"]).sort_values("jarak").drop_duplicates("jarak").reset_index(drop=True)
        if len(out):
            out["jarak"] = out["jarak"] - out["jarak"].iloc[0]
    else:
        raise ValueError("Perlu kolom lat dan lon, atau kolom jarak (meter dari titik A).")
    if len(out) < 2:
        raise ValueError("Minimal 2 titik yang valid.")
    out["elevasi"] = out["elevasi"].interpolate(limit_direction="both")
    if out["elevasi"].isna().any():
        raise ValueError("Tidak ada nilai elevasi yang valid.")
    if out["jarak"].iloc[-1] <= 0:
        raise ValueError("Panjang rute nol. Periksa koordinat atau kolom jarak.")
    return out


def baca_rute(nama_berkas, isi):
    """Baca berkas unggahan (GPX atau CSV) menjadi tabel rute baku."""
    if nama_berkas.lower().endswith(".gpx"):
        return siapkan_rute(baca_gpx(isi))
    if len(isi) > BATAS_UKURAN:
        raise ValueError("Berkas terlalu besar (maksimum 10 MB).")
    try:
        df = pd.read_csv(io.BytesIO(isi), sep=None, engine="python")  # mengenali koma maupun titik koma
    except Exception as e:
        raise ValueError(f"CSV tidak bisa dibaca: {e}")
    return siapkan_rute(df)


# ------------------------------------------------------------
# Profil per segmen
# ------------------------------------------------------------
def segmentasi(rute, interval=100.0, jendela=3):
    """Bagi rute menjadi segmen sama panjang (sekitar `interval` m) dan hitung kelandaian dan arah.

    Elevasi diinterpolasi lalu dihaluskan dengan rata-rata bergerak `jendela` titik (1 = tanpa penghalusan),
    karena elevasi GPS biasanya berderau.
    """
    d = rute["jarak"].to_numpy(float)
    total = d[-1]
    n = max(int(np.ceil(total / float(interval))), 1)
    titik = np.linspace(0.0, total, n + 1)
    z = np.interp(titik, d, rute["elevasi"].to_numpy(float))
    if jendela and jendela > 1:
        z = pd.Series(z).rolling(int(jendela), center=True, min_periods=1).mean().to_numpy()
    ada_koordinat = "lat" in rute.columns
    if ada_koordinat:
        lat = np.interp(titik, d, rute["lat"].to_numpy(float))
        lon = np.interp(titik, d, rute["lon"].to_numpy(float))
        arah = sudut_arah(lat[:-1], lon[:-1], lat[1:], lon[1:])
    else:
        lat = lon = np.full(n + 1, np.nan)
        arah = np.full(n, np.nan)
    panjang = np.diff(titik)
    seg = pd.DataFrame({
        "Segmen": np.arange(1, n + 1), "Dari (km)": titik[:-1] / 1000, "Sampai (km)": titik[1:] / 1000,
        "Panjang (m)": panjang, "Elevasi awal (m)": z[:-1], "Elevasi akhir (m)": z[1:],
        "Kelandaian (%)": np.diff(z) / panjang * 100, "Arah (°)": arah,
        "Arah mata angin": [nama_arah(a) for a in arah],
        "lat0": lat[:-1], "lon0": lon[:-1], "lat1": lat[1:], "lon1": lon[1:],
    })
    return seg


# ------------------------------------------------------------
# DJ per segmen
# ------------------------------------------------------------
def analisis_rute(param, seg, searah=True, emp_tambah=None, faktor_c=1.0):
    """DJ tiap segmen dengan tambahan emp KB pada arah menanjak.

    searah=True  : arah dominan (arus terbesar, `split` %) searah rute, yaitu A -> B.
    searah=False : arah dominan berlawanan, yaitu B -> A.
    faktor_c     : pengali kapasitas dari faktor lingkungan (cuaca, permukaan, dll); 1,0 berarti tanpa koreksi.
    Segmen yang menanjak untuk A -> B (kelandaian > 0) menaikkan arus ekivalen KB milik arah A -> B;
    segmen yang menurun untuk A -> B menanjak bagi B -> A, sehingga KB arah B -> A yang terkena tambahan.
    """
    if faktor_c <= 0:
        raise ValueError("faktor_c harus positif")
    emp = {**EMP_TAMBAH_BAWAAN, **(emp_tambah or {})}
    h = hitung_kapasitas(**param)
    c, q = h["C"] * faktor_c, h["Q"]  # faktor_c: pengali C dari faktor lingkungan (1,0 = tanpa)
    porsi_ab = param["split"] / 100.0 if searah else 1 - param["split"] / 100.0
    baris = []
    for g in seg["Kelandaian (%)"]:
        kelas = kelas_landai(abs(g))
        if g > 0:
            porsi, arah_naik = porsi_ab, "A → B"
        elif g < 0:
            porsi, arah_naik = 1 - porsi_ab, "B → A"
        else:
            porsi, arah_naik = 0.0, "-"
        kb_naik = param["kb"] * porsi
        qs = q + kb_naik * emp[kelas]
        dj = qs / c
        baris.append((kelas, arah_naik, kb_naik, qs, c, dj, tingkat_pelayanan(dj),
                      "Memenuhi" if dj <= BATAS_DJ else "Tidak memenuhi"))
    ekstra = pd.DataFrame(baris, columns=["Kelas", "Arah tanjakan", "KB di tanjakan (kend/jam)", "Q (smp/jam)",
                                          "C (smp/jam)", "DJ", "LOS", "Status"])
    return pd.concat([seg.reset_index(drop=True), ekstra], axis=1)


def bandingkan_arah(param, seg, emp_tambah=None, faktor_c=1.0):
    """Bandingkan dua pilihan arah dominan: DJ maksimum, DJ rata-rata (berbobot panjang), dan panjang yang tidak memenuhi."""
    baris = []
    for nama, searah in (("A → B", True), ("B → A", False)):
        r = analisis_rute(param, seg, searah, emp_tambah, faktor_c)
        tidak = r.loc[r["DJ"] > BATAS_DJ, "Panjang (m)"].sum()
        total = r["Panjang (m)"].sum()
        baris.append((nama, r["DJ"].max(), float(np.average(r["DJ"], weights=r["Panjang (m)"])),
                      tidak, tidak / total * 100))
    return pd.DataFrame(baris, columns=["Arah dominan", "DJ maks", "DJ rata-rata", "Tidak memenuhi (m)",
                                        "Tidak memenuhi (%)"])


def ringkas_rute(hasil):
    """Angka ringkasan rute dari tabel hasil analisis_rute."""
    g = hasil["Kelandaian (%)"]
    pjg = hasil["Panjang (m)"]
    total = float(pjg.sum())
    z = np.concatenate([hasil["Elevasi awal (m)"].values, hasil["Elevasi akhir (m)"].values[-1:]])
    dz = np.diff(z)
    out = {
        "panjang": total, "z_min": float(z.min()), "z_maks": float(z.max()),
        "beda_tinggi": float(z.max() - z.min()), "naik_total": float(dz[dz > 0].sum()),
        "turun_total": float(-dz[dz < 0].sum()), "g_maks_naik": float(max(g.max(), 0.0)),
        "g_maks_turun": float(min(g.min(), 0.0)), "g_rata_abs": float(np.average(g.abs(), weights=pjg)),
    }
    i = int(hasil["DJ"].idxmax())
    out.update(dj_maks=float(hasil.loc[i, "DJ"]), kritis_dari=float(hasil.loc[i, "Dari (km)"]),
               kritis_sampai=float(hasil.loc[i, "Sampai (km)"]),
               tidak_m=float(pjg[hasil["DJ"] > BATAS_DJ].sum()))
    out["tidak_persen"] = out["tidak_m"] / total * 100
    out.update(arah_ab=None, nama_ab=None, arah_ba=None, nama_ba=None, kelokan=None)
    if hasil["lat0"].notna().all():
        lurus = float(jarak_haversine(hasil["lat0"].iloc[0], hasil["lon0"].iloc[0],
                                      hasil["lat1"].iloc[-1], hasil["lon1"].iloc[-1]))
        if lurus > 1.0:
            ab = float(sudut_arah(hasil["lat0"].iloc[0], hasil["lon0"].iloc[0],
                                  hasil["lat1"].iloc[-1], hasil["lon1"].iloc[-1]))
            ba = (ab + 180.0) % 360.0
            out.update(arah_ab=ab, nama_ab=nama_arah(ab), arah_ba=ba, nama_ba=nama_arah(ba), kelokan=total / lurus)
    return out


# ------------------------------------------------------------
# Rute contoh (sintetis)
# ------------------------------------------------------------
def contoh_rute(n=46, langkah=80.0, lat0=-7.45, lon0=110.22):
    """Rute buatan: menuju timur laut, berkelok, menanjak lalu menurun. Bukan jalan nyata."""
    t = np.linspace(0, 1, n)
    azimut = np.radians(45 + 38 * np.sin(2 * np.pi * t))
    lat, lon = [lat0], [lon0]
    for a in azimut[:-1]:
        lat.append(lat[-1] + np.degrees(langkah * np.cos(a) / R_BUMI))
        lon.append(lon[-1] + np.degrees(langkah * np.sin(a) / (R_BUMI * np.cos(np.radians(lat[-1])))))
    sig = lambda x, k: 1 / (1 + np.exp(-k * x))
    ele = 400 + 120 * sig(t - 0.33, 14) - 85 * sig(t - 0.72, 16)
    return pd.DataFrame({"lat": lat, "lon": lon, "elevasi": np.round(ele, 1)})
