// The koel.  Its call, "ku-hu", gave the app its name: a small bird that is heard a long way
// off, most of all just before sunrise.  Drawn here as shapes, so it needs no image files.
import { h } from "./dom.js";

const FEATHERS = [[118, 92], [104, 100], [112, 112], [97, 118], [105, 131], [90, 136], [97, 150]];

/**
 * Poses: "rest", "listen" (head tilted to you), "call" (beak up), "asleep".
 * ``sing(0..1)`` opens the beak and fills the throat, as the live voice does.
 */
export function koel(pose = "rest") {
  const lower = h("path", { class: "k-beak-low", d: "M169 63C178 65 187 66 197 62C189 71 178 73 167 69Z" });
  const throat = h("ellipse", { class: "k-throat", cx: 156, cy: 84, rx: 19, ry: 22 });
  const head = h("g", { class: "k-head" },
    h("path", { class: "k-body", d: "M108 96C104 62 120 30 148 28C170 27 183 42 181 60C180 82 176 100 164 116C146 128 118 122 108 96Z" }),
    throat,
    lower,
    h("path", { class: "k-beak", d: "M173 49C186 49 198 54 205 64C194 62 182 65 170 65C167 59 168 53 173 49Z" }),
    h("path", { class: "k-nostril", d: "M181 55.5L187 57" }),
    h("path", { class: "k-gloss", d: "M124 58C127 45 136 37 148 36" }),
    h("g", { class: "k-eye" }, h("circle", { class: "k-iris", cx: 158, cy: 52, r: 8.5 }), h("circle", { class: "k-pupil", cx: 159, cy: 52, r: 4 }), h("circle", { class: "k-glint", cx: 161.4, cy: 49.6, r: 1.7 })),
    h("path", { class: "k-lid", d: "M149 53C153 58 162 58 167 53" }));
  const node = h("svg", { class: `koel ${pose}`, viewBox: "0 0 240 260", "aria-hidden": "true", focusable: "false" },
    h("g", { class: "k-tail" },
      h("path", { class: "k-tail-back", d: "M104 146C88 174 66 208 40 240C36 246 42 252 49 249C74 236 100 204 124 164Z" }),
      h("path", { class: "k-wing", d: "M96 146C78 176 54 206 28 230C22 236 27 243 35 241C62 232 92 200 114 164Z" })),
    h("path", { class: "k-body", d: "M118 62C142 52 176 70 176 100C177 134 160 164 128 170C110 173 98 166 94 152C86 118 96 76 118 62Z" }),
    h("path", { class: "k-belly", d: "M170 84C180 118 166 156 130 168C152 150 164 122 170 84Z" }),
    head,
    h("path", { class: "k-wing", d: "M104 80C124 78 140 96 137 118C133 142 112 166 74 188C70 190 67 186 69 182C82 158 82 136 86 114C89 96 94 82 104 80Z" }),
    h("g", { class: "k-feathers" }, FEATHERS.map(([x, y]) => h("path", { d: `M${x} ${y}c6 7 15 7 20 -1` }))),
    h("g", { class: "k-feet" }, h("path", { d: "M124 168L122 184M122 184L112 188M122 184L124 191M122 184L134 187" }), h("path", { d: "M142 163L143 181M143 181L133 186M143 181L146 188M143 181L155 183" })));
  return {
    node,
    pose: (name) => node.setAttribute("class", `koel ${name}`),
    sing: (amount) => {
      lower.style.setProperty("--open", amount.toFixed(3));
      throat.style.setProperty("--open", amount.toFixed(3));
    },
  };
}
