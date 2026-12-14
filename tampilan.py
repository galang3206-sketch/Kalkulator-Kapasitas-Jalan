"""Format angka Indonesia, grafik, dan laporan PDF.

Gaya grafik: satu warna aksen (biru), abu-abu untuk konteks, garis batas
putus-putus, nilai dilabeli langsung, dan latar terang agar terbaca di tema
terang maupun gelap Streamlit.

Semua grafik dibuat dengan matplotlib.figure.Figure (bukan pyplot) sehingga aman dipakai banyak sesi
Streamlit sekaligus: pyplot menyimpan status global yang tidak aman antar-thread dan bocor memori
bila figure lupa ditutup.
"""
import datetime
import io
import textwrap

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

from analisis import BATAS_DJ, NAMA_KUSTOM, interpretasi  # noqa: E402
from kapasitas import KELAS_HS, hitung_kapasitas  # noqa: E402
from lanjutan import cadangan, peta_panas, sensitivitas  # noqa: E402
import ui  # noqa: E402

# ---- Palet (nilai tervalidasi, lihat catatan di akhir berkas) ----
PERMUKAAN = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
REDUP = "#898781"
GRID = "#e1e0d9"
SUMBU = "#c3c2b7"
BIRU = "#2a78d6"      # seri 1
ORANYE = "#eb6834"    # seri 2

matplotlib.rcParams.update({
    "figure.facecolor": PERMUKAAN, "axes.facecolor": PERMUKAAN, "savefig.facecolor": PERMUKAAN,
    "text.color": TINTA, "axes.labelcolor": TINTA_2, "axes.edgecolor": SUMBU,
    "xtick.color": TINTA_2, "ytick.color": TINTA_2, "font.size": 9,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


# ------------------------------------------------------------
# Format angka (titik ribuan, koma desimal)
# ------------------------------------------------------------
def fmt_id(v, nd=0):
    s = f"{v:,.{nd}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".")


def format_df(df, desimal):
    """Salinan df dengan kolom tertentu diubah jadi teks berformat Indonesia.

    desimal: {nama_kolom: jumlah_desimal}. Nilai kosong tetap kosong.
    """
    out = df.copy()
    for kolom, nd in desimal.items():
        if kolom in out.columns:
            out[kolom] = out[kolom].map(lambda v, nd=nd: "" if v != v or v is None else fmt_id(v, nd))
    return out


def format_rincian(df):
    out = df.copy()

    def fmt(r):
        v = r["Nilai"]
        if isinstance(v, str):
            return v
        return fmt_id(v, 0) if r["Satuan"] == "smp/jam" else fmt_id(v, 3)

    out["Nilai"] = out.apply(fmt, axis=1)
    return out


def styler_status(df, kolom="Status"):
    """Warnai kolom status (hijau = memenuhi, merah = tidak) dan kolom Prioritas bila ada."""
    if kolom not in df.columns:
        return df

    def warna(v):
        if v == "Memenuhi":
            return "background-color:#e9f6e9;color:#006300;font-weight:600"
        if v == "Tidak memenuhi":
            return "background-color:#fbeaea;color:#a82727;font-weight:600"
        return ""

    def warna_prioritas(v):
        return {"Mendesak": "background-color:#fbeaea;color:#a82727;font-weight:600",
                "Perlu perbaikan": "background-color:#fdf0e6;color:#9a4a12;font-weight:600",
                "Pantau": "background-color:#fff8e1;color:#7a5b00;font-weight:600",
                "Aman": "background-color:#e9f6e9;color:#006300;font-weight:600"}.get(v, "")

    try:
        sty = df.style
        terapkan = getattr(sty, "map", None) or sty.applymap  # pandas >= 2.1 memakai map
        sty = terapkan(warna, subset=[kolom])
        if "Prioritas" in df.columns:
            sty = (getattr(sty, "map", None) or sty.applymap)(warna_prioritas, subset=["Prioritas"])
        return sty
    except Exception:
        return df


# ------------------------------------------------------------
# Gaya dasar sumbu
# ------------------------------------------------------------
def _gaya(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(SUMBU)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)
    ax.grid(axis=grid, color=GRID, linewidth=0.8)


def _garis_batas(ax, nilai, label, arah="v", **kw):
    """Garis batas putus-putus dengan label langsung."""
    if arah == "v":
        ax.axvline(nilai, color=TINTA_2, linestyle=(0, (4, 3)), linewidth=1.2, zorder=2)
        ax.text(nilai, 1.01, label, transform=ax.get_xaxis_transform(), ha="center",
                va="bottom", fontsize=8, color=TINTA_2, **kw)
    else:
        ax.axhline(nilai, color=TINTA_2, linestyle=(0, (4, 3)), linewidth=1.2, zorder=2)
        ax.text(0.99, nilai, label, transform=ax.get_yaxis_transform(), ha="right",
                va="bottom", fontsize=8, color=TINTA_2, **kw)


def _label_nilai(ax, x, y, teks):
    """Label di ujung batang horizontal; latar permukaan agar garis batas tidak menembus teks."""
    ax.annotate(teks, (x, y), xytext=(6, 0), textcoords="offset points", va="center", ha="left",
                fontsize=8.5, zorder=5, bbox=dict(facecolor=PERMUKAAN, edgecolor="none", pad=1.5))


# ------------------------------------------------------------
# Grafik kalkulator (dua panel)
# ------------------------------------------------------------
def _panel_q_c(ax, h):
    nilai = [h["C"], h["Q"]]
    batang = ax.bar(["Kapasitas C", "Arus Q"], nilai, color=[BIRU, ORANYE], width=0.5, zorder=3)
    for b, v in zip(batang, nilai):
        ax.text(b.get_x() + b.get_width() / 2, v, fmt_id(v), ha="center", va="bottom", fontsize=9)
    batas = BATAS_DJ * h["C"]
    _garis_batas(ax, batas, f"Batas arus 0,85 C = {fmt_id(batas)}", arah="h")
    ax.set_ylim(0, max(nilai) * 1.18)
    ax.set_ylabel("smp/jam")
    ax.set_title(f"Arus dan kapasitas (DJ = {fmt_id(h['DJ'], 3)})")
    _gaya(ax, "y")
    # Legenda di kanan atas: batang Q lebih pendek sehingga tidak menutupi label nilai
    ax.legend(handles=[Patch(color=BIRU, label="Kapasitas C"), Patch(color=ORANYE, label="Arus Q")],
              frameon=False, loc="upper right", fontsize=8, bbox_to_anchor=(1.0, 0.9))


def _panel_hs(ax, h, param):
    kapasitas = []
    for k in KELAS_HS:
        p = dict(param)
        p["kelas_hs"] = k
        kapasitas.append(hitung_kapasitas(**p)["C"])
    x = range(len(KELAS_HS))
    ax.plot(x, kapasitas, color=BIRU, linewidth=2, marker="o", markersize=8,
            markeredgecolor=PERMUKAAN, markeredgewidth=2, zorder=3)
    sekarang = KELAS_HS.index(param["kelas_hs"])
    ax.annotate(f"Kondisi saat ini\n{fmt_id(kapasitas[sekarang])} smp/jam",
                (sekarang, kapasitas[sekarang]), textcoords="offset points", xytext=(0, 14),
                ha="center", fontsize=8, color=TINTA, arrowprops=dict(arrowstyle="-", color=REDUP))
    c_min = h["Q"] / BATAS_DJ
    _garis_batas(ax, c_min, f"C minimum agar DJ = 0,85: {fmt_id(c_min)}", arah="h")
    ax.set_xticks(list(x))
    ax.set_xticklabels(KELAS_HS, rotation=20, ha="right")
    bawah = min(min(kapasitas), c_min)
    atas = max(max(kapasitas), c_min)
    ax.set_ylim(bawah - 0.15 * (atas - bawah + 1), atas + 0.3 * (atas - bawah + 1))
    ax.set_ylabel("Kapasitas C (smp/jam)")
    ax.set_title("Pengaruh hambatan samping terhadap kapasitas")
    _gaya(ax, "y")


def buat_grafik(h, param):
    fig = Figure(figsize=(11, 4.2))
    ax = fig.subplots(1, 2)
    _panel_q_c(ax[0], h)
    _panel_hs(ax[1], h, param)
    fig.tight_layout()
    return fig


# ------------------------------------------------------------
# Grafik skenario, proyeksi, perbandingan, jam puncak
# ------------------------------------------------------------
def grafik_skenario(df):
    n = len(df)
    fig = Figure(figsize=(9, 0.55 * n + 1.4))
    ax = fig.subplots()
    nama = ["\n".join(textwrap.wrap(s, 38)) for s in df["Skenario"]]
    y = list(range(n))[::-1]
    warna = [REDUP if s == "Kondisi eksisting" else ORANYE if s == NAMA_KUSTOM else BIRU
             for s in df["Skenario"]]
    ax.barh(y, df["DJ"], color=warna, height=0.55, zorder=3)
    for yi, dj, st_ in zip(y, df["DJ"], df["Status"]):
        _label_nilai(ax, dj, yi, f"{fmt_id(dj, 3)} ({st_.lower()})")
    ax.set_yticks(y)
    ax.set_yticklabels(nama)
    _garis_batas(ax, BATAS_DJ, "Batas DJ = 0,85", arah="v")
    ax.set_xlim(0, max(1.0, df["DJ"].max() * 1.45))
    ax.set_xlabel("Derajat kejenuhan (DJ)")
    _gaya(ax, "x")
    legenda = [Patch(color=REDUP, label="Kondisi eksisting"), Patch(color=BIRU, label="Skenario perbaikan")]
    if NAMA_KUSTOM in set(df["Skenario"]):
        legenda.append(Patch(color=ORANYE, label=NAMA_KUSTOM))
    ax.legend(handles=legenda, frameon=False, loc="lower right", fontsize=8)
    fig.tight_layout()
    return fig


def _tandai_jenuh(ax, df, tahun, warna, offset, ha):
    dj = float(df.loc[df["Tahun ke-"] == tahun, "DJ"].iloc[0])
    ax.plot([tahun], [dj], marker="o", markersize=9, color=warna,
            markeredgecolor=PERMUKAAN, markeredgewidth=2, zorder=4)
    ax.annotate(f"Tahun ke-{tahun}: DJ = {fmt_id(dj, 2)}", (tahun, dj), textcoords="offset points",
                xytext=offset, ha=ha, fontsize=8.5, arrowprops=dict(arrowstyle="-", color=REDUP))


def grafik_proyeksi(df, tahun_jenuh, df2=None, tahun_jenuh2=None,
                    label1="Kondisi sekarang", label2=NAMA_KUSTOM):
    """DJ per tahun. df2 (opsional) = seri kedua, mis. setelah skenario perbaikan."""
    fig = Figure(figsize=(9, 4.2))
    ax = fig.subplots()
    ax.plot(df["Tahun ke-"], df["DJ"], color=BIRU, linewidth=2, zorder=3, label=label1)
    if df2 is not None:
        ax.plot(df2["Tahun ke-"], df2["DJ"], color=ORANYE, linewidth=2, zorder=3, label=label2)
    _garis_batas(ax, BATAS_DJ, "Batas DJ = 0,85", arah="h")
    if tahun_jenuh is not None:
        _tandai_jenuh(ax, df, tahun_jenuh, BIRU, (-14, 26), "right")
    if df2 is not None and tahun_jenuh2 is not None:
        _tandai_jenuh(ax, df2, tahun_jenuh2, ORANYE, (14, -34), "left")
    ymaks = df["DJ"].max() if df2 is None else max(df["DJ"].max(), df2["DJ"].max())
    ax.set_xlim(0, df["Tahun ke-"].max())
    ax.set_ylim(0, max(1.0, ymaks * 1.1))
    ax.set_xlabel("Tahun ke-")
    ax.set_ylabel("Derajat kejenuhan (DJ)")
    _gaya(ax, "y")
    if df2 is not None:
        ax.legend(frameon=False, loc="upper left", fontsize=8.5)
    fig.tight_layout()
    return fig


def grafik_perbandingan(df):
    d = df.sort_values("DJ", ascending=True).reset_index(drop=True)
    n = len(d)
    fig = Figure(figsize=(9, 0.5 * n + 1.4))
    ax = fig.subplots()
    ax.barh(range(n), d["DJ"], color=BIRU, height=0.55, zorder=3)
    for i, (dj, st_) in enumerate(zip(d["DJ"], d["Status"])):
        _label_nilai(ax, dj, i, f"{fmt_id(dj, 3)} ({st_.lower()})")
    ax.set_yticks(range(n))
    ax.set_yticklabels(["\n".join(textwrap.wrap(str(s), 30)) for s in d["Ruas"]])
    _garis_batas(ax, BATAS_DJ, "Batas DJ = 0,85", arah="v")
    ax.set_xlim(0, max(1.0, d["DJ"].max() * 1.45))
    ax.set_xlabel("Derajat kejenuhan (DJ)")
    _gaya(ax, "x")
    fig.tight_layout()
    return fig


def grafik_jam_puncak(res):
    d = res["tabel"]
    fig = Figure(figsize=(9, 4))
    ax = fig.subplots()
    warna = [BIRU if p else REDUP for p in d["Jam puncak"]]
    ax.bar(range(len(d)), d["Total"], color=warna, width=0.6, zorder=3)
    imaks = int(d["Total"].idxmax())
    ax.text(imaks, d["Total"].iloc[imaks], f"{fmt_id(res['v15_maks'])}", ha="center", va="bottom", fontsize=8.5)
    ax.set_xticks(range(len(d)))
    ax.set_xticklabels(d["waktu"], rotation=45, ha="right")
    ax.set_ylabel("Volume per 15 menit (kend)")
    ax.set_xlabel("Waktu mulai interval")
    ax.set_ylim(0, d["Total"].max() * 1.15)
    ax.set_title(f"Jam puncak mulai {res['waktu_awal']}: {fmt_id(res['total'])} kend/jam, PHF = {fmt_id(res['PHF'], 2)}")
    _gaya(ax, "y")
    ax.legend(handles=[Patch(color=BIRU, label="Jam puncak (4 interval)"), Patch(color=REDUP, label="Interval lain")],
              frameon=False, loc="upper right", fontsize=8)
    fig.tight_layout()
    return fig


# ------------------------------------------------------------
# Sensitivitas (tornado) dan peta panas
# ------------------------------------------------------------
def _panel_sensitivitas(ax, df, dj0):
    n = len(df)
    y = list(range(n))[::-1]
    for yi, (_, r) in zip(y, df.iterrows()):
        if r["Ayunan"] < 1e-9:
            ax.annotate("tidak berpengaruh", (dj0, yi), xytext=(8, 0), textcoords="offset points",
                        va="center", fontsize=8.5, color=TINTA_2)
            continue
        for dj in (r["DJ A"], r["DJ B"]):
            if dj != dj or abs(dj - dj0) < 1e-9:
                continue
            warna = BIRU if dj < dj0 else ORANYE
            ax.barh(yi, dj - dj0, left=dj0, color=warna, height=0.5, zorder=3)
            kanan = dj > dj0
            ax.annotate(fmt_id(dj, 3), (dj, yi), xytext=(6 if kanan else -6, 0), textcoords="offset points",
                        va="center", ha="left" if kanan else "right", fontsize=8.5, zorder=5,
                        bbox=dict(facecolor=PERMUKAAN, edgecolor="none", pad=1.5))
    ax.axvline(dj0, color=TINTA, linewidth=1.4, zorder=4)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['Variabel']}\n({r['Perubahan A']} / {r['Perubahan B']})" for _, r in df.iterrows()],
                       fontsize=8.5)
    _garis_batas(ax, BATAS_DJ, "Batas DJ = 0,85", arah="v")
    semua = [v for v in list(df["DJ A"]) + list(df["DJ B"]) + [dj0, BATAS_DJ] if v == v]
    lebar = max(semua) - min(semua)
    ax.set_xlim(min(semua) - 0.18 * lebar - 0.02, max(semua) + 0.22 * lebar + 0.02)
    ax.set_xlabel(f"Derajat kejenuhan (DJ); garis hitam = kondisi saat ini ({fmt_id(dj0, 3)})")
    _gaya(ax, "x")
    ax.legend(handles=[Patch(color=BIRU, label="DJ turun (membaik)"), Patch(color=ORANYE, label="DJ naik (memburuk)")],
              frameon=False, loc="lower right", fontsize=8)


def grafik_sensitivitas(df, dj0):
    fig = Figure(figsize=(9, 0.62 * len(df) + 1.6))
    ax = fig.subplots()
    _panel_sensitivitas(ax, df, dj0)
    fig.tight_layout()
    return fig


def grafik_peta_panas(grid, param, h):
    """Peta panas DJ berwarna menurut LOS. Garis tebal = batas DJ 0,85; kotak hitam = kondisi saat ini."""
    import numpy as np
    from matplotlib.colors import BoundaryNorm, ListedColormap

    z = grid.values.astype(float)
    batas = [0.0] + [s[1] for s in ui.SEGMEN_LOS[:-1]] + [max(float(np.nanmax(z)), 1.3) + 0.01]
    cmap = ListedColormap([s[2] for s in ui.SEGMEN_LOS])
    norm = BoundaryNorm(batas, cmap.N)
    fig = Figure(figsize=(9, 0.5 * len(grid) + 2.2))
    ax = fig.subplots()
    ax.imshow(z, cmap=cmap, norm=norm, aspect="auto", origin="lower")
    for i in range(z.shape[0]):
        for j in range(z.shape[1]):
            if z[i, j] == z[i, j]:
                huruf = next(s for s in ui.SEGMEN_LOS if z[i, j] <= s[1] or s is ui.SEGMEN_LOS[-1])
                ax.text(j, i, fmt_id(z[i, j], 2), ha="center", va="center", fontsize=8, color=huruf[3])
    if np.isfinite(z).all() and z.min() < BATAS_DJ < z.max():
        ax.contour(z, levels=[BATAS_DJ], colors=[TINTA], linewidths=2.2)
    ax.set_xticks(range(grid.shape[1]))
    ax.set_xticklabels([fmt_id(c, 1) for c in grid.columns])
    ax.set_yticks(range(grid.shape[0]))
    ax.set_yticklabels([f"{fmt_id(s * 100)}%" for s in grid.index])
    ax.set_xlabel("Lebar jalur efektif total (m)")
    ax.set_ylabel("Volume terhadap kondisi saat ini")
    ax.set_title("Derajat kejenuhan menurut lebar jalur dan volume (garis tebal: DJ = 0,85)")
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    if 1.0 in list(grid.index):
        i = list(grid.index).index(1.0)
        j = int(np.argmin(np.abs(np.array(grid.columns, dtype=float) - param["lebar_total"])))
        ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor=TINTA, linewidth=2.4, linestyle=":"))
    fig.tight_layout()
    return fig


# ------------------------------------------------------------
# Rute: profil elevasi dan peta jalur
# ------------------------------------------------------------
def grafik_profil_rute(h):
    """Atas: profil elevasi, tiap segmen diwarnai menurut status DJ. Bawah: DJ per segmen terhadap batas 0,85."""
    import numpy as np

    fig = Figure(figsize=(9, 6))
    a1, a2 = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    z = np.concatenate([h["Elevasi awal (m)"].values, h["Elevasi akhir (m)"].values[-1:]])
    dasar = z.min() - 0.15 * max(z.max() - z.min(), 1.0)
    for _, r in h.iterrows():
        warna = BIRU if r["DJ"] <= BATAS_DJ else ORANYE
        a1.fill_between([r["Dari (km)"], r["Sampai (km)"]], [r["Elevasi awal (m)"], r["Elevasi akhir (m)"]], dasar,
                        color=warna, alpha=0.55, linewidth=0, zorder=2)
    x = np.concatenate([h["Dari (km)"].values, h["Sampai (km)"].values[-1:]])
    a1.plot(x, z, color=TINTA, linewidth=1.4, zorder=3)
    a1.set_ylim(dasar, z.max() + 0.12 * max(z.max() - z.min(), 1.0))
    a1.set_ylabel("Elevasi (m)")
    a1.set_title("Profil elevasi (warna = status DJ tiap segmen)")
    imaks, imin = int(z.argmax()), int(z.argmin())
    for i, teks in ((imaks, "tertinggi"), (imin, "terendah")):
        rel = (x[i] - x[0]) / max(x[-1] - x[0], 1e-9)
        ha = "left" if rel < 0.15 else "right" if rel > 0.85 else "center"
        a1.annotate(f"{fmt_id(z[i], 0)} m ({teks})", (x[i], z[i]), xytext=(0, 9 if i == imaks else 6),
                    textcoords="offset points", ha=ha, fontsize=8, color=TINTA_2, zorder=6,
                    bbox=dict(facecolor=PERMUKAAN, edgecolor="none", pad=1.2, alpha=0.85))
    a1.text(0.005, 0.03, "A", transform=a1.transAxes, fontweight="bold", ha="left", zorder=6)
    a1.text(0.995, 0.03, "B", transform=a1.transAxes, fontweight="bold", ha="right", zorder=6)
    a1.legend(handles=[Patch(color=BIRU, alpha=0.55, label="DJ ≤ 0,85"), Patch(color=ORANYE, alpha=0.55, label="DJ > 0,85")],
              frameon=False, loc="upper right", fontsize=8)
    _gaya(a1, "y")

    tepi = np.concatenate([h["Dari (km)"].values, h["Sampai (km)"].values[-1:]])
    a2.stairs(h["DJ"].values, tepi, color=BIRU, linewidth=1.8, zorder=3)
    a2.fill_between(tepi[:-1], h["DJ"].values, BATAS_DJ, where=h["DJ"].values > BATAS_DJ, step="post",
                    color=ORANYE, alpha=0.5, linewidth=0, zorder=2)
    _garis_batas(a2, BATAS_DJ, "Batas DJ = 0,85", arah="h")
    a2.set_ylim(0, max(1.0, float(h["DJ"].max()) * 1.12))
    a2.set_ylabel("DJ")
    a2.set_xlabel("Jarak dari A (km)")
    a2.set_xlim(tepi[0], tepi[-1])
    _gaya(a2, "y")
    fig.tight_layout()
    return fig


def grafik_peta_rute(h, searah=True):
    """Denah jalur (tanpa peta dasar): warna menurut status DJ, panah menunjukkan arah arus dominan. None bila tanpa koordinat."""
    import numpy as np

    if not h["lat0"].notna().all():
        return None
    fig = Figure(figsize=(7, 5.4))
    ax = fig.subplots()
    for _, r in h.iterrows():
        warna = BIRU if r["DJ"] <= BATAS_DJ else ORANYE
        ax.plot([r["lon0"], r["lon1"]], [r["lat0"], r["lat1"]], color=warna, linewidth=3.2, solid_capstyle="round", zorder=3)
    n = len(h)
    for i in range(max(n // 6, 1) // 2, n, max(n // 6, 1)):
        r = h.iloc[i]
        p0, p1 = ((r["lon0"], r["lat0"]), (r["lon1"], r["lat1"]))
        if not searah:
            p0, p1 = p1, p0
        ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="-|>", color=TINTA, lw=1.2, mutation_scale=14), zorder=5)
    ax.plot(h["lon0"].iloc[0], h["lat0"].iloc[0], "o", color=TINTA, markersize=9, zorder=6)
    ax.plot(h["lon1"].iloc[-1], h["lat1"].iloc[-1], "s", color=TINTA, markersize=9, zorder=6)
    ax.annotate("A", (h["lon0"].iloc[0], h["lat0"].iloc[0]), xytext=(9, 9), textcoords="offset points", fontweight="bold", zorder=7,
                bbox=dict(facecolor=PERMUKAAN, edgecolor="none", pad=1.2))
    ax.annotate("B", (h["lon1"].iloc[-1], h["lat1"].iloc[-1]), xytext=(9, 9), textcoords="offset points", fontweight="bold",
                zorder=7, bbox=dict(facecolor=PERMUKAAN, edgecolor="none", pad=1.2))
    lat_tengah = float(np.nanmean(h["lat0"]))
    ax.set_aspect(1.0 / max(np.cos(np.radians(lat_tengah)), 0.05))
    ax.margins(0.12)
    ax.annotate("U", xy=(0.07, 0.93), xytext=(0.07, 0.80), xycoords="axes fraction", ha="center", fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color=TINTA, lw=1.5))
    ax.ticklabel_format(useOffset=False, style="plain")
    ax.set_xlabel("Bujur")
    ax.set_ylabel("Lintang")
    ax.set_title("Denah jalur (panah = arah arus dominan)")
    ax.legend(handles=[Line2D([0], [0], color=BIRU, lw=3, label="DJ ≤ 0,85"), Line2D([0], [0], color=ORANYE, lw=3, label="DJ > 0,85")],
              frameon=False, loc="lower right", fontsize=8)
    _gaya(ax, "both")
    fig.tight_layout()
    return fig


# ------------------------------------------------------------
# Faktor lingkungan
# ------------------------------------------------------------
def grafik_dampak_faktor(df):
    """DJ bila tiap faktor berlaku sendiri-sendiri, dibanding kondisi dasar PKJI dan batas 0,85."""
    n = len(df)
    fig = Figure(figsize=(9, 0.5 * n + 1.5))
    ax = fig.subplots()
    y = list(range(n))[::-1]
    for yi, (_, r) in zip(y, df.iterrows()):
        warna = BIRU if r["DJ"] <= BATAS_DJ else ORANYE
        ax.barh(yi, r["DJ"], color=warna, height=0.55, zorder=3, alpha=1.0 if r["Faktor"] in ("Semua faktor",) else 0.8)
        _label_nilai(ax, r["DJ"], yi, f"{fmt_id(r['DJ'], 3)}  (×{fmt_id(r['Pengali C'], 2)})")
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['Faktor']}\n{r['Kondisi']}" if r["Kondisi"] not in ("-", "gabungan") else r["Faktor"]
                        for _, r in df.iterrows()], fontsize=8.5)
    _garis_batas(ax, BATAS_DJ, "Batas DJ = 0,85", arah="v")
    ax.set_xlim(0, max(float(df["DJ"].max()), BATAS_DJ) * 1.25)
    ax.set_xlabel("Derajat kejenuhan (DJ); × = pengali kapasitas")
    _gaya(ax, "x")
    ax.legend(handles=[Patch(color=BIRU, label="DJ ≤ 0,85"), Patch(color=ORANYE, label="DJ > 0,85")],
              frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=8)
    fig.tight_layout()
    return fig


def grafik_matriks_kondisi(grid):
    """Peta DJ cuaca x permukaan, diwarnai menurut LOS; kotak bergaris tebal = tidak memenuhi (DJ > 0,85)."""
    import numpy as np
    from matplotlib.colors import BoundaryNorm, ListedColormap

    z = grid.values.astype(float)
    batas = [0.0] + [s[1] for s in ui.SEGMEN_LOS[:-1]] + [max(float(np.nanmax(z)), 1.3) + 0.01]
    cmap = ListedColormap([s[2] for s in ui.SEGMEN_LOS])
    fig = Figure(figsize=(9, 0.62 * len(grid) + 1.9))
    ax = fig.subplots()
    ax.imshow(z, cmap=cmap, norm=BoundaryNorm(batas, cmap.N), aspect="auto", origin="upper")
    for i in range(z.shape[0]):
        for j in range(z.shape[1]):
            seg = next(s for s in ui.SEGMEN_LOS if z[i, j] <= s[1] or s is ui.SEGMEN_LOS[-1])
            ax.text(j, i, fmt_id(z[i, j], 2), ha="center", va="center", fontsize=10, fontweight="bold", color=seg[3])
            if z[i, j] > BATAS_DJ:
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor=TINTA, linewidth=2.2))
    ax.set_xticks(range(grid.shape[1]))
    ax.set_xticklabels([textwrap.fill(str(c), 18) for c in grid.columns], fontsize=8.5)
    ax.set_yticks(range(grid.shape[0]))
    ax.set_yticklabels(list(grid.index), fontsize=8.5)
    ax.xaxis.tick_top()
    ax.set_xlabel("Kondisi permukaan jalan", labelpad=10)
    ax.xaxis.set_label_position("top")
    ax.set_ylabel("Cuaca")
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    return fig


# ------------------------------------------------------------
# Laporan PDF (3 halaman A4)
# ------------------------------------------------------------
_A4 = (8.27, 11.69)


def _tabel(ax, atas, baris, judul_kolom, lebar_kolom, tebal=(), tinggi=0.0215):
    """Gambar tabel dengan tepi atas di y=atas (koordinat sumbu); kembalikan tepi bawah."""
    n = len(baris) + 1
    bawah = atas - n * tinggi
    tb = ax.table(cellText=baris, colLabels=judul_kolom, colWidths=lebar_kolom,
                  cellLoc="left", bbox=[0, bawah, 1, n * tinggi])
    tb.auto_set_font_size(False)
    tb.set_fontsize(8.5)
    for (r, c), sel in tb.get_celld().items():
        sel.set_edgecolor(SUMBU)
        sel.set_linewidth(0.6)
        sel.PAD = 0.03
        if r == 0:
            sel.set_facecolor(GRID)
            sel.set_text_props(fontweight="bold", color=TINTA)
        else:
            sel.set_facecolor(PERMUKAAN)
            sel.set_text_props(color=TINTA, fontweight="bold" if (r - 1) in tebal else "normal")
    return bawah


def laporan_pdf(identitas, param, h, nama_ruas=""):
    """Laporan perhitungan satu ruas dalam bentuk PDF (bytes)."""
    buf = io.BytesIO()
    ok = h["DJ"] <= BATAS_DJ
    with PdfPages(buf) as pdf:
        # ---------- Halaman 1: data, hasil, kesimpulan ----------
        fig = Figure(figsize=_A4)
        ax = fig.add_axes([0.08, 0.04, 0.84, 0.92])
        ax.axis("off")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)

        ax.text(0, 0.995, "LAPORAN PERHITUNGAN KAPASITAS JALAN PERKOTAAN", fontsize=13,
                fontweight="bold", va="top")
        ax.text(0, 0.968, "Acuan: Pedoman Kapasitas Jalan Indonesia (PKJI)", fontsize=9, color=TINTA_2, va="top")
        ax.text(0, 0.950, f"{identitas}", fontsize=9, color=TINTA_2, va="top")
        ax.text(0, 0.932, f"Ruas: {nama_ruas or '-'}   |   Tanggal: {datetime.date.today().strftime('%d-%m-%Y')}",
                fontsize=9, color=TINTA_2, va="top")

        ax.text(0, 0.900, "A. Data masukan", fontsize=10.5, fontweight="bold", va="top")
        masukan = [
            ["Tipe jalan", param["tipe"]],
            ["Lebar jalur efektif total (m)", fmt_id(param["lebar_total"], 2)],
            ["Arus pada arah terbesar (%)", fmt_id(param["split"], 0)],
            ["Tepi jalan", "Berbahu" if param["jenis_hs"] == "bahu" else "Berkereb"],
            ["Lebar bahu / jarak kereb ke penghalang (m)", fmt_id(param["lebar_hs"], 2)],
            ["Kelas hambatan samping", param["kelas_hs"]],
            ["Ukuran kota (juta jiwa, nilai wakil kelas)", fmt_id(param["ukuran_kota_juta"], 2)],
            ["Kendaraan ringan, KR (kend/jam)", fmt_id(param["kr"], 0)],
            ["Kendaraan berat, KB (kend/jam)", fmt_id(param["kb"], 0)],
            ["Sepeda motor, SM (kend/jam)", fmt_id(param["sm"], 0)],
        ]
        y = _tabel(ax, 0.882, masukan, ["Parameter", "Nilai"], [0.7, 0.3])

        ax.text(0, y - 0.022, "B. Hasil perhitungan", fontsize=10.5, fontweight="bold", va="top")
        rincian = format_rincian(h["rincian"])
        baris = rincian.values.tolist()
        tebal = [i for i, r in enumerate(baris) if r[0].startswith(("KAPASITAS", "DERAJAT"))]
        y = _tabel(ax, y - 0.044, baris, ["Parameter", "Satuan", "Nilai"], [0.6, 0.15, 0.25], tebal=tebal)

        ax.text(0, y - 0.022, "C. Kesimpulan", fontsize=10.5, fontweight="bold", va="top")
        simbol = "≤" if ok else ">"
        kesimpulan = (f"Derajat kejenuhan DJ = {fmt_id(h['DJ'], 3)} {simbol} {fmt_id(BATAS_DJ, 2)}, sehingga kinerja "
                      f"ruas jalan {'MEMENUHI' if ok else 'TIDAK MEMENUHI'} syarat (tingkat pelayanan {h['LOS']}).")
        teks = "\n".join(textwrap.wrap(kesimpulan, 100))
        teks += "\n\nInterpretasi:"
        for k in interpretasi(param, h):
            teks += "\n" + "\n".join(textwrap.wrap("- " + k, 100, subsequent_indent="  "))
        for p in h["peringatan"]:
            teks += "\n\nPeringatan: " + "\n".join(textwrap.wrap(p, 100))
        ax.text(0, y - 0.046, teks, fontsize=8.8, va="top", linespacing=1.3)

        ax.text(0, 0.0, "Dibuat dengan Kalkulator Kapasitas Jalan Perkotaan. Untuk keperluan pembelajaran; "
                        "nilai tabel perlu dicocokkan dengan edisi PKJI yang berlaku.",
                fontsize=7.5, color=REDUP, va="bottom")
        pdf.savefig(fig)

        # ---------- Halaman 2: grafik ----------
        fig = Figure(figsize=_A4)
        fig.text(0.08, 0.955, "D. Grafik", fontsize=10.5, fontweight="bold", va="top")
        _panel_q_c(fig.add_axes([0.14, 0.62, 0.78, 0.28]), h)
        _panel_hs(fig.add_axes([0.14, 0.17, 0.78, 0.30]), h, param)
        fig.text(0.08, 0.04, "Grafik atas membandingkan arus dan kapasitas; grafik bawah menunjukkan "
                             "sensitivitas kapasitas terhadap kelas hambatan samping.", fontsize=7.5, color=REDUP)
        pdf.savefig(fig)

        # ---------- Halaman 3: cadangan kapasitas dan sensitivitas ----------
        fig = Figure(figsize=_A4)
        fig.text(0.08, 0.955, "E. Cadangan kapasitas dan sensitivitas", fontsize=10.5, fontweight="bold", va="top")
        cad = cadangan(param, h)
        if cad["persen"] is None:
            ringkas = "Arus saat ini nol, sehingga cadangan tidak dihitung."
        elif h["DJ"] <= BATAS_DJ:
            ringkas = (f"Arus maksimum agar DJ tetap 0,85 adalah {fmt_id(cad['q_maks'])} smp/jam. Arus masih dapat naik "
                       f"sekitar {fmt_id(cad['persen'])}% (cadangan {fmt_id(cad['selisih'])} smp/jam).")
        else:
            ringkas = (f"Arus maksimum agar DJ = 0,85 adalah {fmt_id(cad['q_maks'])} smp/jam. Arus saat ini melebihi "
                       f"batas sekitar {fmt_id(-cad['persen'])}% (kelebihan {fmt_id(-cad['selisih'])} smp/jam).")
        fig.text(0.08, 0.925, "\n".join(textwrap.wrap(ringkas, 105)), fontsize=8.8, va="top", linespacing=1.3)
        sens, dj0 = sensitivitas(param)
        ax3 = fig.add_axes([0.36, 0.56, 0.56, 0.28])
        _panel_sensitivitas(ax3, sens, dj0)
        ax3.set_title("Pengaruh perubahan satu variabel terhadap DJ")
        fig.text(0.08, 0.06, "Tiap variabel diubah sendiri-sendiri sementara variabel lain tetap. "
                             "Batang lebih panjang berarti DJ lebih peka terhadap variabel itu.",
                 fontsize=7.5, color=REDUP)
        pdf.savefig(fig)
    return buf.getvalue()


# Catatan palet: biru #2a78d6 dan oranye #eb6834 adalah slot 1 dan 2 palet kategorikal
# referensi; pasangan ini lolos seluruh pemeriksaan validator pada permukaan #fcfcfb
# (CVD dE 24,7; penglihatan normal dE 33,6; kontras >= 3:1).
