import { initializeApp, getApp, getApps } from "firebase/app";
import { getAuth } from "firebase/auth";
import { getFirestore } from "firebase/firestore";

export const firebaseProject = Object.freeze({
  authDomain: "investimento-dos-guri-a6cff.firebaseapp.com",
  projectId: "investimento-dos-guri-a6cff",
  storageBucket: "investimento-dos-guri-a6cff.firebasestorage.app",
  messagingSenderId: "66653153003",
  appId: "1:66653153003:web:04c9ad1d16258b675780ae",
  measurementId: "G-WNCTQ97DP6"
});

export function initializeFirebase(apiKey) {
  if (typeof apiKey !== "string" || !apiKey.trim()) {
    throw new Error("Configure a chave web do Firebase antes de inicializar.");
  }
  const name = "investimento-dos-guri";
  const app = getApps().some(app => app.name === name)
    ? getApp(name)
    : initializeApp({ ...firebaseProject, apiKey }, name);
  return { app, auth: getAuth(app), db: getFirestore(app) };
}
