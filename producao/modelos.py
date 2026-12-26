"""Modelos de voz, de conferência e de imagem: versão fixa, SHA-256 conferido, download em partes e retomável.

Só `python -m producao baixar-modelos` usa a internet. `rodar` apenas confere se está tudo na pasta."""
import hashlib
import http.client
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit

from producao.arquivos import ErroProducao, arquivo_comum

AQUI = Path(__file__).resolve().parent
LISTA, REQUISITOS = AQUI / "modelos.json", AQUI / "requisitos-real.txt"
PARTE = 64 * 2**20  # cada pedido traz no máximo 64 MB: uma queda perde pouco
TRECHO = 256 * 2**20  # arquivo maior que isto é baixado em trechos, ao mesmo tempo
CONEXOES = 12  # medido na nuvem: 13 GB em 45 s
TENTATIVAS = 5
NUVEM = Path("/opt/dml/modelos")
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
    """A indicada em DML_MODELOS, a do repositório ou, se ela não existir, a que preparar-nuvem.sh deixou pronta."""
    local = AQUI / "modelos"
    return Path(os.environ.get("DML_MODELOS") or (NUVEM if NUVEM.is_dir() and not local.is_dir() else local)).absolute()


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
class _Desvio(urllib.request.HTTPRedirectHandler):
    """O Hugging Face manda baixar de outro endereço, que varia. Se a rede barrar, é ele que precisa ser liberado."""
    def __init__(self):
        self.destino = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.destino = newurl
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _parte(url: str, inicio: int, fim: int):
    pedido = urllib.request.Request(url, headers={"Range": f"bytes={inicio}-{fim}", "User-Agent": "dml-producao"})
    desvio = _Desvio()
    try:
        return urllib.request.build_opener(desvio).open(pedido, timeout=60)
    except OSError as e:
        e.endereco = urlsplit(desvio.destino or url).hostname
        raise


class _Parou(Exception):
    """Outro trecho falhou: este para no fim da parte e fica guardado para continuar depois."""


def _baixar(a: Arquivo, parcial: Path, avisar, de: int = 0, ate: int | None = None, parar=None) -> None:
    """O trecho [de, ate) do arquivo. Continua do ponto em que o arquivo parcial está."""
    falhas, espera, ate = 0, 1, a.tamanho if ate is None else ate
    parcial.parent.mkdir(parents=True, exist_ok=True)
    while (feito := de + (parcial.stat().st_size if parcial.exists() else 0)) < ate:
        if parar and parar.is_set():
            raise _Parou
        fim = min(feito + PARTE, ate) - 1
        try:
            with _parte(a.url, feito, fim) as r, open(parcial, "ab") as f:
                if r.status != 206 or r.headers.get("Content-Range") != f"bytes {feito}-{fim}/{a.tamanho}":
                    raise ErroProducao(f"{a.nome}: o servidor não entregou o trecho pedido (resposta {r.status})")
                shutil.copyfileobj(r, f, 2**20)
            if de + parcial.stat().st_size <= feito:
                raise OSError("a conexão não trouxe dados")
            falhas, espera = 0, 1
            avisar(f"  {a.modelo}/{a.nome}: {(de + parcial.stat().st_size) / 1e6:.0f} de {a.tamanho / 1e6:.0f} MB")
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429) and e.code < 500:
                raise ErroProducao(f"{a.nome}: o servidor {_endereco(e, a)} recusou o download (erro {e.code})") from None
            erro = e
        except (OSError, http.client.HTTPException) as e:
            if getattr(e, "errno", None) == 28:
                raise ErroProducao("o disco está cheio; libere espaço e rode de novo") from None
            erro = e
        else:
            continue
        if parcial.exists() and de + parcial.stat().st_size > feito:
            falhas = 0  # andou: não conta como falha seguida
        falhas += 1
        if falhas >= TENTATIVAS:
            raise ErroProducao(f"{a.nome}: a conexão com {_endereco(erro, a)} falhou {TENTATIVAS} vezes seguidas ({erro}). "
                               "Se a rede do ambiente é limitada, esse endereço precisa estar liberado. "
                               "Rode de novo para continuar de onde parou") from None
        time.sleep(espera)
        espera *= 2


def _endereco(erro: Exception, a: Arquivo) -> str:
    return getattr(erro, "endereco", None) or urlsplit(a.url).hostname


def _parcial(pasta: Path, a: Arquivo, arquivos: list[Arquivo]) -> Path:
    """Arquivos de mesmo conteúdo baixam juntos, e cada um precisa do seu parcial. O número vem da lista inteira: não muda
    quando o outro já ficou pronto, e a retomada acha o que já veio."""
    n = [b for b in arquivos if b.sha256 == a.sha256].index(a)
    return pasta / "parcial" / (f"{a.sha256}-{n}" if n else a.sha256)


def _trechos(a: Arquivo, parcial: Path) -> list[tuple[Path, int, int]]:
    """[(arquivo parcial, de, até)]. O primeiro trecho é o próprio arquivo, em que os outros são emendados."""
    inicios = range(0, max(a.tamanho, 1), TRECHO)
    return [(parcial if not i else parcial.with_name(f"{parcial.name}.{i}"), de, min(de + TRECHO, a.tamanho))
            for i, de in enumerate(inicios)]


def _desemendar(trechos: list[tuple[Path, int, int]]) -> None:
    """Se a emenda foi interrompida, o primeiro arquivo volta ao fim do último trecho emendado por inteiro. Um arquivo
    parcial da versão antiga, que baixava em sequência, volta ao último múltiplo do trecho."""
    primeiro = trechos[0][0]
    if not primeiro.exists():
        return
    guardados, tem = [de for p, de, _ in trechos[1:] if p.exists()], primeiro.stat().st_size
    if trechos[0][2] < tem < trechos[-1][2] or tem > trechos[0][2] and guardados:
        os.truncate(primeiro, min([tem // TRECHO * TRECHO, *guardados]))


def _emendar(trechos: list[tuple[Path, int, int]]) -> None:
    primeiro = trechos[0][0]
    for parte, de, _ in trechos[1:]:
        if parte.exists():
            with open(primeiro, "ab") as f, open(parte, "rb") as g:
                shutil.copyfileobj(g, f, 2**22)
            parte.unlink()


def _falta(trechos: list[tuple[Path, int, int]]) -> list[tuple[Path, int, int]]:
    emendado = trechos[0][0].stat().st_size if trechos[0][0].exists() else 0
    return [t for i, t in enumerate(trechos) if i == 0 or t[1] >= emendado]


def _concluir(pasta: Path, a: Arquivo, trechos: list, trava, avisar) -> None:
    _emendar(trechos)
    parcial = trechos[0][0]
    if (sha := _sha(parcial)) != a.sha256:
        parcial.unlink()
        raise ErroProducao(f"{a.nome}: o conteúdo baixado não confere (SHA-256 {sha[:12]}…, esperado {a.sha256[:12]}…). "
                           "O arquivo foi descartado; rode de novo")
    destino = pasta / a.modelo / a.nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    os.replace(parcial, destino)
    with trava:
        _anotar(pasta, a)
    avisar(f"  {a.modelo}/{a.nome}: conferido")


def _baixar_tudo(pasta: Path, planos: dict, avisar) -> None:
    """Vários trechos ao mesmo tempo. No primeiro erro, os outros param e o que veio fica guardado."""
    parar, trava, faltam = threading.Event(), threading.Lock(), {}

    def trabalhar(a, trecho):
        parcial, de, ate = trecho
        _baixar(a, parcial, avisar, de, ate, parar)
        with trava:
            faltam[a] -= 1
            ultimo = not faltam[a]
        if ultimo:  # quem baixa o último trecho emenda e confere o arquivo
            _concluir(pasta, a, planos[a], trava, avisar)
    tarefas = [(a, t) for a, trechos in planos.items() for t in _falta(trechos)]
    for a, _ in tarefas:
        faltam[a] = faltam.get(a, 0) + 1
    with ThreadPoolExecutor(CONEXOES) as grupo:
        futuros = [grupo.submit(trabalhar, a, t) for a, t in tarefas]
        try:
            for f in as_completed(futuros):
                f.result()
        except BaseException:
            parar.set()
            for f in futuros:
                f.cancel()
            raise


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
    planos = {a: _trechos(a, _parcial(pasta, a, arquivos)) for a in faltam}
    for a, trechos in planos.items():
        _desemendar(trechos)
        for i, (parcial, de, ate) in enumerate(trechos):
            if parcial.exists() and parcial.stat().st_size > (a.tamanho if i == 0 else ate - de):
                parcial.unlink()
    resta = sum(a.tamanho - sum(p.stat().st_size for p, *_ in t if p.exists()) for a, t in planos.items())
    if (livre := shutil.disk_usage(pasta).free) < resta + FOLGA:
        raise ErroProducao(f"faltam {_gb(resta)} para baixar e o disco tem {_gb(livre)} livres "
                           f"(deixe pelo menos {_gb(FOLGA)} de folga)")
    avisar(f"Baixando {_gb(resta)} para {pasta}")
    _baixar_tudo(pasta, planos, avisar)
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
