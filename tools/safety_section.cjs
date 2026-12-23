// The Safety section of an app.js, run on its own, for check_warning_timing.cjs and check_alert_updates.cjs.
// It reads the source and the minified copy alike: the deploy minifies web/app.js in place before the gate runs, so the checks see the code phones get.
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');

module.exports = file => {
  const source = fs.readFileSync(file, 'utf8');
  const head = /\bSafety\s*=\s*(?=\(\(\)\s*=>\s*\{)/g;
  const found = [...source.matchAll(head)];
  if (found.length !== 1) throw new Error(`${file}: expected one Safety section, found ${found.length}`);
  const start = found[0].index + found[0][0].length;
  // The section ends at the first "})()" that closes it: any earlier one leaves code that doesn't parse.
  for (let at = source.indexOf('})()', start); at > 0; at = source.indexOf('})()', at + 1)) {
    let script;
    try { script = new vm.Script(source.slice(start, at + 4)); } catch { continue; }
    return script.runInNewContext();
  }
  throw new Error(`${file}: the Safety section never closes`);
};
