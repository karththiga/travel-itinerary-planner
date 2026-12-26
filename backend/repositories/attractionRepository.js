const { createHash } = require('node:crypto');
const Attraction = require('../models/Attraction');

async function list() {
  const attractions = await Attraction.find({ archived: { $ne: true } }).select('-archived').exec();
  return attractions.map((attraction) => attraction.toJSON());
}

async function listByIds(ids) {
  const attractions = await Attraction.find({ _id: { $in: ids }, archived: { $ne: true } }).select('-archived').exec();
  return attractions.map((attraction) => attraction.toJSON());
}

async function insertMissing(places) {
  await Promise.all(places.map(async (place) => {
    const names = [place.name, ...place.aliases];
    if (await Attraction.exists({ regionalSeedKey: place.name })) return;

    const existing = await Attraction.findOne({ name: { $in: names } })
      .collation({ locale: 'en', strength: 2 })
      .select('name')
      .lean()
      .exec();
    if (existing) {
      await Attraction.updateOne(
        { _id: existing._id },
        {
          $set: { regionalSeedKey: place.name },
          $addToSet: { aliases: { $each: names.filter((name) => name !== existing.name) } },
        },
      ).exec();
      return;
    }

    const id = createHash('sha256')
      .update(`regional-attraction:${place.name}`)
      .digest('hex')
      .slice(0, 24);
    await Attraction.updateOne(
      { _id: id },
      { $setOnInsert: { ...place, regionalSeedKey: place.name } },
      { upsert: true, runValidators: true },
    ).exec();
  }));
}

// Catalog-owned fields that are removed when the catalog no longer supplies them.
const CATALOG_OWNED_FIELDS = ['entryFee', 'localEntryFee', 'freeAdmission', 'entryFeeNote', 'photo'];

function defined(fields) {
  return Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== undefined));
}

async function findCatalogMatch(catalogId, names) {
  const byId = await Attraction.findOne({ catalogId }).select('+catalogId').lean().exec();
  if (byId) return byId;
  // Records owned by another catalog row are never matched by name.
  return Attraction.findOne({
    catalogId: { $exists: false },
    $or: [{ name: { $in: names } }, { aliases: { $in: names } }],
  })
    .collation({ locale: 'en', strength: 2 })
    .select('+catalogId')
    .lean()
    .exec();
}

// Fields whose value can come from a reviewed outside source, and the field holding its credit.
const SOURCED_FIELDS = { description: 'descriptionSource', latitude: 'coordinateSource', longitude: 'coordinateSource' };

const isEmpty = (value) => value == null || value === '' || (Array.isArray(value) && value.length === 0);

function insertCatalogEntry(id, { catalogId, fill, refresh, sample = {} }) {
  const sampleFields = Object.keys(defined(sample)).sort();
  return Attraction.create({
    _id: id,
    catalogId,
    ...defined(sample),
    ...defined(fill),
    ...defined(refresh),
    ...(sampleFields.length && { sampleFields }),
  });
}

// Overwrites admission and hours from the catalog and fills other fields only where empty.
// Real values also replace sampled placeholders (DATA-03). Samples fill empty fields and
// refresh earlier samples, and never overwrite real values.
function updateCatalogEntry(existing, {
  catalogId, names, fill, refresh, sample = {}, rename = false, replaceCoordinates = false,
}) {
  const held = new Set(existing.sampleFields ?? []);
  const $set = { catalogId, ...defined(refresh) };
  // A row whose coord_source_id names a reviewed lookup replaces the stored coordinates (DATA-07).
  if (replaceCoordinates && fill.latitude !== undefined && fill.longitude !== undefined) {
    Object.assign($set, { latitude: fill.latitude, longitude: fill.longitude, coordinateSource: fill.coordinateSource });
    held.delete('latitude');
    held.delete('longitude');
  }
  // Names are kept on re-import, except for a deliberate rename (a pinned catalog_id).
  if (rename && fill.name && fill.name !== existing.name) $set.name = fill.name;
  const $unset = {};
  for (const field of Object.keys(defined(refresh))) held.delete(field);
  for (const field of CATALOG_OWNED_FIELDS) if (refresh[field] === undefined) $unset[field] = 1;
  for (const [field, value] of Object.entries(defined(fill))) {
    if (field === 'name' || field === 'aliases') continue;
    // A credit belongs to the value it came with, so it is written only alongside that value.
    if (Object.values(SOURCED_FIELDS).includes(field)) continue;
    // Looked-up values give way to curated values or a newer review; curated values are kept
    // (DATA-04, DATA-05).
    const replaceable = field in SOURCED_FIELDS && existing[SOURCED_FIELDS[field]];
    if (isEmpty(existing[field]) || held.has(field) || replaceable) {
      $set[field] = value;
      held.delete(field);
    }
  }
  for (const [field, source] of Object.entries(SOURCED_FIELDS)) {
    if (!(field in $set) || source in $set) continue;
    if (fill[source]) $set[source] = fill[source];
    else if (existing[source]) $unset[source] = 1;
  }
  for (const [field, value] of Object.entries(defined(sample))) {
    if (field in $set) continue;
    if (isEmpty(existing[field]) || held.has(field)) {
      $set[field] = value;
      held.add(field);
    }
  }
  if (held.size) $set.sampleFields = [...held].sort();
  else if (existing.sampleFields) $unset.sampleFields = 1;
  const aliases = names.filter((name) => name.toLowerCase() !== existing.name.toLowerCase());
  return Attraction.updateOne(
    { _id: existing._id },
    {
      $set,
      ...(Object.keys($unset).length && { $unset }),
      ...(aliases.length && { $addToSet: { aliases: { $each: aliases } } }),
    },
    { runValidators: true },
  ).exec();
}

// Active attractions with the fields the knowledge graph needs (DATA-03).
async function listForKnowledgeGraph() {
  return Attraction.find({ archived: { $ne: true } })
    .select('+catalogId name district province category description entryFee freeAdmission interests environment ' +
      'bestMonths latitude longitude ' +
      'avgRating popularityScore estimatedVisitDuration openingTime closingTime catalogSource sampleFields')
    .lean()
    .exec();
}

function listForAdmin() {
  return Attraction.find().sort({ name: 1, _id: 1 }).exec();
}

function create(fields) {
  return Attraction.create(fields);
}

function update(id, changes) {
  return Attraction.findByIdAndUpdate(id, changes, { returnDocument: 'after', runValidators: true }).exec();
}

module.exports = {
  list, listByIds, insertMissing, findCatalogMatch, insertCatalogEntry, updateCatalogEntry, listForKnowledgeGraph,
  listForAdmin, create, update,
};
