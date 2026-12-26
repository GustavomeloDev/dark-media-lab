#!/bin/bash
# Prepara uma máquina da nuvem para `produzir`: ffmpeg, bibliotecas e modelos, em /opt/dml, fora do repositório.
#
#   bash producao/preparar-nuvem.sh
#
# Pode rodar quantas vezes quiser: o que já está pronto é só conferido, e o download continua de onde parou.
# No script de preparação do ambiente, que roda na pasta acima do repositório e não pode terminar com erro:
#   if [ -d dark-media-lab ]; then bash dark-media-lab/producao/preparar-nuvem.sh || true; fi
# A nuvem só guarda a cópia pronta da máquina se tudo acabar em uns 5 minutos: por isso cada parte tem limite.
# Nenhum segredo é usado. DML_NUVEM muda a pasta de destino; DML_LIMITE_S, o tempo máximo de cada parte.
set -uo pipefail
RAIZ=$(cd "$(dirname "$0")/.." && pwd) || exit 1
DESTINO=${DML_NUVEM:-/opt/dml}
LIMITE=${DML_LIMITE_S:-270}
VENV=$DESTINO/venv
export DML_MODELOS=$DESTINO/modelos PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 UV_LINK_MODE=copy
SECONDS=0
dizer() { echo "[${SECONDS}s] $*"; }
mkdir -p "$DESTINO" && cd "$RAIZ" || exit 1

bibliotecas_prontas() {
  [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c \
    'import sys; from producao import modelos; sys.exit(bool(modelos.bibliotecas_erradas()))' 2>/dev/null
}

preparar_ffmpeg() {
  command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null && return 0
  export DEBIAN_FRONTEND=noninteractive
  # O apt-get update avisa e segue se um repositório de terceiros falhar; o que decide é a instalação.
  timeout "$LIMITE" apt-get update -qq
  timeout "$LIMITE" apt-get install -y -qq --no-install-recommends ffmpeg >/dev/null
  command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null
}

preparar_bibliotecas() {
  bibliotecas_prontas && return 0
  rm -rf "$VENV"
  if command -v uv >/dev/null; then
    # unsafe-best-match: a lista usa dois índices, e o do PyTorch tem versões antigas de pacotes do PyPI. As versões são fixas.
    timeout "$LIMITE" uv venv -q --python 3.12 "$VENV" &&
      timeout "$LIMITE" uv pip install -q --python "$VENV/bin/python" --index-strategy unsafe-best-match \
        --no-deps -r producao/requisitos-real.txt
  else
    python3.12 -m venv "$VENV" && timeout "$LIMITE" "$VENV/bin/python" -m pip install -q --no-deps -r producao/requisitos-real.txt
  fi
  bibliotecas_prontas
}

preparar_modelos() { timeout "$LIMITE" python3 -m producao baixar-modelos | { grep -v ' MB$' || true; }; }

falhas=()
declare -A processo
for parte in ffmpeg bibliotecas modelos; do
  (preparar_$parte) & processo[$parte]=$!
done
for parte in ffmpeg bibliotecas modelos; do
  if wait "${processo[$parte]}"; then dizer "$parte: pronto"; else dizer "$parte: FALHOU"; falhas+=("$parte"); fi
done

if [ ${#falhas[@]} -eq 0 ] && "$VENV/bin/python" -c 'from producao import geradores; geradores.verificar(geradores.escolher("real"))'; then
  dizer "PRONTO. Use: $VENV/bin/python -m producao produzir <pasta>"
  exit 0
fi
dizer "NÃO FICOU PRONTO: ${falhas[*]:-conferência final}. Endereços de rede:"
python3 -m producao conferir-rede
exit 1
