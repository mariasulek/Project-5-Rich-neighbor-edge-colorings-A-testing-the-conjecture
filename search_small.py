"""
Sistematično iskanje: vsi povezani neregularni grafi z dano največjo stopnjo Δ
in danim številom vozlišč n.

Za vsak graf preverimo:
  1. ali zadošča 2Δ - 2 barv (graf je pod mejo);
  2. če ne, ali zadošča 2Δ - 1 barv (graf mejo doseže);
  3. če tudi to ne, je graf protiprimer domnevi; potrdimo ga še s CLP.

Uporaba (v mapi repozitorija, z aktiviranim okoljem):
  python search_small.py 4 9           # Δ = 4, n = 9
  python search_small.py 4 10 3/8      # le 3. od 8 delov (za delitev med računalnike)

Rezultati se zapišejo v mapo results/small/:
  D4_n9_povzetek.csv        povzetek (število grafov po kategorijah, čas)
  D4_n9_meja.g6             grafi, ki mejo 2Δ - 1 dosežejo (zapis graph6)
  D4_n9_protiprimeri.g6     morebitni protiprimeri (le če obstajajo)
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

import networkx as nx

from checker import is_rn_coloring
from rn_sat import rn_sat

OUT_DIR = os.path.join("results", "small")
PROGRESS_SECONDS = 30   # kako pogosto izpišemo napredek (v sekundah)


def find_geng():
    """Poišče program geng (ime je odvisno od namestitve)."""
    for name in ("geng", "nauty-geng"):
        path = shutil.which(name)
        if path:
            return path
    sys.exit("Programa geng ni mogoče najti. Ali je okolje aktivirano?")


def geng_command(D, n, part, count_only=False):
    """Ukaz za geng: povezani grafi na n vozliščih z Δ ≤ D (po želji le en del)."""
    cmd = [find_geng(), "-c", "-q", f"-D{D}", str(n)]
    if count_only:
        cmd.insert(1, "-u")
    if part:
        cmd.append(part)
    return cmd


def count_graphs(D, n, part):
    """Hitro prešteje grafe, ki jih bo geng generiral (za oceno preostalega časa)."""
    cmd = geng_command(D, n, part, count_only=True)
    cmd.remove("-q")
    out = subprocess.run(cmd, capture_output=True, text=True).stderr
    for word_before, word in zip(out.split(), out.split()[1:]):
        if word == "graphs":
            return int(word_before)
    return None


def fmt_time(seconds):
    """Čas v obliki h:mm:ss."""
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def progress_line(generated, total, checked, elapsed):
    """Vrstica z napredkom in oceno preostalega časa."""
    if not total:
        return f"   preverjenih {checked}, čas {fmt_time(elapsed)}"
    share = generated / total
    remaining = elapsed * (1 - share) / share
    return (f"   {100 * share:.1f} % ({generated} / {total}), preverjenih {checked}, "
            f"čas {fmt_time(elapsed)}, še približno {fmt_time(remaining)}")


def graphs_from_geng(D, n, part):
    """Vrača grafe (kot niz graph6) vseh povezanih grafov na n vozliščih z Δ ≤ D."""
    cmd = geng_command(D, n, part)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            yield line.strip()


def confirm_with_ilp(edges, k):
    """Neodvisno potrdi, da barvanje s k barvami ne obstaja. Potrebuje okolje Sage."""
    try:
        from rn_ilp import rn_ilp
    except ImportError:
        return "ni potrjeno (Sage ni na voljo)"
    return "potrjeno s CLP" if rn_ilp(edges, k) is None else "NEUJEMANJE S CLP"


def colour_and_check(edges, k):
    """Poišče barvanje s k barvami s SAT; najdeno barvanje preveri checker."""
    coloring = rn_sat(edges, k)
    if coloring is not None:
        ok, reason = is_rn_coloring(edges, coloring)
        if not ok:
            raise RuntimeError(f"SAT je vrnil neveljavno barvanje: {reason}")
    return coloring


def main():
    parser = argparse.ArgumentParser(description="Sistematično iskanje za dano Δ in n.")
    parser.add_argument("D", type=int, help="največja stopnja Δ")
    parser.add_argument("n", type=int, help="število vozlišč")
    parser.add_argument("part", nargs="?", default="", help="del, npr. 3/8 (neobvezno)")
    args = parser.parse_args()
    D, n, part = args.D, args.n, args.part

    os.makedirs(OUT_DIR, exist_ok=True)
    tag = f"D{D}_n{n}" + (f"_del{part.replace('/', 'od')}" if part else "")
    bound_file = os.path.join(OUT_DIR, f"{tag}_meja.g6")
    counter_file = os.path.join(OUT_DIR, f"{tag}_protiprimeri.g6")
    summary_file = os.path.join(OUT_DIR, f"{tag}_povzetek.csv")

    total = count_graphs(D, n, part)
    print(f"----- START ----- Δ = {D}, n = {n}, del: {part or 'vse'}, "
          f"grafov za pregled: {total}", flush=True)
    start = last_report = time.time()
    generated = checked = below = at_bound = counterexamples = 0

    with open(bound_file, "w") as fb:
        for g6 in graphs_from_geng(D, n, part):
            generated += 1
            G = nx.from_graph6_bytes(g6.encode())
            degrees = [d for _, d in G.degree()]

            # Le grafi z največjo stopnjo natanko D, ki niso regularni.
            if max(degrees) != D or min(degrees) == D:
                continue
            checked += 1
            edges = list(G.edges())

            if colour_and_check(edges, 2 * D - 2) is not None:
                below += 1
            elif colour_and_check(edges, 2 * D - 1) is not None:
                at_bound += 1
                fb.write(g6 + "\n")
            else:
                counterexamples += 1
                status = confirm_with_ilp(edges, 2 * D - 1)
                with open(counter_file, "a") as fc:   # datoteko ustvarimo le ob protiprimeru
                    fc.write(f"{g6}  # {status}\n")
                print(f"!!! PROTIPRIMER: {g6} ({status})", flush=True)

            now = time.time()
            if now - last_report >= PROGRESS_SECONDS:
                last_report = now
                print(progress_line(generated, total, checked, now - start), flush=True)

    elapsed = time.time() - start
    with open(summary_file, "w") as fs:
        fs.write("Δ,n,del,generiranih,preverjenih,pod_mejo,na_meji,protiprimerov,čas_s,datum\n")
        fs.write(f"{D},{n},{part or 'vse'},{generated},{checked},{below},{at_bound},"
                 f"{counterexamples},{elapsed:.1f},{datetime.now():%Y-%m-%d %H:%M}\n")

    print(f"Preverjenih {checked} grafov (od {generated} generiranih): "
          f"pod mejo {below}, na meji {at_bound}, protiprimerov {counterexamples}. "
          f"Čas: {elapsed:.1f} s", flush=True)
    print("----- END -----", flush=True)


if __name__ == "__main__":
    main()
