# Barvanja povezav z bogatim sosedom

**Projekt 5, skupina A: preizkušanje domneve**
Finančni praktikum, FMF, 2026/27 · Tina Zupan, Maria Šulek, Makar Mitrović

## Domneva

Naj bodo povezave grafa G pravilno pobarvane. Povezava je *bogata*, če so vse povezave, ki imajo z njo skupno krajišče, paroma različnih barv. Pravilno barvanje povezav je *barvanje z bogatim sosedom*, če je vsaka neizolirana povezava sosednja vsaj eni bogati povezavi. Najmanjše število barv, s katerim tako barvanje grafa G obstaja, označimo s χ'_rn(G) in ga imenujemo kromatični indeks z bogatim sosedom.

Bogata povezava in njene sosede morajo biti paroma različnih barv. V Δ-regularnem grafu ima vsaka povezava 2Δ − 2 sosednjih povezav, zato tak graf potrebuje vsaj 2Δ − 1 barv. Povezan graf imenujemo *izjemen*, če je eden od grafov C4, C7, K4, K2,2,2 in K6. Domneva ([Kashima, Petruševski, Sedlar, Škrekovski](https://arxiv.org/abs/2610.16446)) pravi:

> Za vsak povezan graf G z Δ ≥ 2, ki ni izjemen, velja χ'_rn(G) ≤ 2Δ − 1.

Naša skupina je domnevo računalniško preverjala na **neregularnih** grafih. Ob tem nas je zanimalo tudi, kateri grafi mejo 2Δ − 1 dosežejo, torej katerih ne moremo pobarvati z 2Δ − 2 barvami.

## Pristop

Preverjanje smo razdelili na dva dela:

- **Izčrpno iskanje.** Za Δ od 3 do 7 s programom `geng` iz paketa nauty generiramo vse povezane grafe z n vozlišči in največjo stopnjo Δ ter obdržimo neregularne. Za vsak graf najprej preverimo, ali ga lahko pobarvamo z 2Δ − 2 barvami, in, če ne, še z 2Δ − 1 barvami.
- **Hevristično iskanje.** Pri večjih grafih je pregled vseh računsko prezahteven, zato grafe izbiramo naključno ali ciljno, v treh smereh: naključni grafi, skoraj regularni grafi in plezanje. Barvanje z 2Δ − 1 barvami najprej iščemo s simuliranim ohlajanjem, če to ne uspe, odloči SAT.

Domnevo preverjamo na dva neodvisna načina, vsako dobljeno barvanje pa preveri še ločena funkcija:

- **SAT** (reševalnik CaDiCaL prek knjižnice `python-sat`) je glavna metoda, saj je bistveno hitrejši;
- **CLP** (celoštevilski linearni program v okolju SageMath, reševalnik GLPK) je druga, neodvisna metoda;
- **checker** barvanje preveri neposredno po definiciji.

Vsako najdeno barvanje preveri checker, vsak morebiten protiprimer pa bi neodvisno potrdil CLP. Metodi smo pred iskanjem preizkusili na majhnih grafih: SAT se ujema z naivnim pregledom vseh barvanj, CLP in SAT se ujemata med seboj, med vsemi povezanimi grafi do 7 vozlišč pa obe najdeta natanko pet izjemnih grafov. Podrobnosti so v [`results/00_izbira_metode.md`](results/00_izbira_metode.md).

## Rezultati

Celotno poročilo je v [`docs/porocilo/porocilo.pdf`](docs/porocilo/porocilo.pdf).

Domneva je obveljala za vse preverjene grafe.

**Izčrpno iskanje** je zajelo 201,5 milijona neregularnih grafov:

| Δ | n | pregledanih grafov | na meji pri največjem n | čas [h] |
|---|---|---:|---:|---:|
| 3 | 4–18 | 94 983 730 | 86,3 % | 40,2 |
| 4 | 5–13 | 76 066 071 | 17,9 % | 102,3 |
| 5 | 6–11 | 21 899 709 | 1,2 % | 38,0 |
| 6 | 7–10 | 3 948 980 | 0,046 % | 10,7 |
| 7 | 8–10 | 4 604 783 | 0,0024 % | 6,1 |
| **skupaj** | | **201 503 273** | | **197,3** |

Čas je skupni procesorski čas. Povzetki za vsak Δ in n posebej so v `results/small/`.

Pri Δ = 3 mejo 2Δ − 1 doseže večina grafov, z vsakim naslednjim Δ pa jih je približno za red velikosti manj. Veliko večino takih grafov (pri večjih n med 97 in 99 %) pojasni preprost lokalni razlog: graf ima povezavo, katere vse sosednje povezave imajo obe krajišči stopnje Δ. Pri 2Δ − 2 barvah taka povezava ne more imeti bogate sosede (razdelek 3.3 poročila).

**Hevristično iskanje** je preizkusilo približno 9,0 milijona grafov, od tega 8,1 milijona različnih, z Δ od 4 do 7 in 16 do 100 vozlišči. Opazili smo, da so skoraj regularni grafi zahtevni za simulirano ohlajanje, za SAT pa ne: SAT vsakega od njih pobarva v manj kot desetih sekundah. Povzetki po smereh iskanja so v `results/large/`.

## Struktura

```
checker.py             checker in pomožne funkcije
rn_sat.py              SAT: rn_sat(edges, k) in chi_rn(edges)
rn_ilp.py              CLP: rn_ilp(edges, k) (potrebuje Sage)
test_crosscheck.ipynb  navzkrižno preverjanje metod
test_exceptions.ipynb  preverjanje izjemnih grafov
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

Celoten projekt teče v okolju SageMath (Sage), ki ga namestimo s conda:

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
