/* Exercise the homepage diagram offline, including both retraction procedures. */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  children = [];
  attrs = {};
  dataset = {};
  events = {};
  classList = {toggle() {}};
  style = {setProperty() {}};
  setAttribute(key, value) {
    this.attrs[key] = String(value);
    if (key === 'data-operation') this.dataset.operation = value;
  }
  removeAttribute(key) { delete this.attrs[key]; }
  appendChild(child) { this.children.push(child); }
  replaceChildren(...children) { this.children = children; }
  append(text) { this.children.push(text); }
  addEventListener(name, handler) { this.events[name] = handler; }
  getTotalLength() { return 100; }
  getPointAtLength(x) { return {x, y: 0}; }
}

function diagram() {
  const ids = {};
  const find = id => ids[id] ??= new Element();
  const methods = ['edit', 'cached_rebuild'].map(value => Object.assign(new Element(), {value}));
  const document = {
    getElementById: find,
    createElement: () => new Element(),
    createElementNS: () => new Element(),
    querySelectorAll: () => methods,
    querySelector: selector => selector.startsWith('input') ? methods[0] : find(selector),
    addEventListener() {},
  };
  let tick;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../docs/process.js'), 'utf8'), {
    document,
    requestAnimationFrame(callback) { tick = callback; },
    cancelAnimationFrame() { tick = undefined; },
  });
  const svg = find('revision-graph');
  const nodes = svg.children.filter(e => e.attrs.role === 'img');
  return {
    values: () => nodes.map(e => e.children.find(c => c.attrs.class === 'single-value').textContent).join(''),
    count: () => find('stage-explanation').children[0].textContent,
    select: i => find('.process-steps').children[i].events.click(),
    rebuild: () => methods[1].events.change(),
    play: () => find('play-process').events.click(),
    isPlaying: () => Boolean(tick),
    advance: time => tick(time),
  };
}

test('the same withdrawal has different effects before the new assumption', () => {
  const d = diagram();
  // Node order A, C, D, E, F, G, H. Reference states from the paper oracle at cut 1.0.
  assert.equal(d.values(), 'TUUUUUU');
  assert.match(d.count(), /^3 of 6/);
  d.select(0);
  assert.equal(d.values(), 'TTTTTUU');
  d.select(2);
  assert.equal(d.values(), 'TUFUUFF');
  assert.match(d.count(), /^5 of 6/);
  d.rebuild();
  assert.equal(d.values(), 'TUFTTFF');
  assert.match(d.count(), /^3 of 6/);
  d.select(1);
  assert.equal(d.values(), 'TUUTTUU');
  assert.match(d.count(), /^1 of 6/);
  d.select(0);
  assert.equal(d.values(), 'TTTTTUU');
});

test('playback runs once and changing procedure stops it at the selected stage', () => {
  const d = diagram();
  assert.equal(d.isPlaying(), false);
  d.play();
  for (let time = 0; time <= 20000 && d.isPlaying(); time += 200) d.advance(time);
  assert.equal(d.isPlaying(), false);
  assert.equal(d.values(), 'TUFUUFF');
  d.play();
  d.advance(0);
  d.advance(4500);
  d.rebuild();
  assert.equal(d.isPlaying(), false);
  assert.equal(d.values(), 'TUUTTUU');
});
