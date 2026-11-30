"""Pencarian daftar dataset di situs Open Data Badan Pangan Nasional.

File ini hanya mengambil daftar dataset. Berkas CSV diunduh sendiri oleh
pengguna lewat browser karena robots.txt situs mencantumkan "Disallow: /download/".
Situs tidak memiliki API publik, jadi pencarian memakai komponen Livewire.
"""

import html
import re

import requests

ALAMAT_SITUS = "https://data.badanpangan.go.id"
ALAMAT_DATA_UTAMA = f"{ALAMAT_SITUS}/datasetpublications/cky/ikp-kabupaten-kota-2024-2026"
ALAMAT_DATA_KERAWANAN = f"{ALAMAT_SITUS}/datasetpublications?category=2"
BATAS_WAKTU = 25  # detik
IDENTITAS_PERAMBAN = {"User-Agent": "Mozilla/5.0"}

KATEGORI = {
    "Ketersediaan Pangan": 4,
    "Keterjangkauan Pangan": 3,
    "Kerawanan Pangan dan Gizi": 2,
    "Keamanan Pangan": 1,
    "Pemenuhan Konsumsi Pangan dan Gizi": 5,
}
PRIORITAS = {"Semua": "", "Prioritas": "1", "Non Prioritas": "2"}
SIFAT_DATA = {"Semua": "", "Terbuka": "1", "Tertutup": "0", "Terbatas": "2"}

POLA_DATASET = re.compile(
    r'<a href="(https://data\.badanpangan\.go\.id/datasetpublications/[^"]+)"'
    r"[\s\S]*?<h5[^>]*>([\s\S]*?)</h5>([\s\S]*?)</a>"
)


class KesalahanBapanas(RuntimeError):
    """Situs Bapanas tidak dapat dihubungi atau susunan halamannya berubah."""


def cari_dataset(kategori, prioritas="", sifat="", kata_kunci=""):
    """Cari dataset. Situs menampilkan paling banyak 10 hasil."""
    alamat_halaman = f"{ALAMAT_SITUS}/datasetpublications?category={kategori}"
    try:
        sesi = requests.Session()
        sesi.headers.update(IDENTITAS_PERAMBAN)
        jawaban = sesi.get(alamat_halaman, timeout=BATAS_WAKTU)
        jawaban.raise_for_status()
        token = re.search(r'name="csrf-token" content="([^"]+)"', jawaban.text)
        kondisi_halaman = re.search(r'wire:snapshot="([\s\S]*?)"\s+wire:effects', jawaban.text)
        if not token or not kondisi_halaman:
            raise KesalahanBapanas("Susunan halaman Bapanas berubah.")

        isi_permintaan = {
            "_token": token.group(1),
            "components": [
                {
                    "snapshot": html.unescape(kondisi_halaman.group(1)),
                    "updates": {
                        "searchDataset": kata_kunci,
                        "searchJenisDataset": prioritas,
                        "searchSifatDataset": sifat,
                    },
                    "calls": [],
                }
            ],
        }
        jawaban = sesi.post(
            f"{ALAMAT_SITUS}/livewire/update",
            json=isi_permintaan,
            headers={
                "X-CSRF-TOKEN": token.group(1),
                "X-Livewire": "1",
                "Accept": "application/json",
                "Referer": alamat_halaman,
            },
            timeout=BATAS_WAKTU,
        )
        jawaban.raise_for_status()
        isi_halaman = jawaban.json()["components"][0]["effects"]["html"]
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as kesalahan:
        raise KesalahanBapanas(
            f"Daftar dataset Bapanas tidak dapat diambil ({type(kesalahan).__name__})."
        ) from kesalahan
    return baca_daftar_dataset(isi_halaman)


def baca_daftar_dataset(isi_halaman):
    """Ambil judul, alamat, dan sifat dataset dari HTML."""
    daftar_dataset = []
    for alamat, judul, keterangan in POLA_DATASET.findall(isi_halaman):
        sifat = re.search(r"(Terbuka|Terbatas|Tertutup)</span>", keterangan)
        daftar_dataset.append(
            {
                "judul": html.unescape(re.sub(r"\s+", " ", judul)).strip(),
                "alamat": alamat,
                "sifat": sifat.group(1) if sifat else "",
            }
        )
    return daftar_dataset
