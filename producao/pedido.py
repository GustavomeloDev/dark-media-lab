"""Leitura e validação do pedido, conforme docs/PEDIDO_PRODUCAO.md (versão 1)."""
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

TIPO, VERSAO = "dml-pedido-producao", 1
TAMANHO_MAX = 256 * 1024
ID_MAX = 2**63 - 1  # maior número que o banco do aplicativo aceita
ATALHOS = (".lnk", ".url")

_PEDIDO = {"tipo": str, "versao": int, "roteiro": dict, "cenas": list, "integridade": str}
_ROTEIRO = {"id": int, "titulo": str, "aprovado_em": (str, type(None))}
_CENA = {"ordem": int, "narracao": str, "texto_na_tela": str, "prompt_imagem": str}
_NOMES = {str: "texto", int: "número inteiro", dict: "objeto", list: "lista", type(None): "null"}
_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


class PedidoInvalido(Exception):
    """A mensagem é mostrada ao usuário."""


@dataclass(frozen=True)
class Cena:
    narracao: str
    texto_na_tela: str
    prompt_imagem: str


@dataclass(frozen=True)
class Pedido:
    arquivo: str
    id: int
    titulo: str
    aprovado_em: str | None
    integridade: str
    cenas: tuple[Cena, ...]

    @property
    def nome(self) -> str:
        """Base dos arquivos de saída: pedidos diferentes do mesmo roteiro nunca se misturam."""
        return f"pedido-{self.id}-{self.integridade[7:15]}"


def canonico(valor) -> bytes:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def resumo(valor) -> str:
    return hashlib.sha256(canonico(valor)).hexdigest()


def integridade(pedido: dict) -> str:
    return "sha256:" + resumo({k: v for k, v in pedido.items() if k != "integridade"})


def listar(pasta: Path) -> list[Path]:
    """Candidatos a pedido, em ordem natural (pedido-2 antes de pedido-10). Atalhos entram para serem recusados."""
    nomes = [n for n in os.listdir(pasta) if not n.startswith(".") and n.lower().endswith((".json", *ATALHOS))]
    return [pasta / n for n in sorted(nomes, key=lambda n: ([(int(p) if p.isdecimal() else 0, p) for p in
                                                            re.split(r"(\d+)", n.lower())], n))]


def nome_legivel(caminho: Path) -> str:
    """Um nome de arquivo fora do UTF-8 não pode impedir a gravação do relatório."""
    return os.fsencode(caminho.name).decode("utf-8", "replace")


def _ler_bytes(caminho: Path) -> bytes:
    try:
        if stat.S_ISLNK(os.lstat(caminho).st_mode) or caminho.name.lower().endswith(ATALHOS):
            raise PedidoInvalido("é um atalho; coloque o próprio arquivo na pasta")
        # O_NOFOLLOW: vale mesmo se o arquivo for trocado por um atalho depois da linha acima.
        fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_BINARY", 0))
        with open(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise PedidoInvalido("não é um arquivo comum")
            dados = f.read(TAMANHO_MAX + 1)
    except OSError as e:
        raise PedidoInvalido(f"não foi possível ler ({e.strerror})") from None
    if len(dados) > TAMANHO_MAX:
        raise PedidoInvalido("tem mais de 256 KB")
    return dados


def _sem_repetir(pares):
    obj = {}
    for chave, valor in pares:
        if chave in obj:
            raise PedidoInvalido(f"campo repetido: {chave[:60]!r}")
        obj[chave] = valor
    return obj


def _constante(nome):
    raise PedidoInvalido(f"valor não permitido: {nome}")


def _campos(obj, onde: str, campos: dict) -> None:
    if type(obj) is not dict:
        raise PedidoInvalido(f"{onde}: deveria ser um objeto")
    if falta := [c for c in campos if c not in obj]:
        raise PedidoInvalido(f"{onde}: falta o campo {', '.join(falta)}")
    if sobra := [c[:60] for c in obj if c not in campos]:
        raise PedidoInvalido(f"{onde}: campo desconhecido: {', '.join(map(repr, sobra[:5]))}")
    for campo, tipos in campos.items():
        tipos = tipos if isinstance(tipos, tuple) else (tipos,)
        if type(obj[campo]) not in tipos:  # type() e não isinstance(): true não é número
            raise PedidoInvalido(f"{onde}: {campo} deveria ser {' ou '.join(_NOMES[t] for t in tipos)}")
        if type(obj[campo]) is str and "\r" in obj[campo]:
            raise PedidoInvalido(f"{onde}: {campo} tem quebra de linha fora do padrão")


def _data_valida(texto: str) -> bool:
    try:
        return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") == texto
    except ValueError:
        return False


def interpretar(dados: bytes, arquivo: str = "pedido.json") -> Pedido:
    if dados.startswith(b"\xef\xbb\xbf"):
        raise PedidoInvalido("começa com BOM; o arquivo deve ser UTF-8 sem BOM")
    try:
        obj = json.loads(dados.decode("utf-8"), object_pairs_hook=_sem_repetir, parse_constant=_constante)
    except UnicodeDecodeError:
        raise PedidoInvalido("não está em UTF-8") from None
    except (ValueError, RecursionError):
        raise PedidoInvalido("não é um JSON válido (arquivo incompleto ou alterado)") from None
    # Tipo e versão primeiro: um pedido de outra versão pode ter outros campos.
    if type(obj) is not dict or obj.get("tipo") != TIPO:
        raise PedidoInvalido("não é um pedido de produção")
    if type(obj.get("versao")) is not int or obj["versao"] != VERSAO:
        raise PedidoInvalido(f"versão desconhecida: esta ferramenta lê somente a versão {VERSAO}")
    _campos(obj, "pedido", _PEDIDO)
    roteiro, cenas = obj["roteiro"], obj["cenas"]
    _campos(roteiro, "roteiro", _ROTEIRO)
    if not cenas:
        raise PedidoInvalido("não tem cenas")
    for i, cena in enumerate(cenas, 1):
        _campos(cena, f"cena {i}", _CENA)
        if cena["ordem"] != i:
            raise PedidoInvalido(f"cena {i}: ordem deveria ser {i}")
        if not any(c.isalnum() for c in cena["narracao"]):
            raise PedidoInvalido(f"cena {i}: narracao não tem texto para falar")
    if not 1 <= roteiro["id"] <= ID_MAX:
        raise PedidoInvalido("roteiro: id fora do intervalo")
    if not roteiro["titulo"].strip():
        raise PedidoInvalido("roteiro: titulo vazio")
    if roteiro["aprovado_em"] is not None and not _data_valida(roteiro["aprovado_em"]):
        raise PedidoInvalido("roteiro: aprovado_em deveria estar como AAAA-MM-DDTHH:MM:SSZ")
    try:
        esperado = integridade(obj)
    except UnicodeEncodeError:
        raise PedidoInvalido("tem caracteres inválidos") from None
    if obj["integridade"] != esperado:
        raise PedidoInvalido("código de integridade não confere: o arquivo foi alterado ou está incompleto; baixe de novo")
    return Pedido(arquivo, roteiro["id"], roteiro["titulo"], roteiro["aprovado_em"], esperado,
                  tuple(Cena(c["narracao"], c["texto_na_tela"], c["prompt_imagem"]) for c in cenas))


def ler_pedido(caminho: Path) -> Pedido:
    return interpretar(_ler_bytes(caminho), nome_legivel(caminho))


def avisos(pedido: Pedido) -> list[str]:
    """Limites recomendados do contrato. Nunca recusam nem cortam."""
    saida = []
    for i, cena in enumerate(pedido.cenas, 1):
        linhas = [linha.strip() for linha in cena.texto_na_tela.split("\n") if linha.strip()]
        for nome, limite, linha in zip(("título", "detalhe"), (30, 60), linhas):
            if len(linha) > limite:
                saida.append(f"Cena {i}: {nome} na tela com {len(linha)} caracteres (recomendado: até {limite}).")
        if len(linhas) > 2:
            saida.append(f"Cena {i}: texto na tela com {len(linhas)} linhas (recomendado: até 2).")
        if (palavras := len(cena.prompt_imagem.split())) > 45:
            saida.append(f"Cena {i}: prompt de imagem com {palavras} palavras (recomendado: até 45).")
        if not cena.prompt_imagem.strip():
            saida.append(f"Cena {i}: sem prompt de imagem; vira um cartão com texto.")
        if any(_CONTROLE.search(t) for t in (cena.narracao, cena.texto_na_tela, cena.prompt_imagem)):
            saida.append(f"Cena {i}: há caracteres de controle invisíveis no texto.")
    return saida
