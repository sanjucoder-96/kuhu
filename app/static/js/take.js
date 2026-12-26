// One recording: listen, then send.  A finished recording is never lost to a bad connection:
// it stays here until the server has answered, and its number keeps it from counting twice.
import { ApiError, call, state, t } from "./api.js";
import { tell } from "./dom.js";
import { follower, MicError, record } from "./mic.js";
import { hush } from "./sound.js";

const number = () => crypto.randomUUID?.() ?? [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");

/** The server is told when the app's own voice ended shortly before, in case a little of it can still be heard. */
const playback = (seconds) => (seconds >= 0 && seconds < 10 ? { since_playback: seconds.toFixed(2) } : {});
const address = (path, query) => `${path}${path.includes("?") ? "&" : "?"}${new URLSearchParams(query)}`;

/**
 * ui: { dock, line, words } where ``line`` is the live text and ``words`` what the person reads while they
 * speak: in a low window it must not stay behind the capsule.  gone(): the person has left this screen.
 * ahead: where to send what was said so far while the person pauses, so that an answer is ready sooner.
 * Returns the server's answer, or null when there is nothing to show (the person was told why).
 */
export async function capture(path, { dock, line, words, gone = () => false }, { onLevel = () => null, range = null, stopper, busy, ahead, ...options } = {}) {
  hush();
  stopper ??= new AbortController();
  line.textContent = t("get_ready");
  const draw = dock.listen(() => stopper.abort(), range);
  const inView = () => {
    if (!words) return;
    words.style.scrollMarginBottom = `calc(${dock.node.offsetHeight}px + 1.2rem)`;
    words.scrollIntoView({ block: "nearest" });
  };
  inView();
  const follow = follower();
  let take;
  try {
    take = await record({
      ...options, signal: stopper.signal, buzz: true,
      onPause: ahead && ((makeWav, since) => call("POST", address(ahead, playback(since)), makeWav()).catch(() => {})),
      onAsk: (asks) => {
        line.textContent = t(asks ? "mic_ask" : "get_ready");
        line.classList.toggle("ask", asks);
        inView();
      },
      onReady: () => {
        line.textContent = t("listening");
        inView();
      },
      onLevel: (level, voice) => {
        const strength = follow(level, voice);
        draw(level, voice, strength);
        const over = onLevel(level, voice, strength) === "over";
        const now = t(over ? "too_strong_live" : "listening");
        if (line.textContent !== now) line.textContent = now;
      },
    });
  } catch (error) {
    if (!(error instanceof MicError)) throw error;
    if (!gone()) tell(t(error.message));
    return null;
  } finally {
    line.textContent = "";
    line.classList.remove("ask");
  }
  return gone() ? null : send(path, take, { dock, gone, busy });
}

async function send(path, take, { dock, gone, busy }) {
  const to = address(path, {
    take: number(), processing: take.processing, device: take.device.slice(0, 380), clipped: take.clipped.toFixed(6), interrupted: take.interrupted,
    ...playback(take.sincePlayback),
  });
  for (;;) {
    dock.busy(t(busy || "checking"));
    try {
      return await call("POST", to, take.wav, { tries: 3 });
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
