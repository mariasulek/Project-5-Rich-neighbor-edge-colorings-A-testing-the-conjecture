"""
Barvanje povezav z bogatim sosedom s celoštevilskim linearnim programom (CLP).

  rn_ilp(edges, k): ali obstaja barvanje s k barvami (vrne barvanje ali None)

Uporablja okolje Sage (MixedIntegerLinearProgram, privzeti reševalnik GLPK).
Graf in barvanje zapišemo enako kot v checker.py.
"""

from sage.all import MixedIntegerLinearProgram
from sage.numerical.mip import MIPSolverException

from checker import adjacent_edges


def rn_ilp(edges, k):
    """
    Ali ima graf barvanje z bogatim sosedom s k barvami? Reši s CLP.

    Vrne barvanje {povezava: barva} z barvami 0, ..., k-1 ali None,
    če takega barvanja ni.
    """
    nb = adjacent_edges(edges)
    E = list(nb)
    idx = {e: i for i, e in enumerate(E)}

    # Povezave pri posameznem vozlišču (kot indeksi).
    at_vertex = {}
    for e in E:
        for v in e:
            at_vertex.setdefault(v, []).append(idx[e])

    # Lomljenje simetrije (kot pri SAT): povezave pri vozlišču največje stopnje
    # dobijo barve 0, 1, 2, ... Če jih je več kot k, barvanje ne obstaja.
    star = max(at_vertex.values(), key=len)
    if len(star) > k:
        return None

    p = MixedIntegerLinearProgram(maximization=False)
    #   x[i, c] = 1: povezava i ima barvo c
    #   r[i] = 1:    povezava i je bogata
    x = p.new_variable(binary=True)
    r = p.new_variable(binary=True)

    # Vsaka povezava ima natanko eno barvo.
    for i in range(len(E)):
        p.add_constraint(sum(x[i, c] for c in range(k)) == 1)

    # Pravilnost: pri vsakem vozlišču je vsaka barva uporabljena največ enkrat.
    for es in at_vertex.values():
        for c in range(k):
            p.add_constraint(sum(x[i, c] for i in es) <= 1)

    for e in E:
        i = idx[e]
        N = [idx[f] for f in nb[e]]
        if not N:
            continue
        # Če je r[i] = 1, se vsaka barva med sosednjimi povezavami pojavi največ enkrat.
        # Če je r[i] = 0, je desna stran dovolj velika, da omejitev ne velja.
        for c in range(k):
            p.add_constraint(sum(x[j, c] for j in N) <= 1 + len(N) * (1 - r[i]))
        # Vsaka neizolirana povezava ima bogato sosednjo povezavo.
        p.add_constraint(sum(r[j] for j in N) >= 1)

    for c, i in enumerate(star):
        p.add_constraint(x[i, c] == 1)

    p.set_objective(None)  # iščemo le dopustno rešitev
    try:
        p.solve()
    except MIPSolverException:
        return None

    X = p.get_values(x)
    return {tuple(E[i]): c for i in range(len(E)) for c in range(k) if X[i, c] > 0.5}
