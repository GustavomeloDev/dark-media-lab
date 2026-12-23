"""Ligação entre os fatos-chave (uma linha de texto cada) e as afirmações da checagem.

Não há chave estrangeira: a correspondência é pelo texto, sem espaços nas pontas e em minúsculas.
É feita no Python porque o lower() do SQLite só converte letras ASCII.
"""
from app.domain.enums import CLAIM_KINDS

BULLETS = " -•\t"  # marcadores no início/fim da linha, que o aplicativo já ignora ao ler os fatos
UNCHECKED = "sem checagem registrada"


def _norm(text: str) -> str:
    return text.strip().lower()


def matches(line: str, claim_text: str) -> bool:
    """A linha é o texto da afirmação, com ou sem marcador de lista ("- fato")."""
    wanted = _norm(claim_text)
    return bool(wanted) and wanted in (_norm(line), _norm(line.strip(BULLETS)))


def remove_fact(key_facts: str, removed: str, remaining: list[str]) -> tuple[str, str]:
    """Retira as linhas iguais à afirmação excluída, sem tocar nas outras.

    Devolve o novo texto e o que aconteceu: "removido", "mantido" (outra afirmação tem o mesmo
    texto) ou "ausente" (nenhum fato-chave correspondia)."""
    lines = key_facts.splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if matches(line, removed)]
    drop = {i for i in hits if not any(matches(lines[i], other) for other in remaining)}
    if not drop:
        return key_facts, "mantido" if hits else "ausente"
    kept = "".join(line for i, line in enumerate(lines) if i not in drop)
    if len(lines) - 1 in drop and not lines[-1].endswith(("\n", "\r")):  # o texto não terminava em quebra
        kept = kept.removesuffix("\n").removesuffix("\r")
    return kept, "removido"


def labeled_facts(pauta) -> list[tuple[str, str]]:
    """(rótulo, fato) de cada fato-chave: tipo e situação da afirmação correspondente.

    Com afirmações repetidas, só conta como verificado se todas estiverem."""
    out = []
    for line in pauta.key_facts.splitlines():
        if not (text := line.strip(BULLETS)):
            continue
        claims = [c for c in pauta.claims if matches(line, c.text)]
        if claims:
            kinds = " + ".join(dict.fromkeys(CLAIM_KINDS.get(c.kind, c.kind) for c in claims))
            label = f"{kinds}; {'verificada' if all(c.verified for c in claims) else 'não verificada'}"
        else:
            label = UNCHECKED
        out.append((label, text))
    return out
