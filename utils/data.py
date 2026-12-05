"""
utils/data.py
Fungsi untuk memuat dan mengolah data ulasan untuk Dashboard Monitoring
di halaman "Tentang Proyek".
"""

from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

from utils.theme_classifier import kategori_keluhan

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "data" / "6_dataset_dashboard.csv"

# Nama kolom standar yang dipakai di seluruh dashboard.
KOL_TANGGAL = "tanggal"
KOL_RATING = "rating"
KOL_TEKS = "raw_text"
KOL_LABEL = "label"
KOL_NORMALISASI = "normalisasi"
KOL_TEMA = "tema_keluhan"
KOL_KEYWORDS = "keywords"

# Nama kolom pada CSV ekspor notebook (hasil scraping Google Play Store) ->
# nama standar dashboard. Alias hanya dipakai bila kolom standarnya belum ada,
# sehingga CSV yang sudah memakai nama standar tetap terbaca apa adanya.
ALIAS_KOLOM = {
    "at": KOL_TANGGAL,
    "score": KOL_RATING,
}

# Format tanggal pada CSV: bulan/hari/tahun (mis. 7/16/2026), BUKAN hari/bulan.
# Dibaca dengan dayfirst=True akan salah bulan pada sebagian besar baris.
FORMAT_TANGGAL = "%m/%d/%Y"

# Kolom yang wajib ada agar dashboard bisa berjalan sama sekali.
KOLOM_WAJIB = [KOL_TEKS, KOL_LABEL]

# Enam kategori tema keluhan hasil penelitian (urutan tetap -- jangan diubah,
# harus konsisten dengan utils/theme_classifier.py dan hasil penelitian).
TEMA_LIST = [
    "Bug & Update Sistem",
    "Tiket & Pembayaran",
    "Tracking & Akurasi Bus",
    "Informasi Rute & Navigasi",
    "Layanan Operasional",
    "Lainnya",
]


def _rapikan_kolom(df: pd.DataFrame) -> pd.DataFrame:
    """Bersihkan nama kolom CSV ekspor lalu samakan dengan nama standar dashboard.

    - Membuang kolom "Unnamed: n" (kolom kosong sisa ekspor Excel).
    - Memangkas spasi pada nama kolom (mis. "score " -> "score").
    - Mengganti nama kolom sesuai ALIAS_KOLOM.
    """
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")].copy()
    df.columns = [str(k).strip() for k in df.columns]
    rename = {
        asal: baru
        for asal, baru in ALIAS_KOLOM.items()
        if asal in df.columns and baru not in df.columns
    }
    return df.rename(columns=rename)


def _parse_tanggal(nilai: pd.Series) -> pd.Series:
    """Ubah kolom tanggal menjadi datetime.

    Format utama bulan/hari/tahun (FORMAT_TANGGAL). Nilai yang tidak cocok
    dicoba lagi sebagai ISO (2026-07-16) agar CSV berformat ISO tetap terbaca.
    Nilai yang tetap tidak valid menjadi NaT.
    """
    teks = nilai.astype(str).str.strip()
    hasil = pd.to_datetime(teks, format=FORMAT_TANGGAL, errors="coerce")
    sisa = hasil.isna()
    if sisa.any():
        hasil.loc[sisa] = pd.to_datetime(teks[sisa], format="ISO8601", errors="coerce")
    return hasil


def load_dataset() -> Optional[pd.DataFrame]:
    """Memuat dataset ulasan hasil penelitian untuk dashboard monitoring.

    Return None apabila file dataset belum tersedia atau belum memiliki
    kolom minimum (raw_text, label) -- supaya halaman dapat menampilkan
    fallback yang aman, bukan error, ketika file belum diekspor dari
    notebook penelitian.

    Hasil di-cache, tetapi cache dikunci pada waktu-ubah file CSV: begitu file
    diganti, data dibaca ulang otomatis (tanpa perlu menghapus cache manual atau
    me-restart Streamlit).
    """
    if not DATASET_PATH.exists():
        return None
    return _muat_dataset(DATASET_PATH.stat().st_mtime_ns)


@st.cache_data(show_spinner="Memuat data ulasan...")
def _muat_dataset(versi_berkas: int) -> Optional[pd.DataFrame]:
    """Baca & olah CSV. `versi_berkas` (waktu-ubah file) hanya berfungsi sebagai
    kunci cache; nilainya tidak dipakai di dalam fungsi."""
    df = _rapikan_kolom(pd.read_csv(DATASET_PATH))

    for kolom in KOLOM_WAJIB:
        if kolom not in df.columns:
            return None

    df[KOL_LABEL] = df[KOL_LABEL].astype(str).str.lower().str.strip()

    # Kolom tanggal & rating sifatnya opsional. Jika ada tapi tidak valid
    # sama sekali, dianggap tidak tersedia (fitur terkait otomatis
    # disembunyikan oleh halaman, bukan memaksakan tampilan yang salah).
    if KOL_TANGGAL in df.columns:
        df[KOL_TANGGAL] = _parse_tanggal(df[KOL_TANGGAL])
        if df[KOL_TANGGAL].notna().sum() == 0:
            df = df.drop(columns=[KOL_TANGGAL])

    if KOL_RATING in df.columns:
        df[KOL_RATING] = pd.to_numeric(df[KOL_RATING], errors="coerce")
        if df[KOL_RATING].notna().sum() == 0:
            df = df.drop(columns=[KOL_RATING])

    # Tema keluhan & kata kunci SELALU dihitung ulang di sini (bukan dibaca
    # apa adanya dari CSV) memakai utils/theme_classifier.py -- modul yang
    # sama persis dipakai halaman Analisis Sentimen. Ini menjamin hasil
    # kategorisasi pada dashboard selalu konsisten dengan hasil di halaman
    # analisis, dan menghindari masalah serialisasi list saat disimpan/
    # dibaca dari CSV.
    teks_acuan = df[KOL_NORMALISASI] if KOL_NORMALISASI in df.columns else df[KOL_TEKS]

    tema_hasil: List[Optional[str]] = []
    keyword_hasil: List[List[str]] = []
    for label, teks in zip(df[KOL_LABEL], teks_acuan):
        if label != "negatif":
            tema_hasil.append(None)
            keyword_hasil.append([])
            continue
        tema, kw = kategori_keluhan(str(teks))
        tema_hasil.append(tema)
        keyword_hasil.append(kw)

    df[KOL_TEMA] = tema_hasil
    df[KOL_KEYWORDS] = keyword_hasil

    return df


def punya_kolom(df: pd.DataFrame, kolom: str) -> bool:
    """Cek apakah kolom tersedia di dataframe dan punya minimal satu nilai valid."""
    if kolom not in df.columns:
        return False
    # .any() mengembalikan numpy.bool_, bukan bool bawaan Python -- di-cast
    # eksplisit di sini supaya tipe kembalian fungsi ini benar-benar `bool`.
    return bool(df[kolom].notna().any())


def rentang_tanggal(df: pd.DataFrame) -> Optional[Tuple[pd.Timestamp, pd.Timestamp]]:
    """Rentang tanggal (min, max) yang tersedia pada dataset, atau None jika
    kolom tanggal tidak tersedia."""
    if not punya_kolom(df, KOL_TANGGAL):
        return None
    return df[KOL_TANGGAL].min(), df[KOL_TANGGAL].max()


def filter_periode(
    df: pd.DataFrame,
    tanggal_mulai: Optional[date],
    tanggal_akhir: Optional[date],
) -> pd.DataFrame:
    """Filter dataframe berdasarkan rentang tanggal (inklusif kedua ujung).

    Jika kolom tanggal tidak tersedia, atau salah satu batas tanggal
    bernilai None, mengembalikan df apa adanya (tidak ada yang bisa
    difilter berdasarkan waktu).
    """
    if not punya_kolom(df, KOL_TANGGAL) or tanggal_mulai is None or tanggal_akhir is None:
        return df.copy()

    # Dibandingkan langsung sebagai Timestamp (bukan lewat .dt.date, yang
    # bertipe object dan sulit dilacak oleh type checker) -- batas_akhir
    # digeser +1 hari lalu dipakai "<" supaya seluruh hari tanggal_akhir
    # (jam berapa pun) tetap ikut terhitung.
    batas_awal = pd.Timestamp(tanggal_mulai)
    batas_akhir = pd.Timestamp(tanggal_akhir) + pd.Timedelta(days=1)
    mask: pd.Series = (df[KOL_TANGGAL] >= batas_awal) & (df[KOL_TANGGAL] < batas_akhir)
    hasil: pd.DataFrame = df.loc[mask].copy()
    return hasil


def granularitas_waktu(tanggal: pd.Series) -> str:
    """Pilih granularitas agregasi waktu secara adaptif ('D'/'W'/'ME')
    berdasarkan rentang tanggal yang tersedia pada data yang sedang
    ditampilkan, supaya grafik tren tetap terbaca baik baik untuk periode
    pendek (harian) maupun rentang panjang (bulanan)."""
    tanggal_valid = tanggal.dropna()
    if tanggal_valid.empty:
        return "D"
    rentang_hari = (tanggal_valid.max() - tanggal_valid.min()).days
    if rentang_hari <= 31:
        return "D"
    if rentang_hari <= 180:
        return "W"
    return "ME"