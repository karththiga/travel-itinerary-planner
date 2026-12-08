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

function insertCatalogEntry(id, { catalogId, fill, refresh }) {
  return Attraction.create({ _id: id, catalogId, ...defined(fill), ...defined(refresh) });
}

// Overwrites admission and hours from the catalog, and fills other fields only where empty.
function updateCatalogEntry(existing, { catalogId, names, fill, refresh }) {
  const $set = { catalogId, ...defined(refresh) };
  const $unset = {};
  for (const field of CATALOG_OWNED_FIELDS) if (refresh[field] === undefined) $unset[field] = 1;
  for (const [field, value] of Object.entries(defined(fill))) {
    if (field !== 'name' && field !== 'aliases' && (existing[field] == null || existing[field] === '')) $set[field] = value;
  }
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
  list, listByIds, insertMissing, findCatalogMatch, insertCatalogEntry, updateCatalogEntry, listForAdmin, create, update,
};
