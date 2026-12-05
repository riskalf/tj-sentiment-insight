"""
utils/model.py

Fungsi untuk memuat model dan prediksi sentimen.
"""

from typing import Dict, List, Tuple, TypedDict, cast

import streamlit as st
import torch
import torch.nn.functional as F
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from transformers.modeling_outputs import SequenceClassifierOutput
from transformers.modeling_utils import PreTrainedModel
from transformers.tokenization_utils_base import PreTrainedTokenizerBase

# Repository model di Hugging Face
REPO_ID = "riskalf/tj-sentiment-indobert"

# Urutan label harus sesuai dengan model saat training
LABELS = ["negatif", "positif"]

# Panjang maksimum token
MAX_LENGTH = 128


class HasilPrediksi(TypedDict):
    """Bentuk hasil prediksi sentimen."""

    label: str
    confidence: float
    probabilities: Dict[str, float]


@st.cache_resource(show_spinner="Memuat model IndoBERT dari Hugging Face...")
def load_model() -> Tuple[PreTrainedModel, PreTrainedTokenizerBase]:
    """Memuat model dan tokenizer."""

    tokenizer = cast(
        PreTrainedTokenizerBase,
        AutoTokenizer.from_pretrained(REPO_ID),  # pyright: ignore[reportUnknownMemberType]
    )

    model = cast(
        PreTrainedModel,
        AutoModelForSequenceClassification.from_pretrained(REPO_ID),  # pyright: ignore[reportUnknownMemberType]
    )

    model.eval()  # mode inferensi: matikan dropout, dsb.

    return model, tokenizer


def predict_sentiment(normalized_text: str) -> HasilPrediksi:
    """Prediksi sentimen dari teks yang sudah dinormalisasi."""

    model, tokenizer = load_model()

    inputs = tokenizer(
        normalized_text,
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt",
    )

    with torch.no_grad():
        outputs = cast(
            SequenceClassifierOutput,
            model(**inputs),
        )

        logits_opsional = outputs.logits
        if logits_opsional is None:
            raise RuntimeError("Model tidak mengembalikan logits.")
        logits: torch.Tensor = logits_opsional

        probs_tensor: torch.Tensor = F.softmax(
            logits,
            dim=-1,
        ).squeeze()

        probs: List[float] = cast(
            List[float],
            probs_tensor.tolist(),  # pyright: ignore[reportUnknownMemberType]
        )

    idx_terpilih = int(
        torch.argmax(logits, dim=-1).item()
    )

    return {
        "label": LABELS[idx_terpilih],
        "confidence": probs[idx_terpilih],
        "probabilities": {
            LABELS[i]: probs[i]
            for i in range(len(LABELS))
        },
    }
