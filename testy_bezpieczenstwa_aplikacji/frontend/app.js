/*
 * frontend/app.js — Bezpieczna logika interfejsu użytkownika.
 *
 * Celowo używam tutaj wyłącznie document.createElement() i .textContent
 * zamiast wygodnego, ale niebezpiecznego .innerHTML. Nawet gdyby ktoś wpisał
 * w treści zgłoszenia "<script>alert(1)</script>" albo "<img src=x onerror=...>",
 * przeglądarka potraktuje ten ciąg jak zwykły tekst i nigdy go nie wykona (DOM XSS = 0).
 */

async function sprawdzStanApi() {
  const statusEl = document.getElementById("api-status");
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const data = await resp.json();
    statusEl.textContent = `API aktywne: ${data.aplikacja} (${data.status})`;
  } catch (err) {
    statusEl.textContent = `Brak połączenia z API (${err.message})`;
  }
}

async function zaladujZgloszenia(fraza = "") {
  const listEl = document.getElementById("notes-list");
  const query = fraza ? `?szukaj=${encodeURIComponent(fraza)}` : "";
  const resp = await fetch(`/api/zgloszenia${query}`);
  const elementy = await resp.json();

  listEl.replaceChildren();
  if (!Array.isArray(elementy) || elementy.length === 0) {
    const empty = document.createElement("li");
    empty.className = "note-item";
    empty.textContent = "Brak pasujących zgłoszeń.";
    listEl.appendChild(empty);
    return;
  }

  for (const item of elementy) {
    const li = document.createElement("li");
    li.className = "note-item";

    const top = document.createElement("div");
    top.className = "note-top";

    const title = document.createElement("strong");
    title.textContent = `#${item.id} ${item.tytul}`;

    const badge = document.createElement("span");
    badge.className = `badge badge-${item.priorytet}`;
    badge.textContent = item.priorytet;

    const desc = document.createElement("p");
    desc.className = "note-desc";
    desc.textContent = item.opis;

    top.appendChild(title);
    top.appendChild(badge);
    li.appendChild(top);
    li.appendChild(desc);
    listEl.appendChild(li);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("note-form");
  const searchForm = document.getElementById("search-form");
  const feedback = document.getElementById("form-feedback");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    feedback.textContent = "";

    const tytul = document.getElementById("tytul").value;
    const opis = document.getElementById("opis").value;
    const priorytet = document.getElementById("priorytet").value;

    const resp = await fetch("/api/zgloszenia", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tytul, opis, priorytet }),
    });

    if (resp.ok) {
      form.reset();
      feedback.textContent = "Dodano zgłoszenie bezpiecznie przez API.";
      await zaladujZgloszenia(document.getElementById("szukaj-input").value);
    } else {
      const err = await resp.json().catch(() => ({}));
      feedback.textContent = `Błąd walidacji: ${err.detail || resp.status}`;
    }
  });

  searchForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await zaladujZgloszenia(document.getElementById("szukaj-input").value);
  });

  sprawdzStanApi();
  zaladujZgloszenia();
});
