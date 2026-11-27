;(() => {
  'use strict';
  const target = /*__TARGET__*/;
  if (window.self !== window.top) return;

  // The Desktop hub uses a new loopback port at each launch. Its built-in
  // browser has its own preload. IDE webviews have a different protocol.
  const hub = target === 'desktop' && ['http:', 'https:'].includes(location.protocol)
    && ['127.0.0.1', 'localhost'].includes(location.hostname) && Boolean(location.port);
  const workbench = target === 'ide' && (
    (location.protocol === 'vscode-file:' && location.hostname === 'vscode-app') ||
    (location.protocol === 'file:' && !location.hostname)
  ) && /\/resources\/app\/out\/vs\/code\/electron-browser\/workbench\/workbench(?:-jetski-agent)?\.html$/i.test(location.pathname);
  if (!hub && !workbench) return;

  // The standard IDE workbench loads its own language pack. Limit our DOM
  // changes to Antigravity panels and their pop-ups inside that workbench.
  const panelOnly = workbench && !location.pathname.endsWith('workbench-jetski-agent.html');
  const panels = [
    '[id^="antigravity."]', '.antigravity-agent-side-panel', '.antigravity-agent-manager',
    '.antigravity-agent-mode', '.antigravity-configure-plugins-page', '.antigravity-plugin-page',
    '.antigravity-plugin-config-modal', '.antigravity-ide-welcome', '.antigravity-welcome-container',
    '.antigravity-onboarding-container', '.antigravity-modal-panel-overlay',
    '.antigravity-statusbar-settings-panel', '.jetski-full-screen-view', '.cascade-bar',
    '[data-floating-ui-portal]', '.react-tooltip', '.action-nudge-button',
  ].join(',');
  const excluded = [
    'script', 'style', 'noscript', 'code', 'pre', 'kbd', 'samp', 'svg', 'iframe', 'webview',
    '[translate="no"]', '.notranslate', '[contenteditable]:not([contenteditable="false"])',
    '[role="log"]', '[role="treeitem"]', '[role="terminal"]', '[aria-hidden="true"]',
    '.monaco-editor', '.xterm', '.file-viewer-root', '.filename', '.monaco-icon-label',
    '.antigravity-welcome-workspace-item', '.antigravity-welcome-workspace-name-container',
    '.monaco-breadcrumbs', '.tab-label', '.terminal-tab', '.font-mono',
    '.material-symbols-outlined', '.material-symbols-rounded',
    '.markdown-body', '.rendered-markdown', '.prose', '.chat-response', '.chat-request',
    '[data-project-name]', '[data-project-card]', '[data-card-name]', '[data-file-uri]',
    '[data-resource-name]', '[data-project-label]', '[data-turn-index]', '[data-frame-key]',
    '[data-testid="file-title-name"]', '[data-testid="file-title-badge"]',
    '[data-testid="subagent-tab-header-title"]', '[data-testid="project-selector-trigger"]',
    '[data-testid="settings-nav-item-Account"]', '[data-testid^="conversation-row-"]',
    '[data-testid^="conversation-navigator"]', '[data-testid="user-message-bubble"]',
    '[data-testid="user-input-step"]', '[data-testid="planner-response-text"]',
    '[data-testid="progress-update-response-text"]', '[data-testid="commentable-content"]',
    '[data-testid="side-question-followup-user"]', '[data-testid="side-question-question"]',
    '[data-testid="artifact-view"]', '[data-testid="terminal-surface"]',
    '[data-testid="transcript-line-text"]', '[data-testid^="live-"]',
    '[data-testid^="voice-transcript-summary-"]',
  ].join(',');
  const labels = [
    'button', 'label', 'option', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'summary',
    '[role="button"]', '[role^="menuitem"]', '[role="tab"]', '[role="heading"]',
    '[role="tooltip"]', '[role="switch"]', '[role="radio"]', '[role="checkbox"]',
    '[role="option"]', '[data-testid$="-button"]', '[data-testid^="settings-nav-item-"]',
    '[data-testid="section-header"]', '[data-testid="menu-option-description"]',
    '.setting-item-label', '.setting-item-description', '.react-tooltip', '.entrance-title',
    '.action-nudge-button', '.antigravity-welcome-action-button-text', '.antigravity-welcome-header-title',
    '.antigravity-welcome-recent-workspaces-headline', '.extension-section-headline',
    '.extension-recommendation-description', '.extension-recommendation-cta',
    // The Hub and agent panel share this layout for settings titles and descriptions.
    '.flex.flex-col.gap-4.w-full.max-w-2xl.mx-auto .text-muted-foreground',
    '.flex.flex-col.gap-4.w-full.max-w-2xl.mx-auto .text-secondary-foreground',
    '.flex.flex-col.gap-4.w-full.max-w-2xl.mx-auto .font-medium',
    '.flex.flex-col.gap-4.w-full.max-w-2xl.mx-auto .justify-between > .flex-col > .items-center > span.text-sm',
  ].join(',');
  const attributeHosts = `input, textarea, select, ${labels}`;
  const attributes = ['aria-label', 'title', 'placeholder', 'data-tooltip'];
  const dictionary = /*__DICTIONARY__*/;

  function lookup(source) {
    const key = source.trim();
    if (!Object.prototype.hasOwnProperty.call(dictionary, key)) return source;
    const start = source.indexOf(key);
    return source.slice(0, start) + dictionary[key] + source.slice(start + key.length);
  }

  function inPanel(element) {
    return !panelOnly || Boolean(element.closest(panels));
  }

  function translateText(node) {
    const parent = node.parentElement;
    const next = lookup(node.data);
    if (next === node.data || !parent || !inPanel(parent) || !parent.closest(labels)) return;
    if (!parent.closest('input, textarea, [role="textbox"]')) node.data = next;
  }

  function translateAttributes(element) {
    if (!element.hasAttributes()) return;
    for (const name of attributes) {
      const source = element.getAttribute(name);
      if (!source) continue;
      const next = lookup(source);
      if (next !== source && inPanel(element) && element.matches(attributeHosts)) element.setAttribute(name, next);
    }
  }

  function scan(root) {
    if (!root.isConnected) return;
    if (root.nodeType === Node.TEXT_NODE) {
      if (!root.parentElement?.closest(excluded)) translateText(root);
      return;
    }
    if (root.nodeType !== Node.ELEMENT_NODE || root.closest(excluded)) return;
    translateAttributes(root);
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        return node.nodeType === Node.ELEMENT_NODE && node.matches(excluded)
          ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeType === Node.TEXT_NODE) translateText(node);
      else translateAttributes(node);
    }
  }

  function start() {
    const observer = new MutationObserver(records => {
      const changed = new Set();
      for (const record of records) {
        if (record.type === 'childList') {
          for (const added of record.addedNodes) changed.add(added);
        } else if (record.type === 'characterData') {
          changed.add(record.target);
        } else if (!record.target.closest(excluded)) {
          translateAttributes(record.target);
        }
      }
      for (const node of changed) scan(node);
    });
    observer.observe(document.documentElement, {
      subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: attributes,
    });
    scan(document.documentElement);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
