// Stand-ins for Cloudflare's Durable Objects, so the group server (server/src/index.js) runs in Node with no account:
// used by tools/test_crew_server.mjs and tools/crew_dev_server.mjs.
const tick = () => new Promise(r => setImmediate(r));   // every call really waits, so overlapping requests interleave (stricter than Cloudflare, whose storage calls hold other requests back)
export class Storage {   // the key-value calls the server uses, kept in sorted order like the real thing
  constructor() { this.m = new Map(); this.alarm = null; }
  async get(k) { await tick(); return Array.isArray(k) ? new Map(k.filter(x => this.m.has(x)).map(x => [x, structuredClone(this.m.get(x))])) : structuredClone(this.m.get(k)); }
  async put(k, v) { await tick(); if (typeof k === 'object') { for (const [a, b] of Object.entries(k)) this.m.set(a, structuredClone(b)); } else this.m.set(k, structuredClone(v)); }
  async delete(k) { await tick(); let n = 0; for (const x of [].concat(k)) n += this.m.delete(x) ? 1 : 0; return Array.isArray(k) ? n : n > 0; }
  async deleteAll() { await tick(); this.m.clear(); }
  async list({ prefix = '', start, end, limit, reverse } = {}) {
    await tick();
    const ks = [...this.m.keys()].filter(k => k.startsWith(prefix) && (start == null || k >= start) && (end == null || k < end)).sort(); if (reverse) ks.reverse();
    return new Map(ks.slice(0, limit ?? ks.length).map(k => [k, structuredClone(this.m.get(k))]));
  }
  async setAlarm(t) { this.alarm = t; }
  async getAlarm() { return this.alarm; }
  async deleteAlarm() { this.alarm = null; }
}
export function namespace(Cls, env = {}) {   // one object per name, each with its own storage. Requests overlap, as on Cloudflare: the object must line them up itself.
  // env: the bindings each object gets (v0.23: a group's object asks the Keys object for the push key)
  const objs = new Map();
  return {
    objs, idFromName: n => n,
    get: id => {
      if (!objs.has(id)) { const st = new Storage(); objs.set(id, { o: new Cls({ storage: st }, env), st }); }
      const { o, st } = objs.get(id);
      return { fetch: (u, init) => o.fetch(new Request(u, init)), alarm: () => { st.alarm = null; return o.alarm && o.alarm(); } };   // alarm(): tests fire it by hand
    },
  };
}
