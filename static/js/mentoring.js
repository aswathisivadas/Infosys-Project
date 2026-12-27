function notificationIcon(kind) {
  const paths = {
    message: ["M4 5h16v11H9l-5 4V5z", "M8 9h8M8 12h5"],
    request: ["M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2", "M14 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM20 8v6M17 11h6"],
    chatbot: ["M6 8h12a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-6a3 3 0 0 1 3-3z", "M12 8V4M10 4h4M8 13h.01M16 13h.01M9 17h6"],
    progress: ["M4 19h16M7 15v-4M12 15V7M17 15V4"]
  };
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "notification-icon");
  (paths[kind] || paths.message).forEach((d) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    svg.append(path);
  });
  return svg;
}

let dashboardCheckinUser = null;
let checkinPending = false;
let lastCheckinAttempt = 0;
let notificationRefreshPending = false;
let historyRefreshPending = false;
let lastHistoryHtml = null;

async function requestDashboardCheckins() {
  if (!document.getElementById("view-landing") ||
      typeof currentUser === "undefined" || !currentUser ||
      currentUser.role !== "student" || !currentUser.profile_completed ||
      checkinPending) return;
  const local = new Date(Date.now() + 330 * 60000);
  const monday = new Date(local);
  monday.setUTCDate(local.getUTCDate() - (local.getUTCDay() + 6) % 7);
  const key = currentUser.id + ":" + monday.toISOString().slice(0, 10);
  if (dashboardCheckinUser === key || Date.now() - lastCheckinAttempt < 60000) return;
  checkinPending = true;
  lastCheckinAttempt = Date.now();
  try {
    const response = await fetch("/api/notifications/checkins", { method: "POST" });
    if (response.ok) {
      dashboardCheckinUser = key;
      await refreshMentorInbox();
    }
  } catch (error) {
    console.error("Could not request weekly check-in", error);
  } finally {
    checkinPending = false;
  }
}

async function refreshMentorInbox() {
  requestDashboardCheckins();
  const center = document.getElementById("notification-center");
  if (!center) return;
  const role = document.body.dataset.role ||
    (typeof currentUser !== "undefined" && currentUser ? currentUser.role : null);
  center.hidden = !["student", "faculty"].includes(role);
  if (center.hidden || notificationRefreshPending) return;
  notificationRefreshPending = true;
  try {
    const response = await fetch("/api/notifications", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok || !data.success) return;
    const badge = document.getElementById("notification-badge");
    badge.hidden = !data.total;
    badge.textContent = data.total > 99 ? "99+" : String(data.total);
    document.getElementById("notification-request-dot").hidden = !data.unread_requests && !data.unread_activities;
    center.querySelector("summary").setAttribute("aria-label",
      `Notifications, ${data.unread_messages} unread messages, ${data.unread_requests} request updates · ${data.unread_activities || 0} project updates`);
    document.getElementById("notification-summary").textContent =
      `${data.unread_messages} unread messages · ${data.unread_requests} request updates · ${data.unread_activities || 0} project updates`;
    const list = document.getElementById("notification-list");
    list.replaceChildren();
    if (!data.items.length) {
      const empty = document.createElement("p");
      empty.className = "notification-empty";
      empty.textContent = "You're all caught up.";
      list.append(empty);
    }
    data.items.slice(0, 5).forEach((item) => {
      const link = document.createElement("a");
      link.className = "notification-item" + (item.read ? "" : " is-unread");
      link.href = item.href;
      const title = document.createElement("strong");
      title.textContent = item.title;
      const preview = document.createElement("small");
      preview.textContent = item.preview;
      const content = document.createElement("span");
      content.className = "notification-item-text";
      content.append(title);
      if (item.preview) content.append(preview);
      const time = document.createElement("time");
      time.dateTime = item.created_at;
      time.textContent = item.display_label || "";
      content.append(time);
      link.append(notificationIcon(item.icon || item.type), content);
      if (!item.read && (item.type === "request" || item.type === "activity")) {
        link.addEventListener("click", async (event) => {
          event.preventDefault();
          try {
            await fetch("/api/notifications/seen", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ key: item.key })
            });
          } finally { location.href = item.href; }
        });
      }
      list.append(link);
    });
  } catch (error) {
    console.error("Could not refresh notifications", error);
  } finally {
    notificationRefreshPending = false;
  }
}

async function refreshNotificationHistory() {
  const results = document.getElementById("notification-history-results");
  if (!results || historyRefreshPending || document.hidden || results.contains(document.activeElement)) return;
  historyRefreshPending = true;
  try {
    const url = new URL(location.href);
    url.searchParams.set("fragment", "1");
    const response = await fetch(url, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok || !data.success || data.html === lastHistoryHtml) return;
    lastHistoryHtml = data.html;
    results.innerHTML = data.html;
    results.querySelectorAll("[data-notification-icon]").forEach(slot => {
      slot.replaceChildren(notificationIcon(slot.dataset.notificationIcon));
    });
  } catch (error) {
    console.error("Could not refresh notification history", error);
  } finally {
    historyRefreshPending = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  refreshMentorInbox();
  const menu = document.getElementById("notification-menu");
  menu?.addEventListener("toggle", () => { if (menu.open) refreshMentorInbox(); });
  window.setInterval(() => { refreshMentorInbox(); refreshNotificationHistory(); }, 20000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) { refreshMentorInbox(); refreshNotificationHistory(); }
  });
  document.querySelectorAll("[data-notification-icon]").forEach((slot) => {
    slot.replaceChildren(notificationIcon(slot.dataset.notificationIcon));
  });
  document.addEventListener("click", async (event) => {
    const link = event.target.closest(".history-item");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
        !["request", "activity"].includes(link.dataset.eventType)) return;
    event.preventDefault();
    try {
      await fetch("/api/notifications/seen", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: link.dataset.eventKey })
      });
    } finally { location.href = link.href; }
  });
  refreshNotificationHistory();
  document.addEventListener("click", (event) => {
    const menu = document.getElementById("notification-menu");
    if (menu && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("keydown", (event) => {
    const menu = document.getElementById("notification-menu");
    if (event.key === "Escape" && menu?.open) {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
});
