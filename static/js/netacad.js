(() => {
  const search = document.getElementById("outlineSearch");
  const outline = document.getElementById("courseOutline");
  const outlineTabButtons = document.querySelectorAll("[data-outline-tab]");
  const resources = document.getElementById("resourceOutline");
  const readerScroll = document.getElementById("readerScroll");
  const breadcrumb = document.getElementById("activeBreadcrumb");
  const workspace = document.querySelector(".netacad-workspace");
  const sidebarToggle = document.getElementById("desktopSidebarToggle");

  if (search && outline) {
    search.addEventListener("input", () => {
      const query = search.value.trim().toLowerCase();
      outline.querySelectorAll("[data-outline-item]").forEach((item) => {
        item.hidden = Boolean(query) && !item.textContent.toLowerCase().includes(query);
      });
    });
  }

  outlineTabButtons.forEach((button) => {
    button.addEventListener("click", () => {
      outlineTabButtons.forEach((tab) => tab.classList.remove("active"));
      button.classList.add("active");
      const showResources = button.dataset.outlineTab === "resources";
      outline?.classList.toggle("d-none", showResources);
      resources?.classList.toggle("d-none", !showResources);
    });
  });

  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-mode]").forEach((tab) => tab.classList.remove("active"));
      button.classList.add("active");
      if (button.dataset.mode === "live") {
        document.getElementById("netacadLivePanel")?.classList.remove("d-none");
      } else {
        document.getElementById("netacadLivePanel")?.classList.add("d-none");
      }
    });
  });

  if (sidebarToggle && workspace) {
    sidebarToggle.addEventListener("click", () => workspace.classList.toggle("outline-hidden"));
  }

  const readerThemeToggle = document.getElementById("readerThemeToggle");
  if (readerThemeToggle) {
    readerThemeToggle.addEventListener("click", () => {
      const root = document.documentElement;
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      localStorage.setItem("anzeru-theme", root.dataset.theme);
    });
  }

  let readerSize = 16;
  const applyReaderSize = () => {
    document.querySelectorAll(".netacad-page").forEach((page) => page.style.fontSize = `${readerSize}px`);
  };
  document.getElementById("fontDecrease")?.addEventListener("click", () => {
    readerSize = Math.max(14, readerSize - 1);
    applyReaderSize();
  });
  document.getElementById("fontIncrease")?.addEventListener("click", () => {
    readerSize = Math.min(20, readerSize + 1);
    applyReaderSize();
  });

  if ("IntersectionObserver" in window && readerScroll) {
    const pages = document.querySelectorAll(".netacad-page");
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (!visible) return;
      const page = visible.target;
      if (breadcrumb) breadcrumb.textContent = page.dataset.title;
      document.querySelectorAll(".netacad-sublesson").forEach((link) => link.classList.remove("active"));
      const active = document.querySelector(`.netacad-sublesson[href*="lesson/${page.dataset.sublessonId}"]`);
      active?.classList.add("active");
    }, { root: readerScroll, threshold: [0.35, 0.6] });
    pages.forEach((page) => observer.observe(page));
  }
})();
