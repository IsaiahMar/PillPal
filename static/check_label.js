// Pill bottle check: read the label photo ON THE PHONE with Tesseract.js, then send only the
// text to PillPal, which compares it with the patient's medications (drugdata/labelcheck.py).

(function () {
  const root = document.getElementById("label-check");
  if (!root) return;

  const input = document.getElementById("label-photo");
  const preview = document.getElementById("label-preview");
  const status = document.getElementById("check-status");
  const resultBox = document.getElementById("check-result");
  const takeForm = document.getElementById("take-form");
  const MAX_SIDE = 1800;   // phone photos are huge; this size is plenty for reading text

  let workerPromise = null;
  let progressLabel = "";

  function setStatus(text) { status.textContent = text; }

  function getWorker() {
    if (!workerPromise) {
      if (!window.Tesseract) {
        return Promise.reject(new Error("The label reader couldn't load. Check your internet connection."));
      }
      setStatus("Getting the label reader ready… (the first time takes a little while)");
      workerPromise = Tesseract.createWorker("eng", 1, {
        logger: (m) => {
          if (m.status === "recognizing text") {
            setStatus(`${progressLabel} ${Math.round(m.progress * 100)}%`);
          }
        },
      });
    }
    return workerPromise;
  }

  // Shrink and convert to grayscale: faster, and usually easier to read.
  async function prepare(file) {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const ctx = canvas.getContext("2d");
    ctx.filter = "grayscale(1) contrast(1.3)";
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function times(med) {
    return med.times.length ? med.times.join(", ") : "no set time";
  }

  // The patient's own photo of the pill, so they can compare it with what's in the bottle.
  function appendPillReference(card, med) {
    if (!med.photo_url && !med.imprint) return;
    const fig = el("figure", "pill-reference");
    if (med.photo_url) {
      const img = el("img");
      img.src = med.photo_url;
      img.alt = `Your photo of the ${med.name} pill`;
      fig.append(img);
    }
    const caption = el("figcaption", null, `Your ${med.name} pill should look like this.`);
    if (med.imprint) caption.append(el("span", "imprint-line", ` It's marked "${med.imprint}".`));
    fig.append(caption);
    card.append(fig);
  }

  function render(r) {
    resultBox.replaceChildren();
    if (takeForm) takeForm.hidden = true;
    const expected = r.expected;
    const card = el("div", "check-card");
    let ok = false;

    if (r.status === "match") {
      const m = r.matched;
      const warnings = [];
      if (r.extra_drugs.length) {
        warnings.push(`This label also lists ${r.extra_drugs.join(", ")}. Your PillPal list only has ${m.name}. ` +
                      "It may be a different (combination) medicine. Check with your pharmacist before taking it.");
      }
      if (r.strength_ok === false) {
        warnings.push(`The label says ${r.label_strengths.join(" / ")}, but your schedule says ${m.dose}. ` +
                      "Check with your pharmacist before taking it.");
      }
      if (warnings.length) {
        card.classList.add("check-warn");
        card.append(el("h2", null, `⚠️ Careful: this says ${m.name}, but something doesn't match`));
        warnings.forEach((w) => card.append(el("p", null, w)));
      } else {
        ok = true;
        card.classList.add("check-ok");
        card.append(el("h2", null, expected ? `✅ This is your ${m.name}` : `✅ This is your ${m.name} ${m.dose}`));
        if (r.strength_ok === true) card.append(el("p", null, `Strength matches: ${m.dose}.`));
        else card.append(el("p", null, `I couldn't read the strength. Check that the label says ${m.dose}.`));
        if (!expected) card.append(el("p", null, `You take it at: ${times(m)}.`));
        if (!expected) appendPillReference(card, m);
      }
    } else if (r.status === "different_med") {
      card.classList.add("check-warn");
      card.append(el("h2", null, `⚠️ Wrong bottle: this is your ${r.matched.name}`));
      card.append(el("p", null, `You're looking for ${expected.name}. Don't take this one now.`));
      card.append(el("p", null, `${r.matched.name} is taken at: ${times(r.matched)}.`));
    } else if (r.status === "not_on_list") {
      card.classList.add("check-warn");
      card.append(el("h2", null, `⚠️ This looks like ${r.fda_name}`));
      card.append(el("p", null, expected
        ? `That isn't ${expected.name}, and it isn't on your PillPal list. Don't take it in place of ${expected.name}.`
        : "It isn't on your PillPal list. If your doctor prescribed it, add it on the Add page."));
    } else {
      card.classList.add("check-unknown");
      card.append(el("h2", null, "❓ I couldn't find a medication name"));
      card.append(el("p", null, "Try again in good light. Hold the bottle steady so the name fills the photo, and avoid glare."));
    }

    resultBox.append(card);
    if (ok && takeForm) takeForm.hidden = false;
    setStatus("");
    card.scrollIntoView({ behavior: "smooth", block: "center" });   // on phones it's below the photo
  }

  async function check(file) {
    resultBox.replaceChildren();
    if (takeForm) takeForm.hidden = true;
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
    try {
      const [worker, canvas] = await Promise.all([getWorker(), prepare(file)]);
      progressLabel = "Reading the label…";
      setStatus(progressLabel);
      const { data } = await worker.recognize(canvas);
      setStatus("Checking it against your medications…");
      const res = await fetch(root.dataset.checkUrl, {
        method: "POST",
        body: new URLSearchParams({ text: data.text, med_id: root.dataset.medId, csrf_token: root.dataset.csrf }),
      });
      if (!res.ok) throw new Error("PillPal couldn't check the label. Please try again.");
      render(await res.json());
    } catch (err) {
      workerPromise = window.Tesseract ? workerPromise : null;
      setStatus(err.message || "Something went wrong. Please try again.");
    } finally {
      input.value = "";      // so taking another photo of the same bottle works
    }
  }

  input.addEventListener("change", () => {
    if (input.files && input.files[0]) check(input.files[0]);
  });
})();
