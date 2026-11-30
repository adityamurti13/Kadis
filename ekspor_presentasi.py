"""Membuat PPT rapat. Grafik dan tabelnya dapat diedit di PowerPoint."""

import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

import core

WARNA_UTAMA = RGBColor(0, 84, 125)
WARNA_TEKS = RGBColor(40, 55, 65)
CATATAN = (
    "Prioritas berarti perlu dicek, bukan penetapan penerima bantuan. "
    "Penurunan angka belum tentu menunjukkan perubahan kondisi di lapangan."
)


def tambah_teks(slide, teks, posisi, ukuran=18, tebal=False, warna=WARNA_TEKS):
    """Posisi berisi jarak kiri, jarak atas, lebar, dan tinggi dalam inci."""
    kotak = slide.shapes.add_textbox(*[Inches(nilai) for nilai in posisi])
    kotak.text_frame.word_wrap = True
    daftar_teks = [teks] if isinstance(teks, str) else teks
    for nomor, isi in enumerate(daftar_teks):
        paragraf = kotak.text_frame.paragraphs[0] if nomor == 0 else kotak.text_frame.add_paragraph()
        paragraf.text = isi
        paragraf.space_after = Pt(8)
        paragraf.font.size = Pt(ukuran)
        paragraf.font.bold = tebal
        paragraf.font.color.rgb = warna


def tambah_slide(presentasi, judul, keterangan):
    slide = presentasi.slides.add_slide(presentasi.slide_layouts[5])
    kotak_judul = slide.shapes.title
    kotak_judul.left, kotak_judul.top = Inches(0.6), Inches(0.3)
    kotak_judul.width, kotak_judul.height = Inches(12.1), Inches(0.9)
    kotak_judul.text = judul
    tulisan = kotak_judul.text_frame.paragraphs[0]
    tulisan.alignment = PP_ALIGN.LEFT
    tulisan.font.size = Pt(28)
    tulisan.font.bold = True
    tulisan.font.color.rgb = WARNA_UTAMA
    tambah_teks(slide, [keterangan, CATATAN], (0.6, 6.55, 12.1, 0.8), ukuran=11)
    return slide


def tambah_grafik(slide, tabel, jenis_grafik, format_angka, warna=None):
    """Indeks tabel menjadi tahun. Setiap kolom menjadi satu seri grafik."""
    isi_grafik = CategoryChartData(number_format=format_angka)
    isi_grafik.categories = [str(tahun) for tahun in tabel.index]
    for nama_kolom in tabel.columns:
        isi_grafik.add_series(nama_kolom, tabel[nama_kolom].tolist())
    posisi = [Inches(nilai) for nilai in (0.6, 1.3, 12.1, 5.1)]
    grafik = slide.shapes.add_chart(jenis_grafik, *posisi, isi_grafik).chart
    grafik.has_title = False
    grafik.font.size = Pt(14)
    grafik.has_legend = len(tabel.columns) > 1
    if grafik.has_legend:
        grafik.legend.position = XL_LEGEND_POSITION.BOTTOM
        grafik.legend.include_in_layout = False
    grafik.value_axis.visible = False
    grafik.value_axis.has_major_gridlines = False

    bagian_grafik = grafik.plots[0]
    bagian_grafik.has_data_labels = True
    label = bagian_grafik.data_labels
    label.number_format = format_angka
    label.number_format_is_linked = False
    label.position = XL_LABEL_POSITION.OUTSIDE_END if warna else XL_LABEL_POSITION.ABOVE
    for seri in bagian_grafik.series:
        if warna:
            seri.format.fill.solid()
            seri.format.fill.fore_color.rgb = RGBColor.from_string(warna[seri.name].lstrip("#"))
        else:
            seri.format.line.color.rgb = WARNA_UTAMA
            seri.smooth = False


def tambah_tabel(slide, prioritas):
    judul_kolom = ["Wilayah", "Status", "IKP", "Perubahan IKP", "Alasan", "Indeks terlemah"]
    lebar_kolom = [2.7, 2.4, 0.8, 1.4, 3.1, 1.7]
    baris = [judul_kolom]
    for _, wilayah in prioritas.head(10).iterrows():
        status = wilayah[core.KOLOM_STATUS]
        if wilayah["Status Turun"]:
            status = f"{wilayah['Status Sebelumnya']} → {status}"
        baris.append(
            [
                f"{wilayah[core.KOLOM_KABUPATEN]}, {wilayah[core.KOLOM_PROVINSI]}",
                status,
                core.tulis_angka(wilayah["IKP"]),
                core.tulis_angka(wilayah["Perubahan IKP"]),
                wilayah["Alasan"],
                wilayah["Indeks Terlemah"].removeprefix("Indeks "),
            ]
        )
    posisi = [Inches(nilai) for nilai in (0.6, 1.2, sum(lebar_kolom), 0.4 * len(baris))]
    tabel = slide.shapes.add_table(len(baris), len(judul_kolom), *posisi).table
    for nomor_kolom, lebar in enumerate(lebar_kolom):
        tabel.columns[nomor_kolom].width = Inches(lebar)
    for nomor_baris, isi_baris in enumerate(baris):
        for nomor_kolom, isi in enumerate(isi_baris):
            sel = tabel.cell(nomor_baris, nomor_kolom)
            sel.margin_top = sel.margin_bottom = Inches(0.02)
            sel.text = isi
            sel.text_frame.paragraphs[0].font.size = Pt(12)
            if nomor_baris == 0:
                sel.fill.solid()
                sel.fill.fore_color.rgb = WARNA_UTAMA


def buat_presentasi(
    nama_daerah, tahun, sumber, angka_utama, ringkasan, tren_status, tren_ikp, prioritas, warna_status
):
    """Buat PPT empat slide dan kembalikan isinya sebagai byte."""
    presentasi = Presentation()
    presentasi.slide_width, presentasi.slide_height = Inches(13.333), Inches(7.5)
    keterangan = f"Filter: {nama_daerah}, {tahun}. Sumber: {sumber}"

    slide = tambah_slide(presentasi, f"Kerentanan Pangan: {nama_daerah}, {tahun}", keterangan)
    for nomor, (nama_angka, nilai) in enumerate(angka_utama.items()):
        jarak_kiri = 0.6 + nomor * 3.1
        tambah_teks(slide, str(nilai), (jarak_kiri, 1.4, 2.9, 0.7), 26, True, WARNA_UTAMA)
        tambah_teks(slide, nama_angka, (jarak_kiri, 2.1, 2.9, 0.7), 14)
    tambah_teks(slide, ringkasan, (0.6, 3.1, 12.1, 3.2), 20)

    slide = tambah_slide(presentasi, "Jumlah wilayah menurut status", keterangan)
    tambah_grafik(slide, tren_status, XL_CHART_TYPE.COLUMN_CLUSTERED, "0", warna_status)

    slide = tambah_slide(presentasi, "Rata-rata IKP (skala grafik tidak dari nol)", keterangan)
    tambah_grafik(slide, tren_ikp, XL_CHART_TYPE.LINE_MARKERS, "0.00")

    jumlah_tampil = min(len(prioritas), 10)
    judul = f"Prioritas pengecekan: {jumlah_tampil} dari {len(prioritas)} wilayah"
    slide = tambah_slide(presentasi, judul, keterangan)
    if prioritas.empty:
        tambah_teks(slide, "Tidak ada wilayah yang memenuhi aturan prioritas.", (0.6, 1.5, 12, 1), 20)
    else:
        tambah_tabel(slide, prioritas)

    hasil = io.BytesIO()
    presentasi.save(hasil)
    return hasil.getvalue()
