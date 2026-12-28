#!/usr/bin/env bash
# Começa um vídeo novo a partir de um pronto.  Uso: bash cartoon/novo.sh NOME [BASE]   (base padrão: polvo)
set -euo pipefail
A="$(cd "$(dirname "$0")" && pwd)/videos"; N="${1:?diga o nome do vídeo}"; B="${2:-polvo}"
[[ "$N" =~ ^[a-z0-9-]+$ ]] || { echo "Use só letras minúsculas sem acento, números e hífen."; exit 2; }
[ -d "$A/$B" ] || { echo "Base desconhecida: $B. Há: $(ls "$A" | tr '\n' ' ')"; exit 2; }
[ ! -e "$A/$N" ] || { echo "Já existe: $N"; exit 2; }
cp -r "$A/$B" "$A/$N"; echo "Criado cartoon/videos/$N a partir de $B. Troque, nesta ordem: $(cd "$A/$N" && ls video.json filme.* som.py capa.cpp 2>/dev/null | sort -r | tr "\n" " ")"
