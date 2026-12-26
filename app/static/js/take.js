// One recording: listen, then send.  A finished recording is never lost to a bad connection:
// it stays here until the server has answered, and its number keeps it from counting twice.
import { ApiError, call, state, t } from "./api.js";
import { tell } from "./dom.js";
import { follower, MicError, record } from "./mic.js";
import { hush } from "./sound.js";

const number = () => crypto.randomUUID?.() ?? [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");

/**
 * ui: { dock, line } where ``line`` is the live text; gone(): the person has left this screen.
 * Returns the server's answer, or null when there is nothing to show (the person was told why).
 */
export async function capture(path, { dock, line, gone = () => false }, { onLevel = () => null, range = null, stopper, busy, ...options } = {}) {
  hush();
  stopper ??= new AbortController();
  line.textContent = t("get_ready");
  const draw = dock.listen(() => stopper.abort(), range);
  const follow = follower();
  let take;
  try {
    take = await record({
      ...options, signal: stopper.signal,
      onReady: () => (line.textContent = t("listening")),
      onLevel: (level, voice) => {
        const strength = follow(level, voice);
        draw(level, voice, strength);
        const over = onLevel(level, voice, strength) === "over";
        const words = t(over ? "too_strong_live" : "listening");
        if (line.textContent !== words) line.textContent = words;
      },
    });
  } catch (error) {
    if (!(error instanceof MicError)) throw error;
    if (!gone()) tell(t(error.message));
    return null;
  } finally {
    line.textContent = "";
  }
  return gone() ? null : send(path, take, { dock, gone, busy });
}

async function send(path, take, { dock, gone, busy }) {
  const query = new URLSearchParams({ take: number(), processing: take.processing, device: take.device.slice(0, 380), clipped: take.clipped.toFixed(6), interrupted: take.interrupted });
  const address = `${path}${path.includes("?") ? "&" : "?"}${query}`;
  for (;;) {
    dock.busy(t(busy || "checking"));
    try {
      return await call("POST", address, take.wav, { tries: 3 });
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      if (gone()) return null;
      if (error.code === "enough_tries") return { enough: true };
      if (error.status === 401) location.reload();
      if (error.status && error.status < 500 && error.status !== 429) { // sending the same again would not help
        tell(error.code === "bad_recording" ? t("f_again") : state.words[error.code] || t("offline"));
        return null;
      }
      tell(error.status === 429 ? t("slow_down") : t("not_sent"));
      const again = await new Promise((done) => dock.offer({ text: t("send_again"), act: () => done(true), look: "next" }, { text: t("again"), act: () => done(false), look: "again" }));
      if (!again) return null;
      tell("");
    }
  }
}
