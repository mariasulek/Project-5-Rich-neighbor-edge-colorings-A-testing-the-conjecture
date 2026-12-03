#!/bin/bash
# Zažene sistematično iskanje za dani Δ in n, razdeljeno na več vzporednih delov.
#
# Uporaba (v mapi repozitorija, z aktiviranim okoljem):
#   ./run_parts.sh 3 17 10      # Δ = 3, n = 17, v 10 vzporednih delih
#
# Vsak del teče v ozadju in piše svoj log v results/small/logs/.
# Napredek, zaustavitev in ustavitev: python dashboard.py
# Ustavljene dele nadaljujemo s ponovnim zagonom istega ukaza;
# že končani deli se ne računajo znova.

if [ $# -ne 3 ]; then
  echo "Uporaba: ./run_parts.sh Δ n število_delov"
  exit 1
fi
D=$1; N=$2; PARTS=$3

mkdir -p results/small/logs
for ((i = 0; i < PARTS; i++)); do
  LOG="results/small/logs/D${D}_n${N}_del${i}od${PARTS}.log"
  nohup python search_small.py "$D" "$N" "$i/$PARTS" >> "$LOG" 2>&1 &
done
echo "Zagnanih delov: $PARTS (Δ = $D, n = $N). Napredek: python dashboard.py"
