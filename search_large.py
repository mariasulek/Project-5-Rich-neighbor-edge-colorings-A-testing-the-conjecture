"""
Hevristično iskanje na večjih grafih (Δ ≥ 4), kjer pregled vseh grafov ni mogoč.

Za vsak preizkušen graf:
  1. s simuliranim ohlajanjem iščemo barvanje z bogatim sosedom z 2Δ - 1 barvami;
  2. če ohlajanje ne uspe, odloči SAT;
  3. če tudi SAT barvanja ne najde, je graf protiprimer domnevi; potrdimo ga s CLP.

Grafe izbiramo na tri načine (smeri iskanja):
  nakljucni     naključno vpeto drevo s stopnjami največ Δ in naključne dodatne povezave
  skoraj_reg    naključni Δ-regularni graf, ki mu odstranimo eno do tri naključne povezave
  plezanje      graf spreminjamo z majhnimi koraki in spremembo obdržimo,
                če graf postane za ohlajanje vsaj enako težak

Uporaba (v mapi repozitorija, z aktiviranim okoljem):
  python search_large.py skoraj_reg 5 30 60       # smer, Δ, n, trajanje v minutah
  python search_large.py plezanje 4 20 120 --seed 7

Rezultati (mapa results/large/):
  <smer>_D<Δ>_n<n>_s<seme>.csv            vsi preizkušeni grafi, en graf v vrstici
  <smer>_D<Δ>_n<n>_s<seme>_povzetek.csv   povzetek, zapiše se ob koncu procesa
  state/                                  stanje procesov (za nadzorno ploščo)

Povzetke vseh smeri lahko kadarkoli zapišemo znova:
  python search_large.py povzetki
"""

import argparse
import csv
import json
import math
import os
import random
import signal
import sys
import time
from datetime import datetime

import networkx as nx

from checker import adjacent_edges, is_rn_coloring
from rn_sat import rn_sat

OUT_DIR = os.path.join("results", "large")
STATE_DIR = os.path.join(OUT_DIR, "state")
SAVE_SECONDS = 10
ANNEAL_STEPS = 20000      # najmanj korakov ohlajanja pri preizkusu enega grafa
STEPS_PER_EDGE = 300      # pri večjih grafih: koraki = 300 × število povezav
CLIMB_RUNS = 4            # kratki zagoni ohlajanja za oceno težavnosti pri plezanju
CLIMB_STEPS = 3000
CLIMB_STUCK = 50          # po toliko zavrnjenih spremembah začnemo plezati znova

stop_requested = False


def request_stop(signum, frame):
    """Ob signalu za ustavitev proces zapiše stanje in povzetek ter se konča."""
    global stop_requested
    stop_requested = True


# ---------------------------------------------------------------------------
# Simulirano ohlajanje za barvanje povezav
# ---------------------------------------------------------------------------

class Annealer:
    """Barvanje povezav s k barvami in sprotno računanje cene:

        cena = (pari sosednjih povezav iste barve) + (povezave brez bogate sosede)

    Cena 0 pomeni veljavno barvanje z bogatim sosedom. Ob spremembi barve ene
    povezave ceno posodobimo lokalno, brez ponovnega računanja vsega.
    """

    def __init__(self, edges, k, rng):
        nb = adjacent_edges(edges)
        self.keys = list(nb)
        index = {e: i for i, e in enumerate(self.keys)}
        self.N = [[index[f] for f in nb[e]] for e in self.keys]
        self.k, self.rng = k, rng
        m = len(self.keys)
        self.col = [rng.randrange(k) for _ in range(m)]
        # cnt[g][c]: koliko sosed povezave g ima barvo c; excess[g] > 0 pomeni, da g ni bogata
        self.cnt = [[0] * k for _ in range(m)]
        self.excess = [0] * m
        for g in range(m):
            for f in self.N[g]:
                c = self.col[f]
                if self.cnt[g][c] >= 1:
                    self.excess[g] += 1
                self.cnt[g][c] += 1
        self.rich_nb = [sum(self.excess[f] == 0 for f in self.N[h]) for h in range(m)]
        self.conflicts = sum(self.cnt[i][self.col[i]] for i in range(m)) // 2
        self.poor = sum(1 for h in range(m) if self.N[h] and self.rich_nb[h] == 0)

    def cost(self):
        return self.conflicts + self.poor

    def recolour(self, i, new):
        """Povezavi i spremeni barvo in posodobi ceno."""
        old = self.col[i]
        if old == new:
            return
        self.conflicts += self.cnt[i][new] - self.cnt[i][old]
        self.col[i] = new
        for g in self.N[i]:                       # i je soseda povezave g
            was_rich = self.excess[g] == 0
            if self.cnt[g][old] >= 2:
                self.excess[g] -= 1
            self.cnt[g][old] -= 1
            if self.cnt[g][new] >= 1:
                self.excess[g] += 1
            self.cnt[g][new] += 1
            is_rich = self.excess[g] == 0
            if was_rich != is_rich:               # g je postala ali prenehala biti bogata
                delta = 1 if is_rich else -1
                for h in self.N[g]:
                    before = self.rich_nb[h]
                    self.rich_nb[h] += delta
                    if before == 0 and delta == 1:
                        self.poor -= 1
                    elif self.rich_nb[h] == 0:
                        self.poor += 1

    def run(self, steps, t0=1.0, t1=0.05):
        """Ohlajanje; vrne najmanjšo doseženo ceno (0 = barvanje najdeno).
        Število porabljenih korakov shrani v self.steps_used."""
        m = len(self.keys)
        self.steps_used = 0
        if m == 0:
            return 0
        best = self.cost()
        alpha = (t1 / t0) ** (1 / max(steps, 1))
        temp = t0
        for _ in range(steps):
            if best == 0:
                break
            self.steps_used += 1
            i = self.rng.randrange(m)
            old, new = self.col[i], self.rng.randrange(self.k)
            before = self.cost()
            self.recolour(i, new)
            delta = self.cost() - before
            if delta > 0 and self.rng.random() >= math.exp(-delta / temp):
                self.recolour(i, old)             # sprememba zavrnjena
            best = min(best, self.cost())
            temp *= alpha
        return best

    def coloring(self):
        return {tuple(e): c for e, c in zip(self.keys, self.col)}


# ---------------------------------------------------------------------------
# Generiranje grafov
# ---------------------------------------------------------------------------

def in_class(G, D):
    """Povezan, neregularen graf z največjo stopnjo natanko D."""
    degrees = [d for _, d in G.degree()]
    return (G.number_of_nodes() > 1 and nx.is_connected(G)
            and max(degrees) == D and min(degrees) < D)


def random_graph(D, n, rng):
    """Naključno vpeto drevo s stopnjami ≤ D, nato naključne dodatne povezave."""
    while True:
        G = nx.empty_graph(n)
        order = list(range(n))
        rng.shuffle(order)
        for v in order[1:]:
            candidates = [u for u in G if G.degree(u) < D and (G.degree(u) > 0 or u == order[0])]
            G.add_edge(v, rng.choice(candidates))
        target = rng.randint(n, n * D // 2)
        for _ in range(20 * n):
            if G.number_of_edges() >= target:
                break
            u, v = rng.sample(range(n), 2)
            if not G.has_edge(u, v) and G.degree(u) < D and G.degree(v) < D:
                G.add_edge(u, v)
        if in_class(G, D):
            return G


def almost_regular_graph(D, n, rng):
    """Naključni D-regularni graf, ki mu odstranimo 1 do 3 povezave."""
    while True:
        G = nx.random_regular_graph(D, n, seed=rng.randrange(10 ** 9))
        for _ in range(rng.randint(1, 3)):
            G.remove_edge(*rng.choice(list(G.edges())))
        if in_class(G, D):
            return G


def neighbour_graph(G, D, rng):
    """Majhna sprememba grafa: dodamo, odstranimo ali premaknemo povezavo."""
    for _ in range(100):
        H = G.copy()
        move = rng.choice(("dodaj", "odstrani", "premakni"))
        if move in ("odstrani", "premakni"):
            u, v = rng.choice(list(H.edges()))
            H.remove_edge(u, v)
            if move == "premakni":
                w = rng.choice([x for x in H if x != u and not H.has_edge(u, x)] or [v])
                H.add_edge(u, w)
        else:
            u, v = rng.sample(list(H.nodes()), 2)
            if H.has_edge(u, v):
                continue
            H.add_edge(u, v)
        if in_class(H, D):
            return H
    return G


def hardness(G, D, rng):
    """Težavnost za ohlajanje, povprečje več kratkih zagonov ohlajanja:
    delež porabljenih korakov (0 do 1) plus najmanjša dosežena cena.
    Vrednost pod 1 pomeni, da je ohlajanje barvanje našlo; več pomeni težje."""
    edges = list(G.edges())
    total = 0.0
    for _ in range(CLIMB_RUNS):
        a = Annealer(edges, 2 * D - 1, rng)
        best = a.run(CLIMB_STEPS)
        total += a.steps_used / CLIMB_STEPS + best
    return total / CLIMB_RUNS


# ---------------------------------------------------------------------------
# Preizkus enega grafa
# ---------------------------------------------------------------------------

def test_graph(G, D, rng):
    """Vrne (izid, čas). Izid: 'hevristika' (uspelo je ohlajanje), 'sat' (ohlajanje ni uspelo, SAT je)
    ali 'protiprimer'."""
    edges = list(G.edges())
    k = 2 * D - 1
    t = time.time()
    a = Annealer(edges, k, rng)
    if a.run(max(ANNEAL_STEPS, STEPS_PER_EDGE * len(edges))) == 0:
        ok, reason = is_rn_coloring(edges, a.coloring())
        if not ok:
            raise RuntimeError(f"Ohlajanje je vrnilo neveljavno barvanje: {reason}")
        return "hevristika", time.time() - t
    coloring = rn_sat(edges, k)
    if coloring is not None:
        ok, reason = is_rn_coloring(edges, coloring)
        if not ok:
            raise RuntimeError(f"SAT je vrnil neveljavno barvanje: {reason}")
        return "sat", time.time() - t
    return "protiprimer", time.time() - t


def confirm_with_ilp(edges, k):
    """Neodvisno potrdi, da barvanje s k barvami ne obstaja. Potrebuje okolje Sage."""
    try:
        from rn_ilp import rn_ilp
    except ImportError:
        return "ni potrjeno (Sage ni na voljo)"
    return "potrjeno s CLP" if rn_ilp(edges, k) is None else "NEUJEMANJE S CLP"


# ---------------------------------------------------------------------------
# Glavni program
# ---------------------------------------------------------------------------

def fmt_time(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def save_state(state, path):
    state["updated"] = time.time()
    state["pid"] = os.getpid()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def write_summary(csv_path):
    """Iz datoteke z rezultati ene smeri zapiše njen povzetek (<ime>_povzetek.csv)."""
    tag = os.path.basename(csv_path)[:-len(".csv")]
    mode, D, n, seed = tag.rsplit("_", 3)
    tested, heuristic, sat, counter, longest_sat, total = 0, 0, 0, 0, 0.0, 0.0
    distinct = set()
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            seconds = float(row["čas_s"])
            tested += 1
            distinct.add(row["graph6"])
            total += seconds
            if row["izid"] == "hevristika":
                heuristic += 1
            elif row["izid"] == "sat":
                sat += 1
                longest_sat = max(longest_sat, seconds)
            else:
                counter += 1
    summary_path = os.path.join(os.path.dirname(csv_path), f"{tag}_povzetek.csv")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("smer,Δ,n,seme,preizkušenih,različnih,hevristika,sat,protiprimerov,"
                "najdaljši_sat_s,čas_preizkusov_s,datum\n")
        f.write(f"{mode},{D[1:]},{n[1:]},{seed[1:]},{tested},{len(distinct)},{heuristic},{sat},"
                f"{counter},{longest_sat:.3f},{total:.0f},{datetime.now():%Y-%m-%d}\n")
    return summary_path


def write_all_summaries():
    for path in sorted(os.listdir(OUT_DIR)):
        if path.endswith(".csv") and not path.endswith("_povzetek.csv"):
            print(write_summary(os.path.join(OUT_DIR, path)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")       # šumniki in Δ tudi v logih na Windows
    if sys.argv[1:] == ["povzetki"]:
        write_all_summaries()
        return
    parser = argparse.ArgumentParser(description="Hevristično iskanje na večjih grafih.")
    parser.add_argument("mode", choices=["nakljucni", "skoraj_reg", "plezanje"], help="smer iskanja")
    parser.add_argument("D", type=int, help="največja stopnja Δ")
    parser.add_argument("n", type=int, help="število vozlišč")
    parser.add_argument("minutes", type=float, help="trajanje v minutah")
    parser.add_argument("--seed", type=int, default=1, help="seme naključnega generatorja")
    args = parser.parse_args()
    D, n, mode = args.D, args.n, args.mode
    rng = random.Random(args.seed)

    os.makedirs(STATE_DIR, exist_ok=True)
    tag = f"{mode}_D{D}_n{n}_s{args.seed}"
    out_file = os.path.join(OUT_DIR, f"{tag}.csv")
    state_file = os.path.join(STATE_DIR, f"{tag}.json")
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    state = {"tag": tag, "kind": "large", "mode": mode, "D": D, "n": n, "part": f"seme {args.seed}",
             "status": "teče", "budget": args.minutes * 60, "elapsed": 0.0, "remaining": args.minutes * 60,
             "tested": 0, "heuristic": 0, "sat": 0, "counter": 0, "hardest": 0.0}
    new_file = not os.path.exists(out_file)
    print(f"----- ZAČETEK ----- {mode}, Δ = {D}, n = {n}, {args.minutes:g} min, seme {args.seed}", flush=True)

    start = last_save = time.time()
    current = None                                   # trenutni graf pri plezanju
    current_hardness = -1.0
    stuck = 0                                        # zaporedne zavrnjene spremembe
    seen = set()                                     # pri plezanju vsak graf preizkusimo le enkrat
    with open(out_file, "a", encoding="utf-8") as out:
        if new_file:
            out.write("graph6,n,m,smer,izid,čas_s,težavnost,datum\n")
        while time.time() - start < args.minutes * 60 and not stop_requested:
            if mode == "nakljucni":
                G, h = random_graph(D, n, rng), ""
            elif mode == "skoraj_reg":
                G, h = almost_regular_graph(D, n, rng), ""
            else:
                if current is None or stuck >= CLIMB_STUCK or rng.random() < 0.02:
                    current = almost_regular_graph(D, n, rng)   # začnemo znova
                    current_hardness = hardness(current, D, rng)
                    stuck = 0
                candidate = neighbour_graph(current, D, rng)
                cand_hardness = hardness(candidate, D, rng)
                if cand_hardness >= current_hardness:
                    current, current_hardness, stuck = candidate, cand_hardness, 0
                else:
                    stuck += 1
                G, h = current, f"{current_hardness:.2f}"
                state["hardest"] = max(state["hardest"], current_hardness)

            g6 = nx.to_graph6_bytes(G, header=False).decode().strip()
            if mode == "plezanje":
                if g6 in seen:
                    continue
                seen.add(g6)
            result, seconds = test_graph(G, D, rng)
            state["tested"] += 1
            if result == "hevristika":
                state["heuristic"] += 1
            elif result == "sat":
                state["sat"] += 1
            else:
                state["counter"] += 1
                status = confirm_with_ilp(list(G.edges()), 2 * D - 1)
                print(f"!!! PROTIPRIMER: {g6} ({status})", flush=True)
                result = f"protiprimer ({status})"
            out.write(f"{g6},{n},{G.number_of_edges()},{mode},{result},{seconds:.3f},{h},"
                      f"{datetime.now():%Y-%m-%d %H:%M}\n")

            if time.time() - last_save >= SAVE_SECONDS:
                last_save = time.time()
                out.flush()
                state["elapsed"] = time.time() - start
                state["remaining"] = max(args.minutes * 60 - state["elapsed"], 0)
                save_state(state, state_file)
                print(f"   preizkušenih {state['tested']}, ohlajanje {state['heuristic']}, "
                      f"SAT {state['sat']}, protiprimerov {state['counter']}, "
                      f"čas {fmt_time(state['elapsed'])}", flush=True)

    state["elapsed"] = time.time() - start
    state["remaining"] = 0.0
    state["status"] = "ustavljeno" if stop_requested else "končano"
    save_state(state, state_file)
    write_summary(out_file)
    print(f"Preizkušenih {state['tested']} grafov: ohlajanje uspelo {state['heuristic']}, "
          f"le SAT {state['sat']}, protiprimerov {state['counter']}.", flush=True)
    print("----- KONEC -----", flush=True)


if __name__ == "__main__":
    main()
