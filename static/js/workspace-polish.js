/* Shared calendar and navigation controls, layered over the existing workspace. */
(() => {
  const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5m7-7-7 7 7 7"/></svg>';
  const calendar = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16v15H4zM4 10h16M8 3v5m8-5v5"/></svg>';
  const iso = d => [d.getFullYear(), String(d.getMonth()+1).padStart(2,"0"), String(d.getDate()).padStart(2,"0")].join("-");
  const parse = value => {
    const parts = (value || "").split("-").map(Number);
    return parts.length === 3 && parts[0] >= 100 ? new Date(parts[0], parts[1]-1, parts[2]) : null;
  };
  const today = () => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
  let openCalendar = null;
  function enhanceDate(input) {
    const wrap = document.createElement("span");
    wrap.className = "workspace-date";
    input.before(wrap); wrap.append(input);
    const trigger = document.createElement("button");
    trigger.type = "button"; trigger.className = "calendar-trigger";
    trigger.innerHTML = calendar;
    trigger.setAttribute("aria-label", "Open calendar");
    trigger.setAttribute("aria-expanded", "false");
    wrap.append(trigger);
    const panel = document.createElement("div");
    panel.className = "workspace-calendar"; panel.hidden = true;
    panel.setAttribute("role", "dialog"); panel.setAttribute("aria-label", "Choose date");
    wrap.append(panel);
    let month = null;
    function close(focus = false) {
      panel.hidden = true; trigger.setAttribute("aria-expanded", "false");
      if (openCalendar === close) openCalendar = null;
      if (focus) trigger.focus();
    }
    function allowed(d) {
      const value = iso(d);
      return (!input.min || value >= input.min) && (!input.max || value <= input.max);
    }
    function choose(d) {
      if (!allowed(d)) return;
      input.value = iso(d);
      input.dispatchEvent(new Event("input", {bubbles:true}));
      input.dispatchEvent(new Event("change", {bubbles:true}));
      close(true);
    }
    function render(focusDate) {
      panel.replaceChildren();
      const head = document.createElement("div"); head.className = "calendar-heading";
      function nav(text, label, delta) {
        const btn = document.createElement("button"); btn.type = "button";
        btn.textContent = text; btn.setAttribute("aria-label", label);
        btn.onclick = () => { month = new Date(month.getFullYear(), month.getMonth()+delta, 1); render(); panel.querySelector('[aria-label="' + label + '"]')?.focus(); };
        return btn;
      }
      const label = document.createElement("strong");
      label.textContent = month.toLocaleDateString(undefined, {month:"long", year:"numeric"});
      head.append(nav("‹","Previous month",-1), label, nav("›","Next month",1));
      panel.append(head);
      const grid = document.createElement("div"); grid.className = "calendar-grid";
      ["M","T","W","T","F","S","S"].forEach((day, index) => {
        const el = document.createElement("span"); el.className = "calendar-weekday";
        el.textContent = day; el.setAttribute("aria-label", ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][index]);
        grid.append(el);
      });
      const offset = (month.getDay()+6)%7;
      for (let i=0; i<offset; i++) grid.append(document.createElement("span"));
      const count = new Date(month.getFullYear(), month.getMonth()+1, 0).getDate();
      for (let day=1; day<=count; day++) {
        const d = new Date(month.getFullYear(), month.getMonth(), day);
        const btn = document.createElement("button"); btn.type = "button"; btn.textContent = day;
        btn.dataset.date = iso(d); btn.disabled = !allowed(d);
        btn.setAttribute("aria-label", d.toLocaleDateString(undefined, {dateStyle:"full"}));
        btn.setAttribute("aria-pressed", String(input.value === iso(d)));
        if (iso(d) === iso(today())) btn.classList.add("is-today");
        btn.onclick = () => choose(d);
        btn.onkeydown = e => {
          const delta = {ArrowLeft:-1, ArrowRight:1, ArrowUp:-7, ArrowDown:7}[e.key];
          if (!delta) return;
          e.preventDefault();
          const next = new Date(d.getFullYear(), d.getMonth(), d.getDate()+delta);
          if (!allowed(next)) return;
          month = new Date(next.getFullYear(), next.getMonth(), 1); render(next);
        };
        grid.append(btn);
      }
      panel.append(grid);
      const footer = document.createElement("div"); footer.className = "calendar-footer";
      const now = document.createElement("button"); now.type = "button"; now.textContent = "Today";
      now.disabled = !allowed(today()); now.onclick = () => choose(today());
      footer.append(now); panel.append(footer);
      if (focusDate) panel.querySelector('[data-date="' + iso(focusDate) + '"]')?.focus();
    }
    trigger.onclick = () => {
      if (!panel.hidden) { close(true); return; }
      if (openCalendar) openCalendar();
      const selected = parse(input.value) || today();
      month = new Date(selected.getFullYear(), selected.getMonth(), 1);
      panel.hidden = false; trigger.setAttribute("aria-expanded", "true");
      openCalendar = close; render(selected);
    };
    document.addEventListener("click", e => { if (!wrap.contains(e.target)) close(); });
    wrap.addEventListener("keydown", e => {
      if (e.key === "Escape" && !panel.hidden) { e.stopPropagation(); close(true); }
    });
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll('input[type="date"]').forEach(enhanceDate);
    const header = document.querySelector("body > header");
    if (!header) return;
    if (location.pathname === "/") return;
    const existing = header.querySelector(".mentora-header-back");
    const back = existing || document.createElement("a");
    const label = existing?.textContent.replace("←", "").trim() || "Go to previous page or dashboard";
    back.classList.add("workspace-back");
    back.setAttribute("aria-label", label);
    back.title = label;
    back.innerHTML = arrow;
    if (!existing) {
      back.href = "/";
      back.addEventListener("click", e => {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        if (document.referrer && new URL(document.referrer).origin === location.origin && history.length > 1) {
          e.preventDefault(); history.back();
        }
      });
    }
    const left = header.querySelector(".mentora-header-inner") || header;
    left.prepend(back);
  });
})();
