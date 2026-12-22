// One-off / repeatable: keeps Firestore in line with the app.
// 1) deletes blocked-venue events (Cairo Jazz Club) from parties_concerts, theatres_shows and daily_reports/latest
// 2) upserts the Nile boat listings (data/boats.json) into parties_concerts
const admin = require('firebase-admin');
const fs = require('fs');

const BLOCKED = /cairo jazz|جاز كلوب|كايرو جاز|cairojazz|\bcjc\b/i;

(async () => {
  admin.initializeApp({ credential: admin.credential.cert(JSON.parse(process.env.FIREBASE_SERVICE_ACCOUNT)) });
  const db = admin.firestore();

  for (const col of ['parties_concerts', 'theatres_shows']) {
    const snap = await db.collection(col).get();
    let n = 0;
    for (const doc of snap.docs) {
      if (BLOCKED.test(doc.id + ' ' + JSON.stringify(doc.data()))) {
        await doc.ref.delete();
        n++;
        console.log(`deleted ${col}/${doc.id}`);
      }
    }
    console.log(`${col}: deleted ${n}`);
  }

  const ref = db.collection('daily_reports').doc('latest');
  const snap = await ref.get();
  if (snap.exists) {
    const listings = snap.data().listings || [];
    const kept = listings.filter(x => !BLOCKED.test(JSON.stringify(x)));
    if (kept.length !== listings.length) {
      await ref.update({ listings: kept, count: kept.length, updatedAt: new Date().toISOString() });
    }
    console.log(`daily_reports/latest: removed ${listings.length - kept.length}, kept ${kept.length}`);
  }

  const boats = JSON.parse(fs.readFileSync('data/boats.json', 'utf8'));
  for (const b of boats) {
    await db.collection('parties_concerts').doc(b.id).set({ ...b, syncedAt: new Date().toISOString() }, { merge: true });
  }
  console.log(`upserted boats: ${boats.length}`);

  const dining = JSON.parse(fs.readFileSync('data/dining-update.json', 'utf8'));
  for (const d of dining) {
    await db.collection('dining_places').doc(d.id).set({ ...d, syncedAt: new Date().toISOString() }, { merge: true });
  }
  console.log(`upserted dining_places: ${dining.length}`);
})().catch(e => { console.error(e); process.exit(1); });
