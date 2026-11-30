# PanganCare: data dan visualisasi pangan untuk rapat

PanganCare membantu menyiapkan bahan rapat dari data kerentanan pangan Bapanas. Pengguna memilih provinsi dan tahun, melihat visualisasinya, lalu mengunduh PPT atau CSV. Machine learning hanya dipakai untuk menandai wilayah yang perlu dicek ulang.

## Menjalankan aplikasi

Gunakan PowerShell di folder proyek:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

## Halaman aplikasi

| Halaman | Kegunaan |
|---|---|
| **Visualisasi Rapat** | Ringkasan, peta, tren, prioritas pengecekan, detail wilayah, serta unduhan PPT dan CSV |
| **Cek dengan ML** | Membandingkan status Bapanas dengan hasil Random Forest |
| **Jelajah Data** | Mencari dataset Bapanas dan membuat grafik dari CSV |

Untuk menyimpan peta atau grafik sebagai PNG, klik ikon kamera pada gambar.

## Memperbarui data utama

Aplikasi bisa langsung dipakai dengan `data/dataset_bapanas_2024_2026.csv`. Saat ada data baru:

1. Buka **Perbarui data utama** di panel kiri.
2. Buka halaman Bapanas, lalu unduh CSV lewat browser.
3. Unggah CSV ke aplikasi.
4. Kalau datanya lolos pemeriksaan, klik **Simpan sebagai data utama**.

Tombol simpan hanya muncul jika ada berkas `data/live/izinkan_simpan.txt`. Buat berkas kosong ini hanya di komputer sendiri. **Jangan unggah ke GitHub**, karena semua pengunjung aplikasi online akan bisa mengganti data utama. Di aplikasi online, CSV unggahan hanya dipakai selama sesi pengunggah.

Untuk memperbarui aplikasi online, periksa CSV baru di komputer, ganti isi `data/dataset_bapanas_2024_2026.csv`, lalu unggah perubahannya ke GitHub.

Data disimpan di `data/live/data_utama_terbaru.csv` dan dipakai saat aplikasi dibuka lagi. CSV yang tidak lolos pemeriksaan tidak akan menimpa data tersimpan. Untuk kembali ke data bawaan, hapus file tersebut. Sebagian layanan hosting menghapus data tersimpan saat aplikasi dimulai ulang. Jika itu terjadi, aplikasi memakai data bawaan.

Kolom yang diperlukan:

- `Nama Provinsi`, `Nama Kabupaten`, `Tahun`
- `Indeks Ketersediaan`, `Indeks Keterjangkauan`, `Indeks Pemanfaatan`
- `IKP`, `Status Kerentanan`

Halaman ML tetap bisa memakai CSV tanpa kolom `IKP`, tetapi CSV itu tidak bisa disimpan sebagai data utama.

### Mengapa data tidak diunduh otomatis?

Pada 29 November 2026, `robots.txt` Bapanas mencantumkan `Disallow: /download/` untuk bot. Belum jelas apakah aturan ini juga berlaku untuk unduhan yang dimulai pengguna. Halaman Ketentuan Penggunaan tidak menjelaskannya, dan halaman Kebijakan Privasi sedang error. Karena itu, aplikasi tidak mengunduh berkas dari alamat tersebut. Pengguna mengunduhnya sendiri lewat browser. Kalau ingin menambahkan unduhan otomatis, tanyakan dulu ke Bapanas.

Pencarian dataset hanya berjalan setelah tombol **Cari dataset** ditekan. Situs Bapanas tidak punya API publik. Kalau susunan situs berubah, kode pencarian mungkin perlu diperbaiki. Kalau situs tidak bisa diakses, aplikasi menampilkan hasil pencarian terakhir jika ada.

## Aturan prioritas pengecekan

Wilayah masuk daftar kalau memenuhi minimal satu alasan:

1. Statusnya turun dibandingkan tahun data sebelumnya.
2. IKP turun minimal 5 poin.
3. Termasuk Sangat Rentan, Rentan, atau Agak Rentan.

Wilayah dengan alasan terbanyak ditampilkan lebih dulu. Kalau jumlah alasannya sama, wilayah dengan IKP terendah didahulukan. Hasil ML tidak memengaruhi urutan.

- Batas 5 poin adalah usulan tim, bukan standar Bapanas. Nilainya bisa diubah lewat `BATAS_PENURUNAN_IKP` di `core.py`.
- Prioritas berarti **perlu dicek**, bukan penetapan penerima bantuan.
- Penurunan angka belum tentu menunjukkan perubahan kondisi di lapangan.
- Indeks terlemah adalah indeks dengan peringkat nasional terendah pada tahun yang dipilih. Ini bukan bukti penyebab.
- Rata-rata IKP tidak memperhitungkan jumlah penduduk.

## Cara membaca hasil ML

Untuk memeriksa data 2026, model belajar dari tiga indeks dan status tahun 2024–2025. Model lalu memakai indeks 2026 untuk menebak status 2026. Jadi, model meniru klasifikasi Bapanas dan **tidak meramal masa depan**. Hasil yang berbeda belum tentu berarti data Bapanas salah.

Hasil pengujian dengan scikit-learn 1.9.1:

| Tahun | Akurasi | Weighted F1 | Cek ulang |
|---|---|---|---|
| 2026 | 91,44% | 0,9147 | 44 dari 514 wilayah |
| 2025 | 89,49% | 0,8923 | 54 dari 514 wilayah |

Hasil bisa sedikit berbeda kalau versi library berbeda.

## Susunan kode

| File | Isi |
|---|---|
| `app.py` | Tiga halaman aplikasi, peta, dan Random Forest |
| `core.py` | Pemeriksaan data, perbandingan tahun, prioritas, dan ringkasan |
| `bapanas.py` | Pencarian daftar dataset Bapanas |
| `ekspor_presentasi.py` | Pembuatan PPT rapat |
| `test_core.py` | Pengecekan logika utama |

Jalankan pengecekan:

```powershell
python test_core.py
```

## Catatan tentang peta dan Jelajah Data

- Nama wilayah dicocokkan dengan membedakan kabupaten dan kota. Kunci ini juga dipakai untuk mencocokkan nama yang ejaannya berubah antartahun.
- Semua 514 wilayah pada data 2026 cocok dengan `data/kab_kota.geojson`. Batas wilayah pada peta bukan batas hukum.
- Latar belakang peta memerlukan koneksi internet.
- Di Jelajah Data, beberapa baris pada tahun dan kelompok yang sama digabung dengan rata-rata tanpa bobot. Periksa dulu apakah baris total dan rinciannya tercampur.

Sumber batas wilayah yang dapat ditinjau:

- `https://github.com/AlfianAliM/Indonesia-GeoJSON`
- `https://github.com/aaronsanger/idn-geojson`

Periksa lisensi sumber peta sebelum membagikan aplikasi.
