"""O “VÍDEO APROVADO” do revisor-visual: como a resposta é lida e a que arquivo ela vale.

A aprovação é ligada ao SHA-256 do arquivo visto. Se o arquivo mudar, ela deixa de valer sozinha."""
import re
import unicodedata
from pathlib import Path

from producao.arquivos import Pasta

MARCA = "-NAO-APROVADO"
NOTA_MINIMA = 8


class ParecerInvalido(ValueError):
    """A mensagem volta para quem conduz: o revisor precisa completar a resposta."""


def _caminho(pasta: Pasta, nome: str) -> Path:
    return pasta.trabalho / "aprovacoes" / f"{nome}.json"


def aprovar(pasta: Pasta, nome: str, sha256: str, parecer: str) -> None:
    pasta.gravar_registro(_caminho(pasta, nome), {"video": sha256, "parecer": parecer})


def aprovado(pasta: Pasta, nome: str, sha256: str) -> bool:
    """Registro ausente ou danificado conta como não aprovado."""
    registro = pasta.ler_registro(_caminho(pasta, nome))
    return bool(sha256) and registro is not None and registro.get("video") == sha256


def anular(pasta: Pasta, nome: str) -> None:
    _caminho(pasta, nome).unlink(missing_ok=True)


def _limpa(texto: str) -> str:
    return unicodedata.normalize("NFC", texto).replace("*", "").replace("`", "").strip()


def _tabela(texto: str) -> dict[int, tuple[bool, str]]:
    """{cena: (aprovada, motivo)}, das linhas `| cena | o que se vê | nota | APROVADA ou VETADA | motivo |`."""
    linhas = {}
    for linha in texto.splitlines():
        celulas = [c.strip() for c in _limpa(linha).strip("|").split("|")]
        if not linha.lstrip().startswith("|") or not (m := re.fullmatch(r"(?:cena )?(\d+)", celulas[0], re.IGNORECASE)):
            continue
        cena, vereditos = int(m[1]), [i for i, c in enumerate(celulas) if c.upper() in ("APROVADA", "VETADA")]
        if len(vereditos) != 1:
            raise ParecerInvalido(f"a linha da cena {cena} precisa de um só veredito: APROVADA ou VETADA")
        if cena in linhas:
            raise ParecerInvalido(f"a cena {cena} aparece duas vezes na tabela")
        i = vereditos[0]
        nota = re.fullmatch(r"(\d+(?:[.,]\d+)?)(?:\s*/\s*10)?", celulas[i - 1])
        if not nota:
            raise ParecerInvalido(f"falta a nota da cena {cena}, na coluna antes do veredito")
        if float(nota[1].replace(",", ".")) > 10:
            raise ParecerInvalido(f"a cena {cena} tem nota {nota[1]}; a nota vai de 0 a 10")
        passou = celulas[i].upper() == "APROVADA"
        if passou and float(nota[1].replace(",", ".")) < NOTA_MINIMA:
            raise ParecerInvalido(f"a cena {cena} tem nota {nota[1]} e está como APROVADA; abaixo de {NOTA_MINIMA} é veto")
        linhas[cena] = passou, " · ".join(filter(None, [*celulas[1:i - 1], *celulas[i + 1:]]))
    return linhas


def ler_parecer(texto: str, cenas: list[int]) -> tuple[bool, dict[int, str]]:
    """(aprovado, {cena vetada: motivo}). Vetado sem cenas quer dizer defeito que não é de imagem.

    A tabela e a última linha têm de dizer a mesma coisa: na dúvida, nada é aprovado."""
    linhas = [x for x in map(_limpa, texto.splitlines()) if x]
    fim = linhas[-1].rstrip(".") if linhas else ""
    if not (m := re.fullmatch(r"VÍDEO (?:(APROVADO)|VETADO: ?(.+))", fim)):
        raise ParecerInvalido("a última linha precisa ser “VÍDEO APROVADO” ou “VÍDEO VETADO: cenas X, Y”")
    if sum(bool(re.search(r"^VÍDEO (APROVADO|VETADO)", x)) for x in linhas) > 1:
        raise ParecerInvalido("há mais de um veredito final na resposta")
    tabela = _tabela(texto)
    if faltam := [n for n in cenas if n not in tabela]:
        raise ParecerInvalido(f"faltam na tabela as cenas {', '.join(map(str, faltam))}")
    if sobram := [n for n in tabela if n not in cenas]:
        raise ParecerInvalido(f"a tabela julga cenas que não estavam na pasta: {', '.join(map(str, sobram))}")
    vetadas = {n: motivo for n, (passou, motivo) in tabela.items() if not passou}
    if m[1]:
        if vetadas:
            raise ParecerInvalido("a última linha aprova, mas a tabela tem cena vetada")
        return True, {}
    if m[2].lower().startswith("cena"):
        citadas = {int(n) for n in re.findall(r"\d+", m[2])}
        if citadas != set(vetadas):
            raise ParecerInvalido("as cenas vetadas na última linha não são as mesmas da tabela")
        return False, vetadas
    if vetadas:
        raise ParecerInvalido("a tabela tem cena vetada que a última linha não cita")
    return False, {}
