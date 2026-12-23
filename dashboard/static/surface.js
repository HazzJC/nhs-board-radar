// Shows HTML the page wrote and reports what was clicked: the nearest data-go, by mouse or keyboard.
export default function ({ data, parentElement, setTriggerValue }) {
  let box = parentElement.querySelector(".surface");
  if (!box) {
    box = document.createElement("div");
    box.className = "surface";
    parentElement.appendChild(box);
  }
  if (box.shown !== data.html) {
    // Lists keep their place when something in them is chosen; one that asks for something else starts at the top
    const at = Object.fromEntries([...box.querySelectorAll("[data-keep]")].map((e) => [e.dataset.keep, e.scrollTop]));
    box.innerHTML = data.html;
    box.shown = data.html;
    box.querySelectorAll("[data-keep]").forEach((e) => (e.scrollTop = at[e.dataset.keep] || 0));
  }
  let tip = document.querySelector(".tip");
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "tip";
    document.body.appendChild(tip);
  }
  const hide = () => (tip.style.display = "none");
  const go = (e) => {
    const hit = !e.target.closest("a") && e.target.closest("[data-go]");
    if (!hit) return;
    e.preventDefault();
    hide();
    setTriggerValue("go", hit.dataset.go);
  };
  box.onclick = go;
  box.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && go(e);
  box.onmousemove = (e) => {
    const on = e.target.closest("[data-tip]");
    if (!on) return hide();
    tip.textContent = on.dataset.tip;
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = Math.max(e.clientY - tip.offsetHeight - 10, 4) + "px";
  };
  box.onmouseleave = hide;
  return hide;
}
