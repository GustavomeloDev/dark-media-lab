"""Pedido de produção: o JSON que a ferramenta de vídeo recebe. Contrato em docs/PEDIDO_PRODUCAO.md."""
import hashlib
import json

from app.domain.enums import SCRIPT_STATUS
from app.domain.pipeline import script_approval_blockers

KIND, VERSION = "dml-pedido-producao", 1


def order_blockers(script) -> list[str]:
    """Aprovação não basta: uma afirmação incluída depois dela não muda a situação do roteiro."""
    if script.status != "aprovado":
        return [f"O roteiro não está aprovado (situação: {SCRIPT_STATUS.get(script.status, script.status)})."]
    return script_approval_blockers(script)


def _text(value: str) -> str:
    """Só padroniza a quebra de linha (o navegador envia \\r\\n); o resto vai como foi aprovado."""
    return value.replace("\r\n", "\n").replace("\r", "\n")


def integrity(order: dict) -> str:
    """SHA-256 do pedido sem o campo “integridade”, em JSON compacto com as chaves em ordem."""
    content = {k: v for k, v in order.items() if k != "integridade"}
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_order(script) -> dict:
    order = {
        "tipo": KIND, "versao": VERSION,
        "roteiro": {"id": script.id, "titulo": _text(script.title),
                    "aprovado_em": script.approved_at.strftime("%Y-%m-%dT%H:%M:%SZ") if script.approved_at else None},
        "cenas": [{"ordem": i, "narracao": _text(s.narration), "texto_na_tela": _text(s.on_screen_text),
                   "prompt_imagem": _text(s.image_prompt)} for i, s in enumerate(script.scenes, 1)],
    }
    return {**order, "integridade": integrity(order)}


def order_bytes(script) -> bytes:
    return (json.dumps(build_order(script), ensure_ascii=False, indent=1) + "\n").encode("utf-8")
