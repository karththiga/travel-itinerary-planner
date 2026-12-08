// Client for the OSRM Table and Route services.
// OSRM expects "longitude,latitude" pairs and reports durations in seconds and distances in metres.

class OsrmUnavailableError extends Error {
  constructor(message, options) {
    super(message, options);
    this.name = 'OsrmUnavailableError';
  }
}

function blocks(count, size) {
  const result = [];
  for (let start = 0; start < count; start += size) {
    result.push(Array.from({ length: Math.min(size, count - start) }, (_, offset) => start + offset));
  }
  return result;
}

function createOsrmClient({
  baseUrl,
  profile = 'driving',
  maxTableSize = 100,
  timeoutMs = 15000,
  fetchImpl = globalThis.fetch,
} = {}) {
  if (!baseUrl) throw new Error('An OSRM base URL is required.');
  if (!Number.isSafeInteger(maxTableSize) || maxTableSize < 2) {
    throw new Error('The OSRM table size must be an integer of at least 2.');
  }
  const root = baseUrl.replace(/\/+$/, '');

  async function requestBlock(points, sourceIndexes, destinationIndexes) {
    // Send each point once, then address sources and destinations by position in that list.
    const used = [...new Set([...sourceIndexes, ...destinationIndexes])];
    const position = new Map(used.map((index, offset) => [index, offset]));
    const coordinates = used
      .map((index) => `${points[index].longitude.toFixed(6)},${points[index].latitude.toFixed(6)}`)
      .join(';');
    // OSRM rejects percent-encoded separators, so the query keeps literal ';' and ','.
    const sources = sourceIndexes.map((index) => position.get(index)).join(';');
    const destinations = destinationIndexes.map((index) => position.get(index)).join(';');
    const url = `${root}/table/v1/${profile}/${coordinates}` +
      `?sources=${sources}&destinations=${destinations}&annotations=duration,distance`;

    const body = await request(url);
    if (!Array.isArray(body.durations) || !Array.isArray(body.distances)) {
      throw new OsrmUnavailableError('Invalid OSRM table response.');
    }
    return body;
  }

  async function request(url, { allowNoRoute = false } = {}) {
    let response;
    try {
      response = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs) });
    } catch (error) {
      throw new OsrmUnavailableError('The OSRM server could not be reached.', { cause: error });
    }
    const body = await response.json().catch(() => null);
    if (allowNoRoute && ['NoRoute', 'NoSegment'].includes(body?.code)) return null;
    if (response.ok && body?.code === 'Ok') return body;
    throw new OsrmUnavailableError(`OSRM request failed (${body?.code ?? response.status}).`);
  }

  async function route(points) {
    const coordinates = points
      .map(({ longitude, latitude }) => `${longitude.toFixed(6)},${latitude.toFixed(6)}`)
      .join(';');
    const body = await request(
      `${root}/route/v1/${profile}/${coordinates}?overview=full&geometries=geojson&continue_straight=false`,
      { allowNoRoute: true },
    );
    if (!body) return null;
    const path = body.routes?.[0];
    if (!Number.isFinite(path?.distance) || !Number.isFinite(path?.duration) ||
        path.geometry?.type !== 'LineString' || !Array.isArray(path.geometry.coordinates) ||
        path.geometry.coordinates.length < 2 ||
        !path.geometry.coordinates.every((point) =>
          Array.isArray(point) && Number.isFinite(point[0]) && Math.abs(point[0]) <= 180 &&
          Number.isFinite(point[1]) && Math.abs(point[1]) <= 90)) {
      throw new OsrmUnavailableError('Invalid OSRM route response.');
    }
    return {
      coordinates: path.geometry.coordinates,
      distanceKm: path.distance / 1000,
      durationMinutes: path.duration / 60,
    };
  }

  // Returns square matrices in seconds and metres, with null for pairs OSRM cannot route.
  async function table(points) {
    const count = points.length;
    const durations = Array.from({ length: count }, () => new Array(count).fill(null));
    const distances = Array.from({ length: count }, () => new Array(count).fill(null));
    const snapDistances = new Array(count).fill(null);
    // Off-diagonal blocks send coordinates from both groups in one request.
    const groupSize = count <= maxTableSize ? maxTableSize : Math.floor(maxTableSize / 2);
    const groups = blocks(count, groupSize);

    for (const sourceIndexes of groups) {
      for (const destinationIndexes of groups) {
        // A lone stop against itself is the zero diagonal, and OSRM needs two coordinates.
        if (sourceIndexes.length === 1 && destinationIndexes.length === 1 &&
            sourceIndexes[0] === destinationIndexes[0]) continue;
        const body = await requestBlock(points, sourceIndexes, destinationIndexes);
        sourceIndexes.forEach((source, row) => {
          snapDistances[source] ??= body.sources?.[row]?.distance ?? null;
          destinationIndexes.forEach((destination, column) => {
            durations[source][destination] = body.durations[row]?.[column] ?? null;
            distances[source][destination] = body.distances[row]?.[column] ?? null;
          });
        });
      }
    }
    for (let index = 0; index < count; index += 1) {
      durations[index][index] = 0;
      distances[index][index] = 0;
    }
    return { durations, distances, snapDistances };
  }

  return { table, route };
}

module.exports = { createOsrmClient, OsrmUnavailableError };
