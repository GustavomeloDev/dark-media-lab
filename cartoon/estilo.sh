#!/usr/bin/env bash
# Mostra um dos 16 estilos de exemplo (a história do avião de papel, sem som).
#   bash cartoon/estilo.sh 08 quadros 4 12 20      folha com esses segundos
#   bash cartoon/estilo.sh 08 video 6 10           6 segundos a partir do 10
set -euo pipefail
A="$(cd "$(dirname "$0")" && pwd)"; N="${1:?diga o número do estilo, de 01 a 16}"; E="${2:-quadros}"; shift; shift || true
[ -f "$A/estilos/s$N.h" ] || { echo "Não há o estilo $N. Use de 01 a 16."; exit 2; }
O="${SAIDA:-$A/saida}/estilos"; mkdir -p "$O"; O="$(cd "$O" && pwd)"
g++ -std=c++17 -O3 -ffast-math -march=native -pthread -Wno-format-truncation -I "$A/nucleo" -DSTYLE_NR="$N" "$A/estilos/demo.cpp" -o "$O/$N.bin"; cd "$A/nucleo"
case "$E" in
  quadros) [ $# -gt 0 ] || set -- 4 12 20; T=$(mktemp -d); SAIDA_DEMO="$T/q" STILL="$*" "$O/$N.bin"
    ffmpeg -v error -y -pattern_type glob -i "$T/*.bmp" -vf "scale=-2:960,tile=$#x1:padding=6" -frames:v 1 "$O/$N.png"; rm -r "$T"; echo "$O/$N.png";;
  video) SAIDA_DEMO="$O/$N.mp4" "$O/$N.bin" "${1:-6}" "${2:-0}" | tail -1;;
  *) echo "Use quadros ou video."; exit 2;;
esac
