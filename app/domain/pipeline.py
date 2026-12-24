"""Travas do fluxo editorial. A automação economiza trabalho; a aprovação é humana."""
import re


class GateError(ValueError):
    """Transição bloqueada por regra editorial."""


def script_approval_blockers(script) -> list[str]:
    pauta = script.pauta
    blockers = []
    if not pauta.sources:
        blockers.append("A pauta não tem nenhuma fonte cadastrada.")
    pending = [c for c in pauta.claims if not c.verified]
    if pending:
        blockers.append(f"{len(pending)} afirmação(ões) ainda não verificada(s).")
    if pauta.channel.requires_claim_classification and not pauta.claims:
        blockers.append("Canal exige classificar as afirmações (texto bíblico / tradição / hipótese).")
    if not script.scenes:
        blockers.append("Roteiro sem cenas.")
    for s in script.scenes:
        if not s.narration.strip() or "[" in s.narration:
            blockers.append(f"Cena '{s.beat}' com narração vazia ou marcadores [ ] pendentes.")
    if not script.title.strip():
        blockers.append("Roteiro sem título.")
    return blockers


def calendar_transition_blockers(entry, new_status: str) -> list[str]:
    blockers = []
    if new_status in ("aprovado", "publicado"):
        if not entry.script or entry.script.status != "aprovado":
            blockers.append("É preciso vincular um roteiro APROVADO antes de aprovar/publicar.")
        if not entry.platform_title.strip():
            blockers.append("Defina o título adaptado para esta plataforma.")
    if new_status == "publicado" and not entry.published_url.strip():
        blockers.append("Informe o link da publicação (a publicação é manual nesta versão).")
    return blockers


def duplicate_title_warnings(entry, siblings) -> list[str]:
    """Aviso: mesmo título em plataformas diferentes = falta de adaptação."""
    warnings = []
    t = entry.platform_title.strip().lower()
    for s in siblings:
        if s.id != entry.id and s.platform != entry.platform and t and s.platform_title.strip().lower() == t:
            warnings.append(f"Título idêntico ao de {s.platform}: adapte para cada plataforma.")
    return warnings


def caption_with_hashtags(text: str, hashtags: list[str]) -> str:
    """Texto + hashtags do roteiro que ainda não aparecem nele (sem repetir)."""
    text = (text or "").strip()
    missing = [t for t in hashtags or [] if not re.search(re.escape(t) + r"(?!\w)", text, re.IGNORECASE)]
    return "\n\n".join(part for part in (text, " ".join(missing)) if part)


def publish_kit(entry) -> dict:
    """Textos SALVOS para copiar na hora de publicar. O título é só o desta plataforma: se faltar,
    fica vazio (nunca é trocado pelo da pauta ou do roteiro)."""
    script = entry.script
    own = (entry.platform_caption or "").strip()
    base = own or (script.description if script else "") or ""
    return {"title": (entry.platform_title or "").strip(),
            "caption": caption_with_hashtags(base, script.hashtags if script else []),
            "caption_from_script": bool(not own and script and base.strip()),
            "comment": ((script.pinned_comment if script else "") or "").strip()}
