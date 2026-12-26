// Taps from hands that shake.
//
// A browser drops a tap when the finger slides off the button before it lifts, and counts a
// trembling double contact as two taps.  Both are common with tremor, so:
//   - a press that began on a button counts if it ends near that button, soon enough;
//   - a second tap in the same place within a moment is ignored, also on the screen that follows.
const NEAR = 44; // CSS pixels around the button, about 7 mm
const LONGEST = 2500; // a slow press is still a press
const PAUSE = 450;
const SAME_PLACE = 80;

export function steadyTaps(root = document) {
  let press = null;
  let last = { at: -Infinity, x: 0, y: 0 };
  let mine = false;
  let lifted = null;
  const target = (node) => node?.closest?.("button, a[href], label.tick, summary, #notice");

  root.addEventListener("pointerdown", (e) => {
    press = e.isPrimary && e.pointerType !== "mouse" ? { on: target(e.target), at: e.timeStamp } : null;
  }, true);
  root.addEventListener("pointercancel", () => { press = null; }, true);
  root.addEventListener("pointerup", (e) => {
    const began = press;
    press = null;
    if (!began?.on || began.on.disabled || !began.on.isConnected || e.timeStamp - began.at > LONGEST) return;
    if (target(document.elementFromPoint(e.clientX, e.clientY)) === began.on) return; // the browser will send its own click
    const box = began.on.getBoundingClientRect();
    const away = Math.hypot(Math.max(box.left - e.clientX, 0, e.clientX - box.right), Math.max(box.top - e.clientY, 0, e.clientY - box.bottom));
    if (away > NEAR) return;
    mine = true;
    lifted = { x: e.clientX, y: e.clientY };
    began.on.click();
    mine = false;
  }, true);
  root.addEventListener("click", (e) => {
    if (!target(e.target)) return;
    // e.detail is 0 for the keyboard, for screen readers and for our own click above
    if (e.detail === 0 && !mine) return;
    const [x, y] = mine ? [lifted.x, lifted.y] : [e.clientX, e.clientY];
    if (e.timeStamp - last.at < PAUSE && Math.hypot(x - last.x, y - last.y) < SAME_PLACE) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
    last = { at: e.timeStamp, x, y }; // also after an ignored tap: a tremor is a whole run of them
  }, true);
}
