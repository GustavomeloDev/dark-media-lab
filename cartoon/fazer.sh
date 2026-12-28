#!/usr/bin/env bash
# Faz um Short desenhado por código. O estilo está no video.json.
#   bash cartoon/fazer.sh NOME                  tudo: voz, som, filme, capa e conferência
#   bash cartoon/fazer.sh NOME voz              só a narração e os tempos das legendas
#   bash cartoon/fazer.sh NOME quadros 0.4 5 9  folha com esses segundos, sem gerar o filme
#   bash cartoon/fazer.sh NOME som | filme | capa | conferir
# Saída: cartoon/saida/NOME (fora do Git). Outra pasta: SAIDA=/pasta
set -euo pipefail
A="$(cd "$(dirname "$0")" && pwd)"; N="${1:?diga o nome do vídeo}"; E="${2:-tudo}"; V="$A/videos/$N"; O="${SAIDA:-$A/saida}/$N"
[ -f "$V/video.json" ] || { echo "Não achei $V/video.json. Vídeos: $(ls "$A/videos" | tr '\n' ' ')"; exit 2; }
export DML_CARTOON="${DML_CARTOON:-$HOME/.cache/dml-cartoon}" PYTHONDONTWRITEBYTECODE=1; P="$DML_CARTOON/v/bin/python"
[ -x "$P" ] || { echo "Rode antes: bash cartoon/preparar.sh"; exit 2; }
mkdir -p "$O"; O="$(cd "$O" && pwd)"; D=$("$P" -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf8"))["duracao"])' "$V/video.json")
export SAIDA_VIDEO="$O"
PY=""; [ -f "$V/filme.py" ] && PY=1   # filme.py: estilo gráfico, em Python; filme.cpp: os outros, em C++
voz() { "$P" "$A/voz.py" "$V/video.json" "$O"; }
compila() { [ -f "$O/legendas.h" ] || voz; g++ -std=c++17 -O3 -ffast-math -march=native -pthread -Wno-format-truncation -I "$O" -I "$A/nucleo" "$V/$1.cpp" -o "$O/$1.bin"; }
som() { [ -f "$O/narracao.wav" ] || voz
  if [ -n "$PY" ]; then "$P" "$A/grafico/som.py" "$V/filme.py" "$O/narracao.wav" "$O/bruto.wav" "$D"; else "$P" "$V/som.py" "$O/narracao.wav" "$O/bruto.wav"; fi
  ffmpeg -v error -y -i "$O/bruto.wav" -af "acompressor=threshold=0.18:ratio=3:attack=4:release=90:makeup=1.6,loudnorm=I=-15:TP=-3:LRA=7" -ar 48000 "$O/som.wav"; }
filme() { if [ -n "$PY" ]; then [ -f "$O/tempos.json" ] || voz; "$P" "$A/grafico/rodar.py" "$V/filme.py" "$O/mudo.mp4" "$D"; return; fi; compila filme; (cd "$A/nucleo" && "$O/filme.bin" "$D" 0 "$O/mudo.mp4" | tail -1); }
junta() { ffmpeg -v error -y -i "$O/mudo.mp4" -i "$O/som.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart "$O/$N.mp4"; }
capa() { [ -f "$V/capa.cpp" ] || return 0; compila capa; (cd "$A/nucleo" && STILL=0 "$O/capa.bin" 1 0 "$O/capa"); ffmpeg -v error -y -i "$O/capa_still00.bmp" "$O/capa.png"; rm "$O/capa_still00.bmp"; }
quadros() { [ $# -gt 0 ] || { echo "Diga os segundos: quadros 0.4 5 9"; exit 2; }
  if [ -n "$PY" ]; then [ -f "$O/tempos.json" ] || voz; "$P" "$A/grafico/rodar.py" "$V/filme.py" "$O/quadros.png" quadros "$@"; return; fi
  compila filme; local T i=0 c; T=$(mktemp -d); c=$(( $# < 6 ? $# : 6 ))
  for t in "$@"; do printf '%03d %s\0' $i "$t"; i=$((i+1)); done | (cd "$A/nucleo" && F="$O/filme.bin" T="$T" xargs -0 -P4 -I{} sh -c 'set -- {}; STILL="$2" "$F" 1 0 "$T/$1"')
  ffmpeg -v error -y -pattern_type glob -i "$T/*_still00.bmp" -vf "scale=360:-1,tile=${c}x$(( ($# + c - 1) / c )):padding=6" -frames:v 1 "$O/quadros.png"; rm -r "$T"; echo "$O/quadros.png"; }
conferir() { ffprobe -v error -show_entries stream=codec_name,width,height,duration -of csv=p=0 "$O/$N.mp4"; ffmpeg -v error -i "$O/$N.mp4" -f null - && echo "arquivo íntegro"
  ffmpeg -hide_banner -i "$O/$N.mp4" -vf "scale=270:-1,blackdetect=d=0.05:pix_th=0.05,freezedetect=n=0.0003:d=0.4,fps=1,tile=8x6:padding=4" -frames:v 1 -an -y "$O/folha.png" 2>&1 | grep -E 'black_start|freeze_start' || echo "sem trecho preto ou parado"
  "$P" "$A/ouvir.py" "$V/video.json" "$O/tempos.json" "$O/som.wav" 2>/dev/null; echo "Veja $O/folha.png e ouça $O/$N.mp4 antes de publicar."; }
case "$E" in
  voz|filme|capa|conferir) "$E";;
  som) som;;
  juntar) junta;;
  quadros) shift 2; quadros "$@";;
  tudo) voz; som & s=$!; filme; wait $s; junta; capa; conferir;;
  *) echo "Etapa desconhecida: $E"; exit 2;;
esac
