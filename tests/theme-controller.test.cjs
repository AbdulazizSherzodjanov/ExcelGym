const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const baseTemplate = fs.readFileSync(path.join(__dirname, '..', 'templates', 'base.html'), 'utf8');
const inlineScript = baseTemplate.match(/<script>\s*([\s\S]*?)<\/script>/)?.[1];
assert.ok(inlineScript, 'early theme controller should exist in base.html');

function createThemePage({stored = null, osDark = false} = {}) {
  const attributes = {};
  const root = {
    style: {},
    setAttribute(name, value) { attributes[name] = value; },
    getAttribute(name) { return attributes[name] ?? null; },
  };
  const storage = new Map(stored === null ? [] : [['excelgym-theme', stored]]);
  const buttons = ['light', 'dark', 'system'].map(choice => {
    const attrs = {};
    const marker = {textContent: ''};
    const button = {
      dataset: {themeChoice: choice},
      attrs,
      marker,
      selected: false,
      menu: {open: true},
      setAttribute(name, value) { attrs[name] = value; },
      classList: {toggle(_name, state) { button.selected = state; }},
      querySelector(selector) { return selector === 'b' ? marker : null; },
      closest(selector) { return selector === '.theme-menu' ? button.menu : null; },
    };
    return button;
  });
  const handlers = {};
  const media = {
    matches: osDark,
    addEventListener(_event, callback) { this.onChange = callback; },
  };
  const document = {
    documentElement: root,
    addEventListener(name, callback) { handlers[name] = callback; },
    querySelectorAll() { return buttons; },
  };
  const localStorage = {
    getItem(key) { return storage.get(key) ?? null; },
    setItem(key, value) { storage.set(key, value); },
  };
  const window = {matchMedia: () => media};
  vm.runInNewContext(inlineScript, {window, document, localStorage});
  handlers.DOMContentLoaded();
  return {
    root, buttons, media, storage, window,
    choose(choice) {
      const button = buttons.find(item => item.dataset.themeChoice === choice);
      handlers.click({target: {closest: () => button}});
      return button;
    },
  };
}

test('Light and Dark choices set the root immediately and persist across page loads', () => {
  const page = createThemePage({stored: 'dark'});
  assert.equal(page.root.getAttribute('data-theme'), 'dark');
  const lightButton = page.choose('light');
  assert.equal(page.root.getAttribute('data-theme'), 'light');
  assert.equal(page.root.getAttribute('data-theme-mode'), 'light');
  assert.equal(page.storage.get('excelgym-theme'), 'light');
  assert.equal(lightButton.attrs['aria-pressed'], 'true');
  assert.equal(lightButton.menu.open, false);
  page.choose('light');
  assert.equal(page.root.getAttribute('data-theme'), 'light');

  const reloaded = createThemePage({stored: page.storage.get('excelgym-theme')});
  assert.equal(reloaded.root.getAttribute('data-theme'), 'light');
  reloaded.choose('dark');
  assert.equal(reloaded.root.getAttribute('data-theme'), 'dark');
  assert.equal(reloaded.storage.get('excelgym-theme'), 'dark');
  assert.equal(createThemePage({stored: 'dark'}).root.getAttribute('data-theme'), 'dark');
});

test('System follows OS changes but explicit selections ignore them', () => {
  const page = createThemePage({osDark: true});
  assert.equal(page.root.getAttribute('data-theme'), 'dark');
  page.choose('system');
  assert.equal(page.storage.get('excelgym-theme'), 'system');
  assert.equal(page.root.getAttribute('data-theme-mode'), 'system');
  page.media.matches = false;
  page.media.onChange();
  assert.equal(page.root.getAttribute('data-theme'), 'light');
  page.choose('light');
  page.media.matches = true;
  page.media.onChange();
  assert.equal(page.root.getAttribute('data-theme'), 'light');
  page.choose('dark');
  assert.equal(page.storage.get('excelgym-theme'), 'dark');
  assert.equal(page.root.getAttribute('data-theme'), 'dark');
  page.media.matches = false;
  page.media.onChange();
  assert.equal(page.root.getAttribute('data-theme'), 'dark');
});
