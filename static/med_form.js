// Add-medication form: medication name suggestions from the FDA drug list, plus one-tap
// strength buttons. Typing a name by hand still works; suggestions are only a shortcut.

(function () {
  const nameInput = document.getElementById("name");
  const list = document.getElementById("name-suggestions");
  const doseInput = document.getElementById("dose");
  const doseBox = document.getElementById("dose-suggestions");
  if (!nameInput || !list) return;

  const url = nameInput.dataset.suggestUrl;
  let timer = null;
  let lastQuery = "";
  let controller = null;

  function clearSuggestions() {
    list.replaceChildren();
  }

  function describe(drug) {
    const parts = [];
    if (drug.kind === "brand" && drug.generic) parts.push("Brand of " + drug.generic);
    parts.push(drug.rx_otc === "OTC" ? "Over the counter" : drug.rx_otc === "Rx" ? "Prescription" : "Rx or OTC");
    if (drug.forms.length) parts.push(drug.forms[0]);
    return parts.join(" · ");
  }

  function showStrengths(drug) {
    const chips = doseBox.querySelector(".chips");
    chips.replaceChildren();
    drug.strengths.forEach((s) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.textContent = s;
      b.addEventListener("click", () => {
        doseInput.value = s;
        chips.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", String(c === b)));
      });
      chips.appendChild(b);
    });
    doseBox.hidden = drug.strengths.length === 0;
  }

  function choose(drug) {
    nameInput.value = drug.name;
    lastQuery = drug.name.toLowerCase();
    clearSuggestions();
    showStrengths(drug);
    doseInput.focus();
  }

  function render(drugs) {
    clearSuggestions();
    if (!drugs.length) return;
    if (drugs[0].fuzzy) {
      const p = document.createElement("p");
      p.className = "suggest-heading";
      p.textContent = "No exact match. Did you mean:";
      list.appendChild(p);
    }
    drugs.forEach((drug) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "suggestion";
      const name = document.createElement("strong");
      name.textContent = drug.name;
      const info = document.createElement("span");
      info.textContent = describe(drug);
      b.append(name, info);
      b.addEventListener("click", () => choose(drug));
      list.appendChild(b);
    });
  }

  async function lookup(q) {
    if (controller) controller.abort();
    controller = new AbortController();
    try {
      const res = await fetch(url + "?q=" + encodeURIComponent(q), { signal: controller.signal });
      if (!res.ok) return;
      const drugs = await res.json();
      if (nameInput.value.trim().toLowerCase() === q.toLowerCase()) render(drugs);
    } catch (err) {
      if (err.name !== "AbortError") clearSuggestions();  // offline etc.: just typing still works
    }
  }

  nameInput.addEventListener("input", () => {
    const q = nameInput.value.trim();
    doseBox.hidden = true;
    clearTimeout(timer);
    if (q.length < 2 || q.toLowerCase() === lastQuery) {
      clearSuggestions();
      return;
    }
    timer = setTimeout(() => lookup(q), 200);
  });

  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Escape") clearSuggestions();
    if (e.key === "ArrowDown") {
      const first = list.querySelector(".suggestion");
      if (first) { e.preventDefault(); first.focus(); }
    }
  });

  list.addEventListener("keydown", (e) => {
    const items = [...list.querySelectorAll(".suggestion")];
    const i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && i < items.length - 1) { e.preventDefault(); items[i + 1].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); (i > 0 ? items[i - 1] : nameInput).focus(); }
    if (e.key === "Escape") { clearSuggestions(); nameInput.focus(); }
  });
})();
