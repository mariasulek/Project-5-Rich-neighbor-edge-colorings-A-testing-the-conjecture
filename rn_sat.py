"""
Barvanje povezav z bogatim sosedom s SAT-reševalnikom.

  rn_sat(edges, k): ali obstaja barvanje s k barvami (vrne barvanje ali None)
  chi_rn(edges):    najmanjše število barv, χ'_rn

Graf in barvanje zapišemo enako kot v checker.py.
"""

from itertools import combinations

from pysat.solvers import Cadical153

from checker import adjacent_edges, is_rn_coloring, max_degree


def rn_sat(edges, k):
    """
    Ali ima graf barvanje z bogatim sosedom s k barvami? Reši s SAT-reševalnikom.

    Vrne barvanje {povezava: barva} z barvami 0, ..., k-1 ali None,
    če takega barvanja ni.
    """
    nb = adjacent_edges(edges)
    E = list(nb)

    # Spremenljivke SAT so števila 1, 2, 3, ...; negacija je negativno število.
    #   x[e, c]: povezava e ima barvo c
    #   r[e]:    povezava e je bogata
    x = {(e, c): i * k + c + 1 for i, e in enumerate(E) for c in range(k)}
    r = {e: len(E) * k + i + 1 for i, e in enumerate(E)}

    clauses = []

    # Vsaka povezava ima natanko eno barvo.
    for e in E:
        clauses.append([x[e, c] for c in range(k)])
        for c, d in combinations(range(k), 2):
            clauses.append([-x[e, c], -x[e, d]])

    # Pravilnost: sosednji povezavi nimata iste barve.
    for e in E:
        for f in nb[e]:
            for c in range(k):
                clauses.append([-x[e, c], -x[f, c]])

    # Če je e bogata, sta vsaki dve njeni sosednji povezavi različnih barv.
    for e in E:
        for f, g in combinations(nb[e], 2):
            for c in range(k):
                clauses.append([-r[e], -x[f, c], -x[g, c]])

    # Bogata povezava in njene sosede so paroma različnih barv, zato povezava
    # z več kot k - 1 sosedami ne more biti bogata. (Pogoj sledi že iz ostalih,
    # zapisan neposredno pa reševalniku prihrani dolgo dokazovanje.)
    for e in E:
        if len(nb[e]) + 1 > k:
            clauses.append([-r[e]])

    # Vsaka neizolirana povezava ima bogato sosednjo povezavo.
    for e in E:
        if nb[e]:
            clauses.append([r[f] for f in nb[e]])

    # Lomljenje simetrije: povezave pri vozlišču največje stopnje
    # morajo biti različnih barv, zato jim barve 0, 1, 2, ... določimo vnaprej.
    at_vertex = {}
    for e in E:
        for v in e:
            at_vertex.setdefault(v, []).append(e)
    star = max(at_vertex.values(), key=len)
    if len(star) > k:
        return None
    for c, e in enumerate(star):
        clauses.append([x[e, c]])

    with Cadical153(bootstrap_with=clauses) as solver:
        if not solver.solve():
            return None
        true_vars = set(v for v in solver.get_model() if v > 0)

    return {tuple(e): c for (e, c), v in x.items() if v in true_vars}


def chi_rn(edges, method=rn_sat):
    """
    Najmanjše število barv barvanja z bogatim sosedom, χ'_rn.

    Preizkuša k = Δ, Δ+1, ... in vrne (k, barvanje). Vsako najdeno barvanje
    dodatno preveri neodvisni checker.
    """
    k = max_degree(edges)
    while True:
        coloring = method(edges, k)
        if coloring is not None:
            ok, reason = is_rn_coloring(edges, coloring)
            if not ok:
                raise RuntimeError(f"Reševalnik je vrnil neveljavno barvanje: {reason}")
            return k, coloring
        k += 1
