"""
Barvanja povezav z bogatim sosedom: checker in pomožne funkcije.

Definicije:
  - Barvanje povezav je pravilno, če imata povezavi s skupnim krajiščem
    različni barvi.
  - Povezava e je bogata, če so vse njej sosednje povezave paroma različnih barv.
  - Pravilno barvanje je barvanje z bogatim sosedom, če ima vsaka neizolirana
    povezava vsaj eno bogato sosednjo povezavo.

Dogovori:
  - Graf podamo kot seznam povezav, npr. [(0, 1), (1, 2), (2, 0)].
    Iz grafa G v okolju Sage ga dobimo z G.edges(labels=False),
    v knjižnici networkx pa z list(G.edges()). Datoteka tako deluje
    tudi brez okolja Sage, v navadnem Pythonu.
  - Barvanje je slovar {povezava: barva}. Povezavo lahko zapišemo
    kot (u, v) ali (v, u).
"""


def edge_key(u, v):
    """Povezavo zapiše neodvisno od smeri: (u, v) in (v, u) sta ista povezava."""
    return frozenset((u, v))


def adjacent_edges(edges):
    """Za vsako povezavo vrne seznam njej sosednjih povezav (s skupnim krajiščem)."""
    keys = [edge_key(u, v) for u, v in edges]

    # Povezave pri posameznem vozlišču.
    at_vertex = {}
    for e in keys:
        for x in e:
            at_vertex.setdefault(x, []).append(e)

    # Sosednje povezave e: povezave pri obeh krajiščih e, razen e same.
    neighbours = {}
    for e in keys:
        nb = []
        for x in e:
            for f in at_vertex[x]:
                if f != e and f not in nb:
                    nb.append(f)
        neighbours[e] = nb
    return neighbours


def is_rn_coloring(edges, coloring):
    """
    Preverjamo: ali je `coloring` barvanje z bogatim sosedom?

    Definicijo preveri neposredno. Vrne (True, "ok") ali (False, razlog).
    """
    col = {edge_key(*e): c for e, c in coloring.items()}
    nb = adjacent_edges(edges)

    # 1. Vsaka povezava ima barvo.
    for e in nb:
        if e not in col:
            return False, f"povezava {tuple(e)} nima barve"

    # 2. Pravilnost: sosednji povezavi nimata iste barve.
    for e in nb:
        for f in nb[e]:
            if col[e] == col[f]:
                return False, f"sosednji povezavi {tuple(e)} in {tuple(f)} imata isto barvo {col[e]}"

    # 3. Bogate povezave: vse sosednje povezave so paroma različnih barv.
    rich = set()
    for e in nb:
        colours_around = [col[f] for f in nb[e]]
        if len(set(colours_around)) == len(colours_around):
            rich.add(e)

    # 4. Vsaka neizolirana povezava ima vsaj eno bogato sosednjo povezavo.
    for e in nb:
        if nb[e] and not any(f in rich for f in nb[e]):
            return False, f"povezava {tuple(e)} nima bogate sosednje povezave"

    return True, "ok"


def max_degree(edges):
    """Največja stopnja grafa, podanega s seznamom povezav."""
    deg = {}
    for u, v in edges:
        deg[u] = deg.get(u, 0) + 1
        deg[v] = deg.get(v, 0) + 1
    return max(deg.values(), default=0)
