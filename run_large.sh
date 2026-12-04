#!/bin/bash
# Zažene hevristično iskanje na večjih grafih v različnih smereh.
#
# Uporaba (v mapi repozitorija, z aktiviranim okoljem):
#   ./run_large.sh 60            # 10 procesov, vsak teče 60 minut
#   ./run_large.sh 60 2          # enako, z drugim semenom (novi grafi)
#   ./run_large.sh 600 1 4       # tiho: le 4 procesi, 10 ur, nizka prioriteta
#
# Napredek, zaustavitev in ustavitev: python dashboard.py

if [ $# -lt 1 ]; then
  echo "Uporaba: ./run_large.sh minute [seme] [število_procesov]"
  exit 1
fi
MIN=$1; SEED=${2:-1}; COUNT=${3:-10}

# smer Δ n  (po pomembnosti: pri manjšem številu procesov se zaženejo prvi)
RUNS=(
  "skoraj_reg 5 30"  "skoraj_reg 6 30"  "skoraj_reg 5 60"  "plezanje 5 16"
  "skoraj_reg 4 30"  "skoraj_reg 6 60"  "skoraj_reg 4 60"  "plezanje 4 16"
  "nakljucni 5 40"   "nakljucni 6 40"
)

mkdir -p results/large/logs
for R in "${RUNS[@]:0:$COUNT}"; do
  set -- $R
  LOG="results/large/logs/$1_D$2_n$3_s${SEED}.log"
  nohup nice -n 10 python search_large.py "$1" "$2" "$3" "$MIN" --seed "$SEED" >> "$LOG" 2>&1 &
done
echo "Zagnanih procesov: $(( COUNT < ${#RUNS[@]} ? COUNT : ${#RUNS[@]} )) ($MIN min, seme $SEED). Napredek: python dashboard.py"
