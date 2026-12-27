
/* Visual cues only. Existing chat and generation handlers remain in control. */
(() => {
  const base = new URL("../mascot/", document.currentScript.src);
  const asset = name => new URL(name, base).href;
  const fab = document.getElementById("mentor-fab");
  const image = fab?.querySelector("img");
  const popup = document.getElementById("mentor-popup");
  let sleepTimer, pose = "";
  function setPose(next) {
    if (!image || pose === next) return;
    pose = next;
    fab.dataset.pose = next;
    image.src = asset({sleeping:"sleeping.png", awake:"mentora-heart.png", working:"thinking.png", excited:"mentora-jump.png"}[next]);
  }
  function working() {
    return [...document.querySelectorAll(".mentora-generation-art, .generate-document:disabled, button:disabled")]
      .some(el => el.getClientRects().length && (el.classList.contains("mentora-generation-art") ||
        /generat|preparing|building/i.test(el.textContent)));
  }
  function rest() {
    clearTimeout(sleepTimer);
    if (working()) { setPose("working"); return; }
    setPose("awake");
    if (popup?.hidden !== false) sleepTimer = setTimeout(() => setPose("sleeping"), 30000);
  }
  if (fab && image) {
    rest();
    fab.addEventListener("pointerenter", () => { clearTimeout(sleepTimer); setPose("excited"); });
    fab.addEventListener("pointerleave", rest);
    fab.addEventListener("focus", rest);
    fab.addEventListener("blur", rest);
    fab.addEventListener("click", rest);
    if (popup) new MutationObserver(rest).observe(popup, {attributes:true, attributeFilter:["hidden"]});
  }
  const docButton = document.querySelector(".generate-document");
  let docArt;
  if (docButton) {
    docArt = document.createElement("span");
    docArt.className = "mentora-doc-generation";
    docArt.hidden = true;
    docArt.setAttribute("aria-hidden", "true");
    const img = document.createElement("img");
    img.src = asset("thinking.png"); img.alt = "";
    docArt.append(img);
    docButton.after(docArt);
  }
  let pending = false;
  function refresh() {
    pending = false;
    if (docArt) docArt.hidden = !docButton.disabled;
    if (fab) {
      if (working()) { clearTimeout(sleepTimer); setPose("working"); }
      else if (pose === "working") {
        setPose("excited");
        clearTimeout(sleepTimer);
        sleepTimer = setTimeout(rest, 2000);
      }
    }
  }
  const observer = new MutationObserver(() => {
    if (!pending) { pending = true; requestAnimationFrame(refresh); }
  });
  observer.observe(document.body, {subtree:true, childList:true, attributes:true, attributeFilter:["disabled","class"]});
  refresh();
})();
