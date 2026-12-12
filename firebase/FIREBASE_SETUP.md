# Firebase Firestore Setup (Website + Android APK)

1. Go to https://console.firebase.google.com/ -> Create a project (e.g., `hi-citystars-concierge`).
2. Go to **Build -> Firestore Database -> Create database** (Production mode).
3. Under **Firestore -> Rules**, paste the rules from `firebase/firestore.rules` and publish.
4. Go to **Project Settings -> Your apps -> Web (`</>`)**, register the app, and copy `firebaseConfig`.
5. Open `www/index.html`, search for `FIREBASE_CONFIG`, and replace the `YOUR_*` placeholders with your `firebaseConfig`.
6. Open the app, click **Private Guide -> JSON for Firebase** (`JSON لـ Firebase`) to download `citystars_firestore_seed.json`, and import those collections (`matches`, `theatres_shows`, `dining_places`, `landmarks`, `cinema_movies`, `local_food`, `medical_places`) into Firestore.
7. Push to GitHub `main` — both your GitHub Pages website and Android APK will sync live via `onSnapshot`!
