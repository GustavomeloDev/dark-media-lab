"""Legendas sincronizadas (SRT) a partir da narração.

Sem áudio, o tempo é ESTIMADO pela taxa de palavras por segundo. Após gerar a
narração (TTS), recalcule a partir dos tempos reais.
"""
from dataclasses import dataclass

from app.domain.scripts import strip_markers


@dataclass
class Cue:
    start: float
    end: float
    text: str


def _chunks(text: str, max_words: int = 6, max_chars: int = 38) -> list[str]:
    words, out, cur = text.split(), [], []
    for w in words:
        candidate = " ".join(cur + [w])
        if cur and (len(cur) >= max_words or len(candidate) > max_chars):
            out.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        out.append(" ".join(cur))
    return out


def build_cues(narrations: list[str], wps: float) -> list[Cue]:
    t, cues = 0.0, []
    for narration in narrations:
        for chunk in _chunks(strip_markers(narration)):
            dur = max(0.6, len(chunk.split()) / wps)
            cues.append(Cue(round(t, 3), round(t + dur, 3), chunk))
            t += dur
    return cues


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: list[Cue]) -> str:
    return "\n".join(f"{i}\n{_ts(c.start)} --> {_ts(c.end)}\n{c.text}\n" for i, c in enumerate(cues, 1))
