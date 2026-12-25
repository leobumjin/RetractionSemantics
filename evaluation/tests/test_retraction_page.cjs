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
  const rows = [...example('history').matchAll(/<tr>([\s\S]*?)<\/tr>/g)].slice(1);
  const cases = rows.map(([, row]) => {
    const [earlier, before, after] = [...row.matchAll(/<td>(.*?)<\/td>/g)]
      .map(([, cell]) => cell.replace(/<[^>]+>/g, '').trim());
    const history = earlier.split(/\s*→\s*/);
    assert.equal(after, history.at(-1));
    return {history, before, after};
  });
  assert.equal(cases.length, 2);
  assert.deepEqual(cases[0].history, [...cases[1].history].reverse());
  assert.equal(cases[0].before, cases[1].before);
  assert.notEqual(cases[0].after, cases[1].after);
});

test('Edit and Rebuild show both borrowing answers without playback or a selection', () => {
  const comparison = example('procedures');
  const answers = [...comparison.matchAll(/<h3>(\w+)<\/h3>\s*<p class="answer"><strong[^>]*>(\w+)<\/strong>/g)];
  assert.deepEqual(answers.map(([, method, answer]) => [method, answer]), [
    ['Edit', 'Unknown'], ['Rebuild', 'Allowed'],
  ]);
  assert.doesNotMatch(home, /process\.js/);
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
