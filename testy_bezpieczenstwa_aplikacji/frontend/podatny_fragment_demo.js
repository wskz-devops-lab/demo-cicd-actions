/*
 * NIEPODPIĘTY FRAGMENT DYDAKTYCZNY — przykład podatności DOM XSS dla Semgrepa.
 *
 * Tego pliku nie ładuję w `index.html`. Pokazuję w nim, jak nasza własna reguła
 * Semgrep (`.semgrep/reguly_kursu.yml`) potrafi wyłapać błąd także po stronie
 * frontendu (JavaScript), gdy ktoś wstawia dane z URL przez `.innerHTML`.
 */

function niebezpiecznePowitanieDemo() {
  const params = new URLSearchParams(window.location.search);
  const komunikat = params.get("komunikat") || "";
  const baner = document.getElementById("api-status");
  if (baner) {
    // Błąd DOM XSS: surowa wartość trafia bezpośrednio do parsera HTML!
    baner.innerHTML = "Komunikat: " + komunikat;
  }
}
