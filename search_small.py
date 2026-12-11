"""
Izčrpno iskanje: vsi povezani neregularni grafi z dano največjo stopnjo Δ
in danim številom vozlišč n.

Za vsak graf preverimo:
  1. ali zadošča 2Δ - 2 barv (graf je pod mejo);
  2. če ne, ali zadošča 2Δ - 1 barv (graf mejo doseže);
  3. če tudi to ne, je graf protiprimer domnevi; potrdimo ga še s CLP.

Grafe pregledujemo po številu povezav, od najredkejših do najgostejših. Tako je
ocena preostalega časa zanesljivejša, saj so gosti grafi bistveno zahtevnejši.

Uporaba (v mapi repozitorija, z aktiviranim okoljem):
  python search_small.py 4 9           # Δ = 4, n = 9
  python search_small.py 4 10 3/8      # le 3. od 8 delov (za vzporedno računanje)

Proces lahko kadarkoli ustavimo (Ctrl + C ali nadzorna plošča). Ob ponovnem zagonu
istega ukaza nadaljuje, kjer je ostal. Končanega primera ne računa znova.

Rezultati (mapa results/small/):
  D4_n9_povzetek.csv        povzetek (število grafov po skupinah, čas)
  D4_n9_meja.g6             grafi, ki mejo 2Δ - 1 dosežejo (zapis graph6)
  D4_n9_protiprimeri.g6     morebitni protiprimeri (le če obstajajo)
  state/D4_n9.json          stanje procesa (za nadzorno ploščo in nadaljevanje)
"""

import argparse
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime

import networkx as nx

from checker import is_rn_coloring
from rn_sat import rn_sat

OUT_DIR = os.path.join("results", "small")
STATE_DIR = os.path.join(OUT_DIR, "state")
SAVE_SECONDS = 10        # kako pogosto shranimo stanje in izpišemo napredek
SAMPLE_PER_CLASS = 5     # vzorec grafov na razred za začetno oceno časa
SAMPLE_BUDGET = 60       # največ sekund za začetno oceno

stop_requested = False


def request_stop(signum, frame):
    """Ob signalu za ustavitev proces shrani stanje in se konča."""
    global stop_requested
    stop_requested = True


# ---------------------------------------------------------------------------
# geng
# ---------------------------------------------------------------------------

def find_geng():
    """Poišče program geng (ime je odvisno od namestitve)."""
    for name in ("geng", "nauty-geng"):
        path = shutil.which(name)
        if path:
            return path
    sys.exit("Programa geng ni mogoče najti. Ali je okolje aktivirano?")


def geng_command(D, n, m, part, count_only=False):
    """Ukaz za geng: povezani grafi na n vozliščih z Δ ≤ D in natanko m povezavami."""
    cmd = [find_geng(), "-c", "-u" if count_only else "-q", f"-D{D}", str(n), f"{m}:{m}"]
    if part:
        cmd.append(part)
    return cmd


def count_class(D, n, m, part):
    """Število grafov z m povezavami (geng jih le prešteje)."""
    out = subprocess.run(geng_command(D, n, m, part, count_only=True),
                         capture_output=True, text=True).stderr.split()
    for word_before, word in zip(out, out[1:]):
        if word == "graphs":
            return int(word_before)
    return 0


def graphs_in_class(D, n, m, part):
    """Vrača grafe (niz graph6) z m povezavami."""
    proc = subprocess.Popen(geng_command(D, n, m, part), stdout=subprocess.PIPE, text=True)
    try:
        for line in proc.stdout:
            yield line.strip()
    finally:
        proc.kill()


# ---------------------------------------------------------------------------
# Preverjanje grafa
# ---------------------------------------------------------------------------

def colour_and_check(edges, k):
    """Poišče barvanje s k barvami s SAT; najdeno barvanje preveri checker."""
    coloring = rn_sat(edges, k)
    if coloring is not None:
        ok, reason = is_rn_coloring(edges, coloring)
        if not ok:
            raise RuntimeError(f"SAT je vrnil neveljavno barvanje: {reason}")
    return coloring


def confirm_with_ilp(edges, k):
    """Neodvisno potrdi, da barvanje s k barvami ne obstaja. Potrebuje okolje Sage."""
    try:
        from rn_ilp import rn_ilp
    except ImportError:
        return "ni potrjeno (Sage ni na voljo)"
    return "potrjeno s CLP" if rn_ilp(edges, k) is None else "NEUJEMANJE S CLP"


def classify(g6, D):
    """Uvrsti graf: None (ni v našem razredu), 'pod', 'meja' ali 'proti'."""
    G = nx.from_graph6_bytes(g6.encode())
    degrees = [d for _, d in G.degree()]
    if max(degrees) != D or min(degrees) == D:   # le Δ = D in neregularni grafi
        return None, None
    edges = list(G.edges())
    if colour_and_check(edges, 2 * D - 2) is not None:
        return "pod", edges
    if colour_and_check(edges, 2 * D - 1) is not None:
        return "meja", edges
    return "proti", edges


# ---------------------------------------------------------------------------
# Ocena preostalega časa
# ---------------------------------------------------------------------------

def sample_correction(state):
    """Prvi grafi v razredu so praviloma zahtevnejši od povprečja, zato vzorec čas
    precenjuje. Popravek je povprečno razmerje (dejanski čas / vzorec) pri dveh
    najgostejših že izmerjenih razredih; dokler takih ni, uporabimo izkustveno vrednost 0,6."""
    measured = sorted((int(m), state["class_time"][m] / state["class_done"][m] / state["sample"][m])
                      for m in state["class_done"]
                      if state["class_done"][m] >= 50 and state["sample"].get(m))
    recent = [ratio for _, ratio in measured[-2:]]   # najgostejša dva izmerjena razreda
    return sum(recent) / len(recent) if recent else 0.6


def class_avg(state, m, correction=1.0):
    """Ocena povprečnega časa na graf v razredu m (v sekundah) ali None."""
    done = state["class_done"].get(str(m), 0)
    if done >= 50:
        return state["class_time"][str(m)] / done
    sample = state["sample"].get(str(m))
    return sample * correction if sample else None


def estimate_remaining(state):
    """Preostali čas: za vsak razred (preostali grafi) × (čas na graf).

    Za razrede brez meritve čas ocenimo z log-linearno ekstrapolacijo,
    saj čas na graf z gostoto približno eksponentno narašča.
    """
    correction = sample_correction(state)
    known = [(int(m), class_avg(state, m, correction)) for m in state["classes"]]
    known = [(m, a) for m, a in known if a]
    fit = None
    if len(known) >= 2:
        xs = [m for m, _ in known]
        ys = [math.log(a) for _, a in known]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
        fit = (slope, my - slope * mx)

    remaining = 0.0
    for m, total in state["classes"].items():
        left = total - state["class_done"].get(m, 0)
        if left <= 0:
            continue
        avg = class_avg(state, m, correction)
        if avg is None:
            avg = math.exp(fit[0] * int(m) + fit[1]) if fit else (known[0][1] if known else 0.002)
        remaining += left * avg
    return remaining


def take_sample(state, D, n, part):
    """Začetna ocena: v vsakem razredu izmerimo čas za nekaj prvih grafov."""
    spent = 0.0
    for m in sorted(state["classes"], key=int):
        if spent > SAMPLE_BUDGET:
            break
        times = []
        for i, g6 in enumerate(graphs_in_class(D, n, int(m), part)):
            if i >= SAMPLE_PER_CLASS:
                break
            t = time.time()
            classify(g6, D)
            times.append(time.time() - t)
        if times:
            state["sample"][m] = sum(times) / len(times)
            spent += sum(times)


# ---------------------------------------------------------------------------
# Pomožno
# ---------------------------------------------------------------------------

def fmt_time(seconds):
    """Čas v obliki h:mm:ss."""
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def save_state(state, path):
    """Stanje zapišemo varno: najprej v začasno datoteko, nato jo preimenujemo."""
    state["updated"] = time.time()
    state["pid"] = os.getpid()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def keep_awake():
    """Na macOS preprečimo spanje računalnika, dokler proces teče."""
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])


def new_state(tag, D, n, part):
    return {"tag": tag, "D": D, "n": n, "part": part or "vse", "status": "teče",
            "classes": {}, "class_done": {}, "class_time": {}, "sample": {},
            "current_m": None, "pos": 0, "generated": 0, "checked": 0, "below": 0,
            "at_bound": 0, "counter": 0, "bound_lines": 0, "elapsed": 0.0,
            "remaining": None, "pid": os.getpid(), "updated": time.time()}


# ---------------------------------------------------------------------------
# Glavni program
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Izčrpno iskanje za dani Δ in n.")
    parser.add_argument("D", type=int, help="največja stopnja Δ")
    parser.add_argument("n", type=int, help="število vozlišč")
    parser.add_argument("part", nargs="?", default="", help="del, npr. 3/8 (neobvezno)")
    args = parser.parse_args()
    D, n, part = args.D, args.n, args.part

    os.makedirs(STATE_DIR, exist_ok=True)
    tag = f"D{D}_n{n}" + (f"_del{part.replace('/', 'od')}" if part else "")
    bound_file = os.path.join(OUT_DIR, f"{tag}_meja.g6")
    counter_file = os.path.join(OUT_DIR, f"{tag}_protiprimeri.g6")
    summary_file = os.path.join(OUT_DIR, f"{tag}_povzetek.csv")
    state_file = os.path.join(STATE_DIR, f"{tag}.json")

    if os.path.exists(summary_file):
        print(f"Primer {tag} je že končan (glej {summary_file}).", flush=True)
        return

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    keep_awake()

    if os.path.exists(state_file):
        # Nadaljevanje: seznam grafov na meji skrajšamo na zadnje shranjeno stanje.
        with open(state_file) as f:
            state = json.load(f)
        state["status"] = "teče"
        with open(bound_file) as f:
            kept = [next(f) for _ in range(state["bound_lines"])]
        with open(bound_file, "w") as f:
            f.writelines(kept)
        print(f"----- NADALJUJEM ----- Δ = {D}, n = {n}, del: {state['part']}, "
              f"pri {state['generated']} od {sum(state['classes'].values())} grafov", flush=True)
    else:
        state = new_state(tag, D, n, part)
        for m in range(n - 1, n * D // 2 + 1):
            count = count_class(D, n, m, part)
            if count:
                state["classes"][str(m)] = count
        state["current_m"] = min(state["classes"], key=int) if state["classes"] else None
        open(bound_file, "w").close()
        save_state(state, state_file)
        print(f"----- ZAČETEK ----- Δ = {D}, n = {n}, del: {state['part']}, "
              f"grafov za pregled: {sum(state['classes'].values())}", flush=True)
        take_sample(state, D, n, part)

    total = sum(state["classes"].values())
    session_start = time.time()
    elapsed_before = state["elapsed"]
    last_save = time.time()

    def checkpoint(status="teče"):
        if not fb.closed:
            fb.flush()
        state["elapsed"] = elapsed_before + time.time() - session_start
        state["remaining"] = estimate_remaining(state)
        state["status"] = status
        save_state(state, state_file)

    classes = sorted(state["classes"], key=int)
    start_index = classes.index(state["current_m"]) if state["current_m"] else len(classes)

    with open(bound_file, "a") as fb:
        for m in classes[start_index:]:
            if m != state["current_m"]:
                state["current_m"], state["pos"] = m, 0
            skip = state["pos"]
            for i, g6 in enumerate(graphs_in_class(D, n, int(m), part)):
                if i < skip:
                    continue
                t = time.time()
                result, edges = classify(g6, D)
                if result is not None:
                    state["checked"] += 1
                if result == "pod":
                    state["below"] += 1
                elif result == "meja":
                    state["at_bound"] += 1
                    state["bound_lines"] += 1
                    fb.write(g6 + "\n")
                elif result == "proti":
                    state["counter"] += 1
                    status = confirm_with_ilp(edges, 2 * D - 1)
                    with open(counter_file, "a", encoding="utf-8") as fc:   # datoteko ustvarimo le ob protiprimeru
                        fc.write(f"{g6}  # {status}\n")
                    print(f"!!! PROTIPRIMER: {g6} ({status})", flush=True)

                state["generated"] += 1
                state["pos"] = i + 1
                state["class_done"][m] = state["class_done"].get(m, 0) + 1
                state["class_time"][m] = state["class_time"].get(m, 0.0) + time.time() - t

                if stop_requested:
                    checkpoint("ustavljeno")
                    print(f"----- USTAVLJENO ----- pri {state['generated']} od {total} grafov; "
                          f"ponovni zagon istega ukaza nadaljuje.", flush=True)
                    return
                if time.time() - last_save >= SAVE_SECONDS:
                    last_save = time.time()
                    checkpoint()
                    share = state["elapsed"] / (state["elapsed"] + state["remaining"] or 1)
                    print(f"   {100 * share:.1f} % (grafov {state['generated']} / {total}, "
                          f"povezav {m}), čas {fmt_time(state['elapsed'])}, "
                          f"še približno {fmt_time(state['remaining'])}", flush=True)

    state["current_m"], state["pos"] = None, 0
    checkpoint("končano")
    with open(summary_file, "w", encoding="utf-8") as fs:
        fs.write("Δ,n,del,generiranih,preverjenih,pod_mejo,na_meji,protiprimerov,čas_s,datum\n")
        fs.write(f"{D},{n},{state['part']},{state['generated']},{state['checked']},"
                 f"{state['below']},{state['at_bound']},{state['counter']},"
                 f"{state['elapsed']:.1f},{datetime.now():%Y-%m-%d %H:%M}\n")

    print(f"Preverjenih {state['checked']} grafov (od {state['generated']} generiranih): "
          f"pod mejo {state['below']}, na meji {state['at_bound']}, "
          f"protiprimerov {state['counter']}. Čas: {state['elapsed']:.1f} s", flush=True)
    print("----- KONEC -----", flush=True)


if __name__ == "__main__":
    main()
