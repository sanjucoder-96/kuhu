// The phone's own "Back" is a button, or a swipe from the edge that a trembling hand also makes by accident.  It goes one
// screen back inside Kuhu instead of out of it.  A visit that is left this way can be continued from the first page.
//
// The browser's history holds one entry for every step away from the start.  A start has no way back: there "Back"
// leaves, as on any other page.
let depth = 0;
let before = null;
let ours = 0; // moves through the history that we have asked for ourselves
const at = () => history.state?.step ?? 0;
const move = (by) => { ours += 1; history.go(by); };

export const steps = () => depth;

/** Say with every new screen how many steps it is away from the start, and what shows the screen before it. */
export function step(away = 0, back = null) {
  depth = away;
  before = back;
  if (at() < away) history.pushState({ step: away }, "");
  else if (at() > away) move(away - at());
}

/** The way back from a screen that must not be left by accident: there is none. */
export const stay = () => move(1);

window.addEventListener("popstate", () => {
  if (ours) ours -= 1;
  else if (at() > depth) move(depth - at()); // "Forward", to a screen that is gone
  else if (at() < depth) {
    const back = before;
    back?.()?.then(() => { if (before === back && at() < depth) stay(); }); // the screen before it could not be fetched
  }
});

// the link that jumps to the main part is no step
document.querySelector(".skip")?.addEventListener("click", (event) => {
  event.preventDefault();
  document.querySelector(event.currentTarget.getAttribute("href"))?.focus();
});
