// Turns the curated attraction CSV (backend/data/attractions.csv) into Attraction records and
// imports them. Parsing and mapping are pure so they can be tested without MongoDB.
const { createHash } = require('node:crypto');
const attractions = require('../repositories/attractionRepository');
const { interestsFor } = require('./recommendationService');
const { buildReference, sampleFor } = require('./catalogSampleService');
const { descriptionFor } = require('./descriptionSourceService');
const { coordinatesFor } = require('./coordinateSourceService');

// coord_source_id values meaning "a reviewed lookup in data/attractionCoordinates.json" (DATA-05).
// Such a row's coordinates come from that file and replace the stored ones (DATA-07).
const LOOKED_UP_SOURCES = new Set(['openstreetmap', 'wikidata']);

// RFC 4180 CSV: quoted fields, doubled quotes, commas and newlines inside quotes, CRLF or LF.
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let quoted = false;
  const input = text.replace(/^﻿/, '');
  for (let i = 0; i < input.length; i += 1) {
    const char = input[i];
    if (quoted) {
      if (char === '"' && input[i + 1] === '"') { field += '"'; i += 1; }
      else if (char === '"') quoted = false;
      else field += char;
    } else if (char === '"') quoted = true;
    else if (char === ',') { row.push(field); field = ''; }
    else if (char === '\n' || char === '\r') {
      if (char === '\r' && input[i + 1] === '\n') i += 1;
      row.push(field); rows.push(row); row = []; field = '';
    } else field += char;
  }
  if (quoted) throw new Error('CSV ends inside a quoted field.');
  if (field || row.length) { row.push(field); rows.push(row); }
  const [header, ...records] = rows.filter((cells) => cells.some((cell) => cell.trim()));
  if (!header) return [];
  return records.map((cells, index) => {
    if (cells.length !== header.length) {
      throw new Error(`CSV row ${index + 2} has ${cells.length} fields; expected ${header.length}.`);
    }
    return Object.fromEntries(header.map((name, column) => [name.trim(), cells[column].trim()]));
  });
}

// One side of the fee text, such as "0-200 (estimated)" or "6660-8325 (gazetted base admission)".
// Returns the upper bound in LKR, or undefined when the amount is not a plain per-person price
// (for example "25000 per boat + 3330 per adult").
function feeAmount(part) {
  // Qualifiers in brackets or after a semicolon describe the amount; they are kept in the note.
  const amount = part.split(/[(;]/)[0].trim();
  const match = /^(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?$/.exec(amount);
  if (!match) return undefined;
  const upper = Number(match[2] ?? match[1]);
  return upper > 0 ? upper : undefined;
}

// Parses entry_fee_lkr. "Free" is confirmed free admission. Otherwise the text has
// "Local: … | Foreign: …" parts; the foreign upper bound becomes entryFee, which drives budgets
// and booking prices. The original text is always kept in entryFeeNote. A trailing
// "unconfirmed" qualifier covers both prices, so neither is stored as an amount.
function parseEntryFee(text) {
  const value = (text ?? '').trim();
  if (!value) return {};
  if (/^free$/i.test(value)) return { freeAdmission: true };
  const parts = {};
  if (/unconfirmed/i.test(value)) return { freeAdmission: false, entryFeeNote: value };
  for (const part of value.split('|')) {
    const match = /^\s*(Local|Foreign)\s*:\s*(.*)$/i.exec(part);
    if (match) parts[match[1].toLowerCase()] = match[2];
  }
  return {
    freeAdmission: false,
    entryFee: parts.foreign == null ? undefined : feeAmount(parts.foreign),
    localEntryFee: parts.local == null ? undefined : feeAmount(parts.local),
    entryFeeNote: value,
  };
}

function parseOpeningHours(text) {
  const match = /^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$/.exec((text ?? '').trim());
  if (!match) return {};
  return { openingTime: `${match[1]}:${match[2]}`, closingTime: `${match[3]}:${match[4]}` };
}

// Category words are what recommendations match interests against (see recommendationService tags).
const CATEGORY_LABELS = {
  historical: 'History', temple: 'Religious', beach: 'Beach', wildlife: 'Wildlife', nature: 'Nature',
  waterfall: 'Waterfall', garden: 'Garden', viewpoint: 'Viewpoint', fort: 'Fort', museum: 'Museum',
  'tea/farm': 'Tea • Farm', market: 'Market', food: 'Food', culture: 'Culture', adventure: 'Adventure',
};
const LOCATION_TYPE_LABELS = {
  'Religious Sites': 'Religious', 'Historic Sites': 'History', 'National Parks': 'National park', Museums: 'Museum',
};
const INTEREST_LABELS = { beaches: 'Beach' };
const ENVIRONMENTS = { indoor: 'Indoor', outdoor: 'Outdoor', mixed: 'Both' };

function titleCase(word) {
  return word.charAt(0).toUpperCase() + word.slice(1);
}

function categoryFor(row) {
  const labels = [
    CATEGORY_LABELS[row.category] ?? (row.category ? titleCase(row.category) : ''),
    LOCATION_TYPE_LABELS[row.Location_Type] ?? '',
    ...row.interests.split('|').filter(Boolean).map((interest) => INTEREST_LABELS[interest] ?? titleCase(interest)),
  ].flatMap((label) => label.split(' • ')).filter(Boolean);
  return [...new Set(labels)].join(' • ') || 'Attraction';
}

const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september',
  'october', 'november', 'december'];

// "December to March (dry season)" → [12, 1, 2, 3]. Text in other shapes gives no months.
function parseBestMonths(text) {
  const match = /^([a-z]+)\s+to\s+([a-z]+)/i.exec((text ?? '').trim());
  if (!match) return undefined;
  const from = MONTHS.indexOf(match[1].toLowerCase());
  const to = MONTHS.indexOf(match[2].toLowerCase());
  if (from === -1 || to === -1) return undefined;
  const months = [];
  for (let month = from; ; month = (month + 1) % 12) {
    months.push(month + 1);
    if (month === to) break;
  }
  return months;
}

// Source interest tags → planner interests. Tags with no planner interest (photography,
// family-friendly, nightlife, shopping) are dropped.
const TAG_INTERESTS = {
  history: 'History', culture: 'Culture', nature: 'Nature', beaches: 'Beach', wildlife: 'Wildlife',
  adventure: 'Adventure', hiking: 'Adventure', food: 'Food', tea: 'Nature', viewpoint: 'Nature',
};

// Interests from the source tags plus those the category words already match in recommendations.
function interestsOf(tagText, category) {
  const fromTags = (tagText ?? '').split('|').map((tag) => TAG_INTERESTS[tag.trim()]).filter(Boolean);
  const interests = [...new Set([...fromTags, ...interestsFor({ category })])];
  return interests.length ? interests : undefined;
}

function optionalNumber(text) {
  if (text == null || text.trim() === '') return undefined;
  const value = Number(text);
  return Number.isFinite(value) ? value : undefined;
}

function catalogObjectId(catalogId) {
  return createHash('sha256').update(`catalog-attraction:${catalogId}`).digest('hex').slice(0, 24);
}

// Maps one CSV row to the fields the import writes. `refresh` fields come from the rechecked
// columns and overwrite existing values; `fill` fields are written only where a record lacks them.
// photos: data/attractionPhotos.json, keyed by attraction_id.
function photoFor(entry) {
  if (!entry?.file || !entry.author || !entry.license) return undefined;
  return {
    url: `/images/attractions/${entry.file}`,
    author: entry.author.slice(0, 300),
    license: entry.license,
    licenseUrl: entry.licenseUrl,
    sourceUrl: entry.sourceUrl,
    ...(entry.caption && { caption: entry.caption }),
  };
}

function mapRow(row, photos = {}) {
  const name = row.Location_Name;
  const latitude = optionalNumber(row.latitude);
  const longitude = optionalNumber(row.longitude);
  if (!row.attraction_id || !name || !row.District || latitude === undefined || longitude === undefined ||
      Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
    throw new Error(`Row ${row.attraction_id || '(no id)'} needs an id, name, district, and valid coordinates.`);
  }
  // matched_place is another name for this place only on exact matches; otherwise it names the
  // source of borrowed details or coordinates (e.g. Sigiriya Museum → Sigiriya Rock Fortress).
  const aliases = row.match_note === 'exact match' && row.matched_place &&
    row.matched_place.toLowerCase() !== name.toLowerCase() ? [row.matched_place] : [];
  const category = categoryFor(row);
  return {
    catalogId: row.attraction_id,
    coordSourceId: row.coord_source_id?.trim() || undefined,
    names: [name, ...aliases],
    refresh: {
      ...parseEntryFee(row.entry_fee_lkr),
      ...parseOpeningHours(row.opening_hours),
      photo: photoFor(photos[row.attraction_id]),
    },
    fill: {
      name,
      aliases: aliases.length ? aliases : undefined,
      location: row.Located_City || row.District,
      district: row.District,
      category,
      description: row.description || undefined,
      latitude,
      longitude,
      estimatedVisitDuration: optionalNumber(row.visit_minutes),
      environment: ENVIRONMENTS[row.indoor_outdoor],
      popularityScore: optionalNumber(row.review_count),
      province: row.Province || undefined,
      avgRating: optionalNumber(row.avg_rating),
      bestMonths: parseBestMonths(row.best_time),
      bestTimeNote: row.best_time || undefined,
      interests: interestsOf(row.interests, category),
      budgetUsdLow: optionalNumber(row.budget_usd_low),
      budgetUsdHigh: optionalNumber(row.budget_usd_high),
      catalogSource: 'core',
    },
    categoryKey: row.category || undefined,
  };
}

// Stable catalog id for a lesser-known candidate, which has no id column: L + name digest.
function lesserKnownId(name) {
  const key = name.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  return `L${createHash('sha256').update(`lesser-known:${key}`).digest('hex').slice(0, 6).toUpperCase()}`;
}

// Why a lesser-known candidate row is not imported, or null when it is.
function lesserKnownSkipReason(row) {
  if (row.status === 'new') return null;
  if (row.status === 'existing') return `already in the catalog as ${row.existing_id || 'an existing attraction'}`;
  if (row.status === 'duplicate') return `duplicate of ${row.merge_into || 'another candidate'}`;
  if (row.status === 'not_attraction') return `not an attraction${row.note ? ` (${row.note})` : ''}`;
  return `unrecognized status "${row.status}"`;
}

// Maps a "new" row of lesser_known_candidates_cleaned.csv. District text such as
// "Nuwara Eliya (Hatton area)" gives the district and a location. Optional detail columns are
// used when filled in; otherwise the import samples them.
// The id is a hash of the name, so correcting a name would make a new attraction. An optional
// catalog_id column pins the id instead: the row keeps its attraction, and the import renames it.
function mapLesserKnownRow(row) {
  const name = row.Destination?.trim();
  const pinned = row.catalog_id?.trim();
  if (pinned && !/^L[0-9A-F]{6}$/.test(pinned)) {
    throw new Error(`Lesser-known row "${name}" has catalog_id "${pinned}"; expected L and 6 hex digits.`);
  }
  const districtMatch = /^([^(]+?)\s*(?:\(([^)]+)\))?$/.exec(row.District?.trim() ?? '');
  if (!name || !districtMatch) throw new Error(`Lesser-known row "${name || '(no name)'}" needs a name and district.`);
  const district = districtMatch[1].trim();
  const categoryKey = row.category && row.category !== 'other' ? row.category : undefined;
  const category = categoryFor({ category: categoryKey ?? '', Location_Type: '', interests: '' });
  const latitude = optionalNumber(row.latitude);
  const longitude = optionalNumber(row.longitude);
  const hasCoordinates = latitude !== undefined && longitude !== undefined &&
    Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
  return {
    catalogId: pinned || lesserKnownId(name),
    names: [name],
    rename: Boolean(pinned) && pinned !== lesserKnownId(name),
    refresh: {
      ...parseEntryFee(row.entry_fee_lkr),
      ...parseOpeningHours(row.opening_hours),
    },
    fill: {
      name,
      location: districtMatch[2]?.trim() || district,
      district,
      category,
      description: row.description || undefined,
      latitude: hasCoordinates ? latitude : undefined,
      longitude: hasCoordinates ? longitude : undefined,
      estimatedVisitDuration: optionalNumber(row.visit_minutes),
      environment: ENVIRONMENTS[row.indoor_outdoor],
      popularityScore: optionalNumber(row.review_count),
      interests: interestsOf('', category),
      catalogSource: 'lesser-known',
    },
    categoryKey,
  };
}

// Maps both sources and adds sampled placeholders for missing fields. Core rows calibrate
// the samples. descriptions (data/attractionDescriptions.json, keyed by catalog id) supplies
// reviewed Wikipedia text with its credit where a row has no description (DATA-04), and
// coordinates (data/attractionCoordinates.json) supplies reviewed OpenStreetMap or Wikidata
// positions where a row has none (DATA-05). Returns { entries, skipped }.
function planEntries(rows, { photos = {}, lesserKnownRows = [], descriptions = {}, coordinates = {} } = {}) {
  const core = rows.map((row) => mapRow(row, photos));
  const reference = buildReference(core);
  const skipped = [];
  const uncredited = [];
  const lesser = lesserKnownRows.flatMap((row) => {
    const reason = lesserKnownSkipReason(row);
    if (reason) {
      skipped.push(`${row.Destination}: ${reason}`);
      return [];
    }
    return [mapLesserKnownRow(row)];
  });
  // A known district determines the province, so it is filled rather than sampled.
  for (const entry of lesser) entry.fill.province = reference.districts.get(entry.fill.district)?.province;
  for (const entry of [...core, ...lesser]) {
    const fetched = entry.fill.description ? null : descriptionFor(descriptions[entry.catalogId]);
    if (fetched) Object.assign(entry.fill, fetched);
    const lookedUp = LOOKED_UP_SOURCES.has(entry.coordSourceId);
    const located = entry.fill.latitude === undefined || lookedUp ? coordinatesFor(coordinates[entry.catalogId]) : null;
    if (located) Object.assign(entry.fill, located);
    // Without its reviewed entry the row keeps the CSV coordinates (the same values) but no credit.
    if (lookedUp && located) entry.replaceCoordinates = true;
    else if (lookedUp) uncredited.push(entry.catalogId);
  }
  const entries = [...core, ...lesser].map((entry) => {
    const { values } = sampleFor(entry, reference);
    return { ...entry, sample: values };
  });
  return { entries, skipped, uncredited };
}

// Plans the import against the database, then applies it unless dryRun is set.
async function importCatalog(rows, {
  dryRun = false, photos = {}, lesserKnownRows = [], descriptions = {}, coordinates = {},
} = {}) {
  const { entries, skipped, uncredited } = planEntries(rows, { photos, lesserKnownRows, descriptions, coordinates });
  const seen = new Set();
  for (const { catalogId } of entries) {
    if (seen.has(catalogId)) throw new Error(`Duplicate attraction_id ${catalogId}.`);
    seen.add(catalogId);
  }
  const sampled = {};
  for (const entry of entries) {
    for (const field of Object.keys(entry.sample)) sampled[field] = (sampled[field] ?? 0) + 1;
  }
  const summary = { inserted: [], updated: [], linked: [], conflicts: [], skipped, sampled, uncredited };
  const claimed = new Map();
  for (const entry of entries) {
    const existing = await attractions.findCatalogMatch(entry.catalogId, entry.names);
    if (!existing) {
      if (!dryRun) await attractions.insertCatalogEntry(catalogObjectId(entry.catalogId), entry);
      summary.inserted.push(entry.catalogId);
      continue;
    }
    const id = String(existing._id);
    const owner = existing.catalogId ?? claimed.get(id);
    if (owner && owner !== entry.catalogId) {
      summary.conflicts.push(`${entry.catalogId} matches "${existing.name}", already imported as ${owner}`);
      continue;
    }
    claimed.set(id, entry.catalogId);
    if (!dryRun) await attractions.updateCatalogEntry(existing, entry);
    summary.updated.push(entry.catalogId);
    if (!existing.catalogId) summary.linked.push(`${entry.catalogId} → "${existing.name}"`);
  }
  return summary;
}

module.exports = {
  parseCsv, parseEntryFee, parseOpeningHours, parseBestMonths, categoryFor, mapRow, mapLesserKnownRow,
  lesserKnownId, lesserKnownSkipReason, planEntries, importCatalog, LOOKED_UP_SOURCES,
};
