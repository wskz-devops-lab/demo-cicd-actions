#!/usr/bin/env python3
"""Lekki skaner statyczny prostego frontendu JavaScript (bez Node/npm/kontenerów).

Napisałem ten krótki skrypt w czystym Pythonie, żeby pokazać studentom, jak łatwo
można zbudować własną kontrolę jakości dla warstwy frontendowej nawet wtedy,
gdy na serwerze CI nie chcemy instalować ciężkich narzędzi ekosystemu JS.

Co sprawdza skrypt:
- Szuka niebezpiecznych wzorców XSS w kodzie klienta (`innerHTML`, `outerHTML`,
  `document.write(`, `eval(`, `new Function(`).
- Dla głównego pliku `frontend/app.js` wymaga ZERA wykryć (bramka jakości).
- W pliku edukacyjnym `frontend/podatny_fragment_demo.js` demonstruje wykrycie luki.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WZORCE: list[tuple[str, re.Pattern[str], str]] = [
    ("JS-XSS-01", re.compile(r"\.innerHTML\s*="), "Przypisanie do .innerHTML grozi atakiem DOM XSS (użyj .textContent)."),
    ("JS-XSS-02", re.compile(r"\.outerHTML\s*="), "Przypisanie do .outerHTML grozi wykonaniem wstrzykniętego HTML."),
    ("JS-XSS-03", re.compile(r"\bdocument\.write\s*\("), "document.write() wstrzykuje surowy HTML do DOM."),
    ("JS-EVAL-01", re.compile(r"\beval\s*\("), "eval() wykonuje dowolny tekst jako kod JavaScript."),
    ("JS-EVAL-02", re.compile(r"\bnew\s+Function\s*\("), "new Function() działa jak eval() i łamie ścisłe CSP."),
]


def skanuj_plik(sciezka: Path) -> list[tuple[int, str, str]]:
    """Zwracam listę (numer_linii, kod_reguly, opis) dla wykrytych wzorców."""
    wyniki: list[tuple[int, str, str]] = []
    for nr, linia in enumerate(sciezka.read_text(encoding="utf-8").splitlines(), start=1):
        # Pomijam linie komentarzy jedno- i wieloliniowych w przykładowym opisie
        oczyszczona = linia.strip()
        if oczyszczona.startswith("//") or oczyszczona.startswith("*"):
            continue
        for kod, wzorzec, opis in WZORCE:
            if wzorzec.search(linia):
                wyniki.append((nr, kod, opis))
    return wyniki


def main() -> int:
    app_js = ROOT / "frontend" / "app.js"
    demo_js = ROOT / "frontend" / "podatny_fragment_demo.js"

    print("=== Kontrola bezpieczeństwa JavaScript (skrypt własny w Pythonie) ===")
    bledy_produkcyjne = skanuj_plik(app_js)
    if bledy_produkcyjne:
        print(f"[BLAD] Wykryto niebezpieczne konstrukcje w {app_js.relative_to(ROOT)}:")
        for nr, kod, opis in bledy_produkcyjne:
            print(f"  Linia {nr} [{kod}]: {opis}")
        return 1
    print(f"[OK] Plik produkcyjny {app_js.relative_to(ROOT)} jest wolny od niebezpiecznych ujść DOM.")

    znaleziska_demo = skanuj_plik(demo_js)
    print(f"[DEMO] Plik edukacyjny {demo_js.relative_to(ROOT)} (celowy przykład do nauki):")
    for nr, kod, opis in znaleziska_demo:
        print(f"  - Linia {nr} [{kod}]: {opis}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
