// Finds a freely licensed Wikimedia Commons photo for each catalog attraction, downloads a
// resized copy to public/images/attractions/<attraction_id>.jpg, and records author, licence and
// source in data/attractionPhotos.json. Existing manifest entries are kept unless --refresh is given.
// Usage: node scripts/fetchAttractionPhotos.js [--refresh] [--only A001,X010]
// Review the downloaded photos before importing: automatic matches can show the wrong place.
const fs = require('node:fs/promises');
const path = require('node:path');
const { parseCsv } = require('../services/attractionCatalogImportService');

const ROOT = path.join(__dirname, '..');
const CSV = path.join(ROOT, 'data', 'attractions.csv');
const MANIFEST = path.join(ROOT, 'data', 'attractionPhotos.json');
// Commons files rejected on review (wrong place or unusable), keyed by attraction_id.
const REJECTED = path.join(ROOT, 'data', 'attractionPhotoRejects.json');
const OUTPUT = path.join(ROOT, 'public', 'images', 'attractions');
const USER_AGENT = 'ExploreLankaPhotoScript/1.0 (travel itinerary planner development)';
const WIDTH = 960; // A standard Wikimedia thumbnail width.

// GET with backoff on 429 and 5xx, as asked (Retry-After) or exponentially when there is no hint.
async function get(url) {
  for (let attempt = 1; ; attempt += 1) {
    const response = await fetch(url, { headers: { 'User-Agent': USER_AGENT } });
    if (response.ok) return response;
    if (attempt === 5 || (response.status !== 429 && response.status < 500)) {
      throw new Error(`${new URL(url).host} returned ${response.status}`);
    }
    const retryAfter = Number(response.headers.get('retry-after'));
    await new Promise((resolve) => setTimeout(resolve, (retryAfter > 0 ? retryAfter : 5 * 2 ** attempt) * 1000));
  }
}

async function api(host, params) {
  const url = `https://${host}/w/api.php?${new URLSearchParams({ format: 'json', formatversion: '2', ...params })}`;
  return (await get(url)).json();
}

// Lead image of the Wikipedia article, restricted to free (Commons) files.
async function wikipediaLeadImage(titles) {
  for (const title of titles) {
    const data = await api('en.wikipedia.org', {
      action: 'query', prop: 'pageimages', piprop: 'name', pilicense: 'free', redirects: '1', titles: title,
    });
    const page = data.query?.pages?.[0];
    if (page && !page.missing && page.pageimage) return { file: page.pageimage, via: `Wikipedia: ${page.title}` };
  }
  return null;
}

const GENERIC = new Set(['the', 'and', 'of', 'sri', 'lanka', 'beach', 'temple', 'national', 'park', 'falls',
  'fort', 'museum', 'garden', 'gardens', 'tea', 'factory', 'lake', 'rock', 'island', 'church', 'tour', 'surf',
  'watching', 'whale', 'dolphin', 'vihara', 'viharaya', 'maha', 'raja', 'kovil', 'lighthouse', 'old', 'town',
  'sanctuary', 'reserve', 'forest', 'estate', 'centre', 'center', 'multiple', 'cave', 'tank', 'bridge', 'statue']);

function distinctiveWords(name) {
  return name.toLowerCase().replace(/[^a-z ]/g, ' ').split(/\s+/).filter((word) => word.length > 2 && !GENERIC.has(word));
}

// Fallback for places without a Wikipedia lead image: a Commons file search whose title must
// contain a distinctive word of the place name (generic words like "beach" do not count).
async function commonsSearch(name, rejected) {
  const words = distinctiveWords(name);
  if (!words.length) return null;
  const query = `${name.replace(/\(.*?\)/g, ' ').replace(/,/g, ' ')} Sri Lanka filetype:bitmap`;
  const data = await api('commons.wikimedia.org', {
    action: 'query', list: 'search', srnamespace: '6', srlimit: '10', srsearch: query,
  });
  for (const hit of data.query?.search ?? []) {
    const title = hit.title.replace(/^File:/, '');
    const lower = title.toLowerCase();
    if (!rejected.has(fileKey(title)) && /\.(jpe?g|png|webp)$/i.test(title) && words.some((word) => lower.includes(word)) &&
        !/map|logo|flag|stamp|diagram|coat of arms/i.test(lower)) {
      return { file: title, via: `Commons search: ${query}` };
    }
  }
  return null;
}

// Commons file names use spaces and underscores interchangeably.
function fileKey(name) {
  return name.replace(/_/g, ' ').trim();
}

function plain(html) {
  return (html ?? '').replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
}

async function commonsInfo(file) {
  const data = await api('commons.wikimedia.org', {
    action: 'query', prop: 'imageinfo', titles: `File:${file}`,
    iiprop: 'url|extmetadata|mime', iiurlwidth: String(WIDTH),
  });
  const info = data.query?.pages?.[0]?.imageinfo?.[0];
  if (!info || !/^image\/(jpeg|png|webp)$/.test(info.mime)) return null;
  const meta = info.extmetadata ?? {};
  const license = plain(meta.LicenseShortName?.value);
  if (!license || /fair use|non-free/i.test(license)) return null;
  return {
    thumbUrl: info.thumburl ?? info.url,
    author: plain(meta.Artist?.value) || 'Unknown author',
    license,
    licenseUrl: meta.LicenseUrl?.value,
    sourceUrl: info.descriptionurl,
  };
}

async function download(url, target) {
  const response = await get(url);
  await fs.writeFile(target, Buffer.from(await response.arrayBuffer()));
}

function option(name) {
  const index = process.argv.indexOf(`--${name}`);
  return index === -1 ? undefined : process.argv[index + 1];
}

async function main() {
  const rows = parseCsv(await fs.readFile(CSV, 'utf8'));
  const manifest = JSON.parse(await fs.readFile(MANIFEST, 'utf8').catch(() => '{}'));
  const rejects = JSON.parse(await fs.readFile(REJECTED, 'utf8').catch(() => '{}'));
  const only = option('only')?.split(',');
  const refresh = process.argv.includes('--refresh');
  await fs.mkdir(OUTPUT, { recursive: true });
  const missing = [];
  for (const row of rows) {
    const id = row.attraction_id;
    const rejected = new Set((rejects[id] ?? []).map(fileKey));
    // A manifest entry whose file was later rejected is dropped and searched again.
    if (manifest[id] && rejected.has(fileKey(manifest[id].commonsFile))) {
      delete manifest[id];
      await fs.rm(path.join(OUTPUT, `${id}.jpg`), { force: true });
    }
    if (only ? !only.includes(id) : manifest[id] && !refresh) continue;
    try {
      const titles = [...new Set([row.match_note === 'exact match' && row.matched_place, row.Location_Name].filter(Boolean))];
      let lead = await wikipediaLeadImage(titles);
      if (lead && rejected.has(fileKey(lead.file))) lead = null;
      let info = lead && await commonsInfo(lead.file);
      if (!info) {
        lead = await commonsSearch(row.Location_Name, rejected);
        info = lead && await commonsInfo(lead.file);
      }
      if (!info) { missing.push(`${id} ${row.Location_Name}`); continue; }
      const file = `${id}.jpg`;
      await download(info.thumbUrl, path.join(OUTPUT, file));
      const { thumbUrl, ...credit } = info;
      manifest[id] = { name: row.Location_Name, file, commonsFile: lead.file, via: lead.via, ...credit };
      console.log(`${id} ${row.Location_Name} ← ${lead.file}`);
    } catch (error) {
      missing.push(`${id} ${row.Location_Name} (${error.message})`);
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  const sorted = Object.fromEntries(Object.entries(manifest).sort(([a], [b]) => a.localeCompare(b)));
  await fs.writeFile(MANIFEST, `${JSON.stringify(sorted, null, 2)}\n`);
  console.log(`${Object.keys(sorted).length} photos in manifest; ${missing.length} without a photo:`);
  for (const line of missing) console.log(`  ${line}`);
}

main().catch((error) => {
  console.error('Photo fetch failed:', error.message);
  process.exitCode = 1;
});
