(() => {
  let saved = null;
  try {
    saved = localStorage.getItem("macro-rescue-theme");
  } catch {
    saved = null;
  }
  if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
})();
