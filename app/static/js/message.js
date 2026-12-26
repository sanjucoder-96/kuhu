// One sentence and one button, beside the resting koel.
import { ApiError, state, t } from "./api.js";
import { dock } from "./dock.js";
import { h, show } from "./dom.js";
import { garland, sceneNow, stage } from "./scene.js";

/** ``next``: { text, act, look } of the one button. */
export function message(text, next, { kind = "rest", days, note, more } = {}) {
  const bar = dock();
  bar.offer(next);
  show(stage({ kind, bar, look: days ? "home strung" : "home", over: days ? garland(days) : null }, h("h1", {}, text), more, note));
  return bar;
}

/**
 * Something that cannot be done without the server.  When the connection drops, a page says so, and its button tries
 * the very same again for as often as it takes: nobody is left before a screen on which nothing works any more.
 * ``shown`` is called each time that page has been put up.
 */
export async function reach(work, shown = () => {}) {
  for (;;) {
    try {
      return await work();
    } catch (error) {
      if (!(error instanceof ApiError) || (error.status && error.status < 502)) throw error; // the server has answered
      await new Promise((again) => {
        const bar = message(state.words[error.code] || t("offline"), { text: t("again"), act: () => { bar.busy(t("wait")); again(); }, look: "next" }, { kind: sceneNow() }); // the photograph that is here already
        shown();
      });
    }
  }
}
