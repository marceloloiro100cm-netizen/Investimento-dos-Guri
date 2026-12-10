// Login Google (Firebase Auth) e App Check (reCAPTCHA Enterprise).
// A sessão vale só para a aba (browserSessionPersistence): fechou a aba, saiu.
// Versão fixa do SDK, a mesma usada no Scriptorium.
import { initializeApp } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-app.js";
import {
  browserSessionPersistence, getAuth, GoogleAuthProvider, onAuthStateChanged,
  reauthenticateWithPopup, setPersistence, signInWithPopup, signOut,
} from "https://www.gstatic.com/firebasejs/11.10.0/firebase-auth.js";
import {
  getToken, initializeAppCheck, ReCaptchaEnterpriseProvider,
} from "https://www.gstatic.com/firebasejs/11.10.0/firebase-app-check.js";
import { CONFIG } from "./config.js";

const app = initializeApp(CONFIG.firebase);
const appCheck = initializeAppCheck(app, {
  provider: new ReCaptchaEnterpriseProvider(CONFIG.recaptchaEnterpriseSiteKey),
  isTokenAutoRefreshEnabled: true,
});
const auth = getAuth(app);
auth.languageCode = "pt";
const provedor = new GoogleAuthProvider();
provedor.setCustomParameters({ prompt: "select_account" });
const pronto = setPersistence(auth, browserSessionPersistence);

export function aoMudarSessao(fn) {
  pronto.then(() => onAuthStateChanged(auth, fn));
}

export async function entrar() {
  await pronto;
  return signInWithPopup(auth, provedor);
}

export async function sair() {
  await signOut(auth);
}

export async function reautenticar() {
  if (!auth.currentUser) throw new Error("Faça login de novo.");
  await reauthenticateWithPopup(auth.currentUser, provedor);
  await auth.currentUser.getIdToken(true);
}

export async function tokens() {
  const usuario = auth.currentUser;
  if (!usuario) throw new Error("Faça login.");
  const [id, ac] = await Promise.all([usuario.getIdToken(), getToken(appCheck, false)]);
  return { id, appCheck: ac.token };
}
