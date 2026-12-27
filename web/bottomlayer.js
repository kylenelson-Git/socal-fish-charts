/* Map colors and uncertain depths on a gathered terrain grid. */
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

function create({ terrain, data, toSample, toLatLng }) {
  function prepare(grid) {
    const doubt = [], maxX = grid.w - 1, maxY = grid.h - 1;
    for (const [south, west, north, east] of data.doubt) {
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
    const image = terrain.skin({ ...grid, stretch: 6, doubt: prepared.doubt, color });
    const [low, high] = source.range;
    const key = {
      title: temperature ? `Water temp, ${source.day}` : 'Depth',
      low: temperature ? low.toFixed(1) : low.toLocaleString('en-US'),
      high: temperature ? `${high.toFixed(1)}°F` : `${high.toLocaleString('en-US')} ft`,
      ramp: source.ramp,
    };
    return { image, key };
  }

  return { prepare, paint };
}

window.SFCBottomLayer = { create };
})();
