"""O script de preparação da nuvem e a conferência da rede, sem internet: apt-get, uv e o download são de mentira."""
import shutil
import subprocess
from pathlib import Path

import pytest

from producao import modelos, rede

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture
def maquina(tmp_path):
    """Um PATH só com o necessário e um `python3` que finge baixar. Cada comando anota que foi chamado."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for nome in ("bash", "dirname", "mkdir", "rm", "timeout", "grep", "cat", "chmod", "touch", "sleep"):
        (bin_ / nome).symlink_to(shutil.which(nome, path="/usr/bin:/bin"))

    def comando(nome, corpo):
        (bin_ / nome).write_text(f'#!/bin/bash\necho "{nome} $*" >> {tmp_path}/chamadas\n{corpo}\n', encoding="utf-8")
        (bin_ / nome).chmod(0o755)
    comando("apt-get", f'[ "$1" = install ] && for x in ffmpeg ffprobe; do echo "#!/bin/bash" > {bin_}/$x; chmod +x {bin_}/$x; done; exit 0')
    pronto = 'case "$*" in *bibliotecas_erradas*) [ -e "$(dirname "$0")/instalado" ];; *) exit 0;; esac'
    comando("uv", 'if [ "$1" = venv ]; then for d; do :; done; mkdir -p "$d/bin"; '
                  f"printf '%s\\n' '#!/bin/bash' '{pronto}' > \"$d/bin/python\"; chmod +x \"$d/bin/python\"; "
                  'else touch "$(dirname "$5")/instalado"; fi')
    comando("python3", 'case "$*" in *baixar-modelos*) mkdir -p "$DML_MODELOS";; *) echo "rede conferida"; exit 1;; esac')

    def rodar(**env):
        r = subprocess.run([str(bin_ / "bash"), str(RAIZ / "producao" / "preparar-nuvem.sh")], cwd=tmp_path, capture_output=True, text=True,
                           encoding="utf-8", timeout=30, env={"PATH": str(bin_), "DML_NUVEM": str(tmp_path / "dml"), **env})
        chamadas = tmp_path / "chamadas"
        lidas = chamadas.read_text(encoding="utf-8").splitlines() if chamadas.exists() else []
        chamadas.unlink(missing_ok=True)
        return r.returncode, r.stdout + r.stderr, lidas
    return rodar, comando


def test_machine_is_prepared_once(maquina, tmp_path):
    rodar, _ = maquina
    codigo, saida, chamadas = rodar()
    assert codigo == 0 and "PRONTO. Use:" in saida, saida
    assert any(c.startswith("apt-get install") for c in chamadas)
    assert any("unsafe-best-match" in c and "--no-deps" in c for c in chamadas)
    assert (tmp_path / "dml" / "modelos").is_dir()
    codigo, saida, chamadas = rodar()
    assert codigo == 0 and chamadas == ["python3 -m producao baixar-modelos"]  # só confere


@pytest.mark.parametrize("comando, corpo, parte", [
    ("apt-get", "exit 100", "ffmpeg"), ("uv", "exit 1", "bibliotecas"), ("uv", "sleep 20", "bibliotecas"),
    ("python3", 'case "$*" in *baixar*) exit 1;; *) echo "rede conferida"; exit 1;; esac', "modelos"),
])
def test_failure_says_what_and_checks_the_network(maquina, comando, corpo, parte):
    rodar, trocar = maquina
    trocar(comando, corpo)
    codigo, saida, _ = rodar(DML_LIMITE_S="2")
    assert codigo == 1 and f"NÃO FICOU PRONTO: {parte}." in saida and "rede conferida" in saida and "PRONTO. Use" not in saida


def test_network_check_names_every_address(monkeypatch):
    arquivos = [modelos.Arquivo("voz", n, f"https://huggingface.co/{n}", 1, "0" * 64) for n in ("pequeno", "grande")]
    monkeypatch.setattr(modelos, "lista", lambda: arquivos)

    def abrir(url, faixa=False):
        if url == rede.PYTORCH:
            return ["download.pytorch.org"], b'<a href="https://download-r2.pytorch.org/torch-2.6.0%2Bcpu-cp312-cp312-linux_x86_64.whl#x">', None
        if url.endswith("grande"):
            return ["huggingface.co", "outro.cdn.hf.co"], b"", "Tunnel connection failed: 403 Forbidden"
        return [url.split("/")[2]], b"", None
    monkeypatch.setattr(rede, "_abrir", abrir)
    linhas = []
    assert rede.conferir(linhas.append) == ["outro.cdn.hf.co"]
    texto = "\n".join(linhas)
    assert "FALHOU  outro.cdn.hf.co" in texto and "ok      huggingface.co" in texto and "download-r2.pytorch.org" in texto
    assert linhas[-1] == "Libere na rede do ambiente: outro.cdn.hf.co"
