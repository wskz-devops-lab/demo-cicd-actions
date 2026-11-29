"""WYIZOLOWANY MODUŁ DYDAKTYCZNY — celowe przykłady podatności do nauki SAST.

Ten plik NIE JEST nigdzie importowany ani uruchamiany przez `main.py`.
Umieściłem go tutaj specjalnie po to, żebyś podczas testów narzędziami
Bandit, Ruff (`-S`), Semgrep oraz Trivy (skaner sekretów) zobaczył prawdziwe
ostrzeżenia na ekranie i potrafił je zinterpretować zamiast pustych raportów.

Jeśli kiedykolwiek na zajęciach będziesz naprawiać taki kod na osobnej gałęzi,
zobaczysz, jak analizatory natychmiast zmniejszają liczbę wykrytych błędów.
"""

from __future__ import annotations

import hashlib
import sqlite3
import subprocess

import yaml

# Błąd 1: Zahardkodowany sekret w kodzie źródłowym.
# Prawdziwe hasła i klucze API trzymamy w zmiennych środowiskowych lub w Vaultcie,
# nigdy w repozytorium Git! (Uwaga: nazwa bez prefiksu ghp_/AKIA, ale wykrywana przez SAST).
APP_LEGACY_API_TOKEN = "sekret-demo-nie-commituj-kluczy-do-gita-2026"


def pobierz_uzytkownika_podatne_sqli(conn: sqlite3.Connection, login: str):
    """Błąd 2: Sklejanie zapytania SQL f-stringiem (klasyczny SQL Injection)."""
    zapytanie = f"SELECT id, login FROM uzytkownicy WHERE login = '{login}'"
    return conn.execute(zapytanie).fetchall()


def sprawdz_hosta_podatne_cmdi(adres: str) -> str:
    """Błąd 3: Przekazanie wejścia użytkownika do powłoki systemowej (`shell=True`)."""
    wynik = subprocess.run(
        f"ping -c 1 {adres}",
        shell=True,
        capture_output=True,
        text=True,
        check=False,
    )
    return wynik.stdout


def wczytaj_konfiguracje_podatne_yaml(tekst_yaml: str) -> object:
    """Błąd 4: Użycie `yaml.load` z niebezpiecznym `yaml.Loader` zamiast `yaml.safe_load`."""
    return yaml.load(tekst_yaml, Loader=yaml.Loader)


def skrot_hasla_podatne_md5(haslo: str) -> str:
    """Błąd 5: Przechowywanie hasła za pomocą szybkiego i złamanego MD5 bez KDF (Argon2id)."""
    return hashlib.md5(haslo.encode("utf-8")).hexdigest()
