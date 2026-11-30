"""Pengolahan data PanganCare. File ini tidak bergantung pada Streamlit."""

import os
import re
import unicodedata
from pathlib import Path

import pandas

KOLOM_PROVINSI = "Nama Provinsi"
KOLOM_KABUPATEN = "Nama Kabupaten"
KOLOM_TAHUN = "Tahun"
KOLOM_STATUS = "Status Kerentanan"
KOLOM_INDEKS = ["Indeks Ketersediaan", "Indeks Keterjangkauan", "Indeks Pemanfaatan"]
KOLOM_MODEL = [KOLOM_PROVINSI, KOLOM_KABUPATEN, KOLOM_TAHUN, KOLOM_STATUS, *KOLOM_INDEKS]
KOLOM_WAJIB = [*KOLOM_MODEL, "IKP"]

# Urutan dari kondisi paling rentan sampai paling tahan.
URUTAN_STATUS = [
    "Sangat Rentan",
    "Rentan",
    "Agak Rentan",
    "Agak Tahan",
    "Tahan",
    "Sangat Tahan",
]
STATUS_RENTAN = URUTAN_STATUS[:3]

BATAS_PENURUNAN_IKP = 5  # Usulan awal tim, bukan standar Bapanas.
MINIMAL_WILAYAH = 500  # Indonesia memiliki 514 kabupaten/kota pada data saat ini.


# ---------- Nama wilayah ----------
def rapikan_nama(nama):
    """Samakan penulisan nama, misalnya 'Kep. Seribu' dan 'Kepulauan Seribu'."""
    if pandas.isna(nama):
        return ""
    teks = unicodedata.normalize("NFKD", str(nama))
    teks = teks.encode("ascii", "ignore").decode("ascii").lower().strip()
    teks = teks.replace("kep.", "kepulauan ").replace("administrasi", "")
    teks = re.sub(r"\b(kabupaten|kab\.?|kota)\b", "", teks)
    teks = re.sub(r"[^a-z0-9]+", " ", teks)
    return teks.strip()


def buat_kunci_wilayah(nama, provinsi=None):
    """Buat kunci yang membedakan Kabupaten Bandung dan Kota Bandung.

    Spasi dihapus agar 'Tanjung Balai' dan 'Tanjungbalai' dianggap sama.
    """
    jenis = "kota" if re.search(r"\bkota\b", str(nama).lower()) else "kabupaten"
    kunci = f"{jenis}|{rapikan_nama(nama)}"
    if provinsi:
        kunci = f"{rapikan_nama(provinsi)}|{kunci}"
    return kunci.replace(" ", "")


# ---------- Data utama ----------
def rapikan_data(data):
    """Rapikan spasi dan ubah kolom angka. Nilai yang bukan angka menjadi kosong."""
    data = data.copy()
    data.columns = [str(kolom).strip() for kolom in data.columns]
    for kolom in [KOLOM_TAHUN, *KOLOM_INDEKS, "IKP"]:
        if kolom in data:
            data[kolom] = pandas.to_numeric(data[kolom], errors="coerce")
    for kolom in [KOLOM_PROVINSI, KOLOM_KABUPATEN, KOLOM_STATUS]:
        if kolom in data:
            data[kolom] = data[kolom].astype("string").str.strip().replace("", pandas.NA)
    return data


def periksa_data(data):
    """Kembalikan daftar masalah. Daftar kosong berarti data dapat dipakai."""
    kolom_hilang = [kolom for kolom in KOLOM_WAJIB if kolom not in data]
    if kolom_hilang:
        return ["Kolom tidak ditemukan: " + ", ".join(kolom_hilang)]

    if data[KOLOM_WAJIB].isna().any().any():
        return ["Ada nilai kosong atau angka yang tidak valid pada kolom wajib."]

    masalah = []
    if (data[KOLOM_TAHUN] % 1 != 0).any():
        masalah.append("Tahun harus berupa bilangan bulat.")

    status_tidak_dikenal = set(data[KOLOM_STATUS]) - set(URUTAN_STATUS)
    if status_tidak_dikenal:
        masalah.append("Status tidak dikenal: " + ", ".join(sorted(status_tidak_dikenal)))

    nilai = data[[*KOLOM_INDEKS, "IKP"]]
    if ((nilai < 0) | (nilai > 100)).any().any():
        masalah.append("Indeks dan IKP harus bernilai 0 sampai 100.")

    kunci = data[KOLOM_KABUPATEN].map(buat_kunci_wilayah)
    if pandas.DataFrame({"wilayah": kunci, "tahun": data[KOLOM_TAHUN]}).duplicated().any():
        masalah.append("Ada wilayah yang tercatat lebih dari sekali pada tahun yang sama.")

    jumlah_wilayah = kunci.groupby(data[KOLOM_TAHUN]).nunique()
    if len(jumlah_wilayah) < 2:
        masalah.append("Data harus mencakup minimal dua tahun.")
    if (jumlah_wilayah < MINIMAL_WILAYAH).any():
        masalah.append(f"Setiap tahun harus memuat minimal {MINIMAL_WILAYAH} wilayah.")
    return masalah


def simpan_data(data, lokasi):
    """Simpan data yang valid tanpa merusak salinan lama jika penyimpanan gagal."""
    masalah = periksa_data(data)
    if masalah:
        raise ValueError(" ".join(masalah))
    lokasi = Path(lokasi)
    lokasi.parent.mkdir(parents=True, exist_ok=True)
    file_sementara = lokasi.with_suffix(".sementara")
    data.to_csv(file_sementara, index=False, encoding="utf-8-sig")
    os.replace(file_sementara, lokasi)


# ---------- Visualisasi Rapat ----------
def cari_tahun_sebelumnya(data, tahun):
    daftar_tahun = data.loc[data[KOLOM_TAHUN] < tahun, KOLOM_TAHUN]
    return None if daftar_tahun.empty else int(daftar_tahun.max())


def bandingkan_tahun(data, tahun):
    """Bandingkan setiap wilayah dengan tahun data sebelumnya."""
    data = data.assign(Kunci=data[KOLOM_KABUPATEN].map(buat_kunci_wilayah))
    hasil = data[data[KOLOM_TAHUN] == tahun].copy()
    data_lama = data[data[KOLOM_TAHUN] == cari_tahun_sebelumnya(data, tahun)]
    data_lama = data_lama.set_index("Kunci")

    hasil["Status Sebelumnya"] = hasil["Kunci"].map(data_lama[KOLOM_STATUS])
    ikp_sebelumnya = hasil["Kunci"].map(data_lama["IKP"]).astype(float)
    hasil["Perubahan IKP"] = (hasil["IKP"] - ikp_sebelumnya).round(2)

    tingkat_sekarang = hasil[KOLOM_STATUS].map(URUTAN_STATUS.index)
    tingkat_sebelumnya = hasil["Status Sebelumnya"].map(
        {status: tingkat for tingkat, status in enumerate(URUTAN_STATUS)}
    )
    status_turun = tingkat_sekarang < tingkat_sebelumnya
    # Wilayah tanpa data sebelumnya tidak dihitung sebagai status turun.
    hasil["Status Turun"] = status_turun.fillna(False).astype(bool)

    # Peringkat persentil dipakai karena sebaran nilai ketiga indeks berbeda.
    peringkat_nasional = hasil[KOLOM_INDEKS].rank(pct=True)
    hasil["Indeks Terlemah"] = peringkat_nasional.idxmin(axis=1)
    return hasil


def buat_prioritas(perbandingan):
    """Pilih wilayah yang perlu dicek, lengkap dengan alasannya."""

    def cari_alasan(wilayah):
        alasan = []
        if wilayah["Status Turun"]:
            alasan.append("Status turun")
        if wilayah["Perubahan IKP"] <= -BATAS_PENURUNAN_IKP:
            alasan.append(f"IKP turun minimal {BATAS_PENURUNAN_IKP} poin")
        if wilayah[KOLOM_STATUS] in STATUS_RENTAN:
            alasan.append("Termasuk tiga kelas rentan")
        return alasan

    daftar_alasan = [cari_alasan(wilayah) for _, wilayah in perbandingan.iterrows()]
    hasil = perbandingan.copy()
    hasil["Jumlah Alasan"] = [len(alasan) for alasan in daftar_alasan]
    hasil["Alasan"] = ["; ".join(alasan) for alasan in daftar_alasan]
    hasil = hasil[hasil["Jumlah Alasan"] > 0]
    return hasil.sort_values(["Jumlah Alasan", "IKP"], ascending=[False, True])


def tulis_angka(nilai, desimal=2):
    """Tulis angka dengan koma sebagai tanda desimal."""
    if pandas.isna(nilai):
        return "Belum tersedia"
    return f"{nilai:.{desimal}f}".replace(".", ",")


def buat_ringkasan(perbandingan, prioritas, nama_daerah, tahun, tahun_sebelumnya):
    """Susun ringkasan dari angka dengan format kalimat tetap."""
    jumlah_rentan = perbandingan[KOLOM_STATUS].isin(STATUS_RENTAN).sum()
    ringkasan = [
        f"{nama_daerah}, {tahun}: {jumlah_rentan} dari {len(perbandingan)} wilayah "
        "termasuk tiga kelas rentan.",
        f"Rata-rata IKP adalah {tulis_angka(perbandingan['IKP'].mean())} "
        "(tanpa bobot jumlah penduduk).",
    ]
    if tahun_sebelumnya is None:
        ringkasan.append("Perbandingan dengan tahun sebelumnya belum tersedia.")
    else:
        ringkasan.append(
            f"Dibandingkan {tahun_sebelumnya}, status {perbandingan['Status Turun'].sum()} "
            f"wilayah turun dan IKP {(perbandingan['Perubahan IKP'] < 0).sum()} wilayah turun."
        )
    if prioritas.empty:
        ringkasan.append("Tidak ada wilayah yang memenuhi aturan prioritas pengecekan.")
    else:
        wilayah = prioritas.iloc[0]
        ringkasan.append(
            f"Prioritas pengecekan pertama: {wilayah[KOLOM_KABUPATEN]}, "
            f"{wilayah[KOLOM_PROVINSI]} ({wilayah['Alasan']})."
        )
    return ringkasan


# ---------- Jelajah Data ----------
def ringkas_dataset(data):
    """Kenali kolom tahun, indikator, dan kategori pada dataset umum."""
    kolom_angka = data.select_dtypes("number").columns.tolist()
    kolom_tahun = next((kolom for kolom in data if "tahun" in str(kolom).lower()), None)
    pola_identitas = re.compile(r"^(no|nomor|id|kode)([\s_./]|$)", re.IGNORECASE)
    indikator = [
        kolom
        for kolom in kolom_angka
        if kolom != kolom_tahun and not pola_identitas.match(str(kolom))
    ]
    kolom_kelompok = [
        kolom
        for kolom in data
        if kolom not in kolom_angka
        and kolom != kolom_tahun
        and data[kolom].nunique() >= 2
        and not pola_identitas.match(str(kolom))
    ]
    informasi = pandas.DataFrame(
        {
            "Kolom": data.columns,
            "Jenis": [str(jenis) for jenis in data.dtypes],
            "Terisi": data.notna().sum().values,
            "Nilai unik": data.nunique().values,
        }
    )
    return {
        "kolom_tahun": kolom_tahun,
        "indikator": indikator,
        "kolom_kelompok": kolom_kelompok,
        "informasi": informasi,
    }


def buat_tren(data, kolom_tahun, indikator, kolom_kelompok=None):
    """Buat satu nilai per tahun dan kelompok.

    Hasil kedua bernilai True jika ada beberapa baris yang harus dirata-rata.
    """
    data = data.copy()
    data[kolom_tahun] = pandas.to_numeric(data[kolom_tahun], errors="coerce")
    data = data.dropna(subset=[kolom_tahun, indikator])
    kunci = [kolom_tahun] + ([kolom_kelompok] if kolom_kelompok else [])
    dirata_rata = bool(data.duplicated(kunci).any())
    return data.groupby(kunci, as_index=False)[indikator].mean(), dirata_rata
