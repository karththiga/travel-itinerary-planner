// Dataset provenance (DATA-07). data/sources.csv lists every dataset the catalog uses, and the
// attraction CSVs name theirs in a source_ids column (semicolon-separated) and, for coordinates,
// coord_source_id. The import refuses ids that the list does not define, so citations cannot drift.

const REQUIRED = ['source_id', 'title', 'author', 'url', 'licence', 'used_for'];
const SPLIT = /\s*;\s*/;

function idsOf(value) {
  return (value ?? '').split(SPLIT).map((id) => id.trim()).filter(Boolean);
}

// Rows of sources.csv by id. Throws on a missing column or a repeated id.
function sourcesById(rows) {
  const missing = REQUIRED.filter((column) => rows.length && !(column in rows[0]));
  if (missing.length) throw new Error(`sources.csv needs the columns ${missing.join(', ')}.`);
  const sources = new Map();
  for (const row of rows) {
    const id = row.source_id?.trim();
    if (!id) continue;
    if (sources.has(id)) throw new Error(`sources.csv lists ${id} twice.`);
    sources.set(id, row);
  }
  return sources;
}

// Source ids each row names, by row label, for the core and lesser-known CSVs.
function citations(rows, lesserKnownRows = []) {
  return [
    ...rows.map((row) => ({ row: row.attraction_id, ids: [...idsOf(row.source_ids), ...idsOf(row.coord_source_id)] })),
    ...lesserKnownRows.map((row) => ({ row: row.Destination, ids: idsOf(row.source_ids) })),
  ];
}

// Unknown ids are errors; sources with TODO fields are listed so the report can flag them.
function checkSources(rows, lesserKnownRows, sources) {
  const unknown = [];
  for (const { row, ids } of citations(rows, lesserKnownRows)) {
    for (const id of ids) if (!sources.has(id)) unknown.push(`${row}: ${id}`);
  }
  const incomplete = [...sources.values()]
    .filter((source) => Object.values(source).some((value) => /\bTODO\b/.test(value ?? '')))
    .map((source) => source.source_id);
  return { unknown, incomplete };
}

// How many catalog rows each source supplied: rows that name it, and coordinates from it.
function usage(rows, lesserKnownRows = []) {
  const counts = new Map();
  const add = (id, key) => {
    const entry = counts.get(id) ?? { attractions: 0, coordinates: 0 };
    entry[key] += 1;
    counts.set(id, entry);
  };
  for (const row of rows) {
    for (const id of new Set(idsOf(row.source_ids))) add(id, 'attractions');
    for (const id of idsOf(row.coord_source_id)) add(id, 'coordinates');
  }
  for (const row of lesserKnownRows) for (const id of new Set(idsOf(row.source_ids))) add(id, 'attractions');
  return counts;
}

module.exports = { sourcesById, checkSources, usage, idsOf };
