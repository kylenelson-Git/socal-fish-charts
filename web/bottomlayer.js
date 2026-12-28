/* Map colors, public places and protected areas on a gathered terrain grid. */
(() => {
'use strict';

const NO_READING = [150, 150, 150];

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

const visible = point => !point.out && !point.hidden && Number.isFinite(point.x) && Number.isFinite(point.y);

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

function placeNames(labels, candidates, view, center, grid, { width, height, avoid }) {
  const taken = avoid.slice(), names = new Set();
  for (const item of candidates) {
    item.distance = ((item.x - center.x) * grid.mx) ** 2 + ((item.y - center.y) * grid.my) ** 2;
  }
  candidates.sort((a, b) => a.distance - b.distance);
  for (const item of candidates) {
    const { plate, leader, name, width: w, height: h } = item;
    const point = names.size < 8 && !names.has(name) && view.at(item.x, item.y);
    let placed = false;
    if (point && visible(point)) {
      const { x, y } = point;
      for (const [left, top, angle] of [
        [x - w / 2, y - h - 12, -90], [x - w / 2, y + 12, 90],
        [x + 12, y - h / 2, 0], [x - w - 12, y - h / 2, 180]
      ]) {
        const box = { left: Math.min(x, left), right: Math.max(x, left + w),
          top: Math.min(y, top), bottom: Math.max(y, top + h) };
        if (box.left < 2 || box.right > width - 2 || box.top < 2 || box.bottom > height - 2) continue;
        if (taken.some(r => box.left < r.right + 2 && box.right + 2 > r.left &&
                            box.top < r.bottom + 2 && box.bottom + 2 > r.top)) continue;
        taken.push(box);
        names.add(name);
        plate.style.transform = `translate(${left}px, ${top}px)`;
        leader.style.transform = `translate(${x}px, ${y - 1}px) rotate(${angle}deg)`;
        placed = true;
        break;
      }
    }
    if (placed && !plate.parentNode) labels.append(leader, plate);
    if (!placed && plate.parentNode) {
      leader.remove();
      plate.remove();
    }
  }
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
  const depth = data.depthText(feet, uncertain);
  const mexico = data.inMexico(location);
  if (matches.length) {
    const [first, ...others] = matches;
    const lines = [first.rule, ...others.map(a => `${a.name}: ${a.rule}`)];
    if (mexico) lines.push(data.mexicoNote);
    return { depth, protectedArea: true, title: first.name, text: lines.join('\n') };
  }
  if (mexico) return { depth, title: data.mexicoNote, text: '' };
  return { title: depth, text: '' };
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
  return { limited, stripes, reserve, casing, boundary };
}

// Interpolate short straight stretches only where the native depth field
// supports them. Spend additional visibility queries on bends and gaps.
function traceLines(segments, view, grid, scale) {
  const vertical = scale * 6 / (3.28084 * grid.mx);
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

function create({ terrain, data, signal, toSample, toLatLng }) {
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

  function paint(grid, prepared, mode) {
    const temperature = mode === 'temp';
    const source = temperature ? data.temp : data.depth;
    const color = temperature ? waterColor(grid, source, toLatLng) :
      (x, y, feet) => source.color(feet);
    const detail = grid.detail === true && !temperature;
    const [low, high] = source.range;
    const key = {
      title: temperature ? `Water temp, ${source.day}` : 'Depth',
      low: temperature ? low.toFixed(1) : low.toLocaleString('en-US'),
      high: temperature ? `${high.toFixed(1)}°F` : `${high.toLocaleString('en-US')} ft`,
      ramp: source.ramp,
    };
    const near = { w: grid.w, x: (grid.w - 1) / 2, y: (grid.h - 1) / 2, across: AROUND / grid.mx, down: AROUND / grid.my };
    const fitColor = temperature ? null : (d, striped) => fitDepth(d, striped, source, key, detail ? null : near) || color;
    const image = terrain.skin({ ...grid, stretch: 6, doubt: prepared.doubt, color, detail, fitColor });
    return { image, key };
  }

  let areas = data.areas, active;

  function mount({ view, grid, prepared, overlay, labels }) {
    active?.free();
    const project = location => toSample(grid, location);
    const names = publicLabels(data, grid, project, labels);
    const border = lineSegments(data.border.map(([lat, lng]) => project({ lat, lng })), grid, false);
    const paths = strokes(overlay);
    let geometry, drawnAreas;

    function render(layout) {
      if (active !== mounted || signal.aborted) return { uncertainVisible: false, areasVisible: false };
      const { width, height } = layout;
      if (!geometry || drawnAreas !== areas) {
        geometry = areaGeometry(areas, project, grid);
        drawnAreas = areas;
      }
      overlay.setAttribute('viewBox', `0 0 ${width} ${height}`);
      const center = view.look?.() || { x: (grid.w - 1) / 2, y: (grid.h - 1) / 2, zoom: 1 };
      placeNames(labels, names, view, center, grid, layout);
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
      return { areasVisible, uncertainVisible: stripesVisible(prepared.doubt, grid, view, center) };
    }

    function pick(x, y) {
      if (active !== mounted || signal.aborted) return null;
      const point = view.pick(x, y);
      return point && describe(point, grid, prepared, data, areas, toLatLng);
    }

    function release() {
      if (active !== mounted) return;
      active = null;
      overlay.replaceChildren();
      labels.replaceChildren();
    }

    const mounted = { render, pick, free: release };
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
  return { prepare, paint, mount, setAreas, free };
}

window.SFCBottomLayer = { create };
})();
