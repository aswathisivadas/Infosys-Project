(() => {
  const defaults = { theme: "dark", size: "standard", font: "modern", density: "compact" };
  const choices = {
    theme: ["dark", "light", "system"], size: ["small", "standard", "large"],
    font: ["modern", "system", "serif"], density: ["compact", "comfortable"]
  };
  const systemTheme = window.matchMedia("(prefers-color-scheme: light)");
  let settings = { ...defaults };
  function read() {
    try {
      const saved = JSON.parse(localStorage.getItem("mentoraAppearance") || "{}");
      settings = { ...defaults };
      Object.keys(defaults).forEach(key => {
        if (choices[key].includes(saved[key])) settings[key] = saved[key];
      });
    } catch { settings = { ...defaults }; }
  }
  function apply() {
    const root = document.documentElement;
    root.dataset.theme = settings.theme === "system" ? (systemTheme.matches ? "light" : "dark") : settings.theme;
    root.dataset.size = settings.size;
    root.dataset.font = settings.font;
    root.dataset.density = settings.density;
    document.querySelectorAll("[data-theme-toggle]").forEach(button => {
      const label = root.dataset.theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
      button.setAttribute("aria-label", label);
      button.title = label;
    });
    document.querySelectorAll("[data-appearance]").forEach(control => {
      control.value = settings[control.dataset.appearance];
    });
    document.querySelectorAll("[data-appearance-key]").forEach(button => {
      button.setAttribute("aria-pressed", String(settings[button.dataset.appearanceKey] === button.dataset.appearanceValue));
    });
  }
  read();
  apply();
  document.addEventListener("DOMContentLoaded", () => {
    apply();
    document.querySelectorAll("[data-theme-toggle]").forEach(button => {
      button.addEventListener("click", () => {
        settings.theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        try { localStorage.setItem("mentoraAppearance", JSON.stringify(settings)); } catch {}
        apply();
      });
    });
    document.querySelectorAll("[data-appearance-key]").forEach(button => {
      button.addEventListener("click", () => {
        const key = button.dataset.appearanceKey;
        const value = button.dataset.appearanceValue;
        if (!choices[key]?.includes(value)) return;
        settings[key] = value;
        try { localStorage.setItem("mentoraAppearance", JSON.stringify(settings)); } catch {}
        apply();
      });
    });
    document.querySelectorAll("[data-appearance]").forEach(control => {
      control.addEventListener("change", () => {
        const key = control.dataset.appearance;
        if (!choices[key]?.includes(control.value)) return;
        settings[key] = control.value;
        try { localStorage.setItem("mentoraAppearance", JSON.stringify(settings)); } catch {}
        apply();
      });
    });
    document.querySelectorAll(".appearance-settings").forEach(panel => {
      const trigger = panel.querySelector(".settings-trigger");
      const dialog = panel.querySelector(".settings-dialog");
      if (!trigger || !dialog) return;
      trigger.addEventListener("click", async () => {
        dialog.showModal();
        try {
          const response = await fetch("/api/auth/current-user", { cache: "no-store" });
          const data = await response.json();
          panel.querySelectorAll("[data-settings-account]").forEach(section => { section.hidden = !data.user; });
          const profile = panel.querySelector("[data-settings-profile]");
          if (profile) profile.href = data.user?.role === "faculty" ? "/faculty/profile" : "/?workspace=profile";
        } catch {
          panel.querySelectorAll("[data-settings-account]").forEach(section => { section.hidden = true; });
        }
      });
      panel.querySelector(".settings-close")?.addEventListener("click", () => dialog.close());
      dialog.addEventListener("click", event => {
        if (event.target === dialog) dialog.close();
      });
      dialog.addEventListener("close", () => trigger.focus());
    });
  });
  window.addEventListener("storage", event => {
    if (event.key === "mentoraAppearance") { read(); apply(); }
  });
  systemTheme.addEventListener("change", apply);
})();
