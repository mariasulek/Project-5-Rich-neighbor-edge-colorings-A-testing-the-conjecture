# Barvanja povezav z bogatim sosedom

**Projekt 5, skupina A: preizkušanje domneve**
Finančni praktikum, FMF, 2026/27 · Tina Zupan, Maria Šulek, Makar Mitrović

## Domneva

Pravilno barvanje povezav grafa je *barvanje z bogatim sosedom*, če ima vsaka povezava vsaj eno sosednjo povezavo, ki je *bogata*: vse povezave, ki se je dotikajo, so paroma različnih barv. Najmanjše število barv za tako barvanje označimo s χ'_rn(G).

Bogata povezava in njene sosede so vedno paroma različnih barv. V Δ-regularnem grafu ima vsaka povezava 2Δ − 2 sosed, zato tak graf potrebuje vsaj 2Δ − 1 barv. Domneva pravi, da razen v petih izjemah več barv ni treba:

> Za vsak povezan graf G z največjo stopnjo Δ ≥ 2 velja χ'_rn(G) ≤ 2Δ − 1, razen za C4, C7, K4, K2,2,2 in K6.

Naša skupina domnevo preizkuša na **neregularnih** grafih in beleži, kateri grafi mejo 2Δ − 1 dosežejo.

## Pristop

Iščemo na dva načina:

- **Izčrpno iskanje.** Za dani Δ in n z orodjem `geng` iz paketa nauty ustvarimo vse povezane grafe na n vozliščih z največjo stopnjo Δ in pregledamo neregularne. Za vsak graf preverimo, ali zadošča 2Δ − 2 barv in, če ne, ali zadošča 2Δ − 1 barv.
- **Hevristično iskanje.** Pri večjih grafih pregled vseh ni mogoč, zato grafe izbiramo naključno ali ciljno: skoraj regularne grafe in grafe, ki jih s plezanjem spreminjamo proti težjim. Barvanje najprej iščemo s simuliranim ohlajanjem, ob neuspehu pa odloči SAT.

Odgovore dajejo tri med seboj neodvisna orodja:

- **checker** preveri dano barvanje neposredno po definiciji;
- **SAT** (CaDiCaL prek `python-sat`) je glavna metoda, saj je hiter;
- **CLP** (celoštevilski linearni program v Sage, reševalnik GLPK) služi kot druga, neodvisna metoda.

Vsako najdeno barvanje potrdi checker. Vsak graf, za katerega SAT barvanja ne najde, mora potrditi še CLP. Obe metodi smo pred iskanjem preizkusili: med sabo in z naivnim pregledom se ujemata, med vsemi povezanimi grafi do 7 vozlišč pa najdeta natanko pet znanih izjem. Podrobnosti so v [`results/00_izbira_metode.md`](results/00_izbira_metode.md).

## Rezultati

Celotno poročilo je v [`docs/porocilo/porocilo.pdf`](docs/porocilo/porocilo.pdf).

Izčrpno iskanje je zajelo 201,5 milijona neregularnih grafov. Protiprimera ni.

| Δ | n | pregledanih grafov | delež grafov, ki mejo dosežejo (pri največjem n) |
|---|---|---:|---|
| 3 | 4–18 | 94.983.730 | 86,3 % (raste z n) |
| 4 | 5–13 | 76.066.071 | 17,9 % (raste z n) |
| 5 | 6–11 | 21.899.709 | 1,2 % |
| 6 | 7–10 | 3.948.980 | manj kot 0,1 % |
| 7 | 8–10 | 4.604.783 | manj kot 0,01 % |

Meja 2Δ − 1 je torej dosežena, vendar se pogostost močno spreminja z Δ: pri Δ = 3 jo doseže večina grafov, pri Δ ≥ 6 skoraj noben. Povzetki po posameznih primerih so v `results/small/`.

Hevristično iskanje je preizkusilo približno 8,1 milijona različnih grafov do 100 vozlišč (Δ od 4 do 7). Tudi tu protiprimera ni. Opazili smo, da so skoraj regularni grafi težki za simulirano ohlajanje, za SAT pa ne: SAT vsakega od njih pobarva v manj kot desetih sekundah. Povzetki po smereh iskanja so v `results/large/`.

## Struktura

```
checker.py             checker in pomožne funkcije
rn_sat.py              SAT: rn_sat(edges, k) in chi_rn(edges)
rn_ilp.py              CLP: rn_ilp(edges, k) (potrebuje Sage)
test_crosscheck.ipynb  navzkrižno preverjanje metod
test_exceptions.ipynb  preverjanje znanih izjem
search_small.py        izčrpno iskanje za dani Δ in n
search_large.py        hevristično iskanje na večjih grafih
run_parts.sh           zagon izčrpnega iskanja v več delih
run_large.sh           zagon hevrističnega iskanja v več smereh
dashboard.py           nadzorna plošča
results/               povzetki rezultatov
docs/                  navodila in kratka predstavitev projekta
docs/porocilo/         končno poročilo (izvorne datoteke LaTeX in PDF)
```

## Namestitev

Celoten projekt teče v okolju Sage, ki ga namestimo s conda:

```bash
conda create -n sage --override-channels -c conda-forge --strict-channel-priority sage python=3.11
conda activate sage
conda install -c conda-forge "libcxx<19"
pip install python-sat
```

Na macOS je namestitev `libcxx<19` potrebna, sicer se Sage ne zažene. Okolje vsebuje tudi `geng`.

Jedro projekta (checker, SAT in hevristično iskanje) deluje tudi brez Sage, v navadnem Pythonu na katerem koli sistemu:

```bash
pip install python-sat networkx
```

Izčrpno iskanje, skripte za zagon in nadzorna plošča so pisani za macOS in Linux.

## Uporaba

Vse ukaze poganjamo v mapi repozitorija z aktiviranim okoljem.

**Izčrpno iskanje** za Δ = 4 in n = 11, razdeljeno na 10 delov, ki tečejo hkrati:

```bash
./run_parts.sh 4 11 10
```

Iskanje lahko kadarkoli ustavimo; ob ponovnem zagonu istega ukaza nadaljuje tam, kjer je ostalo. Neobvezni četrti argument omeji število hkratnih delov in jim zniža prioriteto, kar je primerno za nočno računanje:

```bash
./run_parts.sh 4 13 10 4
```

**Hevristično iskanje** v eni smeri: smer, Δ, n, trajanje v minutah in seme.

```bash
python search_large.py skoraj_reg 5 30 600 --seed 2
```

Smeri so `nakljucni`, `skoraj_reg` in `plezanje`. Ob koncu proces zapiše povzetek v `results/large/`. Več smeri hkrati zaženemo z `run_large.sh`, na primer 4 smeri po 10 ur:

```bash
./run_large.sh 600 1 4
```

**Nadzorna plošča** v ločenem zavihku terminala prikazuje vse procese z napredkom in oceno preostalega časa ter povzetke končanih primerov:

```bash
python dashboard.py
```

S tipkami procese zaustavimo, nadaljujemo ali ustavimo; ustavljen proces pred koncem shrani stanje.

## Orodja, nastala med delom

Ker izčrpno iskanje pri večjih n traja več ur, smo ob iskanju razvili nekaj pomožnih orodij:

- **Shranjevanje stanja.** Vsak proces vsakih 10 sekund zapiše, kje je. Ob ustavitvi ali sesutju se zato izgubi največ nekaj sekund dela.
- **Ocena časa.** Grafe pregledujemo po številu povezav, od najredkejših do najgostejših, za vsak razred pa najprej izmerimo vzorec. Tako ocena preostalega časa upošteva, da so gosti grafi bistveno zahtevnejši od redkih.
- **Tihi način in vrsta.** Pri omejenem številu hkratnih delov se najprej zaženejo deli z največ preostalega dela, ostali čakajo v vrsti.
- **Nadzorna plošča.** Pregled vseh procesov na enem mestu, z možnostjo zaustavitve in nadaljevanja.

V repozitoriju hranimo le povzetke. Seznami grafov, ki mejo dosežejo, logi in stanje procesov ostanejo lokalno, saj so preveliki.
