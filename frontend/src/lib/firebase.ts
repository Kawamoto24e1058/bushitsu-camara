/**
 * Firebase Firestore リアルタイムリスナー
 * members コレクションの変更を即座に UI に反映する
 */

import { initializeApp, getApps, type FirebaseApp } from "firebase/app";
import {
  getFirestore,
  collection,
  onSnapshot,
  type Firestore,
  type Unsubscribe,
} from "firebase/firestore";

const firebaseConfig = {
  apiKey:            import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain:        import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId:         import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket:     import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId:             import.meta.env.VITE_FIREBASE_APP_ID,
};

let app: FirebaseApp;
let db:  Firestore;

function init() {
  if (!getApps().length) {
    app = initializeApp(firebaseConfig);
  } else {
    app = getApps()[0];
  }
  db = getFirestore(app);
}

export interface MemberDoc {
  id:         string;
  name:       string;
  is_present: boolean;        // ← is_present に統一
  last_seen:  Date | null;
}

export function subscribeMembers(
  callback: (members: MemberDoc[]) => void,
): Unsubscribe {
  init();
  return onSnapshot(collection(db, "members"), (snap) => {
    const members: MemberDoc[] = snap.docs.map((doc) => {
      const d = doc.data();
      return {
        id:         doc.id,
        name:       d.name       ?? "（名前なし）",
        is_present: d.is_present ?? false,
        last_seen:  d.last_seen?.toDate() ?? null,
      };
    });
    // 在室者を先頭に
    members.sort((a, b) => Number(b.is_present) - Number(a.is_present));
    callback(members);
  });
}
