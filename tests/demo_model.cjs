'use strict';

const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { runInNewContext } = require('node:vm');

const readDoc = file => readFileSync(join(__dirname, '..', 'docs', file), 'utf8');
// Load the actual page model, stopping at the first DOM helper.
const match = readDoc('index.html').match(/<script>([\s\S]*?)\nconst \$\s*=/);
if (!match) throw new Error('Cannot find model in docs/index.html');
const simulate = runInNewContext(match[1] + '\nsimulate');

module.exports = { readDoc, simulate };

// Batch all tuples in one Node process when called by tests.check_demo.
if (require.main === module) {
  const cases = JSON.parse(readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(cases.map(args => simulate(...args))));
}
