"use strict";
// The choices in the Settings window, kept by the browser on this PC.
// Loaded before the page is drawn, so the right colors show at once.

const DEFAULTS = { theme: "light", accent: "berry", checks: "auto", motion: true, mode: "quality", details: false, monitor: false };
const ALLOWED = {
  theme: ["light", "dark", "auto"],
  accent: ["berry", "blue", "green", "orange", "violet", "black"],
  checks: ["auto", "light", "dark"],
  motion: [true, false],
  mode: ["fast", "quality", "max", "hair", "compare"],
  details: [true, false],
  monitor: [true, false],
};
const settings = { ...DEFAULTS };
try {
  const saved = JSON.parse(localStorage.getItem("settings")) ?? {};
  for (const key in DEFAULTS) if (ALLOWED[key].includes(saved[key])) settings[key] = saved[key];
} catch { /* nothing saved, or not readable: use the defaults */ }

const darkWindows = matchMedia("(prefers-color-scheme: dark)");

function applySettings() {
  const page = document.documentElement.dataset;
  page.theme = settings.theme === "auto" ? (darkWindows.matches ? "dark" : "light") : settings.theme;
  page.accent = settings.accent;
  page.checks = settings.checks === "auto" ? page.theme : settings.checks;
  page.motion = settings.motion ? "on" : "off";
}

function changeSetting(key, value) {
  settings[key] = value;
  applySettings();
  try {
    localStorage.setItem("settings", JSON.stringify(settings));
  } catch { /* it works now, but won't be remembered */ }
}

applySettings();
darkWindows.addEventListener("change", applySettings);
