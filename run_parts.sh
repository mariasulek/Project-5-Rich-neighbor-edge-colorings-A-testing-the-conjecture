#!/bin/bash
# Zažene sistematično iskanje za dani Δ in n, razdeljeno na več delov.
#
# Uporaba (v mapi repozitorija, z aktiviranim okoljem):
#   ./run_parts.sh 3 17 10      # Δ = 3, n = 17, vseh 10 delov hkrati
#   ./run_parts.sh 4 13 10 4    # tiho: največ 4 deli hkrati, nizka prioriteta,
#                               # ostali čakajo v vrsti
#
# Vsak del teče v ozadju in piše svoj log v results/small/logs/.
# Napredek, zaustavitev in ustavitev: python dashboard.py
# Ustavljene dele nadaljujemo s ponovnim zagonom istega ukaza;
# že končani deli se ne računajo znova.

if [ $# -lt 3 ]; then
  echo "Uporaba: ./run_parts.sh Δ n število_delov [največ_hkrati]"
  exit 1
fi
D=$1; N=$2; PARTS=$3; MAX=${4:-$PARTS}

mkdir -p results/small/logs

start_part() {
  local i=$1 nice_level=$2
  local LOG="results/small/logs/D${D}_n${N}_del${i}od${PARTS}.log"
  nohup nice -n "$nice_level" python search_small.py "$D" "$N" "$i/$PARTS" >> "$LOG" 2>&1 &
}

if [ "$MAX" -ge "$PARTS" ]; then
  for ((i = 0; i < PARTS; i++)); do start_part "$i" 0; done
  echo "Zagnanih delov: $PARTS (Δ = $D, n = $N). Napredek: python dashboard.py"
  exit 0
fi

# Tihi način: vrsta, v kateri teče največ MAX delov hkrati.
# Vrstni red: najprej deli z največ preostalega dela (po oceni iz stanja),
# da se na koncu ne čaka na en sam dolg del.
order() {
  python - "$D" "$N" "$PARTS" <<'PY'
import json, os, sys
D, N, P = sys.argv[1:]
def remaining(i):
    f = f"results/small/state/D{D}_n{N}_del{i}od{P}.json"
    try:
        return json.load(open(f)).get("remaining") or 0.0
    except (OSError, ValueError):
        return 0.0
print(" ".join(str(i) for i in sorted(range(int(P)), key=remaining, reverse=True)))
PY
}

# Stanje dela iz njegove datoteke stanja (teče / ustavljeno / končano).
status_of() {
  python -c "import json,sys; print(json.load(open(sys.argv[1])).get('status',''))" \
    "results/small/state/D${D}_n${N}_del${1}od${PARTS}.json" 2>/dev/null
}

queue() {
  local pids=() parts=()
  for i in $ORDER; do
    while :; do
      local alive=() alive_parts=() k
      for ((k = 0; k < ${#pids[@]}; k++)); do
        if kill -0 "${pids[k]}" 2>/dev/null; then
          alive+=("${pids[k]}"); alive_parts+=("${parts[k]}")
        elif [ "$(status_of "${parts[k]}")" != "končano" ]; then
          echo "Del ${parts[k]} je bil ustavljen, vrsta se ustavi."
          exit 0
        fi
      done
      pids=("${alive[@]}"); parts=("${alive_parts[@]}")
      [ "${#pids[@]}" -lt "$MAX" ] && break
      sleep 20
    done
    start_part "$i" 10
    pids+=("$!"); parts+=("$i")
  done
  wait
}
ORDER=$(order)
export -f start_part status_of queue
export D N PARTS MAX ORDER
nohup bash -c queue > "results/small/logs/D${D}_n${N}_vrsta.log" 2>&1 &
echo "Vrsta zagnana: $PARTS delov, največ $MAX hkrati (Δ = $D, n = $N). Napredek: python dashboard.py"
