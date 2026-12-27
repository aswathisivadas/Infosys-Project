(() => {
  const container = document.querySelector(".chat-container");
  const toggle = document.getElementById("chatSidebarToggle");
  const close = document.querySelector(".chat-sidebar-close");
  const backdrop = document.querySelector(".chat-sidebar-backdrop");
  if (!container || !toggle || !close || !backdrop) return;
  const wide = window.matchMedia("(min-width: 950px)");
  function setOpen(open, restoreFocus = false) {
    container.classList.toggle("sidebar-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    backdrop.hidden = !open;
    if (open) close.focus();
    else if (restoreFocus) toggle.focus();
  }
  toggle.addEventListener("click", () => setOpen(true));
  close.addEventListener("click", () => setOpen(false, true));
  backdrop.addEventListener("click", () => setOpen(false, true));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && container.classList.contains("sidebar-open")) setOpen(false, true);
  });
  document.getElementById("newChatButton")?.addEventListener("click", () => {
    if (container.classList.contains("sidebar-open")) setOpen(false);
  });
  document.getElementById("chatSessionList")?.addEventListener("click", event => {
    if (event.target.closest("button") && container.classList.contains("sidebar-open")) setOpen(false);
  });
  wide.addEventListener("change", () => setOpen(false));
})();
