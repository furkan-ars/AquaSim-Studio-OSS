const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('comparison report keeps labels as text and redraws the selected metric', () => {
  const html = fs.readFileSync(path.join(__dirname, '../renderer_lab/report.html'), 'utf8');
  const script = html.split('<script>')[1].split('</script>')[0];
  class Element {
    children = [];
    style = {};
    add(option) { this.value ??= option.value; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; }
    set innerHTML(_) { assert.fail('Report data must remain text'); }
  }
  const nodes = new Map();
  function getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, new Element());
    return nodes.get(id);
  }
  const label = 'Mobile <test> & preview';
  const row = {name: 'mobile', fps: 60, p99_ms: 20, run: 'A < B'};
  vm.runInNewContext(script, {
    document: {getElementById, createElement: () => new Element()},
    Option: class { constructor(text, value) { this.value = value; } },
    __REPORT_DATA__: {names: {mobile: label}, rows: [row], runs: [row]},
  });
  const selector = getElementById('a');
  assert.equal(getElementById('left').src, 'mobile.png');
  assert.equal(getElementById('origA').href, 'mobile.png');
  selector.value = 'unknown';
  selector.onchange();
  assert.equal(getElementById('left').src, 'mobile.png');
  assert.equal(getElementById('origA').href, 'mobile.png');
  const bars = getElementById('bars');
  assert.equal(bars.children[0].children[0].textContent, label);
  const table = getElementById('runTable').children[0];
  assert.equal(table.children[1].children[0].children[0].textContent, label + ' · A < B');
  const metric = getElementById('metric');
  metric.value = 'fps';
  metric.onchange();
  assert.equal(bars.children.length, 1);
  assert.match(bars.children[0].children[2].textContent, /60.* FPS$/);
});
