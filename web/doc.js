const $ = (id) => document.getElementById(id);
try {
  const data = JSON.parse(sessionStorage.getItem("example"));
  if (data) {
    $("requestJSON").textContent = JSON.stringify(data.request, null, 2);
    $("responseJSON").textContent = JSON.stringify(data.response, null, 2);
    $("lastLink").hidden = $("exchange").hidden = false;
  }
} catch {
  /* The public guide can be used without browser storage. */
}
for (const pre of document.querySelectorAll("pre")) {
  pre.tabIndex = 0;
  const button = document.createElement("button");
  button.textContent = "Copy";
  button.className = "copy";
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(pre.textContent);
      button.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(pre);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      button.textContent = "Selected";
    }
    setTimeout(() => {
      button.textContent = "Copy";
    }, 1800);
  };
  const wrapper = document.createElement("div");
  wrapper.className = "snippet";
  pre.before(wrapper);
  wrapper.append(button, pre);
}
$("run").onclick = async () => {
  if ($("run").ariaDisabled === "true") return;
  $("run").ariaDisabled = "true";
  $("replyTitle").textContent = "Checking h7 → h8…";
  try {
    const response = await fetch("/v1/play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: $("practice").textContent,
      signal: AbortSignal.timeout(12000),
    });
    const data = await response.json();
    $("replyTitle").textContent = "Live response · HTTP " + response.status;
    $("reply").textContent = JSON.stringify(data, null, 2);
  } catch {
    $("replyTitle").textContent = "Could not reach the engine. Try again.";
    $("reply").textContent = "No response received.";
  } finally {
    $("run").ariaDisabled = "false";
    $("replyTitle").scrollIntoView({ block: "center" });
  }
};
const links = [...document.querySelectorAll('nav a[href^="#"]')];
function highlight() {
  const active =
    scrollY + innerHeight >= document.documentElement.scrollHeight - 2
      ? links.filter((a) => !a.hidden).at(-1)
      : links
          .filter(
            (a) =>
              !a.hidden && $(a.hash.slice(1)).getBoundingClientRect().top < 120,
          )
          .at(-1) || links[0];
  for (const a of links)
    a.setAttribute("aria-current", a === active ? "location" : "false");
}
addEventListener("scroll", highlight, { passive: true });
highlight();
