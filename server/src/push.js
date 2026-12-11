/* Web Push for the code-group server (v0.23): phone notifications for chat messages and hot bites, with WebCrypto only.

   - The server's own key pair (VAPID, RFC 8292) is made by the server the first time it's needed and kept in its Keys object, so
     no person ever holds it and it's never in the code. Phones subscribe with its public half; each push is signed with a short
     token (ES256) the push service checks.
   - Each push is encrypted for the one phone it goes to (RFC 8291, "aes128gcm"): only that phone can open it. What's inside is
     the group's message as the group scrambled it, so the push service can't read it twice over, and the server never could.
   - Push addresses are accepted only at the big push services (Apple, Google, Mozilla, Microsoft), so the server can't be used to
     send requests anywhere else. */
const te = new TextEncoder();
export const b64u = a => { let s = ''; for (const x of a) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
export const unb64u = s => Uint8Array.from(atob(String(s).replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const cat = (...as) => { const out = new Uint8Array(as.reduce((n, a) => n + a.length, 0)); let i = 0; for (const a of as) { out.set(a, i); i += a.length; } return out; };

// where a phone's push address may point: the push services browsers use (Safari/iPhone, Chrome/Android, Firefox, Edge)
const PUSH_HOSTS = [/^fcm\.googleapis\.com$/, /^android\.googleapis\.com$/, /(^|\.)push\.apple\.com$/, /^updates\.push\.services\.mozilla\.com$/, /\.notify\.windows\.com$/];
export function okEndpoint(u, env = {}) {
  if (typeof u !== 'string' || u.length > 1000) return false;
  let x; try { x = new URL(u); } catch (e) { return false; }
  if (x.username || x.password || x.hash) return false;
  const dev = String((env && env.PUSH_DEV_HOSTS) || '').split(',').filter(Boolean);   // tests only: a stand-in push service on this computer
  if (dev.includes(x.host)) return x.protocol === 'http:' || x.protocol === 'https:';
  return x.protocol === 'https:' && (x.port === '' || x.port === '443') && PUSH_HOSTS.some(r => r.test(x.hostname));
}

export function pushService(u) {   // which push service an address is at, for counting answers
  let h = ''; try { h = new URL(u).hostname; } catch (e) { return 'other'; }
  return /push\.apple\.com$/.test(h) ? 'apple' : /googleapis\.com$/.test(h) ? 'google' : /mozilla\.com$/.test(h) ? 'mozilla' : /notify\.windows\.com$/.test(h) ? 'microsoft' : 'other';
}
// Pushes are padded to a few sizes (what's encrypted: the message, a 2, then zeros), so a push's size says little about the message.
// 3,990 is the most that fits in the 4,096 bytes push services take (86 bytes of header, 16 of tag).
const PAD_SIZES = [512, 1024, 2048, 3072, 3990];
export const padTo = n => { const want = PAD_SIZES.find(x => x >= n + 1); return want ? want - (n + 1) : 0; };

export async function newVapid() {   // { jwk: the private key, pub: the public key as phones need it (65 bytes, base64url) }
  const kp = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  return { jwk: await crypto.subtle.exportKey('jwk', kp.privateKey), pub: b64u(new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey))) };
}
export async function vapidKey(v) { return { key: await crypto.subtle.importKey('jwk', v.jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']), pub: v.pub }; }
// The Authorization header for one push service: a token for its address, good for 12 hours (the services take up to 24)
export async function vapidAuth(v, endpoint, sub, t = Date.now()) {
  const aud = new URL(endpoint).origin, exp = Math.floor(t / 1000) + 12 * 3600;
  const head = b64u(te.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' }))), body = b64u(te.encode(JSON.stringify({ aud, exp, sub })));
  const sig = new Uint8Array(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, v.key, te.encode(`${head}.${body}`)));   // WebCrypto signs as r||s, which is what a JWT wants
  return { auth: `vapid t=${head}.${body}.${b64u(sig)}, k=${v.pub}`, exp: exp * 1000 };
}

async function hkdf(salt, ikm, info, bytes) {
  const k = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, k, bytes * 8));
}
// RFC 8291: the body of one push, for one phone. sub: { p: its p256dh key, a: its auth secret } (base64url). salt and as (an ECDH
// key pair) are made fresh for every push; tests pass the RFC's own example values to check this against the standard. pad: zero
// bytes after the record's end mark (RFC 8188 2: the receiver drops them).
export async function encryptPush(sub, plaintext, { salt, as, pad = 0 } = {}) {
  const ua = unb64u(sub.p), auth = unb64u(sub.a);
  as = as || await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const asPub = new Uint8Array(await crypto.subtle.exportKey('raw', as.publicKey));
  const uaKey = await crypto.subtle.importKey('raw', ua, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const ecdh = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: uaKey }, as.privateKey, 256));
  const ikm = await hkdf(auth, ecdh, cat(te.encode('WebPush: info\0'), ua, asPub), 32);
  salt = salt || crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdf(salt, ikm, te.encode('Content-Encoding: aes128gcm\0'), 16), nonce = await hkdf(salt, ikm, te.encode('Content-Encoding: nonce\0'), 12);
  const key = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, key, cat(plaintext, new Uint8Array([2]), new Uint8Array(pad))));   // 2: the last (only) record
  const head = new Uint8Array(21 + asPub.length); head.set(salt, 0); new DataView(head.buffer).setUint32(16, 4096); head[20] = asPub.length; head.set(asPub, 21);
  return cat(head, ct);
}
