# pyright: basic
"""
utils/wordcloud_util.py
Pengolahan teks & pembuatan wordcloud untuk Dashboard Monitoring.

Catatan desain:
- Ukuran kata = jumlah ULASAN yang memuat kata itu (document frequency), bukan
  jumlah kemunculan total, agar satu ulasan yang mengulang-ulang satu kata
  tidak membuat kata tersebut tampak dominan.
- Wordcloud sengaja dibuat opsional: bila paket `wordcloud` belum terpasang,
  halaman tetap berjalan dan hanya bagian wordcloud yang menampilkan petunjuk.
"""

import io
import re
from collections import Counter
from typing import Any, Iterable, List, Tuple

import streamlit as st

# Import dibuat opsional. Dipakai `except Exception` (bukan hanya ImportError) karena
# wordcloud bergantung pada numpy/pillow/matplotlib yang bisa gagal dimuat dengan
# error lain (mis. versi biner tidak cocok); dalam kasus itu halaman tetap harus jalan.
_KelasWordCloud: Any = None
try:
    from wordcloud import WordCloud as _WordCloudImpor

    _KelasWordCloud = _WordCloudImpor
except Exception:  # pragma: no cover - bergantung pada lingkungan pengguna
    pass

# Didefinisikan tepat satu kali, sehingga selalu ada (tidak bisa "undefined").
WORDCLOUD_TERSEDIA: bool = _KelasWordCloud is not None

# Kata fungsi bahasa Indonesia (termasuk variasi tidak baku yang umum di ulasan).
# Dibuang karena tidak membawa makna jika berdiri sendiri pada wordcloud.
STOPWORDS_UMUM = frozenset("""
yang dan di ke dari ini itu untuk dengan pada juga saya aku kami kita kamu anda dia mereka
nya lah kah pun sih dong deh kok ya yah nih tuh lho
ada adalah akan agar atau bila bisa dapat dalam dll dua hanya jika kalau kalo kalau karena
lagi lain lebih masih mau oleh para pernah saja aja sama sangat sekali sebagai sebuah sedang
semua seperti serta setiap supaya tapi tetapi telah tentang tiap walau yaitu jadi buat
banget bgt banyak sudah udah udh sdh belum blm tidak tak gak ga nggak ngga gk tdk bukan
jangan sampai sampe cuma biar agak bikin dgn dg utk yg krn karna tp sy jd hrs harus
setelah sebelum ketika saat waktu lalu terus trus kemudian sehingga sedangkan
sini situ sana mana apa siapa kapan kenapa mengapa bagaimana gimana gmn
""".split())

# Nama produk/platform: muncul di hampir semua ulasan sehingga tidak membedakan
# ulasan positif dan negatif. Disembunyikan agar kata yang bermakna terlihat.
STOPWORDS_DOMAIN = frozenset("""
aplikasi aplikasinya apk app apps transjakarta jakarta trans tj jak
""".split())

STOPWORDS = STOPWORDS_UMUM | STOPWORDS_DOMAIN

_POLA_URL = re.compile(r"https?://\S+")
_POLA_BUKAN_HURUF = re.compile(r"[^a-z\s]")
_POLA_HURUF_BERULANG = re.compile(r"(.)\1{2,}")
_POLA_REALTIME = re.compile(r"real[\s\-]?time")


def tokenisasi(teks: Any) -> List[str]:
    """Pecah ulasan menjadi kata bermakna.

    Langkah: huruf kecil, buang URL/angka/tanda baca, satukan 'real time' menjadi
    'realtime', ringkas huruf berulang (mis. 'bagusss' -> 'bagus'), buang kata
    < 3 huruf dan stopword.
    """
    t = _POLA_URL.sub(" ", str(teks).lower())
    t = _POLA_REALTIME.sub("realtime", t)
    t = _POLA_BUKAN_HURUF.sub(" ", t)
    t = _POLA_HURUF_BERULANG.sub(r"\1", t)
    return [w for w in t.split() if len(w) >= 3 and w not in STOPWORDS]


def hitung_frekuensi_kata(teks_ulasan: Iterable[Any], maks_kata: int = 60) -> Tuple[List[Tuple[str, int]], int]:
    """Hitung kata teratas berdasarkan jumlah ulasan yang memuatnya.

    Return (daftar (kata, jumlah_ulasan) terurut menurun, jumlah ulasan yang dianalisis).
    Kata yang hanya muncul di 1 ulasan diabaikan bila ulasan cukup banyak (>= 20),
    agar cloud tidak dipenuhi kata langka/salah ketik.
    """
    daftar = list(teks_ulasan)
    n_ulasan = len(daftar)
    hitung: Counter[str] = Counter()
    for teks in daftar:
        hitung.update(set(tokenisasi(teks)))
    minimal = 2 if n_ulasan >= 20 else 1
    hasil = [(kata, n) for kata, n in hitung.most_common() if n >= minimal][:maks_kata]
    return hasil, n_ulasan


@st.cache_data(show_spinner=False)
def buat_wordcloud_png(frekuensi: Tuple[Tuple[str, int], ...], hue: int) -> bytes:
    """Buat gambar wordcloud (PNG, latar transparan) satu warna dasar.

    `hue` = sudut warna HSL (0 = merah, 212 = biru). Variasi hanya pada
    kecerahan sehingga cloud tetap satu warna dan tidak ramai.
    Hasil di-cache berdasarkan frekuensi + warna.
    """
    if not WORDCLOUD_TERSEDIA or not frekuensi:
        return b""

    def warna(*_args: Any, random_state: Any = None, **_kwargs: Any) -> str:
        terang = 30 if random_state is None else random_state.randint(28, 46)
        return f"hsl({hue}, 62%, {terang}%)"

    wc = _KelasWordCloud(
        width=900,
        height=420,
        mode="RGBA",
        background_color=None,  # None = latar transparan
        max_words=len(frekuensi),
        prefer_horizontal=0.95,
        relative_scaling=0.55,
        min_font_size=11,
        margin=6,
        color_func=warna,
        random_state=42,
    ).generate_from_frequencies(dict(frekuensi))

    buffer = io.BytesIO()
    wc.to_image().save(buffer, format="PNG")
    return buffer.getvalue()