# Testy bezpieczeństwa aplikacji webowej — kompletny przykład dydaktyczny

Przygotowałem ten projekt jako **samodzielne, niezależne od uczelni repozytorium wzorcowe**, które trzymam lokalnie z myślą o publikacji w moim serwerze **Forgejo** (oraz opcjonalnie na **GitHubie**). Celowo oddzielam je od konkretnego przedmiotu i chmury Nextcloud — dzięki temu nie ma tu podwójnej synchronizacji, a każdy student lub zespół może od razu sklonować gotowy kod i przećwiczyć na nim prawdziwe narzędzia bezpieczeństwa.

Aplikacja jest prosta (**„Tablica Zgłoszeń DevSecOps”**: backend w **FastAPI** + baza SQLite + prosty frontend w **HTML/CSS/JS**), tak abyś mógł zrozumieć jej działanie w pięć minut i od razu przejść do testowania jej od środka i z zewnątrz.

---

## 1. Struktura projektu (co i dlaczego tu umieściłem)

```text
testy_bezpieczenstwa_aplikacji/
├── backend/
│   ├── app/
│   │   ├── main.py                  # Czysta aplikacja FastAPI (SQL ?, nagłówki HTTP, Pydantic, hmac)
│   │   └── podatny_modul_demo.py    # Celowy moduł edukacyjny (NIEimportowany!) do ćwiczeń SAST
│   └── requirements.txt             # Wyłącznie zależności uruchomieniowe aplikacji
├── frontend/
│   ├── index.html                   # Prosty interfejs WWW
│   ├── style.css
│   ├── app.js                       # Bezpieczny JS (wyłącznie textContent, zero innerHTML)
│   └── podatny_fragment_demo.js     # Celowy antyprzykład DOM XSS dla reguły Semgrep
├── tests/
│   └── test_aplikacja_i_bezpieczenstwo.py  # Testy pytest (funkcjonalne + SQLi, AuthZ, CSP)
├── .semgrep/
│   └── reguly_kursu.yml             # Moje własne reguły AST napisane pod FastAPI i frontend
├── .githooks/
│   └── pre-commit                   # Lokalny hook Gita blokujący błędy przed wysłaniem commita
├── docker/
│   ├── backend.Dockerfile           # Bezpieczny obraz Python bez uprawnień roota
│   └── nginx.conf                   # Brama Nginx bez sygnatury wersji i z nagłówkami obronnymi
├── compose.yaml                     # Całościowe środowisko: Nginx + FastAPI + DAST/Trivy/Semgrep/ZAP
├── scripts/
│   ├── uruchom_testy_podstawowe.sh  # Komplet lekkich testów BEZ kontenerów
│   ├── pobierz_trivy.sh             # Pobranie binarki Trivy z kontrolą sumy SHA-256
│   ├── sprawdz_frontend_js.py       # Lekki skaner JS pod kątem ujść DOM XSS
│   ├── test_semgrep_z_gitem.sh      # Większy test SAST + porównanie historii w Gicie
│   ├── zainstaluj_hook_git.sh       # Aktywacja .githooks/pre-commit
│   ├── test_dast_lokalny.py         # Test dynamiczny HTTP (bez Dockera lub przeciw Dockerowi)
│   └── sprawdz_docker_testy.py      # Pełna weryfikacja stosu Docker Compose (+ opcja OWASP ZAP)
├── przyklady_edukacyjne/
│   └── requirements_stare_cve.txt   # Stare pakiety do ręcznego sprawdzenia wykrywania CVE
├── .forgejo/workflows/              # Pipeline'y skonfigurowane pod własny runner Forgejo (01..06)
├── .github/workflows/               # Odpowiedniki skonfigurowane pod GitHub Actions (01..06)
└── ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md # Pełny opis przepływu dev -> main, Distroless i Auto-Rollbacku
```

---

## 2. Szybki start aplikacji lokalnie (bez kontenerów)

Jeśli chcesz po prostu uruchomić aplikację na swoim komputerze:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-security.txt

# Opcjonalnie ustaw własny token administratora potrzebny do usuwania wpisów (DELETE)
export APP_ADMIN_TOKEN="moj-tajny-token-lokalny"

# Uvicorn wystawi API pod /api/* oraz prosty frontend pod /
uvicorn backend.app.main:app --reload
```

Otwórz przeglądarkę pod adresem `http://127.0.0.1:8000` (dokumentacja Swagger API jest pod `/docs`).

---

## 3. Podstawowe testy bezpieczeństwa BEZ kontenerów

Uruchom jeden skrypt z komentarzami opisującymi każdy etap (zakłada wcześniej utworzone `.venv` z `pip install -r requirements-security.txt`):

```bash
./scripts/uruchom_testy_podstawowe.sh
```

W środku uruchamiam sześć lekkich narzędzi niewymagających Dockera:
1. **`pytest`** — weryfikuje działanie API oraz regresję bezpieczeństwa (SQLi w wyszukiwarce, kontrolę dostępu `X-Admin-Token`, nagłówki `CSP` i `X-Frame-Options`).
2. **`ruff check`** (`--select E,F,S`) — błyskawiczny linter z regułami bezpieczeństwa Pythona (`flake8-bandit`).
3. **`bandit`** — statyczna analiza SAST kodu Pythona; na głównym `main.py` daje wynik czysty (`0` uwag), a w pliku `podatny_modul_demo.py` celowo wyłapuje SQLi, `shell=True`, `yaml.load`, MD5 i zahardkodowany token.
4. **`pip-audit`** — sprawdza `backend/requirements.txt` w bazie luk CVE (dla demonstracji złego scenariusza możesz uruchomić `pip-audit -r przyklady_edukacyjne/requirements_stare_cve.txt`).
5. **`trivy fs`** — pobrane bezpiecznie z weryfikacją sumy kontrolnej SHA-256 (`./scripts/pobierz_trivy.sh`); skanuje zależności, wycieki sekretów oraz konfigurację `Dockerfile` / `compose.yaml` **bez budowania obrazów**.
6. **`scripts/sprawdz_frontend_js.py`** — lekka kontrola skryptu frontendowego pod kątem użycia `innerHTML` lub `eval()`.

Wszystkie raporty trafiają do katalogu `raporty/` (ignorowanego w `.gitignore`).

---

## 4. Większe testy i rola Gita: Semgrep + analiza różnic

Semgrep ma własny rozbudowany zestaw zależności (m.in. starsze `opentelemetry-api`), dlatego celowo instaluję go w osobnym środowisku `.venv-semgrep` z pliku `requirements-semgrep.txt`, aby nie kolidował z wersją FastAPI:

```bash
python3 -m venv .venv-semgrep
.venv-semgrep/bin/pip install -r requirements-semgrep.txt
./scripts/test_semgrep_z_gitem.sh
```

### Co daje nam Semgrep zamiast samego `grep`a?
Zwykłe szukanie tekstu potrafi zgłosić fałszywy alarm nawet na komentarz w kodzie (co zobaczysz przy porównaniu naiwnego tekstu z drzewem składniowym). **Semgrep** analizuje drzewo składniowe (**AST**) Pythona i JavaScriptu według reguł, które zapisałem w [`.semgrep/reguly_kursu.yml`](.semgrep/reguly_kursu.yml) — dzięki temu działa niezawodnie również **lokalnie i offline** bez zakładania konta w chmurze.

### Jak pomaga tutaj Git (`--baseline-commit` i `pre-commit`)?
W prawdziwym projekcie prawie nigdy nie startujesz z idealnie czystego kodu — często istnieje starszy kod („dług techniczny”, który u nas symuluje `podatny_modul_demo.py`). Gdybyś od razu zablokował CI na wszystkich starych plikach, praca zespołu stanęłaby w miejscu.

Tutaj właśnie wchodzi **Git**:
1. **Na etapie PR / push (`semgrep --baseline-commit BASE_REF`):** Semgrep porównuje obecny stan repozytorium ze starszym commitem w historii Gita (w CI obowiązkowo z `fetch-depth: 0`!). Stare znaleziska są jedynie raportowane jako tło, natomiast **każda NOWA luka dopisana na gałęzi lub w Pull Requeście natychmiast zatrzymuje pipeline na czerwono**.
2. **Jeszcze przed `git commit` (lokalny hook):** uruchom `./scripts/zainstaluj_hook_git.sh`, a plik [`.githooks/pre-commit`](.githooks/pre-commit) przeanalizuje zmodyfikowane pliki w poczekalni Gita (`git diff --cached`), zanim wyślesz błędny kod do Forgejo.

---

## 5. Większy test dynamiczny (DAST) + środowisko Docker Compose

Analiza statyczna widzi kod, ale nie sprawdza działającego serwera WWW, proxy Nginx ani nagłówków w locie. Dlatego masz dwie ścieżki:

### Ścieżka A: Lokalnie bez Dockera
```bash
.venv/bin/python scripts/test_dast_lokalny.py
```
Skrypt sam uruchamia tymczasowo Uvicorna na losowym porcie `127.0.0.1`, wykonuje sondy HTTP (nagłówki obronne, próby SQLi/XSS, błędy `401`/`403`/`422`, metoda `TRACE`), zapisuje wynik w `raporty/dast-lokalny.json` i zamyka proces.

### Ścieżka B: Całościowe środowisko testowe w Docker Compose
```bash
# Uruchomienie aplikacji (Nginx unprivileged + FastAPI bez root) i automatycznych testów HTTP:
./scripts/sprawdz_docker_testy.py

# Opcjonalnie z pełnym skanerem OWASP ZAP Baseline (wymaga pobrania obrazu ghcr.io/zaproxy/zaproxy):
./scripts/sprawdz_docker_testy.py --with-zap

# Samodzielne uruchomienie skanerów w kontenerach:
docker compose --profile skanery run --rm semgrep
docker compose --profile skanery run --rm trivy
```

### Lokalnie (bez kontenerów) vs Docker Compose (i w CI/CD) — plusy i minusy

| Kryterium | Narzędzia lokalnie / bezpośrednio w `.venv` | Środowisko w kontenerach (`Docker Compose`) |
| :--- | :--- | :--- |
| **Szybkość uruchomienia** | Ułamki sekund / kilka sekund (`ruff`, `pytest`, `bandit`). | Wolniejsze przez budowanie warstw i pobieranie obrazów (np. ZAP). |
| **Zasoby dysku i RAM** | Minimalne (~kilkadziesiąt MB w `.venv`). | Duże (obrazy Python, Nginx, Trivy, Semgrep, ZAP potrafią zająć kilka GB). |
| **Powtarzalność** | Zależy od wersji Pythona i systemu u studenta (Windows vs Linux). | Identyczne środowisko, w tym prawdziwy **Nginx + nagłówki proxy**. |
| **Praca w CI (Forgejo / GitHub)** | Działa wszędzie — także na lekkim runnerze Forgejo w Podmanie bez gniazda Dockera. | Na GitHub `ubuntu-latest` działa od razu; na self-hosted Forgejo wymaga runnera z dostępem do demona Dockera (DinD / socket). |

---

## 6. Katalogi CI/CD: GitHub Actions i Forgejo Runner (w tym przepływ `dev → main`)

Przygotowałem kompletny zestaw 6 par potoków w [`.github/workflows/`](.github/workflows/) oraz [`.forgejo/workflows/`](.forgejo/workflows/):
- **`01_testy_bezpieczenstwa_bez_kontenerow.yml`** — szybki pakiet 6 narzędzi bezpieczeństwa bez Dockera + lokalny DAST HTTP.
- **`02_semgrep_i_git_diff.yml`** — analiza drzewa składniowego AST Semgrep z porównaniem historii Git (`--baseline-commit`) i raportem SARIF.
- **`03_docker_compose_i_dast_zap.yml` / `03_docker_dast_manual.yml`** — weryfikacja pełnego stosu Nginx + FastAPI w kontenerach oraz skan OWASP ZAP Baseline.
- **`04_ci_dev_bramki_jakosci.yml`** — docelowy potok CI dla gałęzi roboczych (`dev`, `feat/**`, `fix/**`): 4 rozłączne bramki bezpieczeństwa + Gitleaks + SBOM CycloneDX uruchamiane **dokładnie raz na commit** z powiadomieniem tabelarycznym na **Zulipa** (wątek `dev i testy`).
- **`05_cd_main_distroless_release.yml`** — potok produkcyjny CD (wyłącznie na `main` po scaleniu zielonego PR z `dev`): budowa obrazów **Google Distroless Python** ([`docker/backend.Distroless.Dockerfile`](docker/backend.Distroless.Dockerfile)) oraz **Chainguard Nginx** ([`docker/frontend.Chainguard.Dockerfile`](docker/frontend.Chainguard.Dockerfile)), bramka `trivy image`, publikacja w rejestrze, wdrożenie po SSH z kluczem w Base64 ([`scripts/deploy-production-host.sh.example`](scripts/deploy-production-host.sh.example)) i raport na **Zulipa** (wątek `produkcja`).
- **`06_rollback_production.yml`** — ręczny rollback / przełączenie produkcji w kilka sekund na wskazany tag SHA z rejestru kontenerów.

👉 **Szczegółowe omówienie architektury `dev → main`, obrazów Distroless i auto-rollbacku:** **[`ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md`](./ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md)**.
