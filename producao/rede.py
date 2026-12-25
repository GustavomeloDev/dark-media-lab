"""python -m producao conferir-rede: os endereços de que a preparação precisa, um por um, e quais a rede não deixa usar.

A lista padrão de pacotes do ambiente na nuvem cobre só PyPI e Ubuntu. O Hugging Face e o PyTorch mandam baixar de outro
endereço; o do Hugging Face varia com a região e a data, por isso ele é descoberto na hora, arquivo por arquivo."""
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

from producao import modelos

PYTORCH = "https://download.pytorch.org/whl/cpu/torch/"
FIXOS = {"http://archive.ubuntu.com/ubuntu/dists/noble/InRelease": "ffmpeg", "http://security.ubuntu.com/ubuntu/dists/noble-security/InRelease": "ffmpeg",
         "https://pypi.org/simple/pillow/": "bibliotecas", "https://files.pythonhosted.org/": "bibliotecas"}


def _abrir(url: str, faixa: bool = False) -> tuple[list[str], bytes, str | None]:
    """(endereços por onde passou, começo da resposta, erro). Uma resposta qualquer do servidor certo já serve; a de um
    proxy que barra é 403 ou 407."""
    caminho = [urlsplit(url).hostname]

    class Desvio(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            caminho.append(urlsplit(newurl).hostname)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    pedido = urllib.request.Request(url, headers={"User-Agent": "dml-producao", **({"Range": "bytes=0-0"} if faixa else {})})
    try:
        with urllib.request.build_opener(Desvio).open(pedido, timeout=20) as r:
            return caminho, r.read(2**20), None
    except urllib.error.HTTPError as e:
        return caminho, b"", f"erro {e.code}" if e.code in (401, 403, 407) or e.code >= 500 else None
    except OSError as e:
        return caminho, b"", str(getattr(e, "reason", None) or e)


def conferir(avisar=print) -> list[str]:
    """Devolve os endereços que falharam."""
    achados: dict[str, tuple[str, str | None]] = {}

    def anotar(resposta, para_que):
        caminho, _, erro = resposta
        for i, host in enumerate(caminho):
            falha = erro if i == len(caminho) - 1 else None  # os anteriores responderam: foram eles que mandaram adiante
            if host not in achados or falha:
                achados[host] = para_que, falha
    with ThreadPoolExecutor(8) as grupo:
        for url, r in zip(FIXOS, grupo.map(_abrir, FIXOS)):
            anotar(r, FIXOS[url])
        indice = _abrir(PYTORCH)
        anotar(indice, "bibliotecas (torch)")
        if m := re.search(rb'href="([^"#]*torch-2\.6\.0%2Bcpu-cp312-cp312-[^"#]*x86_64\.whl)', indice[1]):
            anotar(_abrir(urljoin(PYTORCH, m[1].decode()), True), "bibliotecas (torch)")
        # Todos os arquivos: os pequenos e os grandes saem de endereços diferentes.
        for r in grupo.map(lambda a: _abrir(a.url, True), modelos.lista()):
            anotar(r, "modelos")
    for host, (para_que, erro) in achados.items():
        avisar(f"  {'FALHOU' if erro else 'ok    '}  {host:32} {para_que}" + (f": {erro}" if erro else ""))
    ruins = [h for h, (_, erro) in achados.items() if erro]
    if ruins:
        avisar(f"Libere na rede do ambiente: {', '.join(ruins)}")
    return ruins
