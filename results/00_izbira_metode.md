# Izbira metode za iskanje

*Kontrolna točka po fazi gradnje in preverjanja (2. 12. 2026).*

## Kaj imamo

- `checker.py`: neodvisni checker, ki barvanje preveri neposredno po definiciji.
- `rn_sat.py`: SAT-formulacija (reševalnik CaDiCaL prek `python-sat`) in funkcija `chi_rn`.
- `rn_ilp.py`: CLP-formulacija istega vprašanja (Sage, reševalnik GLPK).

## Kaj smo preverili

- **Naivni pregled vseh barvanj proti SAT:** vsi povezani grafi do 6 vozlišč z največ 7 povezavami, brez neujemanj (`test_crosscheck.ipynb`).
- **CLP proti SAT:** 837 povezanih grafov (vsi do 6 vozlišč ter vsi na 7 vozliščih z Δ ≤ 5), brez neujemanj (`test_crosscheck.ipynb`).
- **Izjemni grafi:** med vsemi povezanimi grafi do 7 vozlišč so edine kršitve meje 2Δ − 1 natanko izjemni grafi C4, C7, K4, K2,2,2 in K6; vsako potrdita obe metodi (`test_exceptions.ipynb`).

## Hitrost

Podatki iz `primerjava_clp_sat.csv`:

| grafi | število grafov | čas CLP [s] | čas SAT [s] |
|---|---:|---:|---:|
| vsi, n ≤ 6 | 142 | 5,34 | 0,31 |
| n = 7, Δ = 3 | 62 | 0,13 | 0,02 |
| n = 7, Δ = 4 | 289 | 1,85 | 0,27 |
| n = 7, Δ = 5 | 344 | 13,63 | 0,84 |

SAT je 7- do 17-krat hitrejši, razlika pa raste z Δ. Pri grafih na 7 vozliščih z Δ = 6 CLP v več kot pol ure ni končal.

## Odločitev

- **Iskanje izvajamo s SAT.**
- **Vsak pozitiven odgovor** (barvanje obstaja) preveri checker.
- **Vsak morebiten protiprimer** (barvanje z 2Δ − 1 barvami ne obstaja) neodvisno potrdimo s CLP. Ker so takšni primeri redki, počasnost CLP ne moti.

## Kako naprej

Pri iskanju za vsak graf ne računamo celotnega χ'_rn, temveč odgovorimo le na dve vprašanji:

1. Ali obstaja barvanje z 2Δ − 2 barvami? (Če ne, graf mejo 2Δ − 1 doseže.)
2. Če ne, ali obstaja barvanje z 2Δ − 1 barvami? (Če ne, je graf protiprimer domnevi.)

To je hitreje in daje natanko podatke, ki jih potrebujemo.
