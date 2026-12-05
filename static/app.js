// Registers the service worker and shows an "Install PillPal" banner on phones.

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch((err) => console.warn("Service worker not registered:", err));
  });
}

(function installBanner() {
  const banner = document.getElementById("install-banner");
  if (!banner) return;

  const installButton = document.getElementById("install-button");
  const iosHint = document.getElementById("install-ios-hint");
  const dismissButton = document.getElementById("install-dismiss");

  const isInstalled =
    window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  if (isInstalled || localStorage.getItem("pillpal-install-dismissed")) return;

  dismissButton.addEventListener("click", () => {
    banner.hidden = true;
    localStorage.setItem("pillpal-install-dismissed", "1");
  });

  // Android / desktop Chrome and Edge: the browser offers a real install prompt.
  let deferredPrompt = null;
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredPrompt = event;
    installButton.hidden = false;
    banner.hidden = false;
  });
  installButton.addEventListener("click", async () => {
    if (!deferredPrompt) return;
    deferredPrompt.prompt();
    await deferredPrompt.userChoice;
    deferredPrompt = null;
    banner.hidden = true;
  });
  window.addEventListener("appinstalled", () => { banner.hidden = true; });

  // iPhone / iPad: Safari has no install prompt, so explain the steps.
  const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  if (isIos) {
    iosHint.hidden = false;
    banner.hidden = false;
  }
})();
