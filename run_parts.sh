#!/bin/bash
# Zažene sistematično iskanje za dani Δ in n, razdeljeno na več vzporednih delov.
#
# Uporaba (v mapi repozitorija, z aktiviranim okoljem):
#   ./run_parts.sh 3 17 10      # Δ = 3, n = 17, v 10 vzporednih delih
#
# Vsak del teče v ozadju in piše svoj log v results/small/logs/.
# Napredek:  tail -n 2 results/small/logs/D3_n17_*.log

if [ $# -ne 3 ]; then
  echo "Uporaba: ./run_parts.sh Δ n število_delov"
  exit 1
fi
D=$1; N=$2; PARTS=$3

# Na macOS preprečimo, da bi računalnik med računanjem zaspal.
KEEP_AWAKE=""
if command -v caffeinate > /dev/null; then
  KEEP_AWAKE="caffeinate -i"
fi

mkdir -p results/small/logs
for ((i = 0; i < PARTS; i++)); do
  LOG="results/small/logs/D${D}_n${N}_del${i}od${PARTS}.log"
  nohup $KEEP_AWAKE python search_small.py "$D" "$N" "$i/$PARTS" > "$LOG" 2>&1 &
  echo "Zagnan del $i/$PARTS  ->  $LOG"
done
echo "Vsi deli tečejo v ozadju. Napredek: tail -n 2 results/small/logs/D${D}_n${N}_*.log"
