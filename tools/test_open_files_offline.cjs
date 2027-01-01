// Open files, entirely synthetic in-memory responses.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/sw.js','utf8');
const stamp = '2026-12-29T01:02:03Z';

function phone(build) {
  const location = new URL('https://demo.invalid/bay/sw.js');
  const handlers = {}, entries = new Map();
  const key = req=>new URL(req.url || req).pathname;
  const cache = {
    async match(req) { return entries.get(key(req))?.clone(); },
    async put(req, response) { entries.set(key(req), response.clone()); },
    async delete(req) { return entries.delete(key(req)); }
  };
  let status = 0;
  const env = {
    self:{addEventListener(type, fn) { handlers[type] = fn; }, location},
    location, URL, Request, Response, Headers, setTimeout, clearTimeout,
    caches:{open:async ()=>cache, match:cache.match},
    async fetch() {
      if (!status) throw Error('offline');
      return new Response('',{status});
    }
  };
  vm.runInNewContext(source.replace(/build:\s*(['"])\1/, "build: '"+build+"'"),env);
  return async function read(name, reply=0) {
    const url = new URL(name,location);
    if (!entries.has(url.pathname)) await cache.put(url.href,Response.json({built:stamp}));
    status = reply;
    let answer;
    const jobs = [];
    handlers.fetch({request:new Request(url),respondWith(p){answer=p;},waitUntil(p){jobs.push(p);}});
    const response = await answer;
    await Promise.all(jobs);
    return response;
  };
}
for (const build of ['demo','']) for (const status of [402,401]) {
  test((build || 'free')+' open files offline after '+status,async ()=>{
    const read=phone(build);
    assert.equal((await read('data/app.json',status)).status,status);
    for (const name of ['app','history','wind']) {
      const hit=await read('data/'+name+'.json');
      assert.equal(hit.status,build ? 0 : 200,name);
    }
    for (const name of ['storms','accuracy','tides']) {
      const file='data/'+name+'.json?v=2';
      const hit=await read(file);
      assert.equal(hit.status,200,name);
      assert.equal(hit.headers.get('X-SFC-Saved'),'1');
      assert.equal((await hit.json()).built,stamp);
      assert.equal((await read(file,status)).status,status);
    }
    assert.equal((await read('data/app.json')).status,build ? 0 : 200);
  });
}
