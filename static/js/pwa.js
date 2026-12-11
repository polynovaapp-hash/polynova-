(() => {
  const themeMeta = document.querySelector('meta[name="theme-color"]');
  if (themeMeta) {
    const themeColor = getComputedStyle(document.documentElement)
      .getPropertyValue("--brand-dark-green").trim();
    if (themeColor) themeMeta.setAttribute("content", themeColor);
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/service-worker.js", { scope: "/" })
        .catch(() => {
          // The site remains usable when offline storage is unavailable or disallowed.
        });
    }, { once: true });
  }
})();
