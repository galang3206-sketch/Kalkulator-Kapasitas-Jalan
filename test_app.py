"""Uji end-to-end halaman Streamlit tanpa browser (AppTest). Dilewati bila streamlit belum terpasang."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from analisis import baris_daftar  # noqa: E402

PARAM_SPLIT_RENDAH = dict(tipe="2/2 TT", lebar_total=7.0, split=40.0, jenis_hs="bahu", kelas_hs="Sedang",
                          lebar_hs=1.0, ukuran_kota_juta=0.3, kr=600.0, kb=80.0, sm=1200.0)


def _jalankan():
    return AppTest.from_file("app.py", default_timeout=120).run()


def test_halaman_terbuka_tanpa_galat():
    at = _jalankan()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.tabs) == 10


def test_ubah_volume_dan_contoh_kasus():
    at = _jalankan()
    at.number_input(key="in_kr").set_value(900.0).run()
    assert not at.exception, [e.value for e in at.exception]
    for tombol in at.sidebar.button:
        if tombol.key and tombol.key.startswith("contoh_"):
            tombol.click().run()
            assert not at.exception, (tombol.key, [e.value for e in at.exception])


def test_muat_ruas_dengan_split_di_bawah_50_tidak_error():
    """Dulu in_split=40 dikirim ke kolom isian yang minimumnya 50 sehingga halaman error."""
    at = AppTest.from_file("app.py", default_timeout=120)
    at.session_state["daftar"] = [baris_daftar("Ruas X", PARAM_SPLIT_RENDAH)]
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="btn_muat").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["in_split"] == 60.0


def test_input_tidak_valid_tampil_pesan_bukan_error():
    at = _jalankan()
    at.number_input(key="in_lebar_hs").set_value(0.0).run()
    assert not at.exception
