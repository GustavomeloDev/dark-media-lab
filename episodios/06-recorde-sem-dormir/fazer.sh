#!/bin/bash
# Refaz o vídeo 6. Uso, dentro desta pasta: ESTUDIO=/pasta ./fazer.sh [voz] [imagens] [tempo] [cenas] [juntar]
# Sem etapas, faz todas. PYV = Python com OpenCV; PYR = Python com torch, diffusers, chatterbox e faster-whisper.
set -e
cd "$(dirname "$0")"; : "${ESTUDIO:?defina ESTUDIO}"; export ESTUDIO
PYV="${PYV:-$ESTUDIO/vb/bin/python}"; PYR="${PYR:-$ESTUDIO/vreal/bin/python}"
SAIDA="${SAIDA:-ep/video6.mp4}"
juntar_audio() { ffmpeg -v error -y -f f32le -ar 48000 -ac 1 -i <(tail -c +129 ep/voz.npy) -ar 16000 ep/voz.wav; }
for etapa in ${@:-voz imagens tempo cenas juntar}; do
  case $etapa in
    voz) "$PYR" ep/voz.py $(for i in $(seq 0 14); do echo ${i}_1; done); "$PYR" ep/ouve.py $(seq 0 14) ;;
    imagens) "$PYR" ep/imgs.py; "$PYV" ep/retoques.py ;;
    tempo) "$PYV" ep/tempo.py > /dev/null; juntar_audio; "$PYR" ep/pal.py > /dev/null; python3 ep/ajusta.py; "$PYR" ep/som.py ;;
    cenas) # quatro processos ao mesmo tempo, um por núcleo
      p=(); for g in "G A" "K D" "I F B L" "E J H C"; do "$PYV" ep/filme.py $g & p+=($!); done; for x in "${p[@]}"; do wait "$x"; done ;;
    juntar) for c in A B C D E F G H I J K L; do echo "file c-$c.mp4"; done > ep/lista.txt
      ffmpeg -v error -y -f concat -i ep/lista.txt -i ep/mix.wav -af loudnorm=I=-14.5:TP=-1.5 -ar 48000 -c:v libx264 -crf 19 -preset fast -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart -shortest "$SAIDA" ;;
    *) echo "etapa desconhecida: $etapa"; exit 1 ;;
  esac
done
