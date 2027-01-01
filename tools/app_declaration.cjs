// The compressed app keeps declaration names, but not newlines. Parse through
// the first complete declaration so nested blocks and string braces still work.
const { Script } = require('node:vm');
module.exports = function declaration(source, name) {
  const start = source.indexOf('function ' + name + '(');
  if (start < 0) throw Error('Missing declaration: ' + name);
  for (let end = source.indexOf('}', start); end >= 0 && end - start < 64000; end = source.indexOf('}', end + 1)) {
    const code = '(' + source.slice(start, end + 1) + ')';
    try {
      new Script(code);
      return code;
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
  }
  throw Error('Incomplete declaration: ' + name);
};
