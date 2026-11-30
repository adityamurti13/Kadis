"""Cek cepat pengolahan data. Jalankan: python test_core.py"""

import tempfile
from pathlib import Path

import pandas

import bapanas
import core

FOLDER_DATA = Path(__file__).parent / "data"
data_asli = core.rapikan_data(pandas.read_csv(FOLDER_DATA / "dataset_bapanas_2024_2026.csv"))


def cek_nama_wilayah():
    kunci = core.buat_kunci_wilayah
    assert core.rapikan_nama(pandas.NA) == ""
    assert kunci("Kabupaten Bandung") != kunci("Kota Bandung")
    assert kunci("Bandung", "Jawa Barat") != kunci("Bandung", "Banten")
    # Ejaan berikut benar-benar berbeda antartahun pada data Bapanas.
    assert kunci("Kep. Seribu") == kunci("Administrasi Kepulauan Seribu")
    assert kunci("Kota Jakarta Pusat") == kunci("Kota Administrasi Jakarta Pusat")
    assert kunci("Kota Tanjung Balai") == kunci("Kota Tanjungbalai")
    assert kunci("Kota Bau-Bau") == kunci("Kota Bau Bau")


def cek_pemeriksaan_data():
    assert core.periksa_data(data_asli) == []

    def ubah(kolom, nilai):
        data = data_asli.astype({"Tahun": float})
        data.loc[0, kolom] = nilai
        return data

    data_salah = [
        data_asli.drop(columns="IKP"),
        ubah("IKP", 101),
        ubah("IKP", float("nan")),
        ubah("Tahun", 2024.5),
        ubah("Status Kerentanan", "Tidak Dikenal"),
        pandas.concat([data_asli, data_asli.head(1)]),
        data_asli[data_asli["Tahun"] == 2026],
        data_asli.groupby("Tahun").head(100),
    ]
    assert all(core.periksa_data(data) for data in data_salah)
    assert core.periksa_data(core.rapikan_data(ubah("Nama Kabupaten", "  ")))


def cek_penyimpanan_data():
    with tempfile.TemporaryDirectory() as folder:
        lokasi = Path(folder) / "data_utama.csv"
        core.simpan_data(data_asli, lokasi)
        isi_awal = lokasi.read_bytes()
        assert core.periksa_data(core.rapikan_data(pandas.read_csv(lokasi))) == []

        try:
            core.simpan_data(data_asli.drop(columns="IKP"), lokasi)
            raise AssertionError("Data yang salah seharusnya ditolak.")
        except ValueError:
            pass
        assert lokasi.read_bytes() == isi_awal


def cek_prioritas():
    hasil = core.bandingkan_tahun(data_asli, 2026)
    assert len(hasil) == 514
    assert hasil["Status Sebelumnya"].notna().all()
    assert hasil["Status Turun"].sum() == 38
    assert (hasil["Perubahan IKP"] < 0).sum() == 150
    assert (hasil["Perubahan IKP"] <= -5).sum() == 13

    prioritas = core.buat_prioritas(hasil)
    wilayah = prioritas.set_index("Nama Kabupaten").loc["Bener Meriah"]
    assert wilayah["Status Sebelumnya"] == "Tahan"
    assert wilayah["Status Kerentanan"] == "Agak Rentan"
    assert wilayah["Perubahan IKP"] == -8.85
    assert wilayah["Jumlah Alasan"] == 3
    assert prioritas["Jumlah Alasan"].is_monotonic_decreasing

    # Tahun pertama tidak punya pembanding, tetapi wilayah rentan tetap masuk daftar.
    tahun_pertama = core.bandingkan_tahun(data_asli, 2024)
    assert core.cari_tahun_sebelumnya(data_asli, 2024) is None
    assert tahun_pertama["Perubahan IKP"].isna().all()
    assert not tahun_pertama["Status Turun"].any()
    assert len(core.buat_prioritas(tahun_pertama)) == 92

    # Daftar kosong tidak boleh menimbulkan kesalahan.
    kosong = core.buat_prioritas(hasil[hasil["Nama Provinsi"] == "Tidak Ada"])
    assert kosong.empty
    ringkasan = core.buat_ringkasan(hasil, kosong, "Semua provinsi", 2026, 2025)
    assert "67 dari 514" in ringkasan[0]
    assert "status 38 wilayah turun dan IKP 150 wilayah turun" in ringkasan[2]
    assert core.tulis_angka(1.5, 1) == "1,5"


def cek_jelajah_data():
    data = pandas.DataFrame(
        {
            "No": [1, 2, 3, 4],
            "Kode_Wilayah": [11, 12, 11, 12],
            "Tahun": [2024, 2024, 2025, 2025],
            "Wilayah": ["Aceh", "Bali", "Aceh", "Bali"],
            "Nilai": [10.0, 20.0, 30.0, 50.0],
        }
    )
    ringkasan = core.ringkas_dataset(data)
    assert ringkasan["kolom_tahun"] == "Tahun"
    assert ringkasan["indikator"] == ["Nilai"]
    assert ringkasan["kolom_kelompok"] == ["Wilayah"]

    tren, dirata_rata = core.buat_tren(data, "Tahun", "Nilai")
    assert tren["Nilai"].tolist() == [15, 40] and dirata_rata
    tren, dirata_rata = core.buat_tren(data, "Tahun", "Nilai", "Wilayah")
    assert len(tren) == 4 and not dirata_rata


def cek_daftar_dataset():
    isi_halaman = (
        '<a href="https://data.badanpangan.go.id/datasetpublications/x/y">'
        "<h5>Judul &amp; Uji</h5><span>Terbuka</span></a>"
    )
    assert bapanas.baca_daftar_dataset(isi_halaman) == [
        {
            "judul": "Judul & Uji",
            "alamat": "https://data.badanpangan.go.id/datasetpublications/x/y",
            "sifat": "Terbuka",
        }
    ]


if __name__ == "__main__":
    cek_nama_wilayah()
    cek_pemeriksaan_data()
    cek_penyimpanan_data()
    cek_prioritas()
    cek_jelajah_data()
    cek_daftar_dataset()
    print("Semua pengecekan berhasil.")
