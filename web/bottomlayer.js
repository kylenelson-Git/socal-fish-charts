/* Map colors, public places and protected areas on a gathered terrain grid. */
(() => {
'use strict';

const NO_READING = [150, 150, 150];
const STRETCH = 4, FT = 3.28084;   // heights, as the screen says them

// Between successive box edges the same vertical spans cover the grid.
// Check each strip from north to south, including adjoining boxes.
function coversGrid(boxes, maxX, maxY) {
  const edges = new Set([0]);
  for (const [left, , right] of boxes) {
    if (left > 0 && left < maxX) edges.add(left);
    if (right > 0 && right < maxX) edges.add(right);
  }
  const byNorth = boxes.slice().sort((a, b) => a[1] - b[1]);
  for (const x of edges) {
    let covered = 0;
    for (const [left, top, right, bottom] of byNorth) {
      if (x < left || x >= right) continue;
      if (top > covered) return false;
      covered = Math.max(covered, bottom);
    }
    if (covered < maxY) return false;
  }
  return true;
}

// Offshore banks lie at the deep, dark end of the map's colors. Fit the colors
// to the 8 nautical miles around the place where even the shallow part is deeper than this (ft).
const OFFSHORE = 120, AROUND = 4 * 1852;

// Count only water actually colored by the terrain skin. Integer-foot
// bins cover the full signed quarter-meter tile range without sorting.
// near: only the samples within that many rows and columns of the middle. Then
// null means there is shallow water or land there, so the map's own colors
// already show the shape.
function fitDepth(d, striped, source, key, near) {
  const bins = new Uint32Array(32768);
  let count = 0;
  for (let i = 0; i < d.length; i++) {
    if (near && (Math.abs(i % near.w - near.x) > near.across || Math.abs(Math.floor(i / near.w) - near.y) > near.down)) continue;
    if (near && d[i] <= 0) return null;
    if (!(d[i] > 0) || !Number.isFinite(d[i]) || striped?.[i]) continue;
    bins[Math.min(bins.length - 1, Math.round(d[i]))]++;
    count++;
  }
  if (!count) return near ? null : (x, y, feet) => source.color(feet);
  function percentile(p) {
    let rank = Math.floor((count - 1) * p), i = 0;
    while (rank >= bins[i]) rank -= bins[i++];
    return i;
  }

  // Favor the top of a bank over the drop-off beside it. Ignore isolated
  // extremes, and never stretch a flat bottom across less than 60 feet.
  const start = percentile(near ? .003 : .02);
  if (near && percentile(.02) < OFFSHORE) return null;
  const end = Math.min(percentile(.98), Math.max(start + 60, percentile(.72)));
  const step = end - start > 600 ? 100 : end - start > 200 ? 20 : 10;
  const low = Math.max(0, step * Math.round(Math.min(start, (start + end - 60) / 2) / step));
  const high = Math.max(low + 60, step * Math.round(end / step));

  // Sample the active map palette over its own logarithmic depth scale.
  // Space these same colors linearly between the new labels on both surfaces.
  const [a, b] = source.range.map(Math.log1p);
  const palette = Array.from({ length: 257 }, (_, i) =>
    source.color(Math.expm1(a + (b - a) * i / 256)));
  const stops = palette.map(rgb => `rgb(${rgb.join(',')})`);
  key.low = low.toLocaleString('en-US') + (d.some((v, i) => v > 0 && v < low && !striped?.[i]) ? ' or less' : '');
  key.high = high.toLocaleString('en-US') + '+ ft';
  key.ramp = `linear-gradient(90deg, ${stops.join(',')})`;
  const scale = 256 / (high - low);
  return (x, y, feet) => palette[Math.max(0, Math.min(256, Math.round((feet - low) * scale)))];
}

function waterColor(grid, temp, toLatLng) {
  // Longitude depends only on the column and Mercator latitude only on the row.
  const columns = new Float64Array(grid.w), rows = new Float64Array(grid.h);
  for (let x = 0; x < grid.w; x++) columns[x] = toLatLng(grid, x, 0).lng;
  for (let y = 0; y < grid.h; y++) rows[y] = toLatLng(grid, 0, y).lat;
  const point = { lat: 0, lng: 0 };
  return (x, y) => {
    point.lat = rows[y];
    point.lng = columns[x];
    const reading = temp.sample(point);
    return Number.isFinite(reading) ? temp.color(reading) : NO_READING;
  };
}

// The step between depth lines, by how much the bottom changes in the view: fine
// over a flat, coarse over a canyon, so the lines tell the shape and don't run together.
function lineStep(d, striped) {
  const bins = new Uint32Array(32768);
  let count = 0;
  for (let i = 0; i < d.length; i++) {
    if (!(d[i] > 0) || striped?.[i]) continue;
    bins[Math.min(bins.length - 1, Math.round(d[i]))]++;
    count++;
  }
  const at = p => { let rank = Math.floor((count - 1) * p), i = 0; while (rank >= bins[i]) rank -= bins[i++]; return i; };
  const range = count ? at(.98) - at(.02) : 0;
  return [5, 10, 20, 50].find(step => step >= range / 70) || 100;
}

// The surface current over the square, read on a small lattice and blended between.
// Only on views fine enough to show the side of a bank. null: no reading, or slack.
// It changes while the view is open (a new hour, a reading grown too old), so the
// lattice is read again for every painting, and its key tells when to paint again.
const SLACK = .1 / 1.94384, FINE = 20, LATTICE = 4;
function readWater(grid, read, toLatLng) {
  const n = LATTICE, cells = [];
  if (read) for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++)
    cells.push(read(toLatLng(grid, (grid.w - 1) * i / n, (grid.h - 1) * j / n)) || null);
  return { cells, key: cells.map(c => c ? [Math.round(Math.hypot(c.u, c.v) * 1.94384 * 20), Math.round(Math.atan2(c.v, c.u) * 18 / Math.PI), c.words].join() : '-').join('|') };   // (to 0.05 kn and 10 degrees: a model's drift moves a little all the time)
}
function flowOver(grid, cells) {
  const n = LATTICE;
  if (grid.mx > FINE || !cells.some(c => c && Math.hypot(c.u, c.v) >= SLACK)) return null;
  return (x, y) => {
    const a = x / (grid.w - 1) * n, b = y / (grid.h - 1) * n;
    const i = Math.min(n - 1, Math.floor(a)), j = Math.min(n - 1, Math.floor(b)), s = a - i, t = b - j, k = j * (n + 1) + i;
    let u = 0, v = 0;
    for (const [cell, share] of [[cells[k], (1 - s) * (1 - t)], [cells[k + 1], s * (1 - t)], [cells[k + n + 1], (1 - s) * t], [cells[k + n + 2], s * t]]) {
      if (!share) continue;
      if (!cell) return null;
      u += cell.u * share;
      v += cell.v * share;
    }
    return Math.hypot(u, v) >= SLACK ? { u, v } : null;
  };
}

// How the true ground (never the stretched one) falls away at a sample, over about 60
// yards: slope, and the way down as east and south. null beside a gap, land or stripes.
function fall({ d, w, h, mx }, x, y, striped) {
  const s = Math.max(1, Math.round(28 / mx)), i = y * w + x;
  if (x < s || y < s || x >= w - s || y >= h - s) return null;
  const west = d[i - s], east = d[i + s], north = d[i - s * w], south = d[i + s * w];
  if (!(west > 0 && east > 0 && north > 0 && south > 0 && d[i] > 0)) return null;
  if (striped && (striped[i] || striped[i - s] || striped[i + s] || striped[i - s * w] || striped[i + s * w])) return null;
  const run = 2 * s * mx * FT, a = (east - west) / run, b = (south - north) / run, slope = Math.hypot(a, b);
  return { slope, east: slope ? a / slope : 0, south: slope ? b / slope : 0 };
}

// 0 to 1: steep ground (a true slope over 8 degrees) whose face the current runs into.
function faces(ground, flow) {
  if (!ground || !flow || ground.slope <= .14) return 0;
  const into = (-ground.east * flow.u + ground.south * flow.v) / Math.hypot(flow.u, flow.v);
  return into <= .55 ? 0 : Math.min(1, (ground.slope - .14) / .08) * Math.min(1, (into - .55) / .2);
}

const PINK = [255, 70, 150];
function tintFacing(image, grid, d, striped, flow) {
  const p = image.data, { w, h } = grid;
  let any = false;
  const at = { ...grid, d };
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const ground = fall(at, x, y, striped); if (!ground || ground.slope <= .14) continue;   // (nearly flat, or not known: no need to ask the water)
    const water = flow(x, y);
    // (it fades in just over slack, so weak water leaves no edge that looks like bottom)
    const share = water && faces(ground, water) * Math.min(1, (Math.hypot(water.u, water.v) / SLACK - 1) / .4) * .6;
    if (!share) continue;
    any = true;
    const i = 4 * (y * w + x), light = (p[i] * .3 + p[i + 1] * .5 + p[i + 2] * .2) / 150;
    for (let k = 0; k < 3; k++) p[i + k] = p[i + k] * (1 - share) + PINK[k] * light * share;
  }
  return any;
}

const visible = point => !point.out && !point.hidden && Number.isFinite(point.x) && Number.isFinite(point.y);

// The state's map on the bottom: percent rock for each sample, 255 where the state has no map. Darker with depth, so the shape reads.
const STONE = [194, 91, 43], SAND = [228, 207, 164], UNMAPPED = [118, 134, 146];
const KINDS = [[STONE, 'Rock'], [SAND, 'Sand or mud'], [UNMAPPED, 'Not mapped']];
function rockColor({ rock, w }) {
  return (x, y, feet) => {
    const share = rock[y * w + x], deep = 1 - .3 * Math.min(1, feet / 900);
    return share === 255 ? UNMAPPED.map(c => c * deep) : SAND.map((c, k) => (c + (STONE[k] - c) * share / 100) * deep);
  };
}
function rockWords(grid, x, y) {
  // At the map's edge nothing is said: every sample around the place has to be mapped.
  for (const j of [Math.floor(y), Math.ceil(y)]) for (const i of [Math.floor(x), Math.ceil(x)]) if (grid.rock[j * grid.w + i] === 255) return '';
  const share = grid.rock[Math.round(y) * grid.w + Math.round(x)];
  return `${share >= 50 ? 'Rock' : share ? 'Patchy rock' : 'Sand or mud'} on the state’s map`;
}

function publicLabels(data, grid, project, labels) {
  const candidates = [];
  for (const { name, latlng, note, private: personal } of data.names) {
    if (personal || !name || !latlng) continue;
    const { x, y } = project(latlng);
    if (!(x >= 0 && x <= grid.w - 1 && y >= 0 && y <= grid.h - 1)) continue;
    const mexico = data.inMexico(latlng);
    const detail = note || (mexico && data.mexicoNote);
    if (mexico && !detail) continue;

    const plate = document.createElement('span'), leader = document.createElement('span');
    plate.className = 'b3dLabel';
    leader.className = 'b3dLeader';
    plate.style.whiteSpace = 'pre';
    plate.textContent = detail ? name + '\n' + detail : name;
    labels.append(leader, plate);
    candidates.push({ x, y, name, plate, leader });
  }
  // Batch all size reads at mount. Turning only changes transforms.
  for (const item of candidates) {
    const { width, height } = item.plate.getBoundingClientRect();
    item.width = Math.ceil(width);
    item.height = Math.ceil(height);
  }
  labels.replaceChildren();
  return candidates;
}

// Around a point: above, below, right, left. Returns the plate's corner, or null.
// alone: only the plate itself needs the room (its stem may cross the pin), and it slides
// sideways to stay on the picture.
function freeSpot({ x, y }, w, h, taken, width, height, gap = 12, sides = 4, alone = false) {
  const across = alone ? Math.max(4, Math.min(width - 4 - w, x - w / 2)) : x - w / 2;
  const ways = [[across, y - h - gap, -90], [across, y + gap, 90],
    [x + gap, y - h / 2, 0], [x - w - gap, y - h / 2, 180]];
  for (const [left, top, angle] of ways.slice(0, sides)) {
    const box = alone ? { left, right: left + w, top, bottom: top + h } : { left: Math.min(x, left), right: Math.max(x, left + w),
      top: Math.min(y, top), bottom: Math.max(y, top + h) };
    if (box.left < 2 || box.right > width - 2 || box.top < 2 || box.bottom > height - 2) continue;
    if (taken.some(r => box.left < r.right + 2 && box.right + 2 > r.left &&
                        box.top < r.bottom + 2 && box.bottom + 2 > r.top)) continue;
    taken.push(box);
    return { left, top, angle };
  }
  return null;
}

function show(labels, item, spot, point) {
  const { plate, leader } = item;
  if (!spot) {
    plate.remove();
    leader?.remove();
    return;
  }
  plate.style.transform = `translate(${spot.left}px, ${spot.top}px)`;
  if (leader) leader.style.transform = `translate(${point.x}px, ${point.y - 1}px) rotate(${spot.angle}deg)`;
  if (!plate.parentNode) labels.append(...[leader, plate].filter(Boolean));
}

function placeNames(labels, candidates, view, center, grid, { width, height }, taken) {
  const names = new Set();
  for (const item of candidates) {
    item.distance = ((item.x - center.x) * grid.mx) ** 2 + ((item.y - center.y) * grid.my) ** 2;
  }
  candidates.sort((a, b) => a.distance - b.distance);
  for (const item of candidates) {
    const point = names.size < 8 && !names.has(item.name) && view.at(item.x, item.y);
    const spot = point && visible(point) ? freeSpot(point, item.width, item.height, taken, width, height) : null;
    if (spot) names.add(item.name);
    show(labels, item, spot, point);
  }
}

// Plates of ours that stand on a sample: made and measured in one go, placed on every drawing.
function plates(labels, list) {
  for (const item of list) {
    item.plate = document.createElement('span');
    item.plate.className = item.kind;
    item.plate.textContent = item.text;
    if (item.tail) {   // a long name is cut short, never what follows it
      const name = document.createElement('span'), tail = document.createElement('span');
      name.textContent = item.text;
      tail.textContent = item.tail;
      item.plate.replaceChildren(name, tail);
    }
    labels.append(item.plate);
  }
  for (const item of list) {
    const box = item.plate.getBoundingClientRect();
    item.width = Math.ceil(box.width);
    item.height = Math.ceil(box.height);
  }
  for (const item of list) item.plate.remove();
  return list;
}

// The highest places in the square, by the Bottom map's own finder, on samples about
// 16 m apart. One in an uncertain place, or judged by it, is left out.
function tops(grid, { striped, clean = grid.d }) {
  const find = window.SFCDepth?.highSpots;
  if (!find) return [];
  // clean: the ground as drawn, without the single soundings far off their neighbors.
  const { w, h, mx } = grid, d = clean, step = Math.max(1, Math.round(16 / mx)), a = Math.floor(w / step), b = Math.floor(h / step);
  const up = new Float32Array(a * b).fill(NaN);
  for (let y = 0; y < b; y++) for (let x = 0; x < a; x++) {
    const i = (y * w + x) * step;
    if (d[i] > 0 && !striped?.[i]) up[y * a + x] = -d[i];
  }
  const least = Math.max(4, Math.min(40, .3 * step * mx));
  return find(up, a, b, { ringPx: 20, minDepth: 8, maxDepth: 6000, minRise: ft => Math.max(least, ft * .03), max: 20 })
    .map(p => {
      // The finder looks at every other sample or so, evened out: the top itself is close by.
      const depths = grid.stored || d, cx = p.x * step, cy = p.y * step, reach = 2 * step;
      let x = cx, y = cy, feet = clean[cy * w + cx] === grid.d[cy * w + cx] ? depths[cy * w + cx] : clean[cy * w + cx];
      for (let j = Math.max(0, cy - reach); j <= Math.min(h - 1, cy + reach); j++) for (let i = Math.max(0, cx - reach); i <= Math.min(w - 1, cx + reach); i++) {
        const k = j * w + i;
        if (depths[k] > 0 && depths[k] < feet && !striped?.[k] && clean[k] === grid.d[k]) { x = i; y = j; feet = depths[k]; }
      }
      return { x, y, feet };
    });
}

// All rings participate in one even-odd test, including holes.
function contains(area, { lat, lng }) {
  let inside = false;
  for (const ring of area.rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [a, b] = ring[i], [c, d] = ring[j];
      if ((a > lat) !== (c > lat) && lng < b + (d - b) * (lat - a) / (c - a)) inside = !inside;
    }
  }
  return inside;
}

// Interpolate only on a complete native cell. A shared edge can have
// support on either side even when the other side touches a gap.
function gridDepth({ d, w, h }, x, y) {
  if (!(x >= 0 && y >= 0 && x <= w - 1 && y <= h - 1)) return null;
  for (let row = Math.floor(y); row >= y - 1; row--) {
    if (row < 0 || row >= h - 1) continue;
    for (let col = Math.floor(x); col >= x - 1; col--) {
      if (col < 0 || col >= w - 1) continue;
      const k = row * w + col, u = x - col, v = y - row;
      const top = d[k] * (1 - u) + d[k + 1] * u;
      const bottom = d[k + w] * (1 - u) + d[k + w + 1] * u;
      const feet = top * (1 - v) + bottom * v;
      if (Number.isFinite(feet)) return feet;
    }
  }
  return null;
}

const WAYS = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest'];
// How far the bottom drops in the next 100 yards, and which way. '' where the samples
// are too far apart to say, or the ground on the way is missing or uncertain.
function slopeWords(x, y, grid, { striped, flow, later }) {
  if (grid.mx > 35) return '';
  const col = Math.round(x), row = Math.round(y), down = fall(grid, col, row, striped);
  if (!down) return '';
  const from = gridDepth(grid, x, y), steps = Math.max(4, Math.ceil(91.44 / grid.mx));
  if (from == null) return '';
  // Every step of the way counts: a hole or a gully can end before the 100 yards do.
  let feet = 0, yards = 100;
  for (let k = 1; k <= steps; k++) {
    const reach = 91.44 / grid.mx * k / steps, tx = col + down.east * reach, ty = row + down.south * reach, to = gridDepth(grid, tx, ty);
    if (!(to > 0) || striped?.[Math.round(ty) * grid.w + Math.round(tx)]) return '';
    if (to - from > feet) { feet = to - from; yards = Math.max(10, 10 * Math.round(10 * k / steps)); }
  }
  if (feet < 3) return down.slope < .03 ? 'nearly flat here' : '';
  const way = WAYS[Math.round(Math.atan2(down.east, -down.south) * 4 / Math.PI + 8) % 8];
  return `drops ${feet < 100 ? Math.round(feet) : 5 * Math.round(feet / 5)} ft in ${yards} yards to the ${way}` +
    (faces(down, flow?.(col, row)) ? later ? ' · would face the surface current ' + later : ' · faces the surface current' : '');
}

function describe(point, grid, prepared, data, areas, toLatLng) {
  const { x, y } = point;
  // The rendered mesh can be dequantized. Tap notes use the stored depths.
  const feet = gridDepth(grid.stored ? {...grid, d: grid.stored} : grid, x, y);
  if (feet == null) return null;
  const location = toLatLng(grid, x, y);
  const primary = data.mpaAt(location);
  const matches = primary ? [primary] : [];
  for (const area of areas || []) {
    if (area === primary || !contains(area, location)) continue;
    if (!matches.some(m => m.name === area.name && m.rule === area.rule)) matches.push(area);
  }
  const uncertain = feet > 0 && prepared.doubt.some(([left, top, right, bottom]) =>
    x >= left && x <= right && y >= top && y <= bottom);
  const depth = data.depthText(feet, uncertain), drop = uncertain ? '' : slopeWords(x, y, grid, prepared), rock = prepared.stone && feet > 0 ? rockWords(grid, x, y) : '';
  const mexico = data.inMexico(location);
  if (matches.length) {
    const [first, ...others] = matches;
    const lines = [first.rule, ...others.map(a => `${a.name}: ${a.rule}`)];
    if (mexico) lines.push(data.mexicoNote);
    return { depth, drop, rock, protectedArea: true, title: first.name, text: lines.join('\n') };
  }
  if (mexico) return { depth, drop, rock, title: data.mexicoNote, text: '' };
  return { title: depth, drop, rock, text: '' };
}

// Clip in grid space first. Long lines can cross the square with both
// original endpoints outside, and a clipped edge is not a new boundary.
function clip(a, b, grid) {
  let start = 0, end = 1;
  const dx = b.x - a.x, dy = b.y - a.y;
  for (const [origin, delta, limit] of [[a.x, dx, grid.w - 1], [a.y, dy, grid.h - 1]]) {
    if (!delta) {
      if (origin < 0 || origin > limit) return null;
      continue;
    }
    const t0 = -origin / delta, t1 = (limit - origin) / delta;
    start = Math.max(start, Math.min(t0, t1));
    end = Math.min(end, Math.max(t0, t1));
  }
  if (start >= end || (!dx && !dy)) return null;
  // Stay just inside the supported cells at a cut edge, even after SVG rounding.
  const point = t => ({
    x: Math.min(grid.w - 1.001, Math.max(.001, a.x + t * dx)),
    y: Math.min(grid.h - 1.001, Math.max(.001, a.y + t * dy))
  });
  return [start ? point(start) : a, end < 1 ? point(end) : b];
}

function lineSegments(points, grid, closed) {
  const segments = [];
  for (let i = closed ? 0 : 1; i < points.length; i++) {
    const segment = clip(points[i ? i - 1 : points.length - 1], points[i], grid);
    if (segment) segments.push(segment);
  }
  return segments;
}

// Intersect diagonal hatch lines with all the original rings before clipping
// them to the square. This keeps holes clear even at the edge of the view.
function hatching(rings, grid, step) {
  const strokes = [];
  for (let sum = step / 2; sum < grid.w + grid.h - 2; sum += step) {
    const crossings = [];
    for (const ring of rings) {
      for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const a = ring[j], b = ring[i], from = a.x + a.y, to = b.x + b.y;
        if ((from > sum) === (to > sum)) continue;
        const x = a.x + (b.x - a.x) * (sum - from) / (to - from);
        crossings.push({ x, y: sum - x });
      }
    }
    crossings.sort((a, b) => a.x - b.x);
    for (let i = 1; i < crossings.length; i += 2) {
      const stroke = clip(crossings[i - 1], crossings[i], grid);
      if (stroke) strokes.push(stroke);
    }
  }
  return strokes;
}

function areaGeometry(areas, project, grid) {
  const result = [];
  for (const area of areas || []) {
    const rings = area.rings.map(ring => ring.map(([lat, lng]) => project({ lat, lng })));
    const outline = rings.flatMap(ring => lineSegments(ring, grid, true));
    if (!outline.length && !contains(area, { lat: grid.lat1, lng: grid.lon0 })) continue;
    result.push({ area, rings, outline });
  }
  return result;
}

function strokes(overlay) {
  overlay.setAttribute('pointer-events', 'none');
  function path(color, width, dash) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    node.setAttribute('fill', 'none');
    node.setAttribute('stroke', color);
    node.setAttribute('stroke-width', width);
    if (dash) node.setAttribute('stroke-dasharray', dash);
    overlay.append(node);
    return node;
  }
  const limited = path('#7b2ff7', 1.8, '6 5');
  const stripes = path('#d61f45', 1.7);
  const reserve = path('#d61f45', 2.2);
  const casing = path('#fff', 5);
  casing.setAttribute('opacity', '.75');
  const boundary = path('#b45309', 2.4, '10 6');
  const arrowEdge = path('#0b1920', 7), arrow = path('#fff', 3.4);
  const ownStem = path('#fff', 2), ownDot = path('#fff', 11), ownHeart = path('#ff4f8f', 8);
  const highStem = path('#ffd76a', 2), highDot = path('#ffd76a', 6);
  arrow.setAttribute('class', 'b3dArrow');
  const fan = path('#fff', 1), wakeEdge = path('#0a1a22', 7), wake = path('#fff', 3.5), aheadEdge = path('#0a1a22', 8), ahead = path('#ffd23f', 4.5, '9 6');
  const closed = path('#ff3b30', 6), tickEdge = path('#0a1a22', 15), tick = path('#ffd23f', 10), mastEdge = path('#0a1a22', 5), mast = path('#fff', 2.2, '4 3');
  const ring = path('#fff', 2.5), boat = path('#fff', 2.5);
  const course = { fan, wakeEdge, wake, aheadEdge, ahead, closed, tickEdge, tick, mastEdge, mast, ring, boat };
  for (const name in course) {
    course[name].setAttribute('class', 'b3dCourse b3d' + name[0].toUpperCase() + name.slice(1));
    course[name].setAttribute('stroke-linejoin', 'round');
    if (name !== 'ahead' && name !== 'mast') course[name].setAttribute('stroke-linecap', 'round');
  }
  fan.setAttribute('fill', '#ffe08a');
  fan.setAttribute('fill-opacity', '.28');
  fan.setAttribute('stroke-opacity', '.7');
  for (const node of [arrowEdge, arrow, ownDot, ownHeart, highDot]) {
    node.setAttribute('stroke-linecap', 'round');
    node.setAttribute('stroke-linejoin', 'round');
  }
  return { limited, stripes, reserve, casing, boundary, arrowEdge, arrow, ownStem, ownDot, ownHeart, highStem, highDot, ...course };
}

// Interpolate short straight stretches only where the native depth field
// supports them. Spend additional visibility queries on bends and gaps.
function traceLines(segments, view, grid, scale) {
  const vertical = scale * STRETCH / (FT * grid.mx);
  let path = '', previous, last;
  function draw(point) {
    if (visible(point)) {
      const command = last && visible(last) ? 'L' : 'M';
      path += command + point.x.toFixed(5) + ' ' + point.y.toFixed(5);
    }
    last = point;
  }
  function span(x, y, dx, dy, length, end) {
    if (visible(last) && visible(end)) {
      const startFt = gridDepth(grid, x, y), endFt = gridDepth(grid, x + dx, y + dy);
      const probes = Math.ceil(length * 2);
      for (let k = 1; k < probes; k++) {
        const t = k / probes;
        const feet = gridDepth(grid, x + dx * t, y + dy * t);
        if (feet == null) {
          last = null;
          break;
        }
        const deviation = Math.abs(feet - (startFt + (endFt - startFt) * t)) * vertical;
        if (deviation > .25 && length > 1) {
          const mx = x + dx / 2, my = y + dy / 2;
          span(x, y, dx / 2, dy / 2, length / 2, view.at(mx, my));
          span(mx, my, dx / 2, dy / 2, length / 2, end);
          return;
        }
      }
    }
    draw(end);
  }
  for (const [a, b] of segments) {
    if (a !== previous) {
      last = null;
      draw(view.at(a.x, a.y));
    }
    previous = b;
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    const steps = Math.max(1, Math.ceil(length * scale / 48));
    const dx = (b.x - a.x) / steps, dy = (b.y - a.y) / steps;
    for (let i = 0; i < steps; i++) {
      const x = a.x + dx * i, y = a.y + dy * i;
      span(x, y, dx, dy, length / steps, view.at(x + dx, y + dy));
    }
  }
  return path.includes('L') ? path : '';
}

function showAreas(paths, geometry, border, grid, view, scale) {
  let red = '', purple = '', hatch = '';
  for (const region of geometry) {
    const line = traceLines(region.outline, view, grid, scale);
    if (region.area.noTake) {
      red += line;
      if (region.scale !== scale) {
        region.scale = scale;
        region.hatch = hatching(region.rings, grid, 28 / scale);
      }
      hatch += traceLines(region.hatch, view, grid, scale);
    } else {
      purple += line;
    }
  }
  paths.limited.setAttribute('d', purple);
  paths.reserve.setAttribute('d', red);
  paths.stripes.setAttribute('d', hatch);
  const line = traceLines(border, view, grid, scale);
  paths.boundary.setAttribute('d', line);
  paths.casing.setAttribute('d', line);
  return !!(red || purple || hatch);
}

function stripesVisible(boxes, grid, view, center) {
  for (const [west, north, east, south] of boxes) {
    const left = Math.max(0, Math.floor(west)), right = Math.min(grid.w - 1, Math.ceil(east));
    const top = Math.max(0, Math.floor(north)), bottom = Math.min(grid.h - 1, Math.ceil(south));
    const x = Math.min(right, Math.max(left, center.x));
    const y = Math.min(bottom, Math.max(top, center.y));
    if (visible(view.at(x, y))) return true;
    for (const col of [left, (left + right) / 2, right]) {
      for (const row of [top, (top + bottom) / 2, bottom]) {
        if (visible(view.at(col, row))) return true;
      }
    }
  }
  return false;
}

// ----- the boat and its drift -----

const feetText = feet => Math.round(feet).toLocaleString('en-US');

// What the boat is about to drift over, in one line. line: {t, feet, uncertain}[] from the boat on,
// t in minutes, feet null where nothing can be said. Swings under 6 ft, or 2% of the depth, aren't told.
function whatNext(line) {
  const stop = line.findIndex(p => p.feet == null), known = stop < 0 ? line : line.slice(0, stop), cut = line[stop];
  const minutes = t => Math.max(1, Math.round(t)), last = known[known.length - 1];
  const rest = cut ? (cut.uncertain ? 'depth uncertain' : cut.inside === false ? 'the line leaves this view' : 'no depths') + (cut.t < 1 ? (cut.inside === false ? '' : ' from here') : ` after ${minutes(cut.t)} min`) : '';
  const and = words => words + (rest && (words ? '. ' : '') + rest.charAt(0).toUpperCase() + rest.slice(1));
  if (known.length < 2 || last.t < 1) return and('');
  const from = known[0].feet, least = Math.max(6, .02 * from), turns = [];
  let deep = known[0], high = known[0], way = 0;
  for (const p of known) {
    if (p.feet > deep.feet) deep = p;
    if (p.feet < high.feet) high = p;
    if (way !== 1 && p.feet - high.feet >= least) {
      if (way) turns.push({ ...high, way });
      way = 1;
      deep = p;
    } else if (way !== -1 && deep.feet - p.feet >= least) {
      if (way) turns.push({ ...deep, way });
      way = -1;
      high = p;
    }
    // The other end starts over at each turn.
    if (way === 1 && deep === p) high = p;
    if (way === -1 && high === p) deep = p;
  }
  if (way) turns.push({ ...(way > 0 ? deep : high), way });
  if (!turns.length) return and(`Little change in the next ${minutes(last.t)} min`);
  // Two swings at most, the first and the biggest after it: the profile shows the rest.
  const a = turns[0], swing = i => Math.abs(turns[i].feet - turns[i - 1].feet), big = turns.reduce((m, _, i) => i && (!m || swing(i) > swing(m)) ? i : m, 0), b = turns[big], to = `${a.way > 0 ? 'Drops' : 'Rises'} to ${feetText(a.feet)} ft in ${minutes(a.t)} min`;
  if (big) return and(`${to}, ${big > 1 ? 'later ' : ''}${b.way > 0 ? 'drops' : 'rises'} ${big > 1 ? 'to ' + feetText(b.feet) : feetText(swing(big))} ft by ${minutes(b.t)} min`);
  if (cut) return and(to);
  if (a.t >= .8 * last.t) return `${a.way > 0 ? 'Deeper' : 'Shallower'} all the way: ${feetText(Math.abs(a.feet - from))} ft ${a.way > 0 ? 'deeper' : 'shallower'} in ${minutes(a.t)} min`;
  return `${to}, then little change`;
}

// The boat and the planner's line on the ground that's loaded: places in samples, depths as a tap reads them.
// wider: the same for the square this closer look was taken from, for the depths past its edge.
function course(grid, prepared, boat, drift, project, wider) {
  const { striped, clean } = prepared, stored = grid.stored ? { ...grid, d: grid.stored } : grid, tidy = clean && { ...grid, d: clean };
  function read(p) {
    const { x, y } = project(p), k = Math.round(y) * grid.w + Math.round(x);
    const inside = x >= 0 && y >= 0 && x <= grid.w - 1 && y <= grid.h - 1, uncertain = inside && !!striped?.[k];
    // Beside a stray sounding too: between samples it would pull the depth along.
    const c = Math.floor(y) * grid.w + Math.floor(x), stray = tidy && [c, c + 1, c + grid.w, c + grid.w + 1].some(i => clean[i] !== grid.d[i] && !Number.isNaN(grid.d[i]));
    if (!inside && wider) return { ...wider(p), x, y, inside };
    const feet = inside && !uncertain ? gridDepth(stray ? tidy : stored, x, y) : null;
    return { x, y, t: p.t, bad: !!p.bad, inside, uncertain, feet: feet > 0 ? feet : null };
  }
  if (drift === undefined) return read;
  const at = read(boat), line = (drift?.line || []).map(read), end = line.length ? line[line.length - 1].t : 0;
  return { at, line, past: (drift?.past || []).map(read), next: line.length > 1 ? whatNext(line) : '',
    fan: drift?.fan && line.length > 1 ? [...drift.fan.left, ...[...drift.fan.right].reverse()].map(read) : [],
    ticks: [5, 10, 15].filter(t => t <= end + .01).map(t => ({ ...line.reduce((a, b) => Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a), t })),
    heading: boat.cog ?? drift?.to ?? null, fresh: !boat.old, still: !!boat.old || !!drift?.dim };
}

// water(latlng) is the surface current at the hour the screen shows, later() that hour in words, or '' for now.
function create({ terrain, data, signal, toSample, toLatLng, water: current = place => data.current?.(place), later = () => '' }) {
  function prepare(grid) {
    const doubt = [], maxX = grid.w - 1, maxY = grid.h - 1;
    for (const [south, west, north, east] of grid.uncertain || data.doubt) {
      const nw = toSample(grid, { lat: north, lng: west });
      const se = toSample(grid, { lat: south, lng: east });
      if (se.x < 0 || nw.x > maxX || se.y < 0 || nw.y > maxY) continue;
      // Keep the actual edges. Clipping would turn interior depths into
      // interpolation controls along the rim of the gathered square.
      doubt.push([nw.x, nw.y, se.x, se.y]);
    }
    return { doubt, allUncertain: coversGrid(doubt, maxX, maxY) };
  }

  // flowing: the sides that face the surface current are marked too (depth only).
  function paint(grid, prepared, mode, flowing) {
    const temperature = mode === 'temp', stone = mode === 'rock' && !!grid.rock;
    prepared.stone = stone;
    const how = temperature ? 'temp' : stone ? 'rock' : 'depth';
    if (prepared.plain?.how !== how) prepared.plain = { how, ...dry(grid, prepared, temperature, stone) };
    const { picture, key, depths } = prepared.plain;
    // Only the water changes from one hour to the next: the picture under its pink is kept.
    const image = new ImageData(new Uint8ClampedArray(picture.data), grid.w, grid.h);
    const water = readWater(grid, current, toLatLng);
    prepared.water = water.key;
    prepared.later = later();
    prepared.flow = flowing ? flowOver(grid, water.cells) : null;
    prepared.facing = !!(!temperature && prepared.flow && tintFacing(image, grid, depths, prepared.striped, prepared.flow));
    return { image, key, lines: prepared.lines, facing: prepared.facing };
  }

  // The bottom in its colors, without the water.
  function dry(grid, prepared, temperature, stone) {
    const source = temperature ? data.temp : data.depth;
    const color = temperature ? waterColor(grid, source, toLatLng) : stone ? rockColor(grid) :
      (x, y, feet) => source.color(feet);
    const [low, high] = source.range;
    const key = {
      title: temperature ? `Water temp, ${source.day}` : 'Depth',
      low: temperature ? low.toFixed(1) : low.toLocaleString('en-US'),
      high: temperature ? `${high.toFixed(1)}°F` : `${high.toLocaleString('en-US')} ft`,
      ramp: source.ramp,
    };
    const near = { w: grid.w, x: (grid.w - 1) / 2, y: (grid.h - 1) / 2, across: AROUND / grid.mx, down: AROUND / grid.my };
    if (stone) Object.assign(key, { title: grid.rock.every(share => share === 255) ? 'The state hasn’t mapped rock and sand here' : '', kinds: KINDS });
    let depths = grid.d;
    const fitColor = (d, striped) => {
      depths = d;
      prepared.striped = striped;
      prepared.clean = d;
      return temperature || stone ? color : fitDepth(d, striped, source, key, grid.close || grid.detail ? null : near) || color;
    };
    const picture = terrain.skin({ ...grid, stretch: STRETCH, doubt: prepared.doubt, color, detail: grid.detail === true && !temperature, fitColor });
    prepared.lines ??= lineStep(depths, prepared.striped);
    return { picture, key, depths };
  }

  // Whether the water has changed since the picture was painted.
  const changed = (grid, prepared) => readWater(grid, current, toLatLng).key !== prepared.water;

  let areas = data.areas, active;

  function mount({ view, grid, prepared, overlay, labels }) {
    active?.free();
    const project = location => toSample(grid, location);
    const names = publicLabels(data, grid, project, labels);
    const border = lineSegments(data.border.map(([lat, lng]) => project({ lat, lng })), grid, false);
    const paths = strokes(overlay);
    let geometry, drawnAreas, numbers = [], arrows = [], knots = [], trip = null, ticks = [];
    const own = plates(labels, (data.own?.() || []).map(spot => {
      const at = project(spot), i = Math.round(at.y) * grid.w + Math.round(at.x);
      if (!(at.x >= 0 && at.y >= 0 && at.x <= grid.w - 1 && at.y <= grid.h - 1)) return null;
      const feet = gridDepth(grid.stored ? { ...grid, d: grid.stored } : grid, at.x, at.y);
      return { ...at, kind: 'b3dLabel b3dOwn', far: Math.hypot(at.x - grid.w / 2, at.y - grid.h / 2),
        text: spot.name, tail: feet > 0 ? ' · ' + (prepared.striped?.[i] ? 'depth uncertain' : Math.round(feet).toLocaleString('en-US') + ' ft') : '' };
    }).filter(Boolean).sort((a, b) => a.far - b.far));
    const highs = plates(labels, tops(grid, prepared).map(at => ({ ...at, kind: 'b3dLabel b3dHigh',
      text: '▲ ' + Math.round(at.feet).toLocaleString('en-US') + ' ft' })));

    // The boat, where it was, and the planner's line over the ground. While the view turns, every other point.
    // Returns whether the boat's place can be seen.
    function sail({ width, height, still }, taken) {
      const seen = p => p.inside && view.at(p.x, p.y), xy = q => q.x.toFixed(1) + ' ' + q.y.toFixed(1), d = {};
      function trace(points, wanted) {
        let out = '', pen = false;
        points.forEach((p, i) => {
          if (!still && i % 2 && i < points.length - 1 && p.bad === points[i - 1].bad) return;
          const q = (!wanted || wanted(p)) && seen(p);
          if (!q || q.hidden || !Number.isFinite(q.x)) { pen = false; return; }
          out += (pen ? 'L' : 'M') + xy(q) + (wanted && !pen ? 'h.01' : '');   // (a corner crossed between two points still shows)
          pen = true;
          if (!q.out) taken.push({ left: q.x - 5, right: q.x + 5, top: q.y - 5, bottom: q.y + 5 });
        });
        return wanted || out.includes('L') ? out : '';
      }
      let shown = false, place = null;
      if (trip) {
        place = seen(trip.at);
        shown = !!place && !place.out && Number.isFinite(place.x);   // the boat is on the water: a hill in front of the ground under it doesn't hide it
        const around = trip.fan.map(seen).filter(q => q && Number.isFinite(q.x));
        d.fan = around.length > 3 && around.length === trip.fan.length ? 'M' + around.map(xy).join('L') + 'Z' : '';
        const mark = shown && { left: place.x - 16, right: place.x + 16, top: place.y - 92, bottom: place.y + 7 };
        if (shown) taken.push(mark);
        d.wake = d.wakeEdge = trace([...trip.past, trip.at]);
        d.ahead = d.aheadEdge = trace(trip.line);
        d.closed = trace(trip.line, p => p.bad);
        d.tick = '';
        const spots = own.slice(0, 60).map(item => view.at(item.x, item.y)).filter(visible).map(q => ({ left: q.x - 7, right: q.x + 7, top: q.y - 7, bottom: q.y + 7 }));   // (the angler's own)
        for (const item of ticks) {
          const q = seen(item.at), on = q && visible(q);
          if (on) d.tick += `M${xy(q)}h.01`;
          const w = item.width, h = item.height;
          let spot = null;
          for (const [left, top] of on ? [[q.x + 11, q.y - h / 2], [q.x - 11 - w, q.y - h / 2], [q.x + 9, q.y - h - 5], [q.x + 9, q.y + 6], [q.x - w - 9, q.y - h - 5]] : []) {
            const box = { left, right: left + w, top, bottom: top + h };
            if (left < 3 || box.right > width - 3 || top < 3 || box.bottom > height - 3 ||
              [...taken, ...spots].some(r => box.left < r.right && box.right > r.left && box.top < r.bottom && box.bottom > r.top)) continue;
            taken.push(box);
            spot = { left, top };
            break;
          }
          show(labels, item, spot, q);
        }
        d.tickEdge = d.tick;
        if (shown) {
          const top = place.y - 74;
          d.mast = d.mastEdge = `M${xy(place)}V${(top + 12).toFixed(1)}`;
          if (!place.hidden) d.ring = `M${(place.x - 9).toFixed(1)} ${place.y.toFixed(1)}a9 5 0 1 0 18 0a9 5 0 1 0 -18 0`;
          let turn = null;
          if (trip.heading != null) {   // the way it moves, as it looks over this ground
            const a = trip.heading * Math.PI / 180, feet = trip.at.feet ?? 0, p = view.at(trip.at.x, trip.at.y, feet);
            for (const far of [60, -60, 8, -8]) {   // (at the square's edge: from the other side)
              const q = view.at(trip.at.x + Math.sin(a) * far / grid.mx, trip.at.y - Math.cos(a) * far / grid.my, feet), s = Math.sign(far);
              if (Number.isFinite(p.x) && Number.isFinite(q.x)) { turn = Math.atan2((q.y - p.y) * s, (q.x - p.x) * s) * 180 / Math.PI + 90; break; }
            }
          }
          d.boat = turn == null ? 'M-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0' : 'M0 -17L12 13L0 6L-12 13Z';
          paths.boat.setAttribute('transform', `translate(${place.x.toFixed(1)} ${top.toFixed(1)}) rotate(${(turn ?? 0).toFixed(1)})`);
          paths.boat.setAttribute('fill', trip.fresh ? '#ff7a1a' : '#8b979e');
        }
      } else for (const item of ticks) show(labels, item, null);
      for (const name of ['fan', 'wakeEdge', 'wake', 'aheadEdge', 'ahead', 'closed', 'tickEdge', 'tick', 'mastEdge', 'mast', 'ring', 'boat']) {
        paths[name].setAttribute('d', d[name] || '');
        paths[name].setAttribute('opacity', trip?.still && !['mastEdge', 'mast', 'ring', 'boat'].includes(name) ? '.45' : '1');
      }
      return shown ? { x: place.x, y: place.y } : null;
    }

    const outer = grid.wider, wider = outer && course(outer.grid, outer.prepared, null, undefined, location => toSample(outer.grid, location));
    // A new position or a new line: null when there's no boat to show.
    function steer(boat, drift) {
      for (const item of ticks) item.plate.remove();
      trip = boat && active === mounted ? course(grid, prepared, boat, drift || null, project, wider) : null;
      ticks = plates(labels, (trip?.ticks || []).map(at => ({ at, kind: 'b3dTick', text: `${at.t} min` + (at.feet == null ? '' : ` · ${feetText(at.feet)} ft`) })));
      if (trip?.still) for (const item of ticks) item.plate.style.opacity = '.6';
      return trip;
    }

    // Marks of ours: the angler's own spots first, then the high spots, the current and
    // the numbers on the heavy depth lines, each only where there's room.
    function marks({ width, height, still }, taken) {
      let stems = '', dots = '', peaks = '', points = '', shafts = '', named = 0;
      for (const item of still ? own : own.slice(0, 60)) {   // (while it turns, the closest sixty)
        const point = view.at(item.x, item.y);
        let spot = null;
        if (visible(point)) {
          const left = Math.max(4, Math.min(width - 4 - item.width, point.x - item.width / 2)), top = point.y - 34 - item.height;
          const box = { left, right: left + item.width, top };
          if (named < 12 && top > 2 && point.x > 2 && point.x < width - 2 && !taken.some(r => box.left < r.right + 2 && box.right + 2 > r.left && top < r.bottom + 2 && top + item.height + 2 > r.top)) {
            taken.push({ ...box, bottom: top + item.height }, { left: point.x - 7, right: point.x + 7, top: point.y - 34, bottom: point.y + 7 });
            spot = { left, top };
            named++;
          }
          stems += spot ? `M${point.x.toFixed(1)} ${point.y.toFixed(1)}v-34` : '';
          dots += `M${point.x.toFixed(1)} ${point.y.toFixed(1)}h.01`;
        }
        show(labels, item, spot, point);
      }
      let shown = 0;
      for (const item of highs) {
        const point = shown < 6 && view.at(item.x, item.y);
        const spot = point && visible(point) ? freeSpot(point, item.width, item.height, taken, width, height, 15, 1, true) : null;
        if (spot) {
          shown++;
          peaks += `M${point.x.toFixed(1)} ${point.y.toFixed(1)}v-15`;
          points += `M${point.x.toFixed(1)} ${point.y.toFixed(1)}h.01`;
        }
        show(labels, item, spot, point);
      }
      let floating = 0;
      for (const item of arrows) {
        const [tail, tip] = item.ends.map(([x, y]) => view.at(x, y, item.feet));
        const long = Math.hypot(tip.x - tail.x, tip.y - tail.y);
        const box = { left: Math.min(tail.x, tip.x) - 8, right: Math.max(tail.x, tip.x) + 8, top: Math.min(tail.y, tip.y) - 8, bottom: Math.max(tail.y, tip.y) + 8 };
        const plate = knots[item.knot];
        // Points along the shaft, so a slanted arrow doesn't claim its whole square.
        const along = Array.from({ length: 9 }, (_, k) => ({ x: tail.x + (tip.x - tail.x) * k / 8, y: tail.y + (tip.y - tail.y) * k / 8 }));
        const busy = floating === 3 || !visible(tail) || !visible(tip) || long < 14 || box.left < 0 || box.right > width || box.top < 0 || box.bottom > height ||
          along.some(q => taken.some(r => q.x > r.left - 7 && q.x < r.right + 7 && q.y > r.top - 7 && q.y < r.bottom + 7));
        if (busy) { show(labels, plate, null); continue; }
        const below = tail.y > tip.y, held = taken.length;
        for (const q of along) taken.push({ left: q.x - 7, right: q.x + 7, top: q.y - 7, bottom: q.y + 7 });
        const spot = freeSpot({ x: tail.x, y: tail.y + (below ? 10 : -10) }, plate.width, plate.height, taken, width, height, 2, 2, true) ||
          freeSpot({ x: tip.x, y: tip.y + (below ? -10 : 10) }, plate.width, plate.height, taken, width, height, 2, 2, true);
        show(labels, plate, spot);
        if (!spot) { taken.length = held; continue; }   // no arrow without its speed
        floating++;
        const a = Math.atan2(tip.y - tail.y, tip.x - tail.x), wing = side => `L${(tip.x - 15 * Math.cos(a + side)).toFixed(1)} ${(tip.y - 15 * Math.sin(a + side)).toFixed(1)}`;
        const head = `${tip.x.toFixed(1)} ${tip.y.toFixed(1)}`;
        shafts += `M${tail.x.toFixed(1)} ${tail.y.toFixed(1)}L${head}M${head}${wing(.45)}M${head}${wing(-.45)}`;
      }
      return { stems, dots, shafts, after() {
        for (const item of numbers) {
          const point = view.at(item.x, item.y);
          const spot = visible(point) ? freeSpot({ x: point.x, y: point.y + item.height / 2 }, item.width, item.height, taken, width, height, 0, 1) : null;
          show(labels, item, spot, point);
        }
        paths.highStem.setAttribute('d', peaks);
        paths.highDot.setAttribute('d', points);
      } };
    }

    // Once the picture rests: which heavy lines get a number, and where the arrows float.
    // Both are kept as places on the bottom, so they turn with it.
    function settle({ width, height, avoid, current: flowing }) {
      for (const item of [...numbers, ...knots]) item.plate.remove();
      numbers = [];
      arrows = [];
      knots = [];
      if (active !== mounted || signal.aborted) return null;
      const free = (x, y) => !avoid.some(r => x > r.left - 4 && x < r.right + 4 && y > r.top - 4 && y < r.bottom + 4);
      const heavy = 5 * prepared.lines, found = [];
      for (const part of view.lines === false ? [] : [.5, .22, .78, .36, .64, .1, .9]) {
        let last = null;
        for (let y = height - 4; y > 4 && found.length < 16; y -= 3) {
          const hit = free(part * width, y) ? view.pick(part * width, y) : null;
          const i = hit && Math.round(hit.y) * grid.w + Math.round(hit.x), feet = hit && !prepared.striped?.[i] ? gridDepth(grid, hit.x, hit.y) : null;
          const band = feet > 1 ? Math.floor(feet / heavy) : null;
          // A number stands on the line itself, between two looks at the same slope.
          if (last && band != null && Math.abs(band - last.band) === 1 &&
              Math.abs(feet - last.feet) > .001 * FT * grid.mx * Math.hypot(hit.x - last.hit.x, hit.y - last.hit.y)) {   // (ground too flat to draw a line on gets no number)
            const value = Math.max(band, last.band) * heavy, t = (value - last.feet) / (feet - last.feet);
            const at = { x: last.hit.x + (hit.x - last.hit.x) * t, y: last.hit.y + (hit.y - last.hit.y) * t };
            if (value > 0) found.push({ ...at, kind: 'b3dNum', text: value.toLocaleString('en-US') });
          }
          last = band == null ? null : { band, feet, hit };
        }
      }
      numbers = plates(labels, found);

      const look = view.look(), here = current(toLatLng(grid, look.x, look.y)) || null;
      if (!flowing) return { here, flowing: false };
      const reach = .1 * .61 * Math.max((grid.w - 1) * grid.mx, (grid.h - 1) * grid.my) / look.zoom;
      const texts = [];
      for (const [px, py] of [[.74, .56], [.27, .68], [.5, .34], [.72, .4], [.28, .5], [.6, .72]]) {
        const hit = free(px * width, py * height) && view.pick(px * width, py * height);
        const water = hit && current(toLatLng(grid, hit.x, hit.y));
        const speed = water ? Math.hypot(water.u, water.v) : 0;
        if (speed < SLACK) continue;
        const dx = water.u / speed * reach / grid.mx, dy = -water.v / speed * reach / grid.my;
        const ends = [[hit.x - dx, hit.y - dy], [hit.x + dx, hit.y + dy]];
        if (ends.some(([x, y]) => !(x >= 0 && y >= 0 && x <= grid.w - 1 && y <= grid.h - 1))) continue;
        // Level with the shallowest ground under it, and a little above.
        let feet = Infinity;
        for (let t = -1; t <= 1; t += .25) feet = Math.min(feet, gridDepth(grid, hit.x + dx * t, hit.y + dy * t) ?? Infinity);
        if (!Number.isFinite(feet)) continue;
        arrows.push({ ends, feet: feet - reach * .22 * FT / STRETCH, knot: texts.length });
        texts.push({ kind: 'b3dKnots', text: water.kn.toFixed(1) + ' kn' });
      }
      knots = plates(labels, texts);
      return { here, flowing: arrows.length > 0 };
    }

    function render(layout) {
      if (active !== mounted || signal.aborted) return { uncertainVisible: false, areasVisible: false, boat: null };
      const { width, height } = layout;
      if (!geometry || drawnAreas !== areas) {
        geometry = areaGeometry(areas, project, grid);
        drawnAreas = areas;
      }
      overlay.setAttribute('viewBox', `0 0 ${width} ${height}`);
      const center = view.look?.() || { x: (grid.w - 1) / 2, y: (grid.h - 1) / 2, zoom: 1 };
      const taken = layout.avoid.slice(), boat = sail(layout, taken), own = marks(layout, taken);
      placeNames(labels, names, view, center, grid, layout, taken);
      own.after();
      for (const [node, d] of [['ownStem', own.stems], ['ownDot', own.dots], ['ownHeart', own.dots], ['arrowEdge', own.shafts], ['arrow', own.shafts]])
        paths[node].setAttribute('d', d);
      const scale = height * center.zoom / (.61 * Math.max(grid.w - 1, grid.h - 1));
      let areasVisible = showAreas(paths, geometry, border, grid, view, scale);
      if (!areasVisible && geometry.length) {
        // A large reserve may cover the viewport with every edge offscreen.
        const hit = view.pick(width / 2, height / 2);
        if (hit) {
          const location = toLatLng(grid, hit.x, hit.y);
          areasVisible = geometry.some(region => contains(region.area, location));
        }
      }
      return { areasVisible, boat, uncertainVisible: stripesVisible(prepared.doubt, grid, view, center) };
    }

    function pick(x, y) {
      if (active !== mounted || signal.aborted) return null;
      const point = view.pick(x, y);
      return point && about(point);
    }

    // The same place on the bottom, asked again: the view may have turned since, so never by its point on the screen.
    function about(point) {
      if (active !== mounted || signal.aborted) return null;
      const said = describe(point, grid, prepared, data, areas, toLatLng);
      return said && { ...said, at: { x: point.x, y: point.y } };
    }

    function release() {
      if (active !== mounted) return;
      active = null;
      overlay.replaceChildren();
      labels.replaceChildren();
    }

    const mounted = { render, settle, steer, pick, about, free: release };
    active = mounted;
    return mounted;
  }

  function setAreas(next) {
    if (signal.aborted) return;
    areas = next;
  }

  function free() {
    active?.free();
    signal.removeEventListener('abort', free);
  }

  signal.addEventListener('abort', free, { once: true });
  return { prepare, paint, changed, mount, setAreas, free };
}

window.SFCBottomLayer = { create, whatNext };
})();
