import pytest

from app.domain import captions, scoring
from app.domain.hooks import STRUCTURES, generate_template_hooks, lint_hook
from app.domain.scripts import PRESETS, build_skeleton, check_script, estimate_seconds, word_budget


# ---- score de oportunidade ----
def test_without_evidence_interest_is_zero_and_never_high_category():
    s = scoring.clamp_scores({"s_interest": 25, "s_retention": 25, "s_share": 20, "s_originality": 15,
                              "s_search": 10, "s_ease": 5}, has_evidence=False)
    assert s["s_interest"] == 0
    total = scoring.total(s)
    assert total == 75
    assert scoring.categorize(total, False, "alta", False, False) == "EXPERIMENTAL"


def test_scores_are_clamped_to_criteria_max():
    s = scoring.clamp_scores({"s_interest": 99, "s_ease": -3}, has_evidence=True)
    assert s["s_interest"] == 25 and s["s_ease"] == 0


@pytest.mark.parametrize("score,urgency,ever,sat,expected", [
    (85, "alta", False, False, "EXPLOSIVO"),
    (85, "media", False, False, "ALTO_POTENCIAL"),
    (70, "alta", False, False, "ALTO_POTENCIAL"),
    (50, "baixa", True, False, "EVERGREEN"),
    (50, "baixa", False, False, "EXPERIMENTAL"),
    (95, "alta", False, True, "SATURADO"),
])
def test_categories(score, urgency, ever, sat, expected):
    assert scoring.categorize(score, True, urgency, ever, sat) == expected


def test_interest_suggestion_uses_real_metrics():
    assert scoring.suggest_interest([]).value == 0
    assert scoring.suggest_interest([("google_trends", {"approx_traffic": "50.000+"})]).value == 21
    assert scoring.suggest_interest([("wikipedia", {"growth_ratio": 3.2})]).value == 25
    sug = scoring.suggest_interest([("google_news", {}), ("wikipedia", {"growth_ratio": 1.0})])
    assert sug.value == 8 and "Wikipedia" in sug.reason


# ---- ganchos ----
def test_template_hooks_cover_all_structures_with_full_input():
    hooks = generate_template_hooks("a história de Jonas", "ele fugiu na direção oposta", "um peixe entra na história")
    assert len(hooks) == len(STRUCTURES) == 10
    assert len({h.structure for h in hooks}) == 10
    assert all(h.text[0].isupper() for h in hooks)
    assert not any("em a " in h.text or "de a " in h.text for h in hooks)
    assert not any("{" in h.text for h in hooks)


def test_template_hooks_keep_proper_nouns():
    hooks = generate_template_hooks("a história de Jonas", "Jonas recebeu uma ordem", "Ele embarcou para Társis")
    texts = " ".join(h.text for h in hooks)
    assert "Mas Jonas recebeu" in texts and "jonas recebeu" not in texts
    assert "Até que ele embarcou" in texts


def test_template_hooks_skip_structures_without_material():
    hooks = generate_template_hooks("o Corinthians de 1977")
    assert 0 < len(hooks) < 10  # sem detalhe/virada, não inventa
    with pytest.raises(ValueError):
        generate_template_hooks("  ")


def test_lint_flags():
    assert any("risco" in f for f in lint_hook("Você não vai acreditar no que aconteceu"))
    assert any("Longo" in f for f in lint_hook(" ".join(["palavra"] * 25)))
    assert any("interrogação" in f for f in lint_hook("Por que isso acontece", "pergunta"))
    assert lint_hook("Seu cérebro faz isso todos os dias sem você perceber.") == []


# ---- roteiros ----
@pytest.mark.parametrize("key", list(PRESETS))
def test_preset_beats_sum_to_one(key):
    assert abs(sum(f for _, f in PRESETS[key].beats) - 1) < 1e-6


def test_skeleton_uses_hook_and_facts_without_inventing():
    scenes = build_skeleton("45-60s", "Gancho real.", ["Fato A.", "Fato B."], 2.5)
    assert scenes[0].narration == "Gancho real."
    texts = " ".join(s.narration for s in scenes)
    assert "Fato A." in texts and "Fato B." in texts
    assert sum(s.target_seconds for s in scenes) == pytest.approx(PRESETS["45-60s"].target_s, abs=1)
    warnings = check_script(scenes, "45-60s", 2.5)
    assert any("marcadores" in w for w in warnings)


def test_estimates():
    assert word_budget(10, 2.5) == 25
    assert estimate_seconds("um dois três quatro cinco [ignorar isto]", 2.5) == 2.0


# ---- legendas ----
def test_srt_generation():
    cues = captions.build_cues(["Primeira frase do vídeo com várias palavras aqui.", "[Gancho — ~12 palavras] Segunda parte."], 2.5)
    srt = captions.to_srt(cues)
    assert srt.startswith("1\n00:00:00,000 --> ")
    assert "Gancho" not in srt and "~12" not in srt and "Segunda parte." in srt
    assert all(a.end <= b.start + 1e-9 for a, b in zip(cues, cues[1:]))
    assert all(len(c.text) <= 38 or len(c.text.split()) == 1 for c in cues)
