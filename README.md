# Centrum Praktyczne CI/CD i DevSecOps: Od pierwszego pipeline'u do architektury `dev → main`

**Koło Naukowe DevOps & Virtualization Lab (WSKZ)**  
Centralne repozytorium referencyjne dla projektów automatyzacji CI/CD (**Projekt 3**) oraz zaawansowanych potoków bezpieczeństwa aplikacji **DevSecOps** (**SAST / DAST / SCA / SBOM / Distroless**).

Aby nie dublować repozytoriów CI/CD w organizacji `wskz-devops-lab`, zgromadziliśmy tutaj **dwa komplementarne poziomy wtajemniczenia**:

| Poziom | Katalog / Pliki | Dla kogo i czego uczy? |
| :--- | :--- | :--- |
| **Poziom 1: Mechanika CI/CD (Start)** | [`rocket_telemetry.py`](./rocket_telemetry.py), [`test_rocket.py`](./test_rocket.py), [`.github/workflows/ci.yml`](./.github/workflows/ci.yml), [`cloudflare-worker-demo/`](./cloudflare-worker-demo/) | Pierwsze kroki w **GitHub Actions** i **Forgejo Actions**: wyzwalacze, matryce wersji Pythona, `workflow_dispatch`, artefakty oraz wdrożenie serverless na **Cloudflare Workers**. |
| **Poziom 2: Pełny projekt DevSecOps & Release Flow (`dev → main`)** | **[`testy_bezpieczenstwa_aplikacji/`](./testy_bezpieczenstwa_aplikacji/)** oraz **[`ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md`](./testy_bezpieczenstwa_aplikacji/ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md)** | Kompletna aplikacja webowa (**FastAPI + SQLite + Frontend JS**) z 6 narzędziami bezpieczeństwa (Pytest, Ruff, Bandit, Semgrep AST + Git baseline, Gitleaks, Trivy SCA/Config/Image/SBOM CycloneDX, DAST + OWASP ZAP), obrazami **Distroless / Chainguard** oraz produkcyjnym przepływem **`dev → main` bez duplikacji testów** z auto-rollbackiem i powiadomieniami na **Zulipa**. |

---

## 1. Poziom 1 — Podstawy GitHub Actions i Własnego Runnera Forgejo

W ramach prac laboratoryjnych uruchomiliśmy również własne środowisko wykonawcze CI/CD na klastrze Proxmox VE:

1. **Organizacja GitHub (`wskz-devops-lab`):** podstawowe środowisko pracy każdego studenta koła (`runs-on: ubuntu-latest`).
2. **Laboratorium własnego runnera (Forgejo + LXC):** instancja laboratoryjna `https://dev.zarnecki.org` z kontenerem LXC `CT 100` (`forgejo-runner v13.2.2`, silnik **Podman**, obraz `node:22-bookworm`).
3. **Aplikacja demonstracyjna:** lekki moduł [`rocket_telemetry.py`](./rocket_telemetry.py) z testami [`test_rocket.py`](./test_rocket.py) w `pytest`.

```mermaid
flowchart LR
    Dev["👨‍💻 Student<br/>git push"] -->|"SSH / HTTPS"| Git["🐙 GitHub (wskz-devops-lab)<br/>lub 🦊 Forgejo Lab"]
    Git -->|"Czyta .github/workflows/ci.yml"| Queue["📋 Kolejka zadań (Actions)"]
    Runner["⚙️ Runner (ubuntu-latest / CT 100)"] -->|"Pobiera zadanie"| Queue
    Runner -->|"Izolowany kontener"| Test["1. actions/checkout@v4<br/>2. pytest -v<br/>3. Raport / Artefakt"]
```

### Przewodniki Poziomu 1:
* **[`SCENARIUSZE_DLA_STUDENTOW.md`](./SCENARIUSZE_DLA_STUDENTOW.md)** — instrukcja krok po kroku: jak uruchomić pipeline na własnym koncie GitHub, zielony vs czerwony build, ochrona gałęzi `main` (Pull Request Gate), sekrety i artefakty.
* **[`KONFIGURACJA_PLATFORM.md`](./KONFIGURACJA_PLATFORM.md)** — porównanie konfiguracji GitHub Actions, self-hosted Forgejo Runnera oraz Cloudflare Workers.
* **[`CLOUDFLARE_WORKERS_PORADNIK.md`](./CLOUDFLARE_WORKERS_PORADNIK.md)** — automatyczny deploy bezserwerowego Edge API przez `wrangler`.

---

## 2. Poziom 2 — Kompletny projekt DevSecOps i potok wydawniczy `dev → main`

W katalogu **[`testy_bezpieczenstwa_aplikacji/`](./testy_bezpieczenstwa_aplikacji/)** znajduje się pełnowymiarowy projekt wzorcowy **„Tablica Zgłoszeń DevSecOps”**, który pokazuje, jak w nowoczesnym inżynierskim zespole łączy się **testy bezpieczeństwa aplikacji** z **automatycznym wdrożeniem produkcyjnym**:

1. **Testy bezpieczeństwa BEZ kontenerów ([`scripts/uruchom_testy_podstawowe.sh`](./testy_bezpieczenstwa_aplikacji/scripts/uruchom_testy_podstawowe.sh)):**
   * `pytest` (testy funkcjonalne + regresja SQL Injection, autoryzacja `X-Admin-Token`, nagłówki CSP),
   * `ruff check --select E,F,S` oraz `bandit` (statyczna analiza SAST kodu Pythona),
   * `pip-audit` oraz `trivy fs` (weryfikacja luk CVE w zależnościach i konfiguracji `Dockerfile` z kontrolą sumy SHA-256 binarki),
   * `sprawdz_frontend_js.py` (kontrola ujść DOM XSS w JavaScripcie).
2. **Analiza drzewa składniowego AST (Semgrep) + historia Gita ([`scripts/test_semgrep_z_gitem.sh`](./testy_bezpieczenstwa_aplikacji/scripts/test_semgrep_z_gitem.sh)):**
   * Własne reguły Semgrep ([`.semgrep/reguly_kursu.yml`](./testy_bezpieczenstwa_aplikacji/.semgrep/reguly_kursu.yml)),
   * Tryb `--baseline-commit` (blokowanie wyłącznie **nowo wprowadzonych** luk przy istniejącym długu technicznym) oraz lokalny hook [`.githooks/pre-commit`](./testy_bezpieczenstwa_aplikacji/.githooks/pre-commit),
   * Skanowanie całej historii Gita pod kątem wycieku sekretów przez **Gitleaks**.
3. **Testy dynamiczne (DAST) i środowisko Docker Compose ([`scripts/sprawdz_docker_testy.py`](./testy_bezpieczenstwa_aplikacji/scripts/sprawdz_docker_testy.py)):**
   * Automatyczne sondy HTTP przeciwko działającemu stosowi **Nginx (unprivileged) + FastAPI (non-root)** oraz integracja ze skanerem **OWASP ZAP Baseline**.
4. **Architektura wydawnicza `dev → main` bez duplikacji testów ([`ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md`](./testy_bezpieczenstwa_aplikacji/ARCHITEKTURA_DEV_MAIN_I_DISTROLESS.md)):**
   * **`04_ci_dev_bramki_jakosci.yml` (na gałęziach `dev`, `feat/**`, `fix/**`)** — wykonuje wszystkie 4 bramki jakości i bezpieczeństwa (wraz z generowaniem **SBOM CycloneDX**) dokładnie raz na commit i raportuje tabelę statusów na **Zulipa** (wątek `dev i testy`).
   * **`05_cd_main_distroless_release.yml` (tylko na `main` po scaleniu zielonego PR z `dev`)** — nie powtarza testów, lecz buduje utwardzone obrazy **Distroless** (`gcr.io/distroless/python3-debian13:nonroot` oraz `cgr.dev/chainguard/nginx`), skanuje je przez `trivy image`, publikuje w rejestrze kontenerów, wdraża po SSH kluczem kodowanym w Base64 z automatycznym rollbackiem i wysyła raport wydania na **Zulipa** (wątek `produkcja`).
   * **`06_rollback_production.yml` (`workflow_dispatch`)** — błyskawiczny, 5-sekundowy powrót produkcji do dowolnego wcześniejszego tagu SHA z rejestru bez ponownego budowania kodu.
