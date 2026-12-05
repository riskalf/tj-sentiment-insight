# pyright: basic
"""
pages/2_Dashboard_Monitoring.py
Dashboard Monitoring Ulasan Pengguna Aplikasi TJ + dokumentasi penelitian.
"""

import html
import inspect
import math
from datetime import date
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.data import (
    KOL_KEYWORDS,
    KOL_LABEL,
    KOL_NORMALISASI,
    KOL_RATING,
    KOL_TANGGAL,
    KOL_TEKS,
    KOL_TEMA,
    TEMA_LIST,
    filter_periode,
    granularitas_waktu,
    load_dataset,
    punya_kolom,
    rentang_tanggal,
)
from utils.ui import load_css, stat_card
from utils.wordcloud_util import WORDCLOUD_TERSEDIA, buat_wordcloud_png, hitung_frekuensi_kata

st.set_page_config(
    page_title="Dashboard Monitoring -- TJ Sentiment Insight",
    page_icon="\u2139\ufe0f",
    layout="wide",
)

load_css()

# ------------------------------------------------------------------
# Palet dibatasi: biru = positif/netral, merah = negatif, kuning = penekanan.
# Abu-abu hanya untuk teks, garis, dan kategori "Lainnya".
# ------------------------------------------------------------------
C_PRIMARY = "#0f4c81"
C_ACCENT = "#f0a202"
C_POSITIF = "#3672b3"
C_NEGATIF = "#b91c1c"
C_TEXT = "#0f172a"
C_TEXT_BODY = "#475569"
C_TEXT_MUTED = "#94a3b8"
C_BORDER = "#e2e8f0"
FONT_FAMILY = "Plus Jakarta Sans, sans-serif"

# Satu warna tetap per tema (urutan = TEMA_LIST). Sengaja tetap dalam keluarga
# biru + satu aksen kuning + abu-abu; merah dicadangkan untuk sentimen negatif.
WARNA_TEMA = ["#0f4c81", "#3672b3", "#8fb3d9", "#f0a202", "#475569", "#cbd5e1"]

PLOTLY_CONFIG = {"displayModeBar": False}

BULAN_ID = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
BULAN_PENDEK = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

PRESET_PERIODE = ["Seluruh periode", "6 bulan terakhir", "3 bulan terakhir", "30 hari terakhir", "Kustom"]

# Streamlit versi baru mengganti use_container_width dengan width="stretch".
# Pengecekan ini membuat kode tetap jalan di kedua versi.
_LEBAR_BARU = "width" in inspect.signature(st.plotly_chart).parameters


# ------------------------------------------------------------------
# Helper tampilan
# ------------------------------------------------------------------
def _tampilkan_chart(fig: go.Figure) -> None:
    """Tampilkan chart Plotly selebar container, kompatibel lintas versi Streamlit."""
    if _LEBAR_BARU:
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    else:
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def _tampilkan_tabel(data: pd.DataFrame, height: int = 380, column_config: dict[str, Any] | None = None) -> None:
    """Tampilkan dataframe selebar container, kompatibel lintas versi Streamlit."""
    if _LEBAR_BARU:
        st.dataframe(data, width="stretch", height=height, hide_index=True, column_config=column_config)
    else:
        st.dataframe(data, use_container_width=True, height=height, hide_index=True, column_config=column_config)


def _tampilkan_gambar(png: bytes) -> None:
    """Tampilkan gambar selebar container, kompatibel lintas versi Streamlit."""
    if _LEBAR_BARU:
        st.image(png, width="stretch")
    else:
        st.image(png, use_container_width=True)


def _apply_layout(fig: go.Figure, height: int = 300, showlegend: bool = False) -> go.Figure:
    """Layout dasar agar semua chart konsisten dengan tema aplikasi."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_FAMILY, color=C_TEXT_BODY, size=12),
        showlegend=showlegend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hoverlabel=dict(font=dict(family=FONT_FAMILY, size=12)),
    )
    # automargin: label sumbu yang panjang (nama tema) tidak terpotong.
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=C_BORDER, automargin=True)
    fig.update_yaxes(showgrid=True, gridcolor=C_BORDER, zeroline=False, automargin=True)
    return fig


def _judul_panel(judul: str, penjelasan: str = "") -> None:
    """Judul panel + satu kalimat penjelasan agar mudah dipahami pembaca non-teknis."""
    st.html(
        f'<div style="font-size:15px; font-weight:700; color:var(--tj-text); margin-bottom:2px">{judul}</div>'
        f'<div style="font-size:12.5px; color:var(--tj-text-body); margin-bottom:10px; line-height:1.5">'
        f"{penjelasan}</div>"
    )


def _spasi(px: int = 16) -> None:
    st.html(f'<div style="height:{px}px"></div>')


def _fmt_id(n: float) -> str:
    """Format angka dengan pemisah ribuan gaya Indonesia (titik)."""
    return f"{n:,.0f}".replace(",", ".")


def _dec_id(v: float, desimal: int = 1) -> str:
    """Angka desimal gaya Indonesia (koma), mis. 31.229 -> '31,2'."""
    return f"{v:.{desimal}f}".replace(".", ",")


def _pct1(v: float) -> str:
    """Persentase 1 desimal gaya Indonesia, mis. 31.229 -> '31,2%'."""
    return _dec_id(v, 1) + "%"


def _tgl_id(d: date) -> str:
    """Tanggal berbahasa Indonesia, mis. '16 Juli 2026'."""
    return f"{d.day} {BULAN_ID[d.month - 1]} {d.year}"


def _gabung_kata(k: Any) -> str:
    """Ubah daftar kata kunci menjadi teks 'a, b, c' untuk ditampilkan di tabel."""
    if isinstance(k, (list, tuple)) and len(k) > 0:
        return ", ".join(str(x) for x in k)
    return ""


def _ke_csv(tabel: pd.DataFrame) -> bytes:
    """Ubah tabel yang sedang tampil menjadi CSV untuk diunduh.

    - UTF-8 dengan BOM agar emoji & huruf khusus terbaca benar saat dibuka di Excel.
    - Tanggal ditulis ISO (YYYY-MM-DD) agar tidak ambigu antara bulan/hari.
    - Sel "\u2014" (= tidak dianalisis) dikosongkan, bukan ditulis sebagai tanda strip.
    - Sel teks yang diawali = + - @ diberi awalan ' agar Excel tidak menjalankannya
      sebagai rumus (ulasan berasal dari pengguna, jadi isinya tidak bisa dipercaya).
    """
    unduh = tabel.copy()
    if "Tanggal" in unduh.columns:
        unduh["Tanggal"] = pd.to_datetime(unduh["Tanggal"]).dt.strftime("%Y-%m-%d")
    unduh = unduh.replace("\u2014", "")
    for kolom in unduh.columns:
        if unduh[kolom].dtype == object or str(unduh[kolom].dtype).startswith("str"):
            unduh[kolom] = unduh[kolom].map(
                lambda v: "'" + v if isinstance(v, str) and v.lstrip()[:1] in ("=", "+", "-", "@") else v
            )
    return unduh.to_csv(index=False).encode("utf-8-sig")


# ------------------------------------------------------------------
# Helper waktu: semua grafik bertanggal memakai granularitas & rentang yang SAMA
# ------------------------------------------------------------------
def _teks_periode(ts: pd.Timestamp, freq: str, pendek: bool = False) -> str:
    """Label periode berbahasa Indonesia (tidak bergantung pada locale server)."""
    bulan = BULAN_PENDEK[ts.month - 1] if pendek else BULAN_ID[ts.month - 1]
    if freq == "D":
        return f"{ts.day} {bulan}" if pendek else f"{ts.day} {bulan} {ts.year}"
    if freq == "W":
        return f"{ts.day} {bulan}" if pendek else f"Pekan berakhir {ts.day} {bulan} {ts.year}"
    return f"{bulan} {ts.year}"


def _frasa_periode(ts: pd.Timestamp, freq: str) -> str:
    """Frasa untuk kalimat insight, mis. 'pada Februari 2026'."""
    bulan = BULAN_ID[ts.month - 1]
    if freq == "D":
        return f"pada {ts.day} {bulan} {ts.year}"
    if freq == "W":
        return f"pada pekan yang berakhir {ts.day} {bulan} {ts.year}"
    return f"pada {bulan} {ts.year}"


def _bins_waktu(df: pd.DataFrame, freq: str) -> pd.Index:
    """Daftar periode (termasuk yang kosong) untuk data yang sedang difilter."""
    return df.groupby(pd.Grouper(key=KOL_TANGGAL, freq=freq)).size().index


def _hitung_per_periode(df: pd.DataFrame, freq: str, bins: pd.Index, pisah: str | None = None) -> Any:
    """Jumlah ulasan per periode, disejajarkan ke `bins` (periode tanpa ulasan = 0).

    pisah=None -> Series; pisah='kolom' -> DataFrame (satu kolom per nilai)."""
    if pisah is None:
        return df.groupby(pd.Grouper(key=KOL_TANGGAL, freq=freq)).size().reindex(bins, fill_value=0)
    tabel = df.groupby([pd.Grouper(key=KOL_TANGGAL, freq=freq), pisah]).size().unstack(fill_value=0)
    return tabel.reindex(bins, fill_value=0)


def _atur_sumbu_waktu(fig: go.Figure, bins: pd.Index, freq: str, maks_tick: int = 8) -> list[str]:
    """Sumbu waktu berlabel Indonesia. Label lengkap dipakai di tooltip,
    label pendek (jarang) di sumbu supaya tidak berdesakan."""
    lengkap = [_teks_periode(pd.Timestamp(t), freq) for t in bins]
    pendek = [_teks_periode(pd.Timestamp(t), freq, pendek=True) for t in bins]
    langkah = max(1, math.ceil(len(lengkap) / maks_tick))
    fig.update_xaxes(
        type="category", categoryorder="array", categoryarray=lengkap,
        tickmode="array", tickvals=lengkap[::langkah], ticktext=pendek[::langkah],
    )
    return lengkap


# ------------------------------------------------------------------
# Filter periode: preset cepat + tanggal kustom (satu sumber kebenaran: session_state)
# ------------------------------------------------------------------
def _hitung_preset(nama: str, tgl_min: date, tgl_max: date) -> tuple[date, date]:
    """Rentang tanggal untuk preset. 'Terakhir' dihitung dari tanggal data paling baru."""
    akhir = pd.Timestamp(tgl_max)
    if nama == "6 bulan terakhir":
        mulai = (akhir - pd.DateOffset(months=6) + pd.Timedelta(days=1)).date()
    elif nama == "3 bulan terakhir":
        mulai = (akhir - pd.DateOffset(months=3) + pd.Timedelta(days=1)).date()
    elif nama == "30 hari terakhir":
        mulai = (akhir - pd.Timedelta(days=29)).date()
    else:
        mulai = tgl_min
    return max(mulai, tgl_min), tgl_max


def _terapkan_preset(tgl_min: date, tgl_max: date) -> None:
    nama = st.session_state.get("preset_periode", PRESET_PERIODE[0])
    if nama != "Kustom":
        mulai, akhir = _hitung_preset(nama, tgl_min, tgl_max)
        st.session_state["tgl_mulai"] = mulai
        st.session_state["tgl_akhir"] = akhir


def _tandai_kustom() -> None:
    st.session_state["preset_periode"] = "Kustom"


def _siapkan_state_filter(tgl_min: date, tgl_max: date) -> None:
    """Isi nilai awal filter, dan rapikan bila di luar rentang data."""
    st.session_state.setdefault("preset_periode", PRESET_PERIODE[0])
    for kunci, awal in (("tgl_mulai", tgl_min), ("tgl_akhir", tgl_max)):
        nilai = st.session_state.get(kunci)
        if not isinstance(nilai, date) or nilai < tgl_min or nilai > tgl_max:
            st.session_state[kunci] = awal


# ====================================================================
# BAGIAN 1 -- DASHBOARD MONITORING ULASAN PENGGUNA (dinamis, per periode)
# ====================================================================

st.html("""
<div style="font-size:24px; font-weight:700; color:var(--tj-text); margin-bottom:4px">
    Dashboard Monitoring Ulasan Pengguna
</div>
<p style="font-size:13.5px; color:var(--tj-text-body); margin:0 0 20px; line-height:1.6; max-width:760px">
    Gambaran cepat ulasan pengguna aplikasi TJ: Transjakarta di Google Play Store:
    seberapa banyak, bagaimana sentimennya, dan keluhan apa yang paling sering muncul.
    Pilih periode di bawah, dan seluruh angka serta grafik akan menyesuaikan.
</p>
""")

# df_semua = seluruh dataset. filtered_df = data setelah filter tanggal, dan
# menjadi SATU-SATUNYA sumber data untuk semua KPI & grafik yang bergantung waktu.
df_semua = load_dataset()
filtered_df = pd.DataFrame()
tanggal_mulai: date | None = None
tanggal_akhir: date | None = None

if df_semua is None:
    st.warning(
        "Dataset ulasan untuk dashboard (`data/6_dataset_dashboard.csv`) belum "
        "ditemukan, atau belum memiliki kolom `raw_text` dan `label`. Jalankan "
        "cuplikan kode ekspor dari notebook penelitian terlebih dahulu, lalu "
        "letakkan hasilnya di folder `data/` pada project ini. Bagian "
        "dokumentasi penelitian di bawah tetap dapat diakses tanpa file ini."
    )
else:
    rentang = rentang_tanggal(df_semua)

    with st.container(border=True):
        if rentang is not None:
            tgl_min, tgl_max = rentang[0].date(), rentang[1].date()
            _judul_panel(
                "Periode ulasan",
                f"Filter ini berlaku untuk seluruh dashboard di bawahnya. "
                f"Data tersedia dari {_tgl_id(tgl_min)} sampai {_tgl_id(tgl_max)}.",
            )
            _siapkan_state_filter(tgl_min, tgl_max)

            st.radio(
                "Rentang cepat", PRESET_PERIODE, horizontal=True, key="preset_periode",
                on_change=_terapkan_preset, args=(tgl_min, tgl_max),
            )
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                tanggal_mulai = st.date_input(
                    "Tanggal mulai", min_value=tgl_min, max_value=tgl_max,
                    key="tgl_mulai", format="DD/MM/YYYY", on_change=_tandai_kustom,
                )
            with col_f2:
                tanggal_akhir = st.date_input(
                    "Tanggal akhir", min_value=tgl_min, max_value=tgl_max,
                    key="tgl_akhir", format="DD/MM/YYYY", on_change=_tandai_kustom,
                )

            if tanggal_mulai is None or tanggal_akhir is None:
                st.info("Pilih tanggal mulai dan tanggal akhir untuk menampilkan dashboard.")
                st.stop()

            if tanggal_mulai > tanggal_akhir:
                st.error("Tanggal mulai tidak boleh melebihi tanggal akhir.")
                st.stop()

            filtered_df = filter_periode(df_semua, tanggal_mulai, tanggal_akhir)
            st.caption(
                f"Menampilkan {_fmt_id(len(filtered_df))} dari {_fmt_id(len(df_semua))} ulasan "
                f"({_tgl_id(tanggal_mulai)} \u2013 {_tgl_id(tanggal_akhir)})."
            )
        else:
            st.info(
                "Dataset saat ini belum memiliki kolom tanggal ulasan yang valid, "
                "sehingga filter periode dinonaktifkan dan seluruh data ditampilkan "
                "sekaligus."
            )
            filtered_df = df_semua.copy()

    if filtered_df.empty:
        st.info("Tidak ada ulasan pada periode yang dipilih. Coba perluas rentang tanggal.")

    _spasi(8)

if not filtered_df.empty:
    total = len(filtered_df)
    n_pos = int((filtered_df[KOL_LABEL] == "positif").sum())
    n_neg = int((filtered_df[KOL_LABEL] == "negatif").sum())
    pct_pos = n_pos / total * 100
    pct_neg = n_neg / total * 100

    df_neg_period = filtered_df[filtered_df[KOL_LABEL] == "negatif"]
    tema_tersedia = not df_neg_period.empty and bool(df_neg_period[KOL_TEMA].notna().any())
    counts_tema_neg = df_neg_period[KOL_TEMA].value_counts() if tema_tersedia else pd.Series(dtype=int)
    top_tema = str(counts_tema_neg.idxmax()) if tema_tersedia else "-"

    tampilkan_rating = punya_kolom(filtered_df, KOL_RATING)
    tampilkan_tanggal = punya_kolom(filtered_df, KOL_TANGGAL)

    # Granularitas & daftar periode dihitung SEKALI dari filtered_df, lalu dipakai
    # semua grafik waktu -> sumbu waktu selalu sejajar dan konsisten.
    freq_global = granularitas_waktu(filtered_df[KOL_TANGGAL]) if tampilkan_tanggal else "D"
    bins_global = _bins_waktu(filtered_df, freq_global) if tampilkan_tanggal else pd.Index([])

    # -------------------- KPI --------------------
    # Kolom terakhir (nama tema bisa panjang) dibuat lebih lebar agar tidak membungkus jadi 3 baris.
    kolom_kpi = st.columns([1, 1, 1, 1, 1.8] if tampilkan_rating else [1, 1, 1, 1.8])
    with kolom_kpi[0]:
        stat_card("Total Ulasan", _fmt_id(total), "pada periode terpilih")
    with kolom_kpi[1]:
        stat_card("Ulasan Positif", _fmt_id(n_pos), f"{_pct1(pct_pos)} dari total")
    with kolom_kpi[2]:
        stat_card("Ulasan Negatif", _fmt_id(n_neg), f"{_pct1(pct_neg)} dari total")
    if tampilkan_rating:
        with kolom_kpi[3]:
            rata_rating = pd.to_numeric(filtered_df[KOL_RATING], errors="coerce").mean()
            stat_card("Rata-rata Rating", _dec_id(rata_rating, 2), "dari skala 1\u20135")
    with kolom_kpi[-1]:
        if tema_tersedia:
            n_top = int(counts_tema_neg.max())
            stat_card("Tema Keluhan Terbanyak", top_tema,
                      f"{_fmt_id(n_top)} ulasan ({_pct1(n_top / n_neg * 100)} dari keluhan)")
        else:
            stat_card("Tema Keluhan Terbanyak", "-", "tidak ada ulasan negatif")

    _spasi(20)

    # -------------------- Ringkasan otomatis (dihitung dari filtered_df) --------------------
    def _susun_ringkasan() -> list[str]:
        butir = [
            f"Terdapat <b>{_fmt_id(total)}</b> ulasan pada periode ini, "
            f"<b>{_pct1(pct_neg)}</b> di antaranya bersentimen negatif."
        ]
        if tema_tersedia:
            butir.append(
                f"Tema keluhan yang paling banyak muncul adalah <b>{html.escape(top_tema)}</b> "
                f"({_fmt_id(int(counts_tema_neg.max()))} ulasan)."
            )
        if (
            df_semua is not None
            and tanggal_mulai is not None
            and tanggal_akhir is not None
            and punya_kolom(df_semua, KOL_TANGGAL)
        ):
            # Pembanding memakai df_semua secara sengaja: butuh data SEBELUM
            # tanggal mulai terpilih, yang tidak ada di filtered_df.
            durasi = (tanggal_akhir - tanggal_mulai).days + 1
            akhir_sebelum = pd.Timestamp(tanggal_mulai) - pd.Timedelta(days=1)
            mulai_sebelum = akhir_sebelum - pd.Timedelta(days=durasi - 1)
            df_sebelum = filter_periode(df_semua, mulai_sebelum.date(), akhir_sebelum.date())
            if not df_sebelum.empty:
                n_neg_sebelum = int((df_sebelum[KOL_LABEL] == "negatif").sum())
                if n_neg > n_neg_sebelum:
                    arah = "meningkat"
                elif n_neg < n_neg_sebelum:
                    arah = "menurun"
                else:
                    arah = "relatif stabil"
                butir.append(
                    f"Jumlah ulasan negatif <b>{arah}</b> dibandingkan periode sebelumnya "
                    f"dengan durasi sama ({_fmt_id(n_neg_sebelum)} \u2192 {_fmt_id(n_neg)} ulasan)."
                )
        if tampilkan_tanggal and not df_neg_period.empty:
            neg_per = _hitung_per_periode(df_neg_period, freq_global, bins_global)
            if int(neg_per.max()) > 0:
                puncak = pd.Timestamp(neg_per.index[int(neg_per.to_numpy().argmax())])
                butir.append(
                    f"Ulasan negatif terbanyak terjadi {_frasa_periode(puncak, freq_global)} "
                    f"({_fmt_id(int(neg_per.max()))} ulasan)."
                )
        return butir

    tab_ringkasan, tab_keluhan, tab_kata, tab_ulasan = st.tabs(
        ["Ringkasan", "Keluhan Pengguna", "Kata Sering Muncul", "Daftar Ulasan"]
    )

    # ==================== TAB 1 -- RINGKASAN ====================
    with tab_ringkasan:
        with st.container(border=True):
            _judul_panel("Ringkasan Periode Ini", "Disusun otomatis dari data pada periode yang dipilih.")
            daftar_li = "".join(f'<li style="margin-bottom:6px">{t}</li>' for t in _susun_ringkasan())
            st.html(
                f'<ul style="margin:0; padding-left:18px; font-size:13.5px; '
                f'color:var(--tj-text-body); line-height:1.7">{daftar_li}</ul>'
            )

        _spasi(12)

        with st.container(border=True):
            _judul_panel(
                "Tren Jumlah Ulasan",
                "Kapan volume ulasan naik atau turun. Tinggi batang = jumlah ulasan pada periode itu; "
                "warna menunjukkan bagian yang negatif dan positif.",
            )
            if tampilkan_tanggal:
                sent_per = _hitung_per_periode(filtered_df, freq_global, bins_global, KOL_LABEL)
                fig_tren = go.Figure()
                label_x = _atur_sumbu_waktu(fig_tren, bins_global, freq_global)
                # Negatif di dasar tumpukan agar naik-turunnya mudah diikuti.
                if "negatif" in sent_per.columns:
                    fig_tren.add_bar(x=label_x, y=sent_per["negatif"], name="Negatif",
                                     marker_color=C_NEGATIF,
                                     hovertemplate="%{y} ulasan<extra>Negatif</extra>")
                if "positif" in sent_per.columns:
                    fig_tren.add_bar(x=label_x, y=sent_per["positif"], name="Positif",
                                     marker_color=C_POSITIF,
                                     hovertemplate="%{y} ulasan<extra>Positif</extra>")
                # Jejak tak terlihat: hanya untuk menampilkan "Total" pada tooltip.
                fig_tren.add_scatter(x=label_x, y=sent_per.sum(axis=1), mode="markers",
                                     marker=dict(size=1, opacity=0), showlegend=False,
                                     hovertemplate="%{y} ulasan<extra>Total</extra>")
                fig_tren.update_layout(barmode="stack", hovermode="x unified",
                                       yaxis_title="Jumlah ulasan", bargap=0.25)
                _tampilkan_chart(_apply_layout(fig_tren, height=300, showlegend=True))

                if tanggal_mulai is not None and tanggal_akhir is not None and freq_global != "D":
                    awal_ts, akhir_ts = pd.Timestamp(tanggal_mulai), pd.Timestamp(tanggal_akhir)
                    belum_penuh = (
                        True if freq_global == "W"
                        else (not awal_ts.is_month_start or not akhir_ts.is_month_end)
                    )
                    if belum_penuh:
                        satuan = "pekan" if freq_global == "W" else "bulan"
                        st.caption(
                            f"Batang pertama/terakhir dapat mencakup {satuan} yang belum penuh "
                            f"karena tanggal mulai/akhir berada di tengah {satuan}."
                        )
            else:
                st.info("Kolom tanggal tidak tersedia -- tren dari waktu ke waktu tidak dapat ditampilkan.")

        _spasi(12)

        col_a, col_b = st.columns(2)
        with col_a:
            with st.container(border=True):
                _judul_panel(
                    "Komposisi Sentimen",
                    "Perbandingan ulasan positif dan negatif. Sentimen ditentukan dari rating "
                    "(1\u20132 negatif, 4\u20135 positif).",
                )
                fig_donut = go.Figure(go.Pie(
                    labels=["Positif", "Negatif"], values=[n_pos, n_neg], hole=0.62, sort=False,
                    marker=dict(colors=[C_POSITIF, C_NEGATIF]),
                    textinfo="label+percent", textfont=dict(size=12, color="white"),
                    customdata=[_fmt_id(n_pos), _fmt_id(n_neg)],
                    hovertemplate="%{label}: %{customdata} ulasan (%{percent})<extra></extra>",
                ))
                fig_donut.add_annotation(
                    text=f"<b>{_fmt_id(total)}</b><br>ulasan", showarrow=False,
                    font=dict(size=14, color=C_TEXT),
                )
                _tampilkan_chart(_apply_layout(fig_donut, height=280, showlegend=False))

        with col_b:
            with st.container(border=True):
                if tampilkan_rating:
                    _judul_panel(
                        "Distribusi Rating",
                        "Jumlah ulasan untuk tiap bintang. Merah = negatif, biru = positif, abu-abu = netral.",
                    )
                    rating_num = pd.to_numeric(filtered_df[KOL_RATING], errors="coerce")
                    n_tanpa_rating = int(rating_num.isna().sum())
                    rating_valid = rating_num[rating_num.between(1, 5)].astype(int)
                    counts_rating = rating_valid.value_counts().reindex([1, 2, 3, 4, 5], fill_value=0)
                    total_rating = int(counts_rating.sum())
                    colors_rating = [C_NEGATIF, C_NEGATIF, C_TEXT_MUTED, C_POSITIF, C_POSITIF]
                    fig_rating = go.Figure(go.Bar(
                        x=[f"{i} \u2605" for i in counts_rating.index], y=counts_rating.values,
                        marker_color=colors_rating, text=counts_rating.values, textposition="outside",
                        customdata=[
                            [_fmt_id(v), _pct1(v / total_rating * 100 if total_rating else 0)]
                            for v in counts_rating.values
                        ],
                        hovertemplate="Rating %{x}: %{customdata[0]} ulasan (%{customdata[1]})<extra></extra>",
                    ))
                    fig_rating.update_layout(yaxis_title="Jumlah ulasan")
                    _tampilkan_chart(_apply_layout(fig_rating, height=280))

                    catatan_rating: list[str] = []
                    if df_semua is not None and int(pd.to_numeric(df_semua[KOL_RATING], errors="coerce").eq(3).sum()) == 0:
                        catatan_rating.append(
                            "Rating 3 bernilai 0 karena ulasan berbintang 3 (netral) tidak digunakan dalam penelitian."
                        )
                    if n_tanpa_rating > 0:
                        catatan_rating.append(
                            f"{_fmt_id(n_tanpa_rating)} ulasan tanpa rating tidak dihitung pada grafik ini."
                        )
                    if catatan_rating:
                        st.caption(" ".join(catatan_rating))
                else:
                    _judul_panel("Distribusi Rating", "")
                    st.info("Kolom rating tidak tersedia pada dataset.")

    # ==================== TAB 2 -- KELUHAN PENGGUNA ====================
    with tab_keluhan:
        if not tema_tersedia:
            st.info("Tidak ada ulasan negatif dengan tema keluhan pada periode yang dipilih.")
        else:
            col_k1, col_k2 = st.columns(2)
            with col_k1:
                with st.container(border=True):
                    _judul_panel(
                        "Tema Keluhan Terbanyak",
                        "Jumlah ulasan negatif menurut temanya. Definisi tiap tema ada di bagian "
                        "\u201cTentang Penelitian\u201d di bawah.",
                    )
                    counts_tema = counts_tema_neg.reindex(TEMA_LIST, fill_value=0).sort_values(ascending=True)
                    total_neg_tema = int(counts_tema.sum())
                    pct_tema = [(v / total_neg_tema * 100 if total_neg_tema else 0) for v in counts_tema.values]
                    fig_tema = go.Figure(go.Bar(
                        x=counts_tema.values, y=counts_tema.index, orientation="h",
                        marker_color=C_PRIMARY,
                        text=[f"{int(v)} ({_pct1(p)})" for v, p in zip(counts_tema.values, pct_tema)],
                        textposition="outside", cliponaxis=False,
                        customdata=[_pct1(p) for p in pct_tema],
                        hovertemplate="%{y}<br>%{x} ulasan negatif (%{customdata} dari keluhan)<extra></extra>",
                    ))
                    fig_tema.update_layout(xaxis_title="Jumlah ulasan negatif")
                    fig_tema.update_yaxes(showgrid=False)
                    _tampilkan_chart(_apply_layout(fig_tema, height=320))
                    if KOL_NORMALISASI in df_neg_period.columns:
                        st.caption("Tema dihitung dari teks yang sudah dinormalisasi (sama dengan notebook penelitian).")
                    else:
                        st.caption(
                            "Tema dihitung dari teks asli karena kolom `normalisasi` tidak ada di dataset; "
                            "hasilnya dapat berbeda dari notebook penelitian."
                        )

            with col_k2:
                with st.container(border=True):
                    _judul_panel(
                        "Kata Kunci yang Sering Muncul",
                        "10 kata kunci yang paling sering terdeteksi pada ulasan negatif "
                        "(pencocokan kata kunci pada penelitian).",
                    )
                    if KOL_KEYWORDS in df_neg_period.columns:
                        kata = df_neg_period[KOL_KEYWORDS].explode().dropna().astype(str).str.strip()
                        kata = kata[kata != ""]
                    else:
                        kata = pd.Series(dtype=str)

                    if kata.empty:
                        st.info("Tidak ada kata kunci yang terdeteksi pada periode ini.")
                    else:
                        top_kata = kata.value_counts().head(10).sort_values(ascending=True)
                        fig_kata = go.Figure(go.Bar(
                            x=top_kata.values, y=top_kata.index, orientation="h",
                            marker_color=C_PRIMARY, text=top_kata.values, textposition="outside",
                            cliponaxis=False,
                            hovertemplate="\u201c%{y}\u201d muncul %{x} kali<extra></extra>",
                        ))
                        fig_kata.update_layout(xaxis_title="Jumlah kemunculan")
                        fig_kata.update_yaxes(showgrid=False)
                        _tampilkan_chart(_apply_layout(fig_kata, height=320))
                        st.caption("Satu ulasan dapat memuat lebih dari satu kata kunci.")

            _spasi(12)

            with st.container(border=True):
                _judul_panel(
                    "Perubahan Tema Keluhan dari Waktu ke Waktu",
                    "Apakah suatu tema lebih sering muncul pada periode tertentu. "
                    "Pilih satu tema untuk melihatnya secara terpisah.",
                )
                tema_pilihan = st.selectbox(
                    "Tema keluhan", ["Semua Tema Keluhan"] + list(TEMA_LIST), key="pilih_tema_tren",
                )
                if not tampilkan_tanggal:
                    st.info("Kolom tanggal tidak tersedia -- tren tema keluhan tidak dapat ditampilkan.")
                else:
                    data_tema = (
                        df_neg_period if tema_pilihan == "Semua Tema Keluhan"
                        else df_neg_period[df_neg_period[KOL_TEMA] == tema_pilihan]
                    )
                    if data_tema.empty:
                        st.info(f"Tidak ada ulasan bertema \u2018{tema_pilihan}\u2019 pada periode yang dipilih.")
                    else:
                        fig_tema_waktu = go.Figure()
                        label_t = _atur_sumbu_waktu(fig_tema_waktu, bins_global, freq_global)
                        if tema_pilihan == "Semua Tema Keluhan":
                            per_tema = _hitung_per_periode(data_tema, freq_global, bins_global, KOL_TEMA)
                            for i, nama_tema in enumerate(TEMA_LIST):
                                if nama_tema in per_tema.columns:
                                    fig_tema_waktu.add_bar(
                                        x=label_t, y=per_tema[nama_tema], name=nama_tema,
                                        marker_color=WARNA_TEMA[i % len(WARNA_TEMA)],
                                        hovertemplate="%{y} ulasan<extra>" + nama_tema + "</extra>",
                                    )
                            fig_tema_waktu.update_layout(barmode="stack", hovermode="x unified")
                            tampil_legenda = True
                        else:
                            per_satu = _hitung_per_periode(data_tema, freq_global, bins_global)
                            warna = WARNA_TEMA[TEMA_LIST.index(tema_pilihan) % len(WARNA_TEMA)]
                            fig_tema_waktu.add_bar(
                                x=label_t, y=per_satu.values, marker_color=warna,
                                hovertemplate="%{y} ulasan<extra>" + tema_pilihan + "</extra>",
                            )
                            fig_tema_waktu.update_layout(hovermode="x unified")
                            tampil_legenda = False
                        fig_tema_waktu.update_layout(yaxis_title="Jumlah ulasan negatif", bargap=0.25)
                        _tampilkan_chart(_apply_layout(fig_tema_waktu, height=320, showlegend=tampil_legenda))

        # Pemeriksaan konsistensi: bila CSV memuat kolom `tema_notebook` (tema hasil notebook penelitian),
        # bandingkan dengan tema yang dihitung aplikasi. Panel hanya muncul jika ada perbedaan.
        if df_semua is not None and "tema_notebook" in df_semua.columns:
            neg_semua = df_semua[df_semua[KOL_LABEL] == "negatif"]
            beda_tema = neg_semua[neg_semua[KOL_TEMA] != neg_semua["tema_notebook"]]
            if not beda_tema.empty:
                _spasi(12)
                with st.expander(
                    f"Pemeriksaan konsistensi data: {len(beda_tema)} ulasan bertema berbeda dari notebook"
                ):
                    st.caption(
                        "Kolom `tema_notebook` pada CSV berisi tema hasil notebook penelitian. Ulasan di bawah ini "
                        "dinilai berbeda oleh `utils/theme_classifier.py`, sehingga jumlah per tema di dashboard "
                        "bisa berbeda dari notebook. Panel ini hilang otomatis bila tidak ada perbedaan."
                    )
                    kol_teks_cek = KOL_NORMALISASI if KOL_NORMALISASI in beda_tema.columns else KOL_TEKS
                    tabel_beda = beda_tema[[kol_teks_cek, KOL_TEMA, "tema_notebook"]].rename(columns={
                        kol_teks_cek: "Teks yang diklasifikasi",
                        KOL_TEMA: "Tema di aplikasi",
                        "tema_notebook": "Tema di notebook",
                    })
                    _tampilkan_tabel(tabel_beda, height=min(90 + 36 * len(tabel_beda), 320))

    # ==================== TAB 3 -- KATA SERING MUNCUL ====================
    with tab_kata:
        if not WORDCLOUD_TERSEDIA:
            st.info(
                "Wordcloud memerlukan paket `wordcloud`. Pasang dengan `pip install wordcloud`, "
                "lalu tambahkan `wordcloud` ke requirements.txt."
            )
        else:
            memakai_normalisasi = KOL_NORMALISASI in filtered_df.columns
            kol_teks_awan = KOL_NORMALISASI if memakai_normalisasi else KOL_TEKS

            col_w1, col_w2 = st.columns(2)
            konfigurasi_awan = (
                (col_w1, "negatif", "Kata pada Ulasan Negatif",
                 "Kata yang paling sering dibahas pengguna ketika tidak puas.", 0),
                (col_w2, "positif", "Kata pada Ulasan Positif",
                 "Kata yang paling sering dibahas pengguna ketika puas.", 212),
            )
            for kolom_ui, label_sentimen, judul_awan, penjelasan_awan, hue_awan in konfigurasi_awan:
                with kolom_ui:
                    with st.container(border=True):
                        _judul_panel(judul_awan, penjelasan_awan)
                        teks_awan = filtered_df.loc[filtered_df[KOL_LABEL] == label_sentimen, kol_teks_awan]
                        frek_kata, n_ulasan_awan = hitung_frekuensi_kata(teks_awan)
                        if n_ulasan_awan < 5:
                            st.info(
                                f"Ulasan {label_sentimen} pada periode ini terlalu sedikit "
                                f"({_fmt_id(n_ulasan_awan)}) untuk membentuk wordcloud yang bermakna."
                            )
                        else:
                            _tampilkan_gambar(buat_wordcloud_png(tuple(frek_kata), hue_awan))
                            lima_teratas = ", ".join(f"{k} ({_fmt_id(n)})" for k, n in frek_kata[:5])
                            st.caption(
                                f"Dari {_fmt_id(n_ulasan_awan)} ulasan {label_sentimen}. "
                                f"Paling banyak: {lima_teratas}."
                            )

            catatan_awan = [
                "Ukuran kata menunjukkan berapa banyak ulasan yang memuatnya (angka dalam kurung = jumlah ulasan).",
                "Kata umum (mis. \u201cyang\u201d, \u201cdan\u201d, \u201ctidak\u201d) dan nama produk "
                "(\u201caplikasi\u201d, \u201ctransjakarta\u201d) disembunyikan agar kata yang bermakna terlihat.",
                "Kata dibaca terpisah dari konteksnya: misalnya \u201cbagus\u201d pada ulasan negatif bisa berasal "
                "dari \u201ctidak bagus\u201d. Buka tab Daftar Ulasan untuk membaca kalimat lengkapnya.",
            ]
            if not memakai_normalisasi:
                catatan_awan.append(
                    "Teks yang dipakai adalah ulasan asli tanpa stemming, sehingga bentuk kata yang berbeda "
                    "(mis. \u201cmembantu\u201d dan \u201cngebantu\u201d) dihitung terpisah."
                )
            st.caption(" ".join(catatan_awan))

    # ==================== TAB 4 -- DAFTAR ULASAN ====================
    with tab_ulasan:
        with st.container(border=True):
            _judul_panel(
                "Daftar Ulasan Pengguna",
                "Baca langsung ulasan pada periode terpilih. Gunakan pencarian atau filter "
                "untuk mempersempit daftar.",
            )
            col_t0, col_t1, col_t2 = st.columns([2, 1, 1])
            with col_t0:
                cari_kata = st.text_input("Cari kata dalam ulasan", placeholder="mis. saldo, error, rute",
                                          key="cari_ulasan")
            with col_t1:
                filter_sentimen = st.selectbox("Sentimen", ["Semua", "Positif", "Negatif"], key="filter_sentimen_tabel")
            with col_t2:
                filter_tema = st.selectbox(
                    "Tema keluhan", ["Semua"] + list(TEMA_LIST), key="filter_tema_tabel",
                    disabled=(filter_sentimen == "Positif"),
                    help="Tema keluhan hanya ditentukan untuk ulasan negatif.",
                )

            data_tabel = filtered_df.copy()
            if filter_sentimen != "Semua":
                data_tabel = data_tabel[data_tabel[KOL_LABEL] == filter_sentimen.lower()]
            if filter_tema != "Semua" and filter_sentimen != "Positif":
                data_tabel = data_tabel[data_tabel[KOL_TEMA] == filter_tema]
            if cari_kata.strip():
                data_tabel = data_tabel[
                    data_tabel[KOL_TEKS].astype(str).str.contains(cari_kata.strip(), case=False, regex=False, na=False)
                ]
            if tampilkan_tanggal:
                data_tabel = data_tabel.sort_values(KOL_TANGGAL, ascending=False)

            peta_kolom: dict[str, str] = {}
            konfig_kolom: dict[str, Any] = {}
            if punya_kolom(data_tabel, KOL_TANGGAL):
                peta_kolom[KOL_TANGGAL] = "Tanggal"
                konfig_kolom["Tanggal"] = st.column_config.DateColumn("Tanggal", format="DD/MM/YYYY", width="small")
            if punya_kolom(data_tabel, KOL_RATING):
                peta_kolom[KOL_RATING] = "Rating"
                konfig_kolom["Rating"] = st.column_config.NumberColumn("Rating", format="%d", width="small")
            peta_kolom[KOL_TEKS] = "Ulasan"
            konfig_kolom["Ulasan"] = st.column_config.TextColumn("Ulasan", width="large")
            peta_kolom[KOL_LABEL] = "Sentimen"

            # Tema & kata kunci hanya ditentukan untuk ulasan negatif. Bila yang ditampilkan
            # hanya ulasan positif, kedua kolom itu pasti kosong sehingga disembunyikan;
            # bila bercampur, sel kosong ditulis "\u2014" (bukan "None") dan dijelaskan di tooltip.
            tampilkan_kolom_keluhan = filter_sentimen != "Positif"
            if tampilkan_kolom_keluhan:
                peta_kolom[KOL_TEMA] = "Tema Keluhan"
                data_tabel["_keywords_str"] = data_tabel[KOL_KEYWORDS].apply(_gabung_kata)
                peta_kolom["_keywords_str"] = "Kata Kunci Terdeteksi"
                keterangan_kolom = "Hanya ditentukan untuk ulasan negatif. Tanda \u2014 berarti tidak dianalisis."
                konfig_kolom["Tema Keluhan"] = st.column_config.TextColumn(
                    "Tema Keluhan", help=keterangan_kolom, width="medium")
                konfig_kolom["Kata Kunci Terdeteksi"] = st.column_config.TextColumn(
                    "Kata Kunci Terdeteksi", help=keterangan_kolom, width="medium")

            tabel_tampil = data_tabel[list(peta_kolom.keys())].rename(columns=peta_kolom)
            tabel_tampil["Sentimen"] = tabel_tampil["Sentimen"].str.capitalize()
            if tampilkan_kolom_keluhan:
                tabel_tampil["Tema Keluhan"] = tabel_tampil["Tema Keluhan"].fillna("\u2014")
                tabel_tampil["Kata Kunci Terdeteksi"] = tabel_tampil["Kata Kunci Terdeteksi"].replace("", "\u2014")
            kol_info, kol_unduh = st.columns([4, 1])
            with kol_info:
                st.caption(
                    f"Menampilkan {_fmt_id(len(tabel_tampil))} dari {_fmt_id(len(filtered_df))} ulasan pada periode ini."
                    + (" Tema keluhan hanya ditentukan untuk ulasan negatif." if filter_sentimen == "Semua" else "")
                )
            with kol_unduh:
                if not tabel_tampil.empty:
                    bagian_nama = ["ulasan_tj"]
                    if tanggal_mulai is not None and tanggal_akhir is not None:
                        bagian_nama += [tanggal_mulai.isoformat(), tanggal_akhir.isoformat()]
                    if filter_sentimen != "Semua":
                        bagian_nama.append(filter_sentimen.lower())
                    st.download_button(
                        "Unduh CSV", data=_ke_csv(tabel_tampil), file_name="_".join(bagian_nama) + ".csv",
                        mime="text/csv", key="unduh_ulasan",
                        help="Mengunduh isi tabel sesuai periode, filter, dan pencarian yang sedang aktif.",
                    )
            if tabel_tampil.empty:
                st.info("Tidak ada ulasan yang cocok dengan pencarian/filter ini.")
            else:
                _tampilkan_tabel(tabel_tampil, height=420, column_config=konfig_kolom)

st.html('<div style="margin:32px 0; border-top:1px solid var(--tj-border)"></div>')

# ====================================================================
# BAGIAN 2 -- DOKUMENTASI PENELITIAN (statis, hasil penelitian tetap)
# ====================================================================

# ---------------------------------------------------------------------------
# HASIL EKSPERIMEN -- sumber: notebook "[8] TJ.ipynb"
#   * SVM      : sel "6. Evaluasi SVM" + "Simpan metrik SVM (Macro Avg)"
#   * IndoBERT : sel "9. Evaluasi IndoBERT" + tabel Trainer per epoch
# Semua angka di bagian dokumentasi WAJIB dibaca dari blok ini (jangan diketik
# ulang di tempat lain) agar KPI, tabel, grafik, dan confusion matrix selalu konsisten.
# ---------------------------------------------------------------------------
DATA_LATIH = 1550
DATA_UJI = 388

# Skor macro average (%), dibulatkan 2 desimal dari output notebook.
HASIL_MODEL = {
    "SVM": {"Accuracy": 96.39, "Precision": 91.80, "Recall": 95.14, "F1-Score": 93.37},
    "IndoBERT": {"Accuracy": 96.65, "Precision": 91.72, "Recall": 96.66, "F1-Score": 93.96},
}

# Confusion matrix: baris = aktual [negatif, positif], kolom = prediksi [negatif, positif].
CM_SVM = [[56, 4], [10, 318]]
# Baris atas (58, 2) terbaca langsung dari gambar notebook; baris bawah (11, 317)
# dihitung dari metrik yang tercetak (akurasi 0,9665 = 375/388; precision negatif 0,84).
CM_INDOBERT = [[58, 2], [11, 317]]

# Loss IndoBERT per epoch (tabel Trainer pada notebook).
EPOCH = [1, 2, 3]
LOSS_TRAIN = [0.401980, 0.096568, 0.044537]
LOSS_VAL = [0.141768, 0.125714, 0.179056]


def _pct_id(v: float) -> str:
    """Persentase berformat Indonesia, mis. 96.65 -> '96,65%'."""
    return f"{v:.2f}".replace(".", ",") + "%"


def _benar(cm: list[list[int]]) -> int:
    return cm[0][0] + cm[1][1]


def chart_perbandingan_model() -> go.Figure:
    """Membuat grafik perbandingan performa model (hasil tetap, dari notebook)."""
    metrics = list(HASIL_MODEL["SVM"].keys())
    svm = list(HASIL_MODEL["SVM"].values())
    bert = list(HASIL_MODEL["IndoBERT"].values())
    fig = go.Figure()
    fig.add_bar(name="SVM", x=metrics, y=svm, marker_color=C_TEXT_MUTED,
                text=[f"{v:.2f}%" for v in svm], textposition="outside",
                hovertemplate="SVM \u2013 %{x}: %{y:.2f}%<extra></extra>")
    fig.add_bar(name="IndoBERT", x=metrics, y=bert, marker_color=C_PRIMARY,
                text=[f"{v:.2f}%" for v in bert], textposition="outside",
                hovertemplate="IndoBERT \u2013 %{x}: %{y:.2f}%<extra></extra>")
    # Sumbu sengaja mulai dari 0 agar batang tidak melebih-lebihkan selisih antar-model.
    fig.update_layout(barmode="group", yaxis_range=[0, 112],
                      yaxis_title="Skor macro average (%)")
    return _apply_layout(fig, height=340, showlegend=True)


def chart_confusion_matrix(z: list[list[int]], colorscale: str) -> go.Figure:
    """Menampilkan confusion matrix dalam bentuk heatmap (hasil tetap, dari notebook).

    Memakai go.Heatmap (bukan plotly.figure_factory.create_annotated_heatmap yang
    sudah dihapus pada Plotly 7) sehingga aman di semua versi Plotly.
    """
    labels = ["Negatif", "Positif"]
    fig = go.Figure(go.Heatmap(
        z=z, x=labels, y=labels, colorscale=colorscale, showscale=False,
        text=z, texttemplate="%{text}", textfont=dict(size=16),
        hovertemplate="Aktual %{y}<br>Prediksi %{x}<br>Jumlah %{z}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", title_text="Aktual")
    fig.update_xaxes(title_text="Prediksi", side="bottom")
    return _apply_layout(fig, height=280)


def chart_training_curve() -> go.Figure:
    """Membuat kurva training dan validation loss IndoBERT (hasil tetap, dari notebook)."""
    epochs = EPOCH
    train_loss = LOSS_TRAIN
    val_loss = LOSS_VAL
    fig = go.Figure()
    fig.add_scatter(x=epochs, y=train_loss, name="Training Loss", mode="lines+markers",
                    line=dict(color=C_ACCENT, width=3), marker=dict(size=8))
    fig.add_scatter(x=epochs, y=val_loss, name="Validation Loss", mode="lines+markers",
                    line=dict(color=C_PRIMARY, width=3), marker=dict(size=8))
    fig.update_layout(xaxis_title="Epoch", yaxis_title="Loss",
                      xaxis=dict(tickmode="array", tickvals=[1, 2, 3]))
    return _apply_layout(fig, height=300, showlegend=True)


st.html("""
<div style="font-size:18px; font-weight:700; color:var(--tj-text); margin-bottom:4px">
    Dokumentasi Penelitian
</div>
<p style="font-size:13px; color:var(--tj-text-body); margin:0 0 16px">
    Metodologi, perbandingan model, dan batasan dari penelitian di balik prototipe ini.
</p>
""")

with st.expander("Tentang Penelitian"):
    KPI = [
        ("Data Terlabeli", "1.938"),
        ("Data Latih / Uji", f"{_fmt_id(DATA_LATIH)} / {_fmt_id(DATA_UJI)}"),
        ("Akurasi Terbaik", _pct_id(max(h["Accuracy"] for h in HASIL_MODEL.values()))),
        ("F1-Score Terbaik (macro)", _pct_id(max(h["F1-Score"] for h in HASIL_MODEL.values()))),
        ("Tema Keluhan", "6 Kategori"),
    ]
    kpi_cols = st.columns(len(KPI))
    for col, (label, value) in zip(kpi_cols, KPI):
        with col:
            st.html(f"""
            <div class="tj-stat-card">
                <div class="tj-stat-label">{label}</div>
                <div class="tj-stat-value" style="font-size:19px">{value}</div>
            </div>
            """)

    st.html('<div style="height:18px"></div>')

    CRISP_DM = [
        ("Business Understanding",
         "Merumuskan tujuan penelitian: memahami sentimen dan tema keluhan "
         "pengguna aplikasi TJ: Transjakarta lewat ulasan Google Play Store."),
        ("Data Understanding",
         "Mengumpulkan ulasan lewat scraping Google Play Store (11 Mei 2024 "
         "\u2013 16 Juli 2026) hingga diperoleh 1.938 ulasan, lalu mengamati "
         "distribusi rating dan tanggal ulasan."),
        ("Data Preparation",
         "Pelabelan otomatis dari rating (1\u20132 negatif, 4\u20135 positif), case folding, "
         "pembersihan noise, normalisasi kata tidak baku, tokenisasi, stopword removal, "
         "dan stemming (khusus jalur SVM)."),
        ("Modeling",
         "Melatih dan membandingkan dua model: Support Vector Machine "
         "dengan TF-IDF dan SMOTE, serta fine-tuning IndoBERT dengan weighted loss."),
        ("Evaluation",
         "Membandingkan accuracy, precision, recall, dan F1-score (macro "
         "average) kedua model pada data uji yang sama."),
        ("Deployment",
         "Prototipe ini -- aplikasi Streamlit yang mengimplementasikan "
         "model terbaik (IndoBERT) untuk analisis sentimen interaktif."),
    ]
    langkah_html = "".join(
        f'''<div style="display:flex; gap:14px; margin-bottom:16px">
            <div style="flex-shrink:0; width:28px; height:28px; border-radius:50%;
                        background:var(--tj-primary-light); color:var(--tj-primary);
                        display:flex; align-items:center; justify-content:center;
                        font-size:13px; font-weight:700">{i}</div>
            <div>
                <div style="font-size:14px; font-weight:500; color:var(--tj-text); margin-bottom:2px">
                    {nama}
                </div>
                <div style="font-size:13px; color:var(--tj-text-body); line-height:1.6">
                    {deskripsi}
                </div>
            </div>
        </div>'''
        for i, (nama, deskripsi) in enumerate(CRISP_DM, start=1)
    )
    st.html(f"""
    <div style="font-size:15px; font-weight:700; color:var(--tj-text); margin:8px 0 16px">
        Tahapan Penelitian (CRISP-DM)
    </div>
    {langkah_html}
    """)

    KATEGORI_TEMA = [
        ("ti-bug", "Bug & Update Sistem",
         "Masalah teknis aplikasi: error, force close, atau tidak bisa dibuka setelah pembaruan."),
        ("ti-credit-card", "Tiket & Pembayaran",
         "Kendala transaksi: isi saldo, scan QR, atau saldo terpotong tanpa transaksi berhasil."),
        ("ti-map-pin", "Tracking & Akurasi Bus",
         "Ketidaksesuaian data posisi atau estimasi waktu kedatangan bus secara real-time."),
        ("ti-route", "Informasi Rute & Navigasi",
         "Kejelasan informasi rute, halte, koridor, dan arah tujuan pada aplikasi."),
        ("ti-steering-wheel", "Layanan Operasional",
         "Kualitas layanan di lapangan: sopir, armada, waktu tunggu, dan kebersihan."),
        ("ti-dots", "Lainnya",
         "Keluhan yang tidak cocok dengan kata kunci pada lima kategori di atas."),
    ]
    kategori_html = "".join(
        f'''<div style="background:var(--tj-bg); border:1px solid var(--tj-border);
                    border-radius:8px; padding:12px">
            <div style="font-size:13px; font-weight:500; color:var(--tj-text); margin-bottom:4px">
                <i class="ti {ikon}" style="color:var(--tj-primary); margin-right:4px"></i>{nama}
            </div>
            <div style="font-size:12px; color:var(--tj-text-body); line-height:1.5">{deskripsi}</div>
        </div>'''
        for ikon, nama, deskripsi in KATEGORI_TEMA
    )
    st.html(f"""
    <div style="font-size:15px; font-weight:700; color:var(--tj-text); margin:24px 0 16px">
        Kategori Tema Keluhan
    </div>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px">
        {kategori_html}
    </div>
    <p style="font-size:11px; color:var(--tj-text-muted); margin-top:10px">
        Tema keluhan dideteksi lewat pencocokan kata kunci dan frasa berbobot (rule-based;
        frasa 2 poin, kata 1 poin) pada teks yang sudah dinormalisasi, hanya dijalankan
        untuk ulasan berlabel negatif (berdasarkan rating).
    </p>
    """)

    TEKNOLOGI = ["Python", "Streamlit", "Plotly", "Hugging Face Transformers",
                 "IndoBERT", "Scikit-learn", "PyTorch"]
    chip_html = "".join(f'<span class="tj-chip">{t}</span>' for t in TEKNOLOGI)
    st.html(f"""
    <div style="font-size:15px; font-weight:700; color:var(--tj-text); margin:24px 0 16px">
        Teknologi yang Digunakan
    </div>
    <div>{chip_html}</div>
    """)

with st.expander("Hasil Perbandingan Model"):
    def _sel(nilai: float, unggul: bool) -> str:
        gaya = "font-weight:700; color:var(--tj-primary)" if unggul else "color:var(--tj-text-body)"
        return f'<td style="padding:10px 4px; text-align:right; {gaya}">{_pct_id(nilai)}</td>'

    baris_html = "".join(
        f'''<tr style="border-bottom:1px solid var(--tj-border)">
            <td style="padding:10px 4px; color:var(--tj-text-body)">{metrik}{" (macro)" if metrik != "Accuracy" else ""}</td>
            {_sel(HASIL_MODEL["SVM"][metrik], HASIL_MODEL["SVM"][metrik] > HASIL_MODEL["IndoBERT"][metrik])}
            {_sel(HASIL_MODEL["IndoBERT"][metrik], HASIL_MODEL["IndoBERT"][metrik] > HASIL_MODEL["SVM"][metrik])}
        </tr>'''
        for metrik in HASIL_MODEL["SVM"]
    )
    _tampilkan_chart(chart_perbandingan_model())
    st.html(f"""
    <div class="tj-card" style="padding:20px">
        <table style="width:100%; border-collapse:collapse; font-size:13px">
            <thead>
                <tr style="border-bottom:2px solid var(--tj-border)">
                    <th style="text-align:left; padding:8px 4px; color:var(--tj-text-muted); font-weight:500">Metrik</th>
                    <th style="text-align:right; padding:8px 4px; color:var(--tj-text-muted); font-weight:500">SVM</th>
                    <th style="text-align:right; padding:8px 4px; color:var(--tj-text-muted); font-weight:500">IndoBERT</th>
                </tr>
            </thead>
            <tbody>{baris_html}</tbody>
        </table>
        <p style="font-size:11px; color:var(--tj-text-muted); margin:12px 0 0">
            Nilai tertinggi pada tiap metrik dicetak tebal. IndoBERT lebih tinggi pada accuracy, recall,
            dan F1-score, sedangkan precision (macro) SVM sedikit lebih tinggi. Selisih antar-model kecil
            (accuracy: {_benar(CM_INDOBERT)} vs {_benar(CM_SVM)} prediksi benar dari {DATA_UJI} data uji).
            IndoBERT dipilih sebagai model yang dipakai pada prototipe ini.
        </p>
    </div>
    """)

    st.html('<div style="height:18px"></div>')
    col_c, col_d = st.columns(2)
    with col_c:
        st.html(f'<div class="tj-label">Confusion Matrix &mdash; SVM ({DATA_UJI} Data Uji)</div>')
        _tampilkan_chart(chart_confusion_matrix(CM_SVM, "Blues"))
    with col_d:
        st.html(f'<div class="tj-label">Confusion Matrix &mdash; IndoBERT ({DATA_UJI} Data Uji)</div>')
        _tampilkan_chart(chart_confusion_matrix(CM_INDOBERT, "Oranges"))

    st.html('<div class="tj-label">Kurva Pelatihan IndoBERT (Training vs Validation Loss)</div>')
    _tampilkan_chart(chart_training_curve())
    st.caption(
        "F1-score tertinggi dicapai pada epoch 2 (0,9396), sehingga checkpoint epoch 2 dipakai "
        "sebagai model akhir (load_best_model_at_end berdasarkan F1). Validation loss naik lagi "
        "pada epoch 3, sementara training loss terus turun."
    )

with st.expander("Batasan Penelitian"):
    st.html("""
    <div style="background:#FFFBEB; border:1px solid #FDE68A; border-radius:8px; padding:16px">
        <div style="font-size:13px; font-weight:500; color:#92400E; margin-bottom:8px">
            <i class="ti ti-alert-triangle"></i> Perlu diperhatikan
        </div>
        <ul style="margin:0; padding-left:18px; font-size:13px; color:#78350F; line-height:1.8">
            <li>Klasifikasi sentimen hanya biner (positif/negatif); ulasan berbintang 3 (netral)
                tidak digunakan saat melatih model.</li>
            <li>Deteksi tema keluhan berbasis pencocokan kata kunci (rule-based), bukan model
                klasifikasi terlatih tersendiri, dan belum divalidasi terhadap data berlabel manusia.</li>
            <li>Sentimen pada dashboard monitoring di atas memakai label hasil rating (ground truth
                penelitian), bukan hasil prediksi model, agar konsisten dengan angka yang dilaporkan.</li>
            <li>Prototipe ini adalah alat bantu riset/demonstrasi -- tidak terhubung dan tidak
                merepresentasikan sistem operasional resmi TJ: Transjakarta.</li>
            <li>Data ulasan diambil dari Google Play Store pada rentang waktu tertentu; sentimen
                pengguna dapat berubah seiring waktu dan pembaruan aplikasi.</li>
        </ul>
    </div>
    """)

st.html("""
<div style="text-align:center; padding-top:32px; margin-top:32px;
            border-top:1px solid var(--tj-border); font-size:12px; color:var(--tj-text-muted)">
    <div>RISKA ALIFIA PUTRI &middot; 15210004 &middot; Program Studi Sains Data</div>
    <div style="margin-top:4px">Universitas Nusa Mandiri &middot; 2026</div>
</div>
""")
