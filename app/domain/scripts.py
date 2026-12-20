"""Fábrica de Roteiros: presets de duração, batidas narrativas e orçamento de palavras."""
import re
from dataclasses import dataclass, field

SHORT_BEATS_FULL = [
    ("Hook inicial", 0.08), ("Desenvolvimento imediato", 0.10), ("Construção de curiosidade", 0.10),
    ("Progressão narrativa", 0.14), ("Quebra de padrão", 0.08), ("Revelação 1", 0.14),
    ("Revelação 2", 0.12), ("Clímax", 0.12), ("Encerramento satisfatório", 0.07), ("CTA contextual", 0.05),
]
SHORT_BEATS_COMPACT = [
    ("Hook inicial", 0.15), ("Desenvolvimento imediato", 0.20), ("Revelação", 0.30),
    ("Clímax", 0.20), ("Encerramento + CTA", 0.15),
]
SHORT_BEATS_MEDIUM = [
    ("Hook inicial", 0.10), ("Desenvolvimento imediato", 0.12), ("Construção de curiosidade", 0.13),
    ("Quebra de padrão", 0.10), ("Revelação", 0.22), ("Clímax", 0.18), ("Encerramento + CTA", 0.15),
]


def _long_beats(chapters: int) -> list[tuple[str, float]]:
    fixed = [("Cold open (hook)", 0.05), ("Promessa do vídeo", 0.04)]
    tail = [("Virada / clímax", 0.10), ("Conclusão", 0.05), ("CTA contextual", 0.02)]
    remaining = 1 - sum(f for _, f in fixed + tail)
    middle = [(f"Capítulo {i + 1}", remaining / chapters) for i in range(chapters)]
    return fixed + middle + tail


@dataclass(frozen=True)
class DurationPreset:
    key: str
    label: str
    min_s: int
    max_s: int
    beats: list = field(default_factory=list)

    @property
    def target_s(self) -> int:
        return round((self.min_s + self.max_s) / 2)

    @property
    def is_short(self) -> bool:
        return self.max_s <= 90


PRESETS: dict[str, DurationPreset] = {p.key: p for p in [
    DurationPreset("15-30s", "15 a 30 segundos", 15, 30, SHORT_BEATS_COMPACT),
    DurationPreset("30-45s", "30 a 45 segundos", 30, 45, SHORT_BEATS_MEDIUM),
    DurationPreset("45-60s", "45 a 60 segundos", 45, 60, SHORT_BEATS_FULL),
    DurationPreset("60-90s", "60 a 90 segundos", 60, 90, SHORT_BEATS_FULL),
    DurationPreset("2-3min", "2 a 3 minutos", 120, 180, _long_beats(3)),
    DurationPreset("5-10min", "5 a 10 minutos", 300, 600, _long_beats(5)),
    DurationPreset("10-20min", "10 a 20 minutos", 600, 1200, _long_beats(7)),
]}


@dataclass
class SceneDraft:
    beat: str
    target_seconds: float
    narration: str = ""
    on_screen_text: str = ""
    retention_reason: str = ""
    visual_description: str = ""
    image_prompt: str = ""
    video_prompt: str = ""
    camera: str = ""
    sfx: str = ""
    transition: str = ""


def word_budget(seconds: float, wps: float) -> int:
    return max(1, round(seconds * wps))


def build_skeleton(preset_key: str, hook_text: str, facts: list[str], wps: float) -> list[SceneDraft]:
    """Esqueleto editável: tempos e orçamento de palavras por batida.

    Fatos-chave informados pelo usuário são distribuídos nas batidas de revelação/
    capítulos. Nada é inventado: batidas sem material ficam com instrução entre colchetes.
    """
    preset = PRESETS[preset_key]
    target = preset.target_s
    fact_queue = list(facts)
    scenes: list[SceneDraft] = []
    for beat, frac in preset.beats:
        secs = round(target * frac, 1)
        budget = word_budget(secs, wps)
        lower = beat.lower()
        if lower.startswith("hook") or lower.startswith("cold open"):
            narration = hook_text.strip() or f"[Gancho — ~{budget} palavras]"
            reason = "Abre uma pergunta que só será respondida adiante."
        elif any(k in lower for k in ("revela", "capítulo", "progress", "desenvolvimento")) and fact_queue:
            narration = fact_queue.pop(0)
            reason = "[Qual nova informação mantém a pessoa assistindo aqui?]"
        elif "cta" in lower:
            narration = f"[CTA ligado ao tema — ~{budget} palavras, ex.: pergunta para os comentários]"
            reason = "Convida a participar sem interromper a narrativa."
        else:
            narration = f"[{beat} — ~{budget} palavras]"
            reason = "[Qual nova informação mantém a pessoa assistindo aqui?]"
        scenes.append(SceneDraft(beat=beat, target_seconds=secs, narration=narration, retention_reason=reason))
    # fatos que sobraram vão para a batida de clímax/virada como lembrete
    if fact_queue:
        for s in scenes:
            if "clímax" in s.beat.lower() or "virada" in s.beat.lower():
                s.narration = s.narration + " " + " ".join(f"[Fato disponível: {f}]" for f in fact_queue)
                break
    return scenes


BRACKETS = re.compile(r"\[[^\]]*\]")


def strip_markers(text: str) -> str:
    """Remove marcadores editoriais [ ... ] (instruções, não fala)."""
    return " ".join(BRACKETS.sub(" ", text).split())


def estimate_seconds(text: str, wps: float) -> float:
    words = len(strip_markers(text).split())
    return round(words / wps, 1) if wps > 0 else 0.0


def check_script(scenes: list, preset_key: str, wps: float) -> list[str]:
    """Checagens de qualidade (avisos)."""
    warnings = []
    preset = PRESETS[preset_key]
    total = sum(estimate_seconds(s.narration, wps) for s in scenes)
    if total < preset.min_s * 0.85:
        warnings.append(f"Narração estimada em {total:.0f}s — abaixo do alvo ({preset.label}).")
    if total > preset.max_s * 1.1:
        warnings.append(f"Narração estimada em {total:.0f}s — acima do alvo ({preset.label}).")
    for s in scenes:
        if "[" in s.narration:
            warnings.append(f"Cena '{s.beat}': ainda há marcadores [ ] para preencher.")
        if not s.retention_reason.strip() or s.retention_reason.strip().startswith("["):
            warnings.append(f"Cena '{s.beat}': falta definir o motivo para continuar assistindo.")
    return warnings
