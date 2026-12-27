
/* Presentation only. Observe existing chat state without changing chat requests. */
(() => {
  const avatar = document.querySelector("#mentorMascot img");
  const badge = document.getElementById("mentorMascot");
  const status = document.getElementById("mentorMascotStatus");
  const typing = document.getElementById("typingIndicator");
  const input = document.getElementById("messageInput");
  const file = document.getElementById("pdfInput");
  const messages = document.getElementById("chatMessages");
  if (!avatar || !badge || !status || !typing || !input || !messages) return;
  const states = {
    idle: ["mentora-heart-alt.png", "Ready to help"],
    listening: ["listening.png", "Listening"],
    reading: ["reading.png", "Reading your attachment"],
    thinking: ["thinking.png", "Thinking"],
    success: ["mentora-jump.png", "Reply ready"]
  };
  const base = new URL(".", avatar.src);
  let successTimer;
  let recentReply = false;
  let wasThinking = false;
  function update() {
    const state = !typing.hidden ? "thinking"
      : file?.files?.length ? "reading"
      : recentReply ? "success"
      : document.activeElement === input && input.value.trim() ? "listening" : "idle";
    if (badge.dataset.state === state) return;
    badge.dataset.state = state;
    // Keep the same mascot visible while the status changes.
    status.textContent = states[state][1];
  }
  new MutationObserver(() => {
    if (!typing.hidden) { wasThinking = true; recentReply = false; }
    else if (wasThinking) {
      wasThinking = false;
      if (messages.lastElementChild?.classList.contains("assistant")) {
        recentReply = true;
        clearTimeout(successTimer);
        successTimer = setTimeout(() => { recentReply = false; update(); }, 2500);
      }
    }
    update();
  }).observe(typing, { attributes: true, attributeFilter: ["hidden"] });
  ["input", "focus", "blur"].forEach(event => input.addEventListener(event, update));
  file?.addEventListener("change", update);
  update();
})();
