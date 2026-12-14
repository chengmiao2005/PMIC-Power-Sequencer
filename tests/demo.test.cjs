'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const readDoc = file => readFileSync(join(__dirname, '..', 'docs', file), 'utf8');
// Load the demo's calculation code up to the first DOM helper.
const match = readDoc('index.html').match(/<script>([\s\S]*?)\nconst \$\s*=/);
assert.ok(match, 'Cannot find model in docs/index.html');
const simulate = runInNewContext(match[1] + '\nsimulate');

test('finite pulses match all 256 RTL sweep rows at an eight-clock timeout', () => {
  const [header, ...rows] = readDoc('pulse_sweep.csv').trim().split(/\r?\n/);
  assert.equal(header, 'good,first_high,width,first_ready,final_fault');
  const seen = new Set();
  for (const row of rows) {
    const [good, rise, width, ready, fault] = row.split(',');
    seen.add([good, rise, width].join(','));
    const result = simulate(+rise, +good, 8, +width);
    // No ready edge is blank in the CSV and zero in the demo.
    assert.equal(result.readyAt, ready === '' ? 0 : Number(ready), row);
    assert.equal(result.code, Number(fault), row);
    assert.equal(result.rows.at(-1).code, result.code, row);
  }
  assert.equal(rows.length, 256);
  assert.equal(seen.size, rows.length);
});

test('a sustained high qualifies at the deadline but not one clock later', () => {
  const onTime = simulate(6, 3, 8, 0);
  assert.equal(onTime.readyAt, 8);
  assert.equal(onTime.code, 0);
  const late = simulate(7, 3, 8, 0);
  assert.equal(late.readyAt, 0);
  assert.equal(late.tripAt, 8);
  assert.equal(late.code, 2);
});

test('the second consecutive low shuts down the enabled rail', () => {
  const pulse = simulate(2, 3, 8, 3);
  assert.equal(pulse.rows[5].ready, 1);
  assert.equal(pulse.tripAt, 6);
  assert.equal(pulse.rows[6].en, 0);
  assert.equal(pulse.rows[6].code, 4);
});
