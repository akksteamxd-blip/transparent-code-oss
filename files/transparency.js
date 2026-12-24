/*
 * transparent-code-oss renderer helper.
 *
 * Loaded before workbench.js from workbench.html. Main process calls
 * window.__tcoApply(config) with settings read from User/settings.json and
 * calls it again whenever the settings file changes.
 */
(function () {
  "use strict";

  var DEFAULTS = {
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

  // Theme CSS variables whose original values are copied to --tco-raw-*
  // so transparency.css can color-mix them without self-referencing the
  // variable it is overriding.
  var THEME_VARS = [
    "--vscode-editor-background",
    "--vscode-editorGutter-background",
    "--vscode-editorGroupHeader-tabsBackground",
    "--vscode-sideBar-background",
    "--vscode-sideBarSectionHeader-background",
    "--vscode-panel-background",
    "--vscode-terminal-background",
    "--vscode-titleBar-activeBackground",
    "--vscode-statusBar-background",
    "--vscode-activityBar-background",
    "--vscode-tab-activeBackground",
    "--vscode-tab-inactiveBackground",
    "--vscode-editorWidget-background",
    "--vscode-editorHoverWidget-background",
    "--vscode-editorSuggestWidget-background",
    "--vscode-editorActionList-background",
    "--vscode-quickInput-background",
    "--vscode-menu-background",
    "--vscode-notifications-background",
    "--vscode-dropdown-background",
    "--vscode-input-background",
    "--vscode-breadcrumbPicker-background",
    "--vscode-peekViewEditor-background",
    "--vscode-peekViewResult-background"
  ];

  var config = Object.assign({}, DEFAULTS);
  var themeObserver = null;
  var refreshTimer = null;

  function clampOpacity(value, fallback) {
    var n = Number(value);
    if (!isFinite(n)) return fallback;
    if (n < 0.05) n = 0.05;
    if (n > 1) n = 1;
    return n;
  }

  function pct(n) {
    return (Math.round(n * 1000) / 10).toFixed(1) + "%";
  }

  // When a translucent layer B sits on top of translucent layer A, choose
  // B's alpha so the combined result equals `target`.
  function overlayAlpha(target, base) {
    if (base >= 0.9999) return target;
    if (target <= base) return 0;
    return 1 - (1 - target) / (1 - base);
  }

  function rawName(variable) {
    // --vscode-editor-background -> --tco-raw-editor-background
    return "--tco-raw-" + variable.slice("--vscode-".length);
  }

  function collectThemeVars() {
    var root = document.documentElement;
    var values = {};
    var themeStyle = document.querySelector("style.contributedColorTheme");
    if (themeStyle && themeStyle.sheet) {
      var rules;
      try {
        rules = themeStyle.sheet.cssRules;
      } catch (e) {
        rules = null;
      }
      if (rules) {
        for (var i = 0; i < rules.length; i++) {
          var rule = rules[i];
          if (!rule || !rule.style || !rule.selectorText) continue;
          if (rule.selectorText.indexOf(".monaco-workbench") === -1) continue;
          for (var j = 0; j < THEME_VARS.length; j++) {
            var name = THEME_VARS[j];
            var value = rule.style.getPropertyValue(name);
            if (value && !values[name]) values[name] = value.trim();
          }
        }
      }
    }
    // Fallback: read from the workbench computed style before our own
    // variables have been applied. This handles the very first paint.
    var wb = document.querySelector(".monaco-workbench");
    if (wb) {
      var cs = getComputedStyle(wb);
      for (var k = 0; k < THEME_VARS.length; k++) {
        var n = THEME_VARS[k];
        if (values[n]) continue;
        var v = cs.getPropertyValue(n);
        if (v && v.trim() && v.indexOf("color-mix(") === -1) {
          values[n] = v.trim();
        }
      }
    }
    for (var name in values) {
      if (Object.prototype.hasOwnProperty.call(values, name)) {
        root.style.setProperty(rawName(name), values[name]);
      }
    }
  }

  function scheduleThemeRefresh() {
    if (refreshTimer) return;
    refreshTimer = setTimeout(function () {
      refreshTimer = null;
      collectThemeVars();
    }, 50);
  }

  function observeTheme() {
    if (themeObserver || !document.head) return;
    themeObserver = new MutationObserver(function (mutations) {
      function isThemeStyle(node) {
        if (!node) return false;
        var el = node.nodeType === 1 ? node : node.parentElement;
        return !!(
          el &&
          el.tagName === "STYLE" &&
          el.classList &&
          el.classList.contains("contributedColorTheme")
        );
      }
      for (var i = 0; i < mutations.length; i++) {
        var m = mutations[i];
        if (isThemeStyle(m.target)) {
          scheduleThemeRefresh();
          return;
        }
        if (m.addedNodes) {
          for (var j = 0; j < m.addedNodes.length; j++) {
            if (isThemeStyle(m.addedNodes[j])) {
              scheduleThemeRefresh();
              return;
            }
          }
        }
      }
    });
    themeObserver.observe(document.head, {
      childList: true,
      subtree: true,
      characterData: true
    });
  }

  function apply(newConfig) {
    var next = Object.assign({}, DEFAULTS, newConfig || {});
    config = {
      enabled: next.enabled !== false,
      editorOpacity: clampOpacity(next.editorOpacity, DEFAULTS.editorOpacity),
      sidebarOpacity: clampOpacity(next.sidebarOpacity, DEFAULTS.sidebarOpacity),
      panelOpacity: clampOpacity(next.panelOpacity, DEFAULTS.panelOpacity),
      terminalOpacity: clampOpacity(next.terminalOpacity, DEFAULTS.terminalOpacity),
      titleBarOpacity: clampOpacity(next.titleBarOpacity, DEFAULTS.titleBarOpacity),
      statusBarOpacity: clampOpacity(next.statusBarOpacity, DEFAULTS.statusBarOpacity),
      activityBarOpacity: clampOpacity(next.activityBarOpacity, DEFAULTS.activityBarOpacity),
      tabsOpacity: clampOpacity(next.tabsOpacity, DEFAULTS.tabsOpacity),
      minimapOpacity: clampOpacity(next.minimapOpacity, DEFAULTS.minimapOpacity),
      widgetOpacity: clampOpacity(next.widgetOpacity, DEFAULTS.widgetOpacity)
    };

    var root = document.documentElement;
    root.classList.toggle("tco-enabled", config.enabled);
    root.classList.toggle("tco-widget-translucent", config.enabled && config.widgetOpacity < 0.999);

    root.style.setProperty("--tco-editor-opacity", pct(config.editorOpacity));
    root.style.setProperty("--tco-sidebar-opacity", pct(config.sidebarOpacity));
    root.style.setProperty("--tco-panel-opacity", pct(config.panelOpacity));
    root.style.setProperty("--tco-terminal-opacity", pct(config.terminalOpacity));
    root.style.setProperty("--tco-titlebar-opacity", pct(config.titleBarOpacity));
    root.style.setProperty("--tco-statusbar-opacity", pct(config.statusBarOpacity));
    root.style.setProperty("--tco-activitybar-opacity", pct(config.activityBarOpacity));
    root.style.setProperty("--tco-tabs-opacity", pct(config.tabsOpacity));
    root.style.setProperty("--tco-widget-opacity", pct(config.widgetOpacity));
    root.style.setProperty("--tco-minimap-opacity", String(config.minimapOpacity));

    // Active tab should visually match the editor background, but it sits
    // on top of the tab bar, so compute the overlay alpha.
    root.style.setProperty(
      "--tco-tab-active-over-opacity",
      pct(overlayAlpha(config.editorOpacity, config.tabsOpacity))
    );
    root.style.setProperty(
      "--tco-terminal-over-sidebar-opacity",
      pct(overlayAlpha(config.terminalOpacity, config.sidebarOpacity))
    );

    collectThemeVars();
    observeTheme();
  }

  window.__tcoApply = apply;
  window.__tcoDefaults = DEFAULTS;

  // Sensible defaults until the main process sends the user's settings.
  // (If the patch is disabled in settings, __tcoApply will remove the class.)
  if (document.documentElement) {
    apply(DEFAULTS);
  }
})();
