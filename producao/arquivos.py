"""Pastas da fila, gravação sem arquivo pela metade e trava contra dois `rodar` ao mesmo tempo."""
import errno
import hashlib
import itertools
import json
import os
import shutil
import stat
from datetime import datetime
from pathlib import Path

from producao.pedido import canonico, resumo

_contador = itertools.count()


class ErroProducao(Exception):
    """Falha esperada; a mensagem é mostrada ao usuário e vai para o relatório."""


class FilaOcupada(ErroProducao):
    pass


def _gravar_no_disco(fd: int) -> None:
    os.fsync(fd)


def sha256_arquivo(caminho: Path) -> str:
    with open(caminho, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def arquivo_comum(caminho: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(caminho).st_mode)
    except OSError:
        return False


class Pasta:
    """`<pasta>/saida` recebe os vídeos; `<pasta>/trabalho` guarda o que pode ser reaproveitado."""

    def __init__(self, raiz: Path):
        self.raiz = Path(raiz).resolve()
        self.saida, self.trabalho = self.raiz / "saida", self.raiz / "trabalho"
        self.tmp, self.logs = self.trabalho / "tmp", self.trabalho / "logs"
        self._trava = None

    def preparar(self) -> None:
        for pasta in (self.saida, self.trabalho, self.tmp, self.logs):
            if pasta.is_symlink():
                raise ErroProducao(f"“{pasta.name}” é um atalho; remova-o para continuar.")
            pasta.mkdir(exist_ok=True)
        for pasta in (self.saida, self.trabalho):  # nada gerado entra no Git, em qualquer lugar que a pasta esteja
            if not (pasta / ".gitignore").exists():
                (pasta / ".gitignore").write_text("*\n", encoding="utf-8")

    def travar(self) -> int:
        """A trava é do sistema operacional: some sozinha quando os processos acabam, mesmo à força."""
        import fcntl
        fd = os.open(self.trabalho / "trava", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            quem = os.read(fd, 200).decode("utf-8", "replace").strip()
            os.close(fd)
            if e.errno not in (errno.EWOULDBLOCK, errno.EACCES):
                raise
            raise FilaOcupada("Já há um comando em andamento nesta pasta" + (f" ({quem})" if quem else "")
                              + ". Espere terminar e tente de novo.") from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"processo {os.getpid()}, desde {datetime.now():%d/%m/%Y %H:%M}".encode(), 0)
        self._trava = fd
        shutil.rmtree(self.tmp)  # com a trava na mão, todo temporário é resto de uma execução interrompida
        self.tmp.mkdir()
        return fd

    def destravar(self) -> None:
        if self._trava is not None:
            import fcntl
            fcntl.flock(self._trava, fcntl.LOCK_UN)
            os.close(self._trava)
            self._trava = None

    def temporario(self, sufixo: str = "") -> Path:
        return self.tmp / f"{os.getpid()}-{next(_contador)}{sufixo}"

    def publicar(self, origem: Path, destino: Path) -> None:
        """Troca de nome no mesmo disco: quem olha a pasta vê o arquivo antigo ou o novo, nunca um pedaço."""
        with open(origem, "rb+") as f:
            _gravar_no_disco(f.fileno())
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(origem, destino)
        fd = os.open(destino.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def gravar(self, destino: Path, dados: bytes) -> None:
        tmp = self.temporario()
        try:
            tmp.write_bytes(dados)
            self.publicar(tmp, destino)
        finally:
            tmp.unlink(missing_ok=True)

    # ---- registros em JSON, com selo para perceber arquivo danificado
    def gravar_registro(self, destino: Path, conteudo: dict) -> None:
        self.gravar(destino, canonico({**conteudo, "selo": resumo(conteudo)}))

    @staticmethod
    def ler_registro(caminho: Path) -> dict | None:
        """None se não existir ou estiver danificado."""
        try:
            if not arquivo_comum(caminho):
                return None
            obj = json.loads(caminho.read_bytes())
            selo = obj.pop("selo")
            return obj if selo == resumo(obj) else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return None


class Itens:
    """Frases, conferências e imagens prontas, identificadas pelo conteúdo que as gerou.

    O registro .json é gravado por último: sem ele, ou se o arquivo não bater com o SHA-256 anotado,
    o item não existe e é refeito."""

    EXTENSAO = {"frase": ".wav", "conferencia": None, "rascunho": ".png", "imagem": ".png"}

    def __init__(self, pasta: Pasta):
        self.pasta, self.raiz = pasta, pasta.trabalho / "itens"

    def arquivo(self, tipo: str, chave: str) -> Path:
        return self.raiz / tipo / (chave + self.EXTENSAO[tipo])

    def guardar(self, tipo: str, chave: str, dados: bytes | None, info: dict | None = None) -> None:
        registro = {"chave": chave, "info": info or {}}
        if self.EXTENSAO[tipo]:
            self.pasta.gravar(self.arquivo(tipo, chave), dados)
            registro["sha256"] = hashlib.sha256(dados).hexdigest()
        self.pasta.gravar_registro(self.raiz / tipo / f"{chave}.json", registro)

    def ler(self, tipo: str, chave: str) -> dict | None:
        registro = self.pasta.ler_registro(self.raiz / tipo / f"{chave}.json")
        if registro is None or registro.get("chave") != chave:
            return None
        if self.EXTENSAO[tipo]:
            arquivo = self.arquivo(tipo, chave)
            try:
                if not arquivo_comum(arquivo) or sha256_arquivo(arquivo) != registro.get("sha256"):
                    return None
            except OSError:
                return None
        return registro
