// Draws the settings (settings.js): the theme on the whole page, the sun or moon switch, and the
// settings panel, which index.html has and the browser opens and closes.

import { el, icon, keptWhileSame, place } from "./dom.js";

const drawn = keptWhileSame();

// The coding agent choice. Its value is set at every draw, so that a refused pick goes back
function drawAgent(agent) {
  document.getElementById("agent-setting").hidden = !agent;
  if (!agent) return;
  const select = document.getElementById("agent");
  place(select, agent.choices.map((c) => drawn(`agent:${c.value}`, c, () => el("option", { value: c.value, text: c.text }))));
  select.value = agent.value;
  select.disabled = agent.disabled;
}

// A setting's choices as a row of buttons, the current one pressed
function drawChoices(id, choices, pick) {
  place(document.getElementById(id), choices.map((c) => drawn(`${id}:${c.text}`, c, () =>
    el("button", { type: "button", "aria-pressed": String(c.current), "data-focus": `${id}:${c.text}`, text: c.text, onclick: () => pick(c) }))));
}

/** The settings of the page's model, drawn. on: {setLayout(layout), setTheme(theme)} */
export function drawSettings({ layouts, theme, themes, flip, agent, vim }, on) {
  drawAgent(agent);
  document.getElementById("vim-on").checked = vim;
  document.getElementById("open-keys").hidden = !vim;
  // With no theme forced, the stylesheet follows the system's
  if (theme) document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
  const button = document.getElementById("flip-theme");
  button.title = flip.text;
  button.setAttribute("aria-label", flip.text);
  place(button, [drawn("flip", flip.icon, icon)]);
  drawChoices("layouts", layouts, (l) => on.setLayout(l.layout));
  drawChoices("themes", themes, (t) => on.setTheme(t.theme));
}
