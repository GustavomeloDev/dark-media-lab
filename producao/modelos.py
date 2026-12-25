"""Modelos de voz, de conferência e de imagem: versão fixa, SHA-256 conferido, download em partes e retomável.

Só `python -m producao baixar-modelos` usa a internet. `rodar` apenas confere se está tudo na pasta."""
import hashlib
import http.client
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from producao.arquivos import ErroProducao, arquivo_comum

AQUI = Path(__file__).resolve().parent
LISTA, REQUISITOS = AQUI / "modelos.json", AQUI / "requisitos-real.txt"
PARTE = 64 * 2**20  # cada pedido traz no máximo 64 MB: uma queda perde pouco
TENTATIVAS = 5
FOLGA = 2**30


@dataclass(frozen=True)
class Arquivo:
    modelo: str
    nome: str
    url: str
    tamanho: int
    sha256: str


def _gb(n: int) -> str:
    return f"{n / 1e9:.1f} GB".replace(".", ",")


def pasta_padrao() -> Path:
    return Path(os.environ.get("DML_MODELOS") or AQUI / "modelos").absolute()


def lista() -> list[Arquivo]:
    dados = json.loads(LISTA.read_text(encoding="utf-8"))
    return [Arquivo(m["pasta"], a["nome"], f"https://huggingface.co/{m['repositorio']}/resolve/{m['versao']}/{a['nome']}",
                    a["tamanho"], a["sha256"]) for m in dados["modelos"] for a in m["arquivos"]]


# ---- registro do que já foi conferido: ler 13 GB a cada `rodar` seria caro
def _marca(caminho: Path) -> list[int]:
    s = os.lstat(caminho)
    return [s.st_size, s.st_mtime_ns]


def _conferidos(pasta: Path) -> dict:
    try:
        lido = json.loads((pasta / "conferido.json").read_text(encoding="utf-8"))
        return lido if isinstance(lido, dict) else {}
    except (OSError, ValueError):
        return {}


def _pronto(pasta: Path, a: Arquivo, conferidos: dict) -> bool:
    caminho = pasta / a.modelo / a.nome
    return arquivo_comum(caminho) and conferidos.get(f"{a.modelo}/{a.nome}") == [a.sha256, *_marca(caminho)]


def _anotar(pasta: Path, a: Arquivo) -> None:
    dados = {**_conferidos(pasta), f"{a.modelo}/{a.nome}": [a.sha256, *_marca(pasta / a.modelo / a.nome)]}
    tmp = pasta / "conferido.json.tmp"
    tmp.write_text(json.dumps(dados, indent=1), encoding="utf-8")
    os.replace(tmp, pasta / "conferido.json")


def _sha(caminho: Path) -> str:
    with open(caminho, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# ---- download
def _parte(url: str, inicio: int, fim: int):
    pedido = urllib.request.Request(url, headers={"Range": f"bytes={inicio}-{fim}", "User-Agent": "dml-producao"})
    return urllib.request.urlopen(pedido, timeout=60)


def _baixar(a: Arquivo, parcial: Path, avisar) -> None:
    """Continua do ponto em que o arquivo parcial está."""
    falhas, espera = 0, 1
    parcial.parent.mkdir(parents=True, exist_ok=True)
    while (feito := parcial.stat().st_size if parcial.exists() else 0) < a.tamanho:
        fim = min(feito + PARTE, a.tamanho) - 1
        try:
            with _parte(a.url, feito, fim) as r, open(parcial, "ab") as f:
                if r.status != 206 or r.headers.get("Content-Range") != f"bytes {feito}-{fim}/{a.tamanho}":
                    raise ErroProducao(f"{a.nome}: o servidor não entregou o trecho pedido (resposta {r.status})")
                shutil.copyfileobj(r, f, 2**20)
            if parcial.stat().st_size <= feito:
                raise OSError("a conexão não trouxe dados")
            falhas, espera = 0, 1
            avisar(f"  {a.modelo}/{a.nome}: {parcial.stat().st_size / 1e6:.0f} de {a.tamanho / 1e6:.0f} MB")
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429) and e.code < 500:
                raise ErroProducao(f"{a.nome}: o servidor recusou o download (erro {e.code})") from None
            erro = e
        except (OSError, http.client.HTTPException) as e:
            if getattr(e, "errno", None) == 28:
                raise ErroProducao("o disco está cheio; libere espaço e rode de novo") from None
            erro = e
        else:
            continue
        if parcial.exists() and parcial.stat().st_size > feito:
            falhas = 0  # andou: não conta como falha seguida
        falhas += 1
        if falhas >= TENTATIVAS:
            raise ErroProducao(f"{a.nome}: a conexão falhou {TENTATIVAS} vezes seguidas ({erro}). "
                               "Rode de novo para continuar de onde parou") from None
        time.sleep(espera)
        espera *= 2


def baixar(pasta: Path, avisar=print) -> None:
    arquivos = lista()
    pasta.mkdir(parents=True, exist_ok=True)
    if not (pasta / ".gitignore").exists():
        (pasta / ".gitignore").write_text("*\n", encoding="utf-8")  # nenhum modelo entra no Git, onde quer que fique
    conferidos, faltam = _conferidos(pasta), []
    for a in arquivos:
        caminho = pasta / a.modelo / a.nome
        if _pronto(pasta, a, conferidos):
            continue
        if arquivo_comum(caminho) and caminho.stat().st_size == a.tamanho and _sha(caminho) == a.sha256:
            _anotar(pasta, a)
        else:
            faltam.append(a)
    if not faltam:
        avisar(f"Modelos prontos e conferidos em {pasta}")
        return
    parciais = {a: pasta / "parcial" / f"{a.sha256}" for a in faltam}
    resta = sum(a.tamanho - (p.stat().st_size if p.exists() else 0) for a, p in parciais.items())
    if (livre := shutil.disk_usage(pasta).free) < resta + FOLGA:
        raise ErroProducao(f"faltam {_gb(resta)} para baixar e o disco tem {_gb(livre)} livres "
                           f"(deixe pelo menos {_gb(FOLGA)} de folga)")
    avisar(f"Baixando {_gb(resta)} para {pasta}")
    for a, parcial in parciais.items():
        if parcial.exists() and parcial.stat().st_size > a.tamanho:
            parcial.unlink()
        _baixar(a, parcial, avisar)
        if (sha := _sha(parcial)) != a.sha256:
            parcial.unlink()
            raise ErroProducao(f"{a.nome}: o conteúdo baixado não confere (SHA-256 {sha[:12]}…, esperado {a.sha256[:12]}…). "
                               "O arquivo foi descartado; rode de novo")
        destino = pasta / a.modelo / a.nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(parcial, destino)
        _anotar(pasta, a)
        avisar(f"  {a.modelo}/{a.nome}: conferido")
    if not any((pasta / "parcial").iterdir()):
        (pasta / "parcial").rmdir()
    avisar(f"Modelos prontos e conferidos em {pasta}")


# ---- o que falta para rodar
def bibliotecas_erradas(*so: str) -> list[str]:
    """Todas as da lista, ou só as citadas."""
    ruins = []
    for linha in REQUISITOS.read_text(encoding="utf-8").splitlines():
        if (m := re.match(r"([\w.-]+)==([^\s;]+)", linha)) and (not so or m[1] in so):
            try:
                instalada = metadata.version(m[1])
            except metadata.PackageNotFoundError:
                instalada = None
            if instalada != m[2]:
                ruins.append(f"{m[1]} {m[2]}" + (f" (instalada: {instalada})" if instalada else ""))
    return ruins


def verificar(pasta: Path | None = None) -> None:
    """Não usa a internet. Explica o que fazer se faltar algo."""
    if ruins := bibliotecas_erradas():
        nomes = ", ".join(ruins[:4]) + (f" e mais {len(ruins) - 4}" if len(ruins) > 4 else "")
        raise ErroProducao(f"faltam bibliotecas do gerador real, ou a versão é outra: {nomes}.\n"
                           "Instale com `python -m pip install --no-deps -r producao/requisitos-real.txt`")
    pasta = pasta or pasta_padrao()
    conferidos = _conferidos(pasta)
    if faltam := [f"{a.modelo}/{a.nome}" for a in lista() if not _pronto(pasta, a, conferidos)]:
        nomes = ", ".join(faltam[:3]) + (f" e mais {len(faltam) - 3}" if len(faltam) > 3 else "")
        raise ErroProducao(f"faltam modelos, ou mudaram depois de conferidos: {nomes} (pasta {pasta}).\n"
                           "`rodar` não baixa nada. Com internet, rode antes `python -m producao baixar-modelos`")
