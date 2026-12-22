(function () {
  const root = document.documentElement;
  const themeButton = document.querySelector(".theme-toggle");
  const savedTheme = localStorage.getItem("bbc-theme");
  if (savedTheme === "dark" || savedTheme === "light") root.dataset.theme = savedTheme;
  if (themeButton) {
    themeButton.addEventListener("click", function () {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      localStorage.setItem("bbc-theme", root.dataset.theme);
    });
  }

  const menuButton = document.querySelector(".menu-toggle");
  const nav = document.querySelector(".main-nav");
  if (menuButton && nav) {
    menuButton.addEventListener("click", function () {
      const open = nav.classList.toggle("nav-open");
      menuButton.setAttribute("aria-expanded", String(open));
      const use = menuButton.querySelector("use");
      if (use) use.setAttribute("href", open ? "#i-close" : "#i-menu");
      document.body.classList.toggle("menu-is-open", open);
    });
    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        nav.classList.remove("nav-open");
        menuButton.setAttribute("aria-expanded", "false");
        document.body.classList.remove("menu-is-open");
      }
    });
  }

  const revealItems = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(function (entries, currentObserver) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          currentObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    revealItems.forEach(function (item) { observer.observe(item); });
  } else {
    revealItems.forEach(function (item) { item.classList.add("is-visible"); });
  }

  document.querySelectorAll(".image-skeleton img").forEach(function (image) {
    if (image.complete) image.parentElement.classList.add("image-loaded");
    else image.addEventListener("load", function () { image.parentElement.classList.add("image-loaded"); }, { once: true });
    image.addEventListener("error", function () { image.parentElement.classList.add("image-error"); }, { once: true });
  });

  document.querySelectorAll("[data-gallery-image]").forEach(function (button) {
    button.addEventListener("click", function () {
      const main = document.querySelector("#detail-main-image");
      if (!main) return;
      main.src = button.dataset.galleryImage;
      document.querySelectorAll(".gallery-thumb").forEach(function (thumb) { thumb.classList.remove("active"); });
      button.classList.add("active");
    });
  });

  document.querySelectorAll("[data-qty-step]").forEach(function (button) {
    button.addEventListener("click", function () {
      const quantity = document.querySelector("#detail-qty");
      if (!quantity) return;
      const next = Number(quantity.value || 1) + Number(button.dataset.qtyStep);
      quantity.value = Math.max(Number(quantity.min || 1), Math.min(Number(quantity.max || 999), next));
    });
  });
})();
