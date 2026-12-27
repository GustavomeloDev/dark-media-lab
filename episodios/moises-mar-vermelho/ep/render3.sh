#!/bin/bash
# render.sh cena... : 540x960; um quadro sim, um não, e F com o começo completo
cd "$ESTUDIO/moises"
for c in "$@"; do
  N=$(python3 -c "import json;print([x[2] for x in json.load(open('ep/tempo.json'))['cenas'] if x[0]=='$c'][0])"); D=$(python3 -c "print($N/24)")
  if [ $c = F ]; then nice -n 15 vb/bin/python -I ep/ep3.py F 480 854 4 ep/r-F 24 0:72:1 $D; nice -n 15 vb/bin/python -I ep/ep3.py F 480 854 4 ep/r-F 24 72:$((N+2)):2 $D
  else nice -n 15 vb/bin/python -I ep/ep3.py $c 480 854 4 ep/r-$c 24 0:$((N+2)):2 $D; fi
done 2>&1 | grep -E "QUADRO|Error"
echo FIM "$@"
