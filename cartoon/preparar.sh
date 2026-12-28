#!/usr/bin/env bash
# Prepara a voz e a conferência. Uma vez por máquina; repetido, só confere.
# Uso: bash cartoon/preparar.sh      Pasta: DML_CARTOON (padrão ~/.cache/dml-cartoon)
set -euo pipefail
D="${DML_CARTOON:-$HOME/.cache/dml-cartoon}"; mkdir -p "$D"; cd "$D"
for p in g++ ffmpeg ffprobe python3 curl sha256sum; do command -v "$p" >/dev/null || { echo "Falta $p. No Ubuntu: sudo apt-get install g++ ffmpeg python3-venv curl"; exit 1; }; done
baixa() { # endereço, arquivo, sha256
  [ -s "$2" ] && echo "$3  $2" | sha256sum -c --status && return 0
  curl -fsSL --retry 2 -o "$2.parte" "$1" || { echo "NÃO FICOU PRONTO: a rede não deixou baixar $1"; return 1; }
  echo "$3  $2.parte" | sha256sum -c --status || { echo "NÃO FICOU PRONTO: $2 veio diferente do esperado"; return 1; }
  mv "$2.parte" "$2"
}
K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
W=https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-base.tar.bz2
(v/bin/python -c 'import kokoro_onnx,soundfile,sherpa_onnx,PIL' 2>/dev/null || { { [ -x v/bin/python ] || python3 -m venv v; } && v/bin/python -m pip -q install --disable-pip-version-check kokoro-onnx==0.7.0 onnxruntime==1.32.0 numpy==2.5.5 soundfile==0.14.0 sherpa-onnx==2.0.4 pillow==12.3.0; }) & a=$!
baixa $K/kokoro-v1.0.onnx kokoro.onnx 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5 & b=$!
baixa $K/voices-v1.0.bin voices.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d & c=$!
([ -s whisper/base-tokens.txt ] || { baixa $W whisper.tar.bz2 911b2083efd7c0dca2ac3b358b75222660dc09fb716d64fbfc417ba6c99ff3de && mkdir -p whisper && tar xjf whisper.tar.bz2 -C whisper --strip-components=1 && rm whisper.tar.bz2; }) & d=$!
wait $a; wait $b; wait $c; wait $d
echo "PRONTO: $D"
