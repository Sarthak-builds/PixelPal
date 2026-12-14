// Wizard helpers: small, no framework. Buttons opt in with data attributes.
// Print opens the browser print dialog. Copy puts the text of the target element on the clipboard.
// No inline scripts: the CSP forbids them, so every button is wired here.

function setMessage(text) {
  const box = document.getElementById("setup-message");
  if (box) box.textContent = text;
}

async function copyTarget(id) {
  const source = document.getElementById(id);
  if (!source || !navigator.clipboard) {
    setMessage("Copy is not available. Select the code and copy it by hand.");
    return;
  }
  try {
    await navigator.clipboard.writeText(source.textContent.trim());
    setMessage("Copied.");
  } catch (error) {
    setMessage("Copy failed. Select the code and copy it by hand.");
  }
}

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-print], [data-copy-target]");
  if (!button) return;
  if (button.hasAttribute("data-print")) {
    window.print();
    return;
  }
  copyTarget(button.dataset.copyTarget);
});
