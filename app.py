"""Aplikasi PanganCare. Jalankan: streamlit run app.py"""

import json
import math
from datetime import datetime
from pathlib import Path

import pandas
import plotly.express as grafik
import streamlit
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import Pipeline

import bapanas
import core
import ekspor_presentasi

FOLDER_DATA = Path(__file__).parent / "data"
FOLDER_TERSIMPAN = FOLDER_DATA / "live"
DATA_BAWAAN = FOLDER_DATA / "dataset_bapanas_2024_2026.csv"
DATA_TERSIMPAN = FOLDER_TERSIMPAN / "data_utama_terbaru.csv"
PETA_BAWAAN = FOLDER_DATA / "kab_kota.geojson"
# Penyimpanan hanya aktif jika berkas ini ada. Jangan unggah berkas ini ke GitHub
# karena semua pengunjung aplikasi online akan bisa mengganti data utama.
IZIN_SIMPAN = FOLDER_TERSIMPAN / "izinkan_simpan.txt"
DAFTAR_TERSIMPAN = FOLDER_TERSIMPAN / "daftar_dataset.json"

WARNA_STATUS = {
    "Sangat Rentan": "#8B0000",
    "Rentan": "#E53935",
    "Agak Rentan": "#FB8C00",
    "Agak Tahan": "#FDD835",
    "Tahan": "#8BC34A",
    "Sangat Tahan": "#1B5E20",
}
KOLOM_KUNCI = [core.KOLOM_PROVINSI, core.KOLOM_KABUPATEN, core.KOLOM_TAHUN]


# ---------- Data utama ----------
def baca_csv(sumber):
    return pandas.read_csv(sumber, encoding="utf-8-sig")


def muat_data_utama():
    """Pilih data: unggahan, lalu data tersimpan, lalu data bawaan.

    Mengembalikan data, keterangan sumber, dan daftar masalah.
    """
    with streamlit.sidebar.expander("Perbarui data utama"):
        streamlit.write("Unduh CSV terbaru dari Bapanas, lalu unggah di sini.")
        streamlit.link_button("Buka data IKP 2024–2026", bapanas.ALAMAT_DATA_UTAMA)
        streamlit.link_button("Cari data tahun lain", bapanas.ALAMAT_DATA_KERAWANAN)
        unggahan = streamlit.file_uploader("Unggah CSV Bapanas", type="csv")

        if unggahan is not None:
            try:
                data = core.rapikan_data(baca_csv(unggahan))
            except ValueError as kesalahan:
                streamlit.error(f"CSV tidak dapat dibaca: {kesalahan}")
                streamlit.stop()
            masalah = core.periksa_data(data)
            if masalah:
                streamlit.warning("Data ini tidak lolos pemeriksaan. " + " ".join(masalah))
            elif not IZIN_SIMPAN.exists():
                streamlit.info("Data ini hanya dipakai selama sesi ini dan tidak disimpan.")
            elif streamlit.button("Simpan sebagai data utama"):
                try:
                    core.simpan_data(data, DATA_TERSIMPAN)
                    streamlit.success("Data tersimpan dan akan dipakai saat aplikasi dibuka lagi.")
                except OSError as kesalahan:
                    streamlit.error(f"Data gagal disimpan: {kesalahan}")
            waktu = datetime.now().strftime("%d-%m-%Y")
            return data, f"CSV unggahan pengguna ({unggahan.name}), dibuka {waktu}", masalah

    if DATA_TERSIMPAN.exists():
        try:
            data = core.rapikan_data(baca_csv(DATA_TERSIMPAN))
            masalah = core.periksa_data(data)
        except (OSError, ValueError) as kesalahan:
            masalah = [str(kesalahan)]
        if not masalah:
            waktu = datetime.fromtimestamp(DATA_TERSIMPAN.stat().st_mtime)
            return data, f"CSV unggahan tersimpan, disimpan {waktu:%d-%m-%Y %H:%M}", []
        streamlit.warning("Data tersimpan bermasalah, jadi aplikasi memakai data bawaan.")

    data = core.rapikan_data(baca_csv(DATA_BAWAAN))
    return data, "Bapanas, CSV bawaan aplikasi", core.periksa_data(data)


# ---------- Pemeriksaan dengan model ----------
def pilih_status_terbanyak(daftar_status):
    return daftar_status.mode().iloc[0]


def latih_model(data_latih):
    """Latih Random Forest untuk meniru status Bapanas dari tiga indeks."""
    model = Pipeline(
        [
            ("isi_nilai_kosong", SimpleImputer(strategy="median")),
            (
                "random_forest",
                RandomForestClassifier(
                    n_estimators=350,
                    random_state=42,
                    class_weight="balanced_subsample",
                    min_samples_leaf=2,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    model.fit(data_latih[core.KOLOM_INDEKS], data_latih[core.KOLOM_STATUS])
    return model


@streamlit.cache_data(max_entries=10, show_spinner="Memeriksa data dengan Random Forest…")
def periksa_dengan_model(data, tahun):
    """Latih dengan tahun-tahun sebelumnya, lalu periksa tahun yang dipilih."""
    # Jika ada data ganda, indeks dirata-rata dan status terbanyak yang dipakai.
    cara_gabung = {kolom: "mean" for kolom in core.KOLOM_INDEKS}
    cara_gabung[core.KOLOM_STATUS] = pilih_status_terbanyak
    data = data.groupby(KOLOM_KUNCI, as_index=False).agg(cara_gabung)
    data[core.KOLOM_STATUS] = data[core.KOLOM_STATUS].astype(str)

    data_latih = data[data[core.KOLOM_TAHUN] < tahun]
    hasil = data[data[core.KOLOM_TAHUN] == tahun].copy()
    if data_latih[core.KOLOM_STATUS].nunique() < 2:
        return None

    model = latih_model(data_latih)
    indeks_wilayah = hasil[core.KOLOM_INDEKS]
    hasil["Status Model"] = model.predict(indeks_wilayah)
    hasil["Keyakinan Model"] = model.predict_proba(indeks_wilayah).max(axis=1)
    status_sama = hasil["Status Model"] == hasil[core.KOLOM_STATUS]
    hasil["Pemeriksaan Model"] = status_sama.map({True: "Sesuai", False: "Cek ulang"})
    return hasil


# ---------- Peta ----------
def sederhanakan_koordinat(koordinat):
    """Bulatkan koordinat agar peta lebih ringan."""
    if koordinat and isinstance(koordinat[0], (int, float)):
        return [round(koordinat[0], 4), round(koordinat[1], 4)]
    return [sederhanakan_koordinat(bagian) for bagian in koordinat]


@streamlit.cache_resource(max_entries=2, show_spinner="Menyiapkan peta…")
def siapkan_peta(isi_berkas, kolom_nama, kolom_provinsi=None):
    """Beri setiap wilayah kunci yang sama dengan kunci pada data."""
    peta = json.loads(isi_berkas)
    for wilayah in peta["features"]:
        informasi = wilayah["properties"]
        provinsi = informasi.get(kolom_provinsi) if kolom_provinsi else None
        wilayah["id"] = core.buat_kunci_wilayah(informasi.get(kolom_nama, ""), provinsi)
        bentuk = wilayah.get("geometry") or {}
        if bentuk.get("coordinates"):
            bentuk["coordinates"] = sederhanakan_koordinat(bentuk["coordinates"])
    return peta


def ambil_titik(koordinat):
    """Ambil semua titik dari bentuk wilayah."""
    if koordinat and isinstance(koordinat[0], (int, float)):
        yield koordinat
    else:
        for bagian in koordinat:
            yield from ambil_titik(bagian)


def atur_posisi_peta(daftar_wilayah, lebar_peta):
    """Hitung titik tengah dan perbesaran agar semua wilayah terlihat."""
    titik = [
        titik
        for wilayah in daftar_wilayah
        if wilayah.get("geometry")
        for titik in ambil_titik(wilayah["geometry"]["coordinates"])
    ]
    if not titik:
        return {"lat": -2.5, "lon": 118}, 3
    bujur, lintang = zip(*titik)
    rentang = max(max(bujur) - min(bujur), 2 * (max(lintang) - min(lintang)), 0.1)
    titik_tengah = {
        "lat": (max(lintang) + min(lintang)) / 2,
        "lon": (max(bujur) + min(bujur)) / 2,
    }
    # Pada perbesaran 0, lebar peta dunia adalah 512 piksel untuk 360 derajat bujur.
    perbesaran = math.log2(360 * lebar_peta / (512 * rentang))
    return titik_tengah, min(perbesaran, 9)


def gambar_peta(data, peta, kolom_status, nama_berkas, kolom_provinsi=None, lebar_peta=800):
    """Tampilkan peta dan kembalikan data wilayah yang tidak ditemukan pada peta.

    Lebar peta adalah perkiraan dalam piksel untuk menghitung perbesaran.
    """
    daftar_provinsi = data[core.KOLOM_PROVINSI] if kolom_provinsi else [None] * len(data)
    data = data.assign(
        Kunci=[
            core.buat_kunci_wilayah(nama, provinsi)
            for nama, provinsi in zip(data[core.KOLOM_KABUPATEN], daftar_provinsi)
        ]
    )
    kunci_data = set(data["Kunci"])
    wilayah_tampil = [wilayah for wilayah in peta["features"] if wilayah["id"] in kunci_data]
    kunci_peta = {wilayah["id"] for wilayah in wilayah_tampil}
    tidak_ditemukan = data[~data["Kunci"].isin(kunci_peta)]
    streamlit.caption(f"{len(data) - len(tidak_ditemukan)} dari {len(data)} wilayah cocok dengan peta.")
    if not wilayah_tampil:
        streamlit.error("Tidak ada wilayah yang cocok dengan peta.")
        return tidak_ditemukan

    titik_tengah, perbesaran = atur_posisi_peta(wilayah_tampil, lebar_peta)
    gambar = grafik.choropleth_map(
        data[data["Kunci"].isin(kunci_peta)],
        geojson={"type": "FeatureCollection", "features": wilayah_tampil},
        locations="Kunci",
        color=kolom_status,
        hover_name=core.KOLOM_KABUPATEN,
        hover_data={core.KOLOM_PROVINSI: True, "Kunci": False},
        category_orders={kolom_status: core.URUTAN_STATUS},
        color_discrete_map=WARNA_STATUS,
        map_style="carto-positron",
        center=titik_tengah,
        zoom=perbesaran,
        opacity=0.72,
        height=520,
    )
    gambar.update_layout(
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        legend={"orientation": "h", "title": "", "y": -0.02, "yanchor": "top"},
    )
    tampilkan_grafik(gambar, nama_berkas)
    return tidak_ditemukan


def tampilkan_grafik(gambar, nama_berkas):
    """Tampilkan grafik dengan tombol kamera untuk mengunduh PNG."""
    pengaturan = {
        "displayModeBar": True,
        "displaylogo": False,
        "toImageButtonOptions": {"format": "png", "filename": nama_berkas, "scale": 2},
    }
    streamlit.plotly_chart(gambar, config=pengaturan, key=nama_berkas)


def tombol_unduh_csv(tulisan, data, nama_berkas):
    isi_berkas = data.to_csv(index=False).encode("utf-8-sig")
    streamlit.download_button(tulisan, isi_berkas, nama_berkas, "text/csv", key=nama_berkas)


# ---------- Halaman 1: Visualisasi Rapat ----------
def tampilkan_visualisasi_rapat(data, sumber, masalah):
    streamlit.header("Visualisasi Rapat")
    if masalah:
        streamlit.error("Halaman ini belum dapat memakai data tersebut. " + " ".join(masalah))
        return

    kolom_filter = streamlit.columns(2)
    daftar_provinsi = ["Semua provinsi", *sorted(data[core.KOLOM_PROVINSI].unique())]
    daftar_tahun = sorted(data[core.KOLOM_TAHUN].astype(int).unique(), reverse=True)
    nama_daerah = kolom_filter[0].selectbox("Provinsi", daftar_provinsi)
    tahun = int(kolom_filter[1].selectbox("Tahun", daftar_tahun))
    tahun_sebelumnya = core.cari_tahun_sebelumnya(data, tahun)

    # Hitungan nasional dibuat dulu agar filter provinsi tidak mengubah pembanding.
    perbandingan = core.bandingkan_tahun(data, tahun)
    hasil_model = periksa_dengan_model(data, tahun)
    if hasil_model is None:
        perbandingan["Pemeriksaan Model"] = "Belum tersedia"
        perbandingan["Keyakinan Model"] = float("nan")
    else:
        kolom_model = [*KOLOM_KUNCI, "Pemeriksaan Model", "Keyakinan Model"]
        perbandingan = perbandingan.merge(hasil_model[kolom_model], on=KOLOM_KUNCI)

    if nama_daerah != "Semua provinsi":
        perbandingan = perbandingan[perbandingan[core.KOLOM_PROVINSI] == nama_daerah]
        data = data[data[core.KOLOM_PROVINSI] == nama_daerah]
    if perbandingan.empty:
        streamlit.info("Tidak ada data untuk provinsi dan tahun ini.")
        return

    prioritas = core.buat_prioritas(perbandingan)
    ringkasan = core.buat_ringkasan(
        perbandingan, prioritas, nama_daerah, tahun, tahun_sebelumnya
    )
    jumlah_turun = "Belum tersedia"
    if tahun_sebelumnya is not None:
        jumlah_turun = int(perbandingan["Status Turun"].sum())
    jumlah_cek_ulang = "Belum tersedia"
    if hasil_model is not None:
        jumlah_cek_ulang = int((perbandingan["Pemeriksaan Model"] == "Cek ulang").sum())
    angka_utama = {
        "Tiga kelas rentan": int(perbandingan[core.KOLOM_STATUS].isin(core.STATUS_RENTAN).sum()),
        "Rata-rata IKP": core.tulis_angka(perbandingan["IKP"].mean()),
        "Status turun": jumlah_turun,
        "Cek ulang menurut model": jumlah_cek_ulang,
    }
    for kolom, (nama_angka, nilai) in zip(streamlit.columns(4), angka_utama.items()):
        kolom.metric(nama_angka, nilai)

    streamlit.subheader("Ringkasan")
    for kalimat in ringkasan:
        streamlit.write("• " + kalimat)

    streamlit.subheader("Peta status")
    peta = siapkan_peta(PETA_BAWAAN.read_bytes(), "name")
    gambar_peta(perbandingan, peta, core.KOLOM_STATUS, "peta_status")

    tren_status = pandas.crosstab(
        data[core.KOLOM_TAHUN].astype(int), data[core.KOLOM_STATUS]
    ).reindex(columns=core.URUTAN_STATUS, fill_value=0)
    tren_ikp = data.groupby(data[core.KOLOM_TAHUN].astype(int))[["IKP"]].mean()
    tampilkan_tren(tren_status, tren_ikp)
    tampilkan_prioritas(perbandingan, prioritas)
    tampilkan_detail_wilayah(data, perbandingan)

    streamlit.subheader("Unduh bahan rapat")
    isi_presentasi = ekspor_presentasi.buat_presentasi(
        nama_daerah,
        tahun,
        sumber,
        angka_utama,
        ringkasan,
        tren_status,
        tren_ikp,
        prioritas,
        WARNA_STATUS,
    )
    akhir_nama = f"{nama_daerah.lower().replace(' ', '_')}_{tahun}"
    streamlit.download_button(
        "Unduh PPT", isi_presentasi, f"pangancare_{akhir_nama}.pptx", type="primary"
    )
    tombol_unduh_csv("Unduh CSV prioritas", prioritas, f"prioritas_{akhir_nama}.csv")
    tombol_unduh_csv("Unduh CSV semua wilayah", perbandingan, f"semua_wilayah_{akhir_nama}.csv")
    streamlit.caption("Untuk menyimpan peta atau grafik, klik ikon kamera pada gambar.")


def tampilkan_tren(tren_status, tren_ikp):
    kolom_status, kolom_ikp = streamlit.columns(2)
    with kolom_status:
        streamlit.subheader("Tren status")
        gambar = grafik.bar(tren_status, color_discrete_map=WARNA_STATUS)
        gambar.update_layout(yaxis_title="Jumlah wilayah", legend_title_text="Status")
        gambar.update_xaxes(type="category")
        tampilkan_grafik(gambar, "tren_status")
    with kolom_ikp:
        streamlit.subheader("Tren rata-rata IKP")
        gambar = grafik.line(tren_ikp, markers=True)
        gambar.update_layout(yaxis_title="Rata-rata IKP", showlegend=False)
        gambar.update_xaxes(type="category")
        tampilkan_grafik(gambar, "tren_ikp")


def tampilkan_prioritas(perbandingan, prioritas):
    streamlit.subheader("Prioritas pengecekan")
    streamlit.caption(
        "Urutan: alasan terbanyak, lalu IKP terendah. Batas penurunan "
        f"{core.BATAS_PENURUNAN_IKP} poin adalah usulan tim, bukan standar Bapanas. "
        "Hasil model tidak mengubah urutan."
    )
    kolom_tabel = [
        core.KOLOM_PROVINSI,
        core.KOLOM_KABUPATEN,
        "Status Sebelumnya",
        core.KOLOM_STATUS,
        "IKP",
        "Perubahan IKP",
        "Alasan",
        "Indeks Terlemah",
        "Pemeriksaan Model",
        "Keyakinan Model",
    ]
    if prioritas.empty:
        streamlit.info("Tidak ada wilayah yang memenuhi aturan prioritas.")
    else:
        streamlit.dataframe(prioritas[kolom_tabel], hide_index=True)
    with streamlit.expander("Lihat wilayah yang perlu dicek ulang menurut model"):
        cek_ulang = perbandingan[perbandingan["Pemeriksaan Model"] == "Cek ulang"]
        kolom_cek_ulang = [kolom for kolom in kolom_tabel if kolom != "Alasan"]
        streamlit.dataframe(cek_ulang[kolom_cek_ulang], hide_index=True)
    streamlit.warning(ekspor_presentasi.CATATAN)
    streamlit.caption(
        "Indeks terlemah dibandingkan dengan seluruh wilayah Indonesia pada tahun yang sama. "
        "Ini bukan bukti penyebab. Perbedaan model juga belum tentu berarti data Bapanas salah."
    )


def tampilkan_detail_wilayah(data, perbandingan):
    streamlit.subheader("Detail wilayah")
    pilihan = perbandingan.sort_values([core.KOLOM_PROVINSI, core.KOLOM_KABUPATEN])
    nama_wilayah = {
        wilayah["Kunci"]: f"{wilayah[core.KOLOM_KABUPATEN]}, {wilayah[core.KOLOM_PROVINSI]}"
        for _, wilayah in pilihan.iterrows()
    }
    kunci = streamlit.selectbox(
        "Kabupaten/kota", list(nama_wilayah), format_func=nama_wilayah.get
    )
    # Kunci dipakai karena ejaan nama wilayah dapat berubah antartahun.
    data_wilayah = data[data[core.KOLOM_KABUPATEN].map(core.buat_kunci_wilayah) == kunci]
    data_wilayah = data_wilayah.sort_values(core.KOLOM_TAHUN)
    gambar = grafik.line(
        data_wilayah, x=core.KOLOM_TAHUN, y=[*core.KOLOM_INDEKS, "IKP"], markers=True
    )
    gambar.update_layout(yaxis_title="Nilai (0–100)", legend_title_text="Indikator")
    gambar.update_xaxes(type="category")
    tampilkan_grafik(gambar, "detail_wilayah")


# ---------- Halaman 2: Cek dengan ML ----------
def tampilkan_pemeriksaan_model(data):
    streamlit.header("Pemeriksaan konsistensi dengan machine learning")
    streamlit.info(
        "Model meniru klasifikasi Bapanas pada tahun yang sama, bukan meramal masa depan. "
        "Hasilnya tidak boleh dipakai untuk menentukan penerima bantuan."
    )
    kolom_hilang = [kolom for kolom in core.KOLOM_MODEL if kolom not in data]
    if kolom_hilang:
        streamlit.error("Kolom tidak ditemukan: " + ", ".join(kolom_hilang))
        return
    data = data.dropna(subset=[*KOLOM_KUNCI, core.KOLOM_STATUS])
    daftar_tahun = sorted(data[core.KOLOM_TAHUN].astype(int).unique())
    if len(daftar_tahun) < 2:
        streamlit.error("Diperlukan minimal dua tahun data.")
        return

    tahun = int(streamlit.selectbox("Tahun evaluasi", daftar_tahun[:0:-1]))
    hasil = periksa_dengan_model(data, tahun)
    if hasil is None:
        streamlit.error("Data latih harus memiliki minimal dua status.")
        return

    status_bapanas, status_model = hasil[core.KOLOM_STATUS], hasil["Status Model"]
    akurasi = accuracy_score(status_bapanas, status_model)
    nilai_f1 = f1_score(status_bapanas, status_model, average="weighted", zero_division=0)
    angka_utama = {
        "Wilayah diperiksa": len(hasil),
        "Cek ulang": int((hasil["Pemeriksaan Model"] == "Cek ulang").sum()),
        "Akurasi": core.tulis_angka(akurasi * 100) + "%",
        "Weighted F1": core.tulis_angka(nilai_f1, 4),
    }
    for kolom, (nama_angka, nilai) in zip(streamlit.columns(4), angka_utama.items()):
        kolom.metric(nama_angka, nilai)

    tampilkan_peta_model(hasil)

    streamlit.subheader("Perbandingan jumlah status")
    jumlah_status = pandas.DataFrame(
        {"Bapanas": status_bapanas.value_counts(), "Model": status_model.value_counts()}
    )
    jumlah_status = jumlah_status.reindex(core.URUTAN_STATUS).fillna(0)
    gambar = grafik.bar(jumlah_status, barmode="group")
    gambar.update_layout(xaxis_title="Status", yaxis_title="Jumlah wilayah", legend_title_text="")
    tampilkan_grafik(gambar, "perbandingan_status")

    streamlit.subheader("Hasil setiap wilayah")
    streamlit.dataframe(hasil, hide_index=True)
    with streamlit.expander("Evaluasi model"):
        streamlit.text(classification_report(status_bapanas, status_model, zero_division=0))
        status_muncul = set(status_bapanas) | set(status_model)
        daftar_status = [status for status in core.URUTAN_STATUS if status in status_muncul]
        daftar_status += sorted(status_muncul - set(daftar_status))
        matriks = confusion_matrix(status_bapanas, status_model, labels=daftar_status)
        gambar = grafik.imshow(
            matriks,
            x=daftar_status,
            y=daftar_status,
            text_auto=True,
            labels={"x": "Model", "y": "Bapanas", "color": "Jumlah"},
        )
        tampilkan_grafik(gambar, "confusion_matrix")
    tombol_unduh_csv("Unduh hasil pemeriksaan (CSV)", hasil, f"pemeriksaan_model_{tahun}.csv")


def tampilkan_peta_model(hasil):
    with streamlit.sidebar.expander("Gunakan peta lain"):
        berkas_peta = streamlit.file_uploader("Unggah GeoJSON", type=["geojson", "json"])
        kolom_nama, kolom_provinsi = "name", None
        isi_berkas = PETA_BAWAAN.read_bytes()
        if berkas_peta is not None:
            isi_berkas = berkas_peta.getvalue()
            try:
                wilayah_pertama = json.loads(isi_berkas)["features"][0]
                daftar_kolom = list(wilayah_pertama["properties"])
            except (ValueError, KeyError, IndexError, TypeError):
                streamlit.error("GeoJSON tidak valid.")
                return
            kolom_nama = streamlit.selectbox("Kolom nama kabupaten/kota", daftar_kolom)
            kolom_provinsi = streamlit.selectbox("Kolom provinsi", [None, *daftar_kolom])

    peta = siapkan_peta(isi_berkas, kolom_nama, kolom_provinsi)
    kolom_kiri, kolom_kanan = streamlit.columns(2)
    with kolom_kiri:
        streamlit.subheader("Status Bapanas")
        tidak_ditemukan = gambar_peta(
            hasil, peta, core.KOLOM_STATUS, "peta_bapanas", kolom_provinsi, lebar_peta=400
        )
    with kolom_kanan:
        streamlit.subheader("Status menurut model")
        gambar_peta(
            hasil, peta, "Status Model", "peta_model", kolom_provinsi, lebar_peta=400
        )
    if not tidak_ditemukan.empty:
        with streamlit.expander("Wilayah yang tidak ditemukan pada peta"):
            streamlit.dataframe(tidak_ditemukan[KOLOM_KUNCI], hide_index=True)


# ---------- Halaman 3: Jelajah Data ----------
@streamlit.cache_data(ttl=6 * 60 * 60, show_spinner="Mencari dataset Bapanas…")
def cari_dataset(kategori, prioritas, sifat, kata_kunci):
    return bapanas.cari_dataset(kategori, prioritas, sifat, kata_kunci)


def tampilkan_pencarian_dataset():
    """Pencarian dimulai setelah tombol ditekan. CSV diunduh lewat browser."""
    streamlit.subheader("1. Cari dan unduh dari Bapanas")
    with streamlit.form("pencarian"):
        kolom = streamlit.columns(4)
        kategori = kolom[0].selectbox("Kategori", list(bapanas.KATEGORI))
        prioritas = kolom[1].selectbox("Prioritas", list(bapanas.PRIORITAS))
        sifat = kolom[2].selectbox("Sifat data", list(bapanas.SIFAT_DATA), index=1)
        kata_kunci = kolom[3].text_input("Judul dataset")
        mulai_mencari = streamlit.form_submit_button("Cari dataset")

    if mulai_mencari:
        try:
            daftar_dataset = cari_dataset(
                bapanas.KATEGORI[kategori],
                bapanas.PRIORITAS[prioritas],
                bapanas.SIFAT_DATA[sifat],
                kata_kunci.strip(),
            )
            streamlit.session_state["daftar_dataset"] = daftar_dataset
            if not daftar_dataset:
                streamlit.info("Tidak ada dataset yang cocok.")
        except bapanas.KesalahanBapanas as kesalahan:
            streamlit.warning(f"{kesalahan} Aplikasi menampilkan hasil pencarian terakhir.")
            if "daftar_dataset" not in streamlit.session_state:
                streamlit.session_state["daftar_dataset"] = baca_daftar_tersimpan()
        else:
            simpan_daftar_dataset(daftar_dataset)

    for dataset in streamlit.session_state.get("daftar_dataset", []):
        streamlit.markdown(f"- [{dataset['judul']}]({dataset['alamat']}) · {dataset['sifat']}")


def baca_daftar_tersimpan():
    try:
        return json.loads(DAFTAR_TERSIMPAN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def simpan_daftar_dataset(daftar_dataset):
    try:
        FOLDER_TERSIMPAN.mkdir(parents=True, exist_ok=True)
        isi_berkas = json.dumps(daftar_dataset, ensure_ascii=False)
        DAFTAR_TERSIMPAN.write_text(isi_berkas, encoding="utf-8")
    except OSError:
        streamlit.warning("Hasil pencarian tidak dapat disimpan.")


def tampilkan_jelajah_data():
    streamlit.header("Jelajah Data")
    tampilkan_pencarian_dataset()

    streamlit.subheader("2. Tampilkan data")
    unggahan = streamlit.file_uploader("Unggah CSV dari Bapanas", type="csv", key="csv_jelajah")
    berkas_tersimpan = sorted(
        berkas for berkas in FOLDER_TERSIMPAN.glob("*.csv") if berkas != DATA_TERSIMPAN
    )
    pilihan = streamlit.selectbox(
        "Atau pilih contoh data yang tersimpan",
        berkas_tersimpan,
        format_func=lambda berkas: berkas.stem.replace("-", " ").replace("_", " "),
    )
    sumber = unggahan if unggahan is not None else pilihan
    if sumber is None:
        streamlit.info("Unggah CSV untuk melihat datanya.")
        return
    try:
        data = baca_csv(sumber)
    except (OSError, ValueError) as kesalahan:
        streamlit.error(f"CSV tidak dapat dibaca: {kesalahan}")
        return
    data.columns = [str(kolom).strip() for kolom in data.columns]
    if data.empty:
        streamlit.info("CSV ini tidak memiliki baris data.")
        return

    ringkasan = core.ringkas_dataset(data)
    streamlit.caption(f"Sumber: {sumber.name} · {len(data)} baris · {len(data.columns)} kolom")
    if ringkasan["kolom_tahun"] and ringkasan["indikator"]:
        tampilkan_tren_dataset(data, ringkasan)
    else:
        streamlit.info("Grafik tren memerlukan kolom tahun dan satu indikator angka.")
    with streamlit.expander("Lihat data dan kualitas kolom"):
        streamlit.dataframe(ringkasan["informasi"], hide_index=True)
        if ringkasan["indikator"]:
            streamlit.dataframe(data[ringkasan["indikator"]].describe().T)
        streamlit.dataframe(data, hide_index=True)
    tombol_unduh_csv("Unduh data ini (CSV)", data, "jelajah_data.csv")


def tampilkan_tren_dataset(data, ringkasan):
    kolom_kiri, kolom_kanan = streamlit.columns(2)
    indikator = kolom_kiri.selectbox("Indikator", ringkasan["indikator"])
    kelompok = kolom_kanan.selectbox(
        "Kelompokkan menurut",
        [None, *ringkasan["kolom_kelompok"]],
        index=1 if ringkasan["kolom_kelompok"] else 0,
        format_func=lambda pilihan: pilihan or "Tanpa kelompok",
    )
    if kelompok:
        daftar_pilihan = sorted(data[kelompok].dropna().unique(), key=str)
        dipilih = streamlit.multiselect(
            "Pilih maksimal lima", daftar_pilihan, daftar_pilihan[:1], max_selections=5
        )
        data = data[data[kelompok].isin(dipilih)]

    tren, dirata_rata = core.buat_tren(data, ringkasan["kolom_tahun"], indikator, kelompok)
    if tren.empty:
        streamlit.info("Tidak ada data untuk pilihan ini.")
        return
    gambar = grafik.line(
        tren, x=ringkasan["kolom_tahun"], y=indikator, color=kelompok, markers=True
    )
    gambar.update_xaxes(type="category")
    tampilkan_grafik(gambar, "tren_jelajah_data")
    if dirata_rata:
        streamlit.warning(
            "Beberapa baris digabung dengan rata-rata tanpa bobot. Periksa dulu apakah "
            "baris total dan rinciannya tercampur sebelum memakai grafik ini."
        )


# ---------- Aplikasi utama ----------
def jalankan_aplikasi():
    streamlit.set_page_config(page_title="PanganCare", page_icon="🌾", layout="wide")
    streamlit.title("🌾 PanganCare")
    streamlit.caption("Data dan visualisasi kerentanan pangan untuk bahan rapat")

    halaman = streamlit.sidebar.radio(
        "Halaman", ["Visualisasi Rapat", "Cek dengan ML", "Jelajah Data"]
    )
    if halaman == "Jelajah Data":
        tampilkan_jelajah_data()
        return

    data, sumber, masalah = muat_data_utama()
    if core.KOLOM_TAHUN in data:
        tahun = data[core.KOLOM_TAHUN].dropna()
        if not tahun.empty:
            sumber += f" (data {int(tahun.min())}–{int(tahun.max())})"
    streamlit.caption(f"Sumber: {sumber}")
    if halaman == "Visualisasi Rapat":
        tampilkan_visualisasi_rapat(data, sumber, masalah)
    else:
        tampilkan_pemeriksaan_model(data)


jalankan_aplikasi()
