"""
Nadzorna plošča za iskanje.

Prikazuje vse procese (iz results/small/state/ in results/large/state/) z napredkom
in oceno preostalega časa ter omogoča zaustavitev, nadaljevanje in ustavitev
posameznih ali vseh procesov. Spodaj sta povzetka končanih primerov izčrpnega
iskanja in hevrističnega iskanja na večjih grafih.

Uporaba (v mapi repozitorija, v ločenem zavihku terminala):
  python dashboard.py          # interaktivna plošča
  python dashboard.py --once   # enkraten izpis stanja (brez tipk)

Tipke:
  ↑ ↓   izbira procesa          p   zaustavi / nadaljuj izbrani proces
  a     zaustavi vse          c   nadaljuj vse
  s     ustavi izbrani proces  x   ustavi vse
  q     zapri ploščo (procesi tečejo dalje)

Zaustavljen proces (⏸) samo počiva in ob nadaljevanju takoj teče dalje.
Ustavljen proces (■) shrani stanje in se konča; nadaljujemo ga s ponovnim zagonom
istega ukaza (python search_small.py ... ali ./run_parts.sh ...).
"""

import curses
import glob
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta

STATE_DIRS = [os.path.join("results", "small", "state"), os.path.join("results", "large", "state")]
SUMMARY_GLOB = os.path.join("results", "small", "*_povzetek.csv")
LARGE_SUMMARY_GLOB = os.path.join("results", "large", "*_povzetek.csv")
REFRESH_SECONDS = 2


# ---------------------------------------------------------------------------
# Branje stanja
# ---------------------------------------------------------------------------

def process_status(pid):
    """'teče', 'zaustavljeno' ali None (proces ne obstaja)."""
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError, TypeError):
        return None
    stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                          capture_output=True, text=True).stdout.strip()
    if not stat or stat.startswith("Z"):
        return None
    return "zaustavljeno" if stat.startswith("T") else "teče"


def load_jobs():
    """Vsi procesi z dejanskim stanjem in oceno časa."""
    jobs = []
    now = time.time()
    paths = [p for d in STATE_DIRS for p in glob.glob(os.path.join(d, "*.json"))]
    for path in paths:
        try:
            with open(path) as f:
                s = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue                      # datoteka se ravno zapisuje
        live = process_status(s.get("pid"))
        if live is None and s["status"] == "teče" and now - s.get("updated", 0) < 30:
            live = "teče"                 # proces ni viden (drug računalnik), a se sproti zapisuje
        if s["status"] == "končano":
            s["view"] = "končano"
        elif live:
            s["view"] = live
        else:
            s["view"] = "ustavljeno"      # ustavljen ali prekinjen proces

        elapsed, remaining = s.get("elapsed") or 0.0, s.get("remaining")
        if s["view"] == "teče":           # od zadnjega zapisa je minilo nekaj časa
            since = now - s.get("updated", now)
            elapsed += since
            if remaining is not None:
                remaining = max(remaining - since, 0.0)
        s["elapsed_now"], s["remaining_now"] = elapsed, remaining
        if s["view"] == "končano":
            s["share"] = 1.0
        elif remaining is not None and elapsed + remaining > 0:
            s["share"] = elapsed / (elapsed + remaining)
        else:
            s["share"] = 0.0
        jobs.append(s)

    order = {"teče": 0, "zaustavljeno": 1, "ustavljeno": 2, "končano": 3}
    jobs.sort(key=lambda j: (order[j["view"]], j["D"], j["n"], j["part"]))
    return jobs


def finished_cases():
    """Povzetki končanih primerov, združeni po (Δ, n) čez vse dele."""
    cases = {}
    for path in glob.glob(SUMMARY_GLOB):
        with open(path, encoding="utf-8") as f:
            for row in f.read().splitlines()[1:]:
                c = row.split(",")
                key = (int(c[0]), int(c[1]))
                parts = int(c[2].split("/")[1]) if "/" in c[2] else 1
                e = cases.setdefault(key, {"parts": parts, "done": 0, "checked": 0,
                                           "below": 0, "at": 0, "counter": 0, "time": 0.0})
                e["done"] += 1
                e["checked"] += int(c[4])
                e["below"] += int(c[5])
                e["at"] += int(c[6])
                e["counter"] += int(c[7])
                e["time"] += float(c[8])
    return cases


# ---------------------------------------------------------------------------
# Izris (seznam vrstic; vsaka vrstica je seznam delov (besedilo, slog))
# ---------------------------------------------------------------------------

def fmt_time(seconds):
    if seconds is None:
        return "  ?    "
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def job_name(j):
    if j.get("kind") == "large":
        return f"{j['mode']} Δ={j['D']} n={j['n']}"
    if j["part"] == "vse":
        return f"Δ={j['D']} n={j['n']}"
    i, total = j["part"].split("/")                 # geng šteje dele od 0, prikažemo od 1
    return f"Δ={j['D']} n={j['n']}  del {int(i) + 1}/{total}"


def large_summary():
    """Skupni povzetek hevrističnega iskanja: zapisani povzetki in procesi, ki še tečejo."""
    tested = heuristic = sat = counter = 0
    for path in glob.glob(LARGE_SUMMARY_GLOB):
        with open(path, encoding="utf-8") as f:
            row = f.read().splitlines()[1].split(",")
        tested, heuristic = tested + int(row[4]), heuristic + int(row[6])
        sat, counter = sat + int(row[7]), counter + int(row[8])
    for path in glob.glob(os.path.join(STATE_DIRS[1], "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            continue
        if s.get("status") == "teče":
            tested, heuristic = tested + s["tested"], heuristic + s["heuristic"]
            sat, counter = sat + s["sat"], counter + s["counter"]
    return tested, heuristic, sat, counter


def build(jobs, cases, selected, width, message):
    now = datetime.now()
    lines = []
    active = [j for j in jobs if j["view"] != "končano"]
    running = sum(j["view"] == "teče" for j in jobs)
    paused = sum(j["view"] == "zaustavljeno" for j in jobs)
    stopped = sum(j["view"] == "ustavljeno" for j in jobs)

    header = " Iskanje · nadzorna plošča"
    right = f"{now:%H:%M:%S} "
    lines.append([(header, "title"), (" " * max(width - len(header) - len(right), 1), ""), (right, "dim")])
    summary = f" tečejo: {running}   zaustavljeni: {paused}   ustavljeni: {stopped}"
    etas = [j["remaining_now"] for j in jobs if j["view"] == "teče" and j["remaining_now"] is not None]
    if etas:
        summary += f"   vsi končani ob ~{now + timedelta(seconds=max(etas)):%H:%M}"
    lines.append([(summary, "dim")])
    lines.append([("─" * width, "dim")])

    if not active:
        lines.append([(" Ni aktivnih procesov.", "dim")])
    bar_w = max(min(width - 70, 30), 10)
    for i, j in enumerate(active):
        mark = "▶ " if i == selected else "  "
        filled = int(round(j["share"] * bar_w))
        bar = "█" * filled + "░" * (bar_w - filled)
        pct = f"{100 * j['share']:5.1f} %"
        if j["view"] == "teče":
            eta = now + timedelta(seconds=j["remaining_now"] or 0)
            status = [(f"  še {fmt_time(j['remaining_now'])}", ""),
                      (f"  konec {eta:%H:%M}", "accent")]
            style = "bar"
        elif j["view"] == "zaustavljeno":
            status = [("  ⏸ zaustavljeno", "warn")]
            style = "warn"
        else:
            status = [("  ■ ustavljeno (nadaljuj z istim ukazom)", "bad")]
            style = "bad"
        counter = [(f"  protiprimeri: {j['counter']}", "bad")] if j.get("counter") else []
        lines.append([(mark, "sel"), (f"{job_name(j):<20}", "bold" if i == selected else ""),
                      (f" {bar} ", style), (pct, ""), (f"  čas {fmt_time(j['elapsed_now'])}", "dim")]
                     + status + counter)

    lines.append([("─" * width, "dim")])
    total_counter = sum(c["counter"] for c in cases.values())
    lines.append([(" Končani primeri", "title"),
                  (f"   protiprimerov: {total_counter}", "good" if total_counter == 0 else "bad")])
    lines.append([(f"   {'Δ':>2} {'n':>3}  {'grafov':>11} {'pod mejo':>11} {'na meji':>10} "
                   f"{'delež na meji':>14} {'čas CPU':>9}", "dim")])
    for (D, n), c in sorted(cases.items()):
        complete = c["done"] >= c["parts"]
        share = 100 * c["at"] / c["checked"] if c["checked"] else 0.0
        note = "" if complete else f"   (delov {c['done']}/{c['parts']})"
        lines.append([(f"   {D:>2} {n:>3}  {c['checked']:>11,} {c['below']:>11,} {c['at']:>10,} "
                       f"{share:>13.1f} % {fmt_time(c['time']):>9}".replace(",", "."),
                       "" if complete else "dim"), (note, "warn")])

    tested, heuristic, sat, large_counter = large_summary()
    if tested:
        lines.append([("─" * width, "dim")])
        lines.append([(" Večji grafi (hevristično)", "title"),
                      (f"   preizkušenih: {tested:,}   hevristika: {heuristic:,}   le SAT: {sat:,}   "
                       .replace(",", "."), ""),
                      (f"protiprimerov: {large_counter}", "good" if large_counter == 0 else "bad")])

    lines.append([("─" * width, "dim")])
    lines.append([(" ↑↓ izbira   p zaustavi/nadaljuj   a zaustavi vse   c nadaljuj vse   "
                   "s ustavi   x ustavi vse   q zapri", "dim")])
    if message:
        lines.append([(f" {message}", "accent")])
    return lines, active


# ---------------------------------------------------------------------------
# Ukazi
# ---------------------------------------------------------------------------

def send(job, sig):
    try:
        os.kill(job["pid"], sig)
        return True
    except (ProcessLookupError, PermissionError, TypeError):
        return False


def pause_toggle(job):
    if job["view"] == "teče":
        return "Zaustavljeno: " + job_name(job) if send(job, signal.SIGSTOP) else ""
    if job["view"] == "zaustavljeno":
        return "Nadaljujem: " + job_name(job) if send(job, signal.SIGCONT) else ""
    return "Ustavljen proces nadaljuješ s ponovnim zagonom istega ukaza."


def stop(job):
    if job["view"] in ("teče", "zaustavljeno"):
        send(job, signal.SIGCONT)        # zaustavljen proces mora teči, da shrani stanje
        send(job, signal.SIGTERM)
        return "Ustavljam (stanje se shrani): " + job_name(job)
    return ""


# ---------------------------------------------------------------------------
# Glavna zanka
# ---------------------------------------------------------------------------

STYLES = {}


def init_styles():
    curses.use_default_colors()
    pairs = {"bar": curses.COLOR_CYAN, "good": curses.COLOR_GREEN, "warn": curses.COLOR_YELLOW,
             "bad": curses.COLOR_RED, "accent": curses.COLOR_YELLOW}
    for i, (name, colour) in enumerate(pairs.items(), start=1):
        curses.init_pair(i, colour, -1)
        STYLES[name] = curses.color_pair(i)
    STYLES.update({"": curses.A_NORMAL, "dim": curses.A_DIM, "bold": curses.A_BOLD,
                   "title": curses.A_BOLD, "sel": curses.color_pair(1) | curses.A_BOLD})


def draw(screen, lines):
    screen.erase()
    height, width = screen.getmaxyx()
    for y, parts in enumerate(lines[:height - 1]):
        x = 0
        for text, style in parts:
            if x >= width - 1:
                break
            text = text[:width - 1 - x]
            try:
                screen.addstr(y, x, text, STYLES.get(style, curses.A_NORMAL))
            except curses.error:
                pass
            x += len(text)
    screen.refresh()


def confirm(screen, question):
    height, _ = screen.getmaxyx()
    screen.addstr(height - 1, 0, f" {question} (y/n) ", STYLES["warn"] | curses.A_BOLD)
    screen.nodelay(False)
    answer = screen.getch()
    screen.nodelay(True)
    return answer in (ord("y"), ord("Y"))


def run(screen):
    curses.curs_set(0)
    init_styles()
    screen.nodelay(True)
    selected, message, last = 0, "", 0.0
    jobs, cases, active = [], {}, []
    while True:
        if time.time() - last >= REFRESH_SECONDS:
            jobs, cases, last = load_jobs(), finished_cases(), time.time()
        width = screen.getmaxyx()[1]
        lines, active = build(jobs, cases, selected, width, message)
        selected = min(selected, max(len(active) - 1, 0))
        draw(screen, lines)

        key = screen.getch()
        if key == -1:
            time.sleep(0.1)
            continue
        message = ""
        if key in (ord("q"), ord("Q")):
            return
        if key == curses.KEY_UP:
            selected = max(selected - 1, 0)
        elif key == curses.KEY_DOWN:
            selected = min(selected + 1, max(len(active) - 1, 0))
        elif key == ord("p") and active:
            message = pause_toggle(active[selected])
        elif key == ord("a"):
            n = sum(send(j, signal.SIGSTOP) for j in active if j["view"] == "teče")
            message = f"Zaustavljenih procesov: {n}"
        elif key == ord("c"):
            n = sum(send(j, signal.SIGCONT) for j in active if j["view"] == "zaustavljeno")
            message = f"Nadaljevanih procesov: {n}"
        elif key == ord("s") and active:
            if confirm(screen, f"Ustavim {job_name(active[selected])}?"):
                message = stop(active[selected])
        elif key == ord("x") and active:
            if confirm(screen, "Ustavim vse procese?"):
                n = sum(bool(stop(j)) for j in active)
                message = f"Ustavljenih procesov: {n} (stanje se shrani)"
        last = 0.0                                   # po ukazu takoj osvežimo


def main():
    if "--once" in sys.argv:
        lines, _ = build(load_jobs(), finished_cases(), -1, 100, "")
        print("\n".join("".join(text for text, _ in parts) for parts in lines))
        return
    curses.wrapper(run)


if __name__ == "__main__":
    main()
