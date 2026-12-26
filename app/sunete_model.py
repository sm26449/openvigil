#!/usr/bin/env python3
"""Modelul de sunete din nvr-ai: AST (AudioSet, 527 de clase), intrebat doar despre geam spart.

Greutati: MIT/ast-finetuned-audioset-10-10-0.4593 (BSD-3-Clause), revizie fixa, descarcate la prima
folosire. ~170 MB VRAM in fp16, ~15 ms pe fereastra. Fara torchaudio, extractorul din transformers
dura 30-160 ms de fereastra pe CPU; `trasaturi` da aceleasi valori (diferenta sub 1e-4) mai repede.

Volumul conteaza: pe sunet incet (camera departe), scorurile scad la jumatate, asa ca fereastra se
aduce intai la acelasi varf.
"""
import threading

import numpy as np

import logare

MODEL_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"
REVIZIE = "f826b80d28226b62986cc218e5cec390b1096902"
RATA = 16000
# „Glass” lipseste intentionat: farfuriile si paharele dintr-o bucatarie il ridicau la 0,29 si dadeau
# zeci de alarme pe zi. Cu suma celor trei de mai jos a ramas cam una pe zi (prag 0,07).
SPART = ("Shatter", "Breaking", "Smash, crash")
MEDIA, DEVIATIA = -4.2677393, 4.5689974      # preprocessor_config.json al modelului
CADRE, BENZI = 1024, 128

_model = None
_lock = threading.Lock()
_win = np.hanning(400).astype(np.float32)
_mel = None


def trasaturi(a):
    """Spectrograma log-mel (ca fbank-ul Kaldi) pe care o cere modelul: [1024, 128]."""
    global _mel
    if _mel is None:
        import warnings

        from transformers.audio_utils import mel_filter_bank
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")      # „filtre goale”: asa e si la antrenarea modelului
            _mel = mel_filter_bank(num_frequency_bins=257, num_mel_filters=BENZI, min_frequency=20,
                                   max_frequency=RATA // 2, sampling_rate=RATA, norm=None, mel_scale="kaldi",
                                   triangularize_in_mel_space=True).astype(np.float32)
    f = np.lib.stride_tricks.sliding_window_view(np.asarray(a, np.float32), 400)[::160]
    f = f - f.mean(1, keepdims=True)
    f = np.concatenate([f[:, :1] * (1 - .97), f[:, 1:] - .97 * f[:, :-1]], 1) * _win
    m = np.log(np.maximum(np.abs(np.fft.rfft(f, 512)) ** 2 @ _mel, 1.192092955078125e-07))
    out = np.zeros((CADRE, BENZI), np.float32)
    out[:len(m)] = m[:CADRE]
    return (out - MEDIA) / (DEVIATIA * 2)


def normeaza(a):
    a = a - a.mean()
    return a * min(0.5 / (float(np.abs(a).max()) + 1e-6), 300.0)


def _get_model():
    global _model
    if _model is None:
        import describe
        import torch
        from transformers import ASTForAudioClassification
        # nu alaturi de incarcarea lui Qwen: aceea tine dtype-ul implicit pe bfloat16
        with describe._init_lock:
            m = ASTForAudioClassification.from_pretrained(MODEL_ID, revision=REVIZIE, dtype=torch.float32)
        m = m.eval()
        _model = m.half().cuda() if torch.cuda.is_available() else m
        logare.info("[sunete] model AST incarcat")
    return _model


def preincarca():
    try:
        with _lock:
            _get_model()
    except Exception as e:
        logare.error(f"[sunete] modelul nu s-a incarcat: {str(e)[:120]}")


def clasifica(pcm):
    """PCM s16le mono 16 kHz (1-10 s) -> {"geam": scor, "top": [[clasa, scor] x 3]}."""
    a = np.frombuffer(pcm[:len(pcm) // 2 * 2], "<i2").astype(np.float32) / 32768.0
    if not RATA <= len(a) <= 10 * RATA:
        raise ValueError("durata sunetului trebuie sa fie intre 1 si 10 s")
    x = trasaturi(normeaza(a))
    import torch
    with _lock, torch.inference_mode():
        m = _get_model()
        p = next(m.parameters())
        s = torch.sigmoid(m(torch.from_numpy(x)[None].to(p.device, p.dtype)).logits.float())[0].cpu().numpy()
    et = m.config.id2label
    return {"geam": round(min(1.0, sum(float(s[i]) for i, n in et.items() if n in SPART)), 3),
            "top": [[et[int(i)], round(float(s[i]), 2)] for i in s.argsort()[::-1][:3]]}
