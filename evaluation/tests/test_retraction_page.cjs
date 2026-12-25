/* The overview should explain both comparisons in its initial HTML. */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = file => fs.readFileSync(path.join(__dirname, '../../docs', file), 'utf8');
const home = read('index.html');

function example(id) {
  const section = home.match(new RegExp(`<section[^>]*id="${id}"[^>]*>([\\s\\S]*?)</section>`));
  assert.ok(section, `Missing ${id} example`);
  assert.doesNotMatch(section[0], /<(button|input|select|details)\b|\shidden\b/);
  return section[1];
}

test('withdrawing the same notice reveals the last remaining notice in each history', () => {
  const figures = [...example('history').matchAll(/<figure>([\s\S]*?)<\/figure>/g)];
  const cases = figures.map(([, figure]) => {
    const caption = figure.match(/<figcaption>(.*?)<\/figcaption>/)[1];
    const [first, second, withdrawn] = caption.replace(/<[^>]+>/g, '').split(/\s*→\s*/);
    assert.ok(caption.includes(`<s>${withdrawn}</s>`));
    assert.ok(figure.includes(`#${first.toLowerCase()}"`));
    assert.ok(figure.includes('#notice"'));
    const branch = figure.match(/library\.svg(?:\?v=\d+)?#(east|west)"/)[1];
    const base = read('assets/library.svg').split(`<symbol id="${branch}"`)[1].split('</symbol>')[0];
    assert.ok(base.includes(`href="#${second.toLowerCase()}"`));
    return [branch, first, second, withdrawn];
  });
  assert.deepEqual(cases, [
    ['east', 'Open', 'Closed', 'Open'],
    ['west', 'Closed', 'Open', 'Open'],
  ]);
});

test('both procedures start with Allowed and show their final answers without interaction', () => {
  const comparison = example('procedures');
  const answers = [...comparison.matchAll(/<h3>(\w+)<\/h3>([\s\S]*?)<p class="answer">(.*?)<\/p>/g)];
  assert.deepEqual(answers.map(([, method, diagram, text]) => {
    assert.match(diagram, /#posted"/);
    assert.match(diagram, /#allowed"/);
    assert.equal(diagram.includes('#unknown"'), method === 'Edit');
    assert.match(text, /aria-hidden="true">Allowed<\/span>/);
    return [method, text.replace(/<span class="original".*?<\/span>|<[^>]+>/g, '')];
  }), [['Edit', 'Unknown'], ['Rebuild', 'Allowed (stored)']]);
  assert.doesNotMatch(home, /process\.js/);
});

test('the same Monday rule is cut but the two procedures start at different beliefs', () => {
  const comparison = example('procedures');
  const cases = [...comparison.matchAll(/<h3>(\w+)<\/h3>([\s\S]*?)<\/ol>/g)];
  assert.deepEqual(cases.map(([, method, body]) => {
    assert.match(body, /#monday"[\s\S]*?class="stop"[\s\S]*?#branch"[\s\S]*?#book"/);
    assert.equal((body.match(/<li>/g) || []).length, 2);
    const position = name => Number(body.match(new RegExp(`#${name}" x="(\\d+)"`))[1]);
    const library = Number(body.match(/translate\((\d+) /)[1]);
    const start = Number(body.match(/class="signal" cx="(\d+)"/)[1]);
    assert.ok(position('monday') < start && start < position('book'));
    return [method, start < library ? 'Monday' : 'library'];
  }), [['Edit', 'library'], ['Rebuild', 'Monday']]);
});

test('all illustrations resolve and playback respects reduced motion', () => {
  const sprite = read('assets/library.svg');
  for (const [, id] of (home + sprite).matchAll(/href="(?:assets\/library\.svg(?:\?v=\d+)?)?#([\w-]+)"/g)) {
    assert.ok((home + sprite).includes(`id="${id}"`), `Missing #${id}`);
  }
  const css = read('motion.css');
  const guard = css.indexOf('@media screen and (prefers-reduced-motion: no-preference)');
  assert.ok(guard !== -1);
  assert.doesNotMatch(css.slice(0, guard), /animation:/);
  assert.match(css.slice(guard), /\.is-playing/);
  for (const name of ['history', 'edit-rebuild']) {
    for (const ext of ['gif', 'png']) {
      assert.ok(fs.existsSync(path.join(__dirname, '../../assets', name + '.' + ext)));
    }
  }
});

test('figures play independently and reset only after leaving the viewport', () => {
  const vm = require('node:vm');
  const script = read('motion.js');
  vm.runInNewContext(script, {window: {}}); // The static fallback needs no observer.
  let update;
  const observed = [];
  class IntersectionObserver {
    constructor(callback) { update = callback; }
    observe(figure) { observed.push(figure); }
  }
  const figures = Array.from(home.matchAll(/ data-motion\b/g), () => ({
    classList: {add() { this.active = true; }, remove() { this.active = false; }, active: false},
  }));
  const document = {querySelectorAll: selector => selector === '[data-motion]' ? figures : []};
  vm.runInNewContext(script, {document, window: {IntersectionObserver}, IntersectionObserver});
  assert.equal(observed.length, 2);
  const scroll = (a, b) => {
    update([a, b].map((ratio, i) => ({
      target: observed[i], intersectionRatio: ratio, isIntersecting: ratio > 0,
    })));
    return figures.map(f => f.classList.active);
  };
  assert.deepEqual(scroll(0.5, 0.1), [true, false]);
  assert.deepEqual(scroll(0.1, 0.8), [true, true]);
  assert.deepEqual(scroll(0, 1), [false, true]);
  assert.deepEqual(scroll(0.9, 0), [true, false]);
});

test('the paper links lead to the rule and task statements and their examples', () => {
  const paper = home.split('id="history"')[0];
  for (const page of ['rules', 'tasks']) {
    assert.ok(paper.includes(`href="${page}/"`));
    const statement = read(`${page}/index.html`);
    for (const [, fragment] of home.matchAll(new RegExp(`href="${page}/#([^"]+)"`, 'g'))) {
      assert.ok(statement.includes(`id="${fragment}"`), `Missing ${page}/#${fragment}`);
    }
  }
});
