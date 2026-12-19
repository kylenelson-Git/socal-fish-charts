/* Fish drawings (v0.35.0): every fish name the app can show -> its drawing in fish/ (made by tools/make_fish_art.py from the owner's
   printmaker originals, one per fish). A name with no drawing gets the
   plain fish (fish/fish.svg), never another fish's drawing. Each image's alt text is the fish's common name.
   Used by app.js (counts, Log a catch, Trip plan) and logpage.js (Log book). Tests: tools/test_fish_art.py. */
(() => {
  'use strict';
  // the app's names (Log book list, Trip plan, the counts' names after pipeline/landings.py) -> file name in fish/ (without -96.webp)
  const ART = {
    'Yellowtail': 'yellowtail', 'Calico bass': 'calico-bass', 'Sand bass': 'sand-bass', 'Spotted bay bass': 'spotted-bay-bass',
    'White seabass': 'white-seabass', 'Halibut': 'halibut', 'Sheephead': 'sheephead', 'Rockfish': 'rockfish', 'Vermilion rockfish': 'vermilion-rockfish',
    'Bocaccio': 'bocaccio', 'Lingcod': 'lingcod', 'Sculpin': 'sculpin', 'Whitefish': 'ocean-whitefish', 'Triggerfish': 'triggerfish', 'Bonito': 'bonito',
    'Barracuda': 'barracuda', 'Black sea bass': 'black-sea-bass', 'Bonefish': 'bonefish', 'Striped bass': 'striped-bass', 'Bluefin tuna': 'bluefin-tuna',
    'Yellowfin tuna': 'yellowfin-tuna', 'Skipjack': 'skipjack', 'Albacore': 'albacore', 'Dorado': 'dorado', 'Striped marlin': 'striped-marlin', 'Blue marlin': 'blue-marlin', 'Swordfish': 'swordfish',
    'Opah': 'opah', 'Wahoo': 'wahoo', 'Chinook salmon': 'chinook-salmon', 'Coho salmon': 'coho-salmon', 'Lobster': 'spiny-lobster', 'Crab': 'crab',
    // bait and sharks
    'Sardine': 'sardine', 'Mackerel': 'mackerel', 'Squid': 'squid', 'Thresher shark': 'thresher-shark', 'Leopard shark': 'leopard-shark', 'Mako shark': 'mako-shark',
  };
  // other words for the same fish (Trip plan and Layers say "Other rockfish" and "Vermilion"; a typed name may be the long one)
  const ALIAS = { 'other rockfish': 'Rockfish', 'ocean whitefish': 'Whitefish', 'spiny lobster': 'Lobster', 'california spiny lobster': 'Lobster',
    'pacific mackerel': 'Mackerel', 'market squid': 'Squid', 'skipjack tuna': 'Skipjack', 'mahi mahi': 'Dorado', 'mahi': 'Dorado', 'giant sea bass': 'Black sea bass', 'vermilion': 'Vermilion rockfish' };
  // names the app shows (the counts, pipeline/landings.py) that have no drawing yet: the plain fish, on purpose
  const PLAIN = ['Bullet tuna', 'Perch', 'Sargo', 'Spanish mackerel', 'Sanddab'];
  const FALLBACK = 'fish/fish.svg';
  const key = n => String(n == null ? '' : n).trim().replace(/\s+/g, ' ').toLowerCase();
  const BY = new Map();
  for (const [n, s] of Object.entries(ART)) BY.set(key(n), [n, s]);
  for (const [a, n] of Object.entries(ALIAS)) BY.set(a, [n, ART[n]]);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  // one crab drawing for every crab (Kyle, Dec 14): Rock crab, Dungeness crab, any count name whose last word is crab
  const find = name => { const k = key(name); return BY.get(k) || (/(^| )crab$/.test(k) ? BY.get('crab') : null) || null; };
  const src = (name, side = 96) => { const f = find(name); return f ? `fish/${f[1]}-${side}.webp` : FALLBACK; };
  // an <img> for a fish; size: the CSS width it shows at (the browser picks the 96 or 360 px file for the screen)
  function img(name, size = 32, cls = '') {
    const f = find(name), alt = esc(f ? f[0] : String(name || 'Fish').trim() || 'Fish');
    return f ? `<img class="fishart${cls ? ' ' + cls : ''}" src="fish/${f[1]}-96.webp" srcset="fish/${f[1]}-96.webp 96w, fish/${f[1]}-360.webp 360w" sizes="${+size || 32}px" alt="${alt}" decoding="async">`
      : `<img class="fishart plain${cls ? ' ' + cls : ''}" src="${FALLBACK}" alt="${alt}" decoding="async">`;
  }
  const files = () => [...new Set(Object.values(ART))].flatMap(s => [`fish/${s}-96.webp`, `fish/${s}-360.webp`]).concat(FALLBACK);
  window.sfcFish = Object.freeze({ img, src, find: n => (find(n) || [null])[0], files, ART: Object.freeze({ ...ART }), ALIAS: Object.freeze({ ...ALIAS }), PLAIN: Object.freeze(PLAIN.slice()), FALLBACK });
})();
