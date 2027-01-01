// Defensive audit: inspect storage key NAMES only. Never read or transmit values.
const SENSITIVE_KEY = /(token|auth|session|cookie|jwt|bearer|oauth|steamlogin)/i;
function classify(key) {
  const k = key.toLowerCase();
  if (k.includes("token") || k.includes("jwt") || k.includes("bearer")) return "token-like key";
  if (k.includes("cookie") || k.includes("session") || k.includes("steamlogin")) return "session-like key";
  return "authentication-related key";
}
function inspectKeyNames(storage, label) {
  const matches = [];
  try {
    for (let i = 0; i < storage.length; i += 1) {
      const key = storage.key(i);
      if (typeof key === "string" && SENSITIVE_KEY.test(key)) matches.push({ storage: label, category: classify(key) });
    }
    return { storage: label, accessible: true, matches };
  } catch (_) { return { storage: label, accessible: false, matches: [] }; }
}
browser.runtime.onMessage.addListener((message) => {
  if (!message || message.type !== "NASA_STEAM_STORAGE_AUDIT") return undefined;
  const local = inspectKeyNames(window.localStorage, "localStorage");
  const session = inspectKeyNames(window.sessionStorage, "sessionStorage");
  return Promise.resolve({ origin: location.origin, checkedAt: new Date().toISOString(), stores: [local, session], matchCount: local.matches.length + session.matches.length });
});
