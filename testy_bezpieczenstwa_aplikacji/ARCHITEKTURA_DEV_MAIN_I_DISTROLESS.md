# Architektura Wydawnicza `dev → main` bez duplikacji testów, Obrazy Distroless i Auto-Rollback

**Koło Naukowe DevOps & Virtualization Lab (WSKZ)**  
Dokumentacja inżynierska rozbudowanego wzorca DevSecOps CI/CD zaimplementowanego w katalogu `testy_bezpieczenstwa_aplikacji/`.

---

## 1. Dlaczego klasyczne pipeline'y CI/CD marnują zasoby i czas?

W większości początkujących konfiguracji GitHub Actions lub Forgejo Actions ten sam zestaw testów jest uruchamiany **trzykrotnie** dla tej samej zmiany kodu:
1. Pierwszy raz przy `git push origin dev` (lub `feat/...`),
2. Drugi raz przy otwarciu Pull Requesta `dev → main` (`on: pull_request`),
3. Trzeci raz chwilę później po kliknięciu *Merge Pull Request* na gałęzi `main` (`on: push: branches: [main]`).

Przy cięższych skanerach bezpieczeństwa (Semgrep AST, Gitleaks, Trivy SCA/SBOM, budowanie obrazów) oznacza to **3× dłuższy czas oczekiwania** i niepotrzebne obciążenie runnera (np. kontenera `CT 100` na Proxmoxie).

---

## 2. Nasze rozwiązanie: Rozdzielenie potoków `CI (dev)` oraz `CD (main)`

W plikach [`04_ci_dev_bramki_jakosci.yml`](./.github/workflows/04_ci_dev_bramki_jakosci.yml), [`05_cd_main_distroless_release.yml`](./.github/workflows/05_cd_main_distroless_release.yml) oraz [`06_rollback_production.yml`](./.github/workflows/06_rollback_production.yml) rozdzieliliśmy odpowiedzialność na trzy dedykowane potoki:

```mermaid
flowchart TB
    subgraph DEV ["1. Gałęzie robocze: dev / feat/* / fix/* (04_ci_dev_bramki_jakosci.yml)"]
        PushDev["👨‍💻 git push origin dev"] --> Gate1["1a. Pytest + Ruff + Bandit"]
        PushDev --> Gate2["1b. Kontrola DOM-XSS + Local DAST"]
        PushDev --> Gate3["2. Semgrep AST + Gitleaks (fetch-depth: 0)"]
        Gate1 & Gate2 --> Gate4["3. Trivy SCA + Dockerfile Config + SBOM CycloneDX"]
        Gate1 & Gate2 & Gate3 & Gate4 --> ZulipDev["💬 Zulip: wątek 'dev i testy'<br/>Tabela 4 bramek + link do utworzenia PR"]
    end

    ZulipDev -->|"Status commita dziedziczy się w PR<br/>(0s czekania!)"| PR["🔀 Pull Request: dev → main"]

    subgraph PROD ["2. Gałąź produkcyjna: main (05_cd_main_distroless_release.yml)"]
        PR -->|"Merge PR"| BuildDistroless["📦 Budowa obrazów Distroless<br/>(Google Distroless Python + Chainguard Nginx)"]
        BuildDistroless --> TrivyImage["🛡️ Trivy Image Gate<br/>(0 HIGH/CRITICAL)"]
        TrivyImage --> Registry["🐳 Push do Container Registry<br/>(:short_sha oraz :latest)"]
        Registry --> SSHDeploy["🔑 SSH Deploy (Base64 Key + forced command)<br/>docker compose pull + healthcheck + auto-rollback"]
        SSHDeploy --> ZulipProd["🚀 Zulip: wątek 'produkcja'<br/>Raport wydania lub alarm"]
    end
```

### Kluczowe zalety tego podejścia:
1. **Zero duplikacji testów:** kiedy tworzysz Pull Request `dev → main`, serwer Git (GitHub / Forgejo) widzi już zielony status ostatniego commita z gałęzi `dev`. Nie trzeba odpalać `on: pull_request`, a po scaleniu do `main` potok produkcyjny przechodzi od razu do budowy artefaktów wydaniowych.
2. **Serwer produkcyjny nigdy nie kompiluje kodu:** maszyna docelowa (np. `LXC 101`) nie przechowuje repozytorium Git ani kompilatorów — pobiera wyłącznie gotowe, przeskanowane i otagowane hashem SHA (`:<short_sha>`) obrazy z rejestru.
3. **Porządek komunikacyjny na Zulipie:**
   * Codzienne testy z gałęzi `dev` wpadają do osobnego wątku **`dev i testy`** (z tabelą 4 bramek i gotowym linkiem *Utwórz PR `dev` → `main`*),
   * Komunikaty wdrożeń produkcyjnych i ewentualnych rollbacków trafiają do czystego wątku **`produkcja`**.

---

## 3. Obrazy Distroless i Chainguard — dlaczego warto wyeliminować `/bin/sh`?

Tradycyjny obraz `python:3.12` lub `nginx:latest` zawiera pełny system Debian/Alpine: powłokę `/bin/sh`, `bash`, `curl`, `apt`/`apk` oraz dziesiątki bibliotek systemowych. Jeśli atakujący znajdzie lukę w aplikacji (np. RCE), może uruchomić powłokę i pobrać złośliwe narzędzia.

W naszych plikach produkcyjnych zastosowaliśmy **Multi-Stage Build z obrazami Distroless**:
* **[`docker/backend.Distroless.Dockerfile`](./docker/backend.Distroless.Dockerfile):**
  * Etap `builder` (`python:3.13-slim-trixie`) instaluje pakiety do `/opt/site-packages`,
  * Etap `test` pozwala uruchomić testy (`docker build --target test`), ale nigdy nie trafia na produkcję,
  * Etap `runtime` bazuje na **`gcr.io/distroless/python3-debian13:nonroot`** (`USER 65532`). W obrazie nie ma nawet `/bin/sh`!
  * **Ważny detal techniczny (`HEALTHCHECK`):** ponieważ w Distroless nie istnieje powłoka `/bin/sh`, instrukcja `HEALTHCHECK CMD curl ...` nie zadziała. Zamiast tego używamy formy tablicowej (*exec form*) wywołującej bezpośrednio interpreter Pythona:
    ```dockerfile
    HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
        CMD ["/usr/bin/python3.13", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
    ```
* **[`docker/frontend.Chainguard.Dockerfile`](./docker/frontend.Chainguard.Dockerfile):**
  * Bazuje na **`cgr.dev/chainguard/nginx`** (Wolfi OS, `USER 65532`, zero znanych podatności CVE).

---

## 4. Bezpieczne wdrożenie po SSH: Base64, `authorized_keys` i Auto-Rollback

W potoku CD ([`05_cd_main_distroless_release.yml`](./.github/workflows/05_cd_main_distroless_release.yml)) zastosowaliśmy trzy praktyczne zabezpieczenia produkcyjne:

### 4.1. Kodowanie klucza prywatnego SSH w Base64 (`DEPLOY_SSH_KEY_B64`)
Wklejanie wieloliniowego klucza prywatnego OpenSSH bezpośrednio do sekretów CI lub zmiennych środowiskowych często prowadzi do błędu `Load key: error in libcrypto` (przez obcięcie końcowego znaku nowej linii lub konwersję CRLF).
* **Rozwiązanie:** przed wklejeniem do sekretów kodujemy klucz w jedną linię Base64:
  ```bash
  base64 -w0 ~/.ssh/id_ed25519_deploy
  ```
* W potoku CI odtwarzamy go bezstratnie:
  ```bash
  printf "%s" "$DEPLOY_SSH_KEY_B64" | base64 -d > ~/.ssh/deploy_ed25519
  chmod 600 ~/.ssh/deploy_ed25519
  ```

### 4.2. Ograniczenie klucza SSH na serwerze docelowym (`command="..."`)
Na serwerze produkcyjnym w pliku `~/.ssh/authorized_keys` klucz używany przez runner CI jest ograniczony do jednego skryptu ([`scripts/deploy-production-host.sh.example`](./scripts/deploy-production-host.sh.example)):
```text
command="/usr/local/bin/deploy-app.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty ssh-ed25519 AAAA... runner-ci
```
Runner przekazuje przez SSH wyłącznie 7-znakowy hash commita (`ssh root@host "${SHORT_SHA}"`). Skrypt na serwerze weryfikuje go wyrażeniem regularnym `^[0-9a-f]{7,40}$`, pobiera obrazy z rejestru, przełącza kontenery, sprawdza `/api/health`, a **w razie niepowodzenia automatycznie przywraca poprzedni działający tag (`AUTO-ROLLBACK`)**.

### 4.3. Ręczny Rollback w 5 sekund (`06_rollback_production.yml`)
Jeśli po wdrożeniu zauważysz błąd logiczny i chcesz natychmiast cofnąć produkcję do wcześniejszej wersji:
1. Wchodzisz w zakładkę **Actions → `06 - Production Rollback / Manual Deploy`**,
2. Klikasz **Run workflow** i wpisujesz 7-znakowy tag SHA poprzedniego obrazu z zakładki **Packages**,
3. Serwer w kilka sekund przełącza kontenery na gotowy obraz z rejestru bez ponownego budowania projektu i wysyła raport `⏪ Rollback` na Zulipa.
