import fs from 'node:fs';
import path from 'node:path';
import admin from 'firebase-admin';

const rawSa = process.env.FIREBASE_SERVICE_ACCOUNT;
if (!rawSa) {
  console.error('Missing FIREBASE_SERVICE_ACCOUNT secret.');
  process.exit(1);
}

const serviceAccount = JSON.parse(rawSa);
if (!admin.apps.length) {
  admin.initializeApp({
    credential: admin.credential.cert(serviceAccount)
  });
}
const db = admin.firestore();

function normKey(v) {
  return String(v || '')
    .trim()
    .toLowerCase()
    .replace(/[\s\-—–_·.,:()]+/g, ' ');
}

function getItemKeys(col, item) {
  const keys = [];
  if (item.id) keys.push(`id:${String(item.id).trim()}`);
  if (col === 'matches') {
    const h = normKey(item.home_en || item.home_ar);
    const a = normKey(item.away_en || item.away_ar);
    const d = String(item.date || '').trim();
    if (h && a && d) keys.push(`match:${h}|${a}|${d}`);
  } else {
    const ar = normKey(item.title_ar || item.name_ar || item.ar);
    const en = normKey(item.title_en || item.name_en || item.en);
    if (ar) keys.push(`ar:${ar}`);
    if (en) keys.push(`en:${en}`);
  }
  return keys;
}

function getCairoTodayStr() {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Africa/Cairo',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).format(new Date());
}

async function syncCollectionInsertOnly(col, items) {
  if (!Array.isArray(items) || !items.length) return { added: 0, skipped: 0 };

  const snap = await db.collection(col).get();
  const existingKeys = new Set();
  snap.docs.forEach(doc => {
    const data = doc.data() || {};
    existingKeys.add(`id:${doc.id}`);
    getItemKeys(col, data).forEach(k => existingKeys.add(k));
  });

  let added = 0;
  let skipped = 0;
  let batch = db.batch();
  let batchOps = 0;

  for (const item of items) {
    if (!item || !item.id) {
      skipped++;
      continue;
    }
    const keys = getItemKeys(col, item);
    if (keys.some(k => existingKeys.has(k))) {
      skipped++;
      continue;
    }

    const docId = String(item.id).replace(/[\/\\]/g, '_');
    const docRef = db.collection(col).doc(docId);
    batch.set(docRef, {
      ...item,
      syncedAt: new Date().toISOString()
    });
    keys.forEach(k => existingKeys.add(k));
    added++;
    batchOps++;

    if (batchOps >= 400) {
      await batch.commit();
      batch = db.batch();
      batchOps = 0;
    }
  }

  if (batchOps > 0) {
    await batch.commit();
  }

  return { added, skipped };
}

async function syncDailyReportMerge(listings) {
  if (!Array.isArray(listings) || !listings.length) return { added: 0, skipped: 0 };
  const todayStr = getCairoTodayStr();
  const ref = db.collection('daily_reports').doc('latest');
  const snap = await ref.get();
  const prev = snap.exists && Array.isArray(snap.data()?.listings) ? snap.data().listings : [];

  // Keep non-expired previous listings
  const merged = prev.filter(x => !x?.date || x.date >= todayStr);
  const existingKeys = new Set();
  merged.forEach(x => getItemKeys('daily', x).forEach(k => existingKeys.add(k)));

  let added = 0;
  let skipped = 0;

  for (const item of listings) {
    if (!item || !item.id) {
      skipped++;
      continue;
    }
    if (item.date && item.date < todayStr) {
      skipped++;
      continue;
    }
    const keys = getItemKeys('daily', item);
    if (keys.some(k => existingKeys.has(k))) {
      skipped++;
      continue;
    }
    merged.push(item);
    keys.forEach(k => existingKeys.add(k));
    added++;
  }

  await ref.set({
    format: 'cairo-giza-daily-v1',
    updatedAt: new Date().toISOString(),
    date: todayStr,
    listings: merged.slice(0, 150)
  });

  return { added, skipped };
}

async function main() {
  const seedPath = path.resolve('data/firebase-seed-all.json');
  if (fs.existsSync(seedPath)) {
    const seed = JSON.parse(fs.readFileSync(seedPath, 'utf8'));
    const collections = [
      'matches',
      'parties_concerts',
      'theatres_shows',
      'dining_places',
      'local_food',
      'cinema_movies',
      'landmarks',
      'medical_places'
    ];

    console.log('=== Syncing Guide Collections (Insert-Only, Skip Duplicates) ===');
    for (const col of collections) {
      const res = await syncCollectionInsertOnly(col, seed[col] || []);
      console.log(`${col}: +${res.added} added, ${res.skipped} skipped (duplicates)`);
    }
  }

  const dailyPath = path.resolve('data/daily-report-latest.json');
  if (fs.existsSync(dailyPath)) {
    const daily = JSON.parse(fs.readFileSync(dailyPath, 'utf8'));
    const list = Array.isArray(daily?.listings) ? daily.listings : [];
    const res = await syncDailyReportMerge(list);
    console.log(`daily_reports/latest: +${res.added} added, ${res.skipped} skipped`);
  }
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
