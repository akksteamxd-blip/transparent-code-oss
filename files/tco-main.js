/*
 * transparent-code-oss main-process bridge.
 *
 * Imported at the very top of /usr/lib/code/out/main.js by patch.py.
 * Reads transparentCodeOss.* settings from User/settings.json, watches the
 * file for changes and pushes the values to every renderer window.
 */
import { app, BrowserWindow } from "electron";
import fs from "node:fs";
import path from "node:path";

const DEFAULTS = {
  enabled: true,
  editorOpacity: 0.82,
  sidebarOpacity: 0.90,
  panelOpacity: 0.82,
  terminalOpacity: 0.82,
  titleBarOpacity: 0.82,
  statusBarOpacity: 0.82,
  activityBarOpacity: 0.90,
  tabsOpacity: 0.78,
  minimapOpacity: 0.82,
  widgetOpacity: 1.0
};

const PREFIX = "transparentCodeOss.";
const TRANSPARENT_BACKGROUND = "#00000000";

function settingsFile() {
  return path.join(app.getPath("userData"), "User", "settings.json");
}

// JSONC parser: strips comments and trailing commas while respecting strings.
function parseJsonc(text) {
  let out = "";
  let inString = false;
  let escaped = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    const n = text[i + 1];
    if (inString) {
      out += c;
      if (escaped) {
        escaped = false;
      } else if (c === "\\") {
        escaped = true;
      } else if (c === '"') {
        inString = false;
      }
      continue;
    }
    if (c === '"') {
      inString = true;
      out += c;
      continue;
    }
    if (c === "/" && n === "/") {
      while (i < text.length && text[i] !== "\n") i++;
      out += "\n";
      continue;
    }
    if (c === "/" && n === "*") {
      i += 2;
      while (i < text.length && !(text[i] === "*" && text[i + 1] === "/")) {
        if (text[i] === "\n") out += "\n";
        i++;
      }
      i++;
      continue;
    }
    out += c;
  }
  // Remove trailing commas before } or ].
  out = out.replace(/,(\s*[}\]])/g, "$1");
  return JSON.parse(out);
}

function clampOpacity(value, fallback) {
  const n = Number(value);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(1, Math.max(0.05, n));
}

function readConfig() {
  const cfg = { ...DEFAULTS };
  try {
    const file = settingsFile();
    if (!fs.existsSync(file)) return cfg;
    const raw = fs.readFileSync(file, "utf8");
    const data = parseJsonc(raw);
    for (const key of Object.keys(DEFAULTS)) {
      const value = data[PREFIX + key];
      if (value === undefined) continue;
      if (key === "enabled") cfg.enabled = value !== false;
      else cfg[key] = clampOpacity(value, DEFAULTS[key]);
    }
  } catch (err) {
    console.warn("[transparent-code-oss] failed to read settings:", err && err.message ? err.message : err);
  }
  return cfg;
}

let currentConfig = { ...DEFAULTS };
let watchedFile = null;
let watchTimer = null;

// VS Code periodically calls BrowserWindow.setBackgroundColor() with the opaque
// theme background (e.g. ~2.5s after startup and after layout/focus changes).
// That kills the transparent ARGB window and makes all backgrounds look opaque.
// Guard the method so the window stays transparent while the feature is enabled.
function installBackgroundGuard(win) {
  if (!win || win.__tcoBackgroundGuarded) return;
  win.__tcoBackgroundGuarded = true;
  const original = win.setBackgroundColor.bind(win);
  win.__tcoOriginalSetBackgroundColor = original;
  win.__tcoLastBackgroundColor = null;
  win.setBackgroundColor = function (color) {
    win.__tcoLastBackgroundColor = color;
    if (currentConfig.enabled) {
      return original(TRANSPARENT_BACKGROUND);
    }
    return original(color);
  };
}

function syncWindowBackground(win) {
  if (!win || win.isDestroyed() || !win.__tcoBackgroundGuarded) return;
  if (currentConfig.enabled) {
    win.__tcoOriginalSetBackgroundColor(TRANSPARENT_BACKGROUND);
  } else if (win.__tcoLastBackgroundColor) {
    win.__tcoOriginalSetBackgroundColor(win.__tcoLastBackgroundColor);
  }
}

function syncAllWindowBackgrounds() {
  for (const win of BrowserWindow.getAllWindows()) syncWindowBackground(win);
}

function pushToWindow(win) {
  if (!win || win.isDestroyed()) return;
  const wc = win.webContents;
  if (!wc || wc.isDestroyed()) return;
  const script = `window.__tcoApply && window.__tcoApply(${JSON.stringify(currentConfig)});`;
  wc.executeJavaScript(script, false).catch(() => {});
}

function pushToAllWindows() {
  for (const win of BrowserWindow.getAllWindows()) pushToWindow(win);
}

function refreshConfig() {
  currentConfig = readConfig();
  syncAllWindowBackgrounds();
  pushToAllWindows();
}

function scheduleRefresh() {
  if (watchTimer) clearTimeout(watchTimer);
  watchTimer = setTimeout(() => {
    watchTimer = null;
    refreshConfig();
  }, 150);
}

function startWatching() {
  const file = settingsFile();
  if (watchedFile === file) return;
  stopWatching();
  watchedFile = file;
  try {
    fs.watchFile(file, { interval: 500 }, scheduleRefresh);
  } catch (err) {
    console.warn("[transparent-code-oss] failed to watch settings:", err && err.message ? err.message : err);
  }
}

function stopWatching() {
  if (watchedFile) {
    try {
      fs.unwatchFile(watchedFile, scheduleRefresh);
    } catch {}
    watchedFile = null;
  }
}

app.on("browser-window-created", (_event, win) => {
  installBackgroundGuard(win);
  win.webContents.on("did-finish-load", () => {
    syncWindowBackground(win);
    pushToWindow(win);
  });
  win.webContents.on("dom-ready", () => {
    syncWindowBackground(win);
    pushToWindow(win);
  });
});

app.whenReady().then(() => {
  currentConfig = readConfig();
  for (const win of BrowserWindow.getAllWindows()) installBackgroundGuard(win);
  startWatching();
  syncAllWindowBackgrounds();
  pushToAllWindows();
});

app.on("before-quit", () => {
  stopWatching();
});
