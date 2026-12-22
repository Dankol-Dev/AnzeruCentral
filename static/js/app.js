const themeKey = "anzeru-theme";
const root = document.documentElement;
const themeToggle = document.getElementById("themeToggle");
const themeIcon = themeToggle ? themeToggle.querySelector("i") : null;
const savedTheme = localStorage.getItem(themeKey);
const initialTheme = savedTheme || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

function setTheme(theme, save = false) {
  const isDark = theme === "dark";
  root.dataset.theme = isDark ? "dark" : "light";
  if (themeToggle && themeIcon) {
    const label = isDark ? "Switch to light mode" : "Switch to dark mode";
    themeToggle.setAttribute("aria-label", label);
    themeToggle.setAttribute("aria-pressed", String(isDark));
    themeToggle.title = label;
    themeIcon.className = isDark ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
  }
  if (save) localStorage.setItem(themeKey, isDark ? "dark" : "light");
}

setTheme(initialTheme);

if (themeToggle) {
  themeToggle.addEventListener("click", () => {
    setTheme(root.dataset.theme === "dark" ? "light" : "dark", true);
  });
}

const search = document.querySelector('input[aria-label="Search"]');
if (search) {
  search.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !search.value.trim()) event.preventDefault();
  });
  const searchForm = search.closest("form");
  if (searchForm && searchForm.dataset.publicSearch === "true") {
    searchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const query = search.value.trim();
      const nextUrl = query ? `/search?q=${encodeURIComponent(query)}` : "/search";
      window.location.assign(`/login?next=${encodeURIComponent(nextUrl)}`);
    });
  }
}

document.querySelectorAll(".subject-card-img img").forEach((image) => {
  const markLoaded = () => image.classList.add("is-loaded");
  const removeFailedImage = () => image.remove();
  if (image.complete) {
    if (image.naturalWidth > 0) markLoaded();
    else removeFailedImage();
  } else {
    image.addEventListener("load", markLoaded, { once: true });
    image.addEventListener("error", removeFailedImage, { once: true });
  }
});
