const API = "http://127.0.0.1:8767";
const $ = id => document.getElementById(id);
let pollTimer = null;
let latestAudit = null;
async function request(path, options = {}) {
  const response = await fetch(API + path, { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  if (!response.ok) throw new Error("Local companion returned HTTP " + response.status);
  return response.json();
}
function showError(message) { $("error").textContent = message || ""; }
function validAccount(account) {
  return !!account && /^7656119\d{10}$/.test(String(account.steamid)) &&
    account.profileUrl === "https://steamcommunity.com/profiles/" + account.steamid;
}
async function render() {
  const saved = await browser.storage.local.get(["steamAccount", "steamBackups"]);
  const account = saved.steamAccount;
  $("account").hidden = !validAccount(account);
  $("connect").hidden = validAccount(account);
  if (validAccount(account)) {
    $("steamid").textContent = "SteamID64: " + account.steamid;
    $("profile").href = account.profileUrl;
    $("backupInfo").textContent = "Saved locally: " + (saved.steamBackups || []).length + " backup snapshot(s).";
  }
}
async function checkCompanion() {
  try { await request("/health"); $("status").textContent = "Local companion online"; return true; }
  catch (_) { $("status").textContent = "Companion offline — start steam_auth_server.py"; return false; }
}
async function connect() {
  showError(""); $("connect").disabled = true;
  try {
    if (!(await checkCompanion())) throw new Error("Start the local companion first. See README.md.");
    const result = await request("/auth/start");
    if (!result.auth_url || !result.auth_url.startsWith("https://steamcommunity.com/openid/login?")) throw new Error("Companion returned an invalid Steam sign-in URL.");
    await browser.tabs.create({ url: result.auth_url });
    $("status").textContent = "Complete sign-in on Steam; waiting for confirmation…";
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(pollAuth, 1200);
  } catch (e) { showError(e.message); } finally { $("connect").disabled = false; }
}
async function pollAuth() {
  try {
    const result = await request("/auth/status");
    if (result.status === "authenticated") {
      clearInterval(pollTimer); pollTimer = null;
      const steamid = String(result.steamid);
      if (!/^7656119\d{10}$/.test(steamid)) throw new Error("Steam returned an invalid account identifier.");
      const account = { steamid, profileUrl: "https://steamcommunity.com/profiles/" + steamid, savedAt: new Date().toISOString() };
      await browser.storage.local.set({ steamAccount: account });
      try { await request("/auth/logout", { method: "POST", body: "{}" }); } catch (_) {}
      $("status").textContent = "Steam account connected and saved locally.";
      await createBackup(false); await render();
    } else if (result.status === "error") {
      clearInterval(pollTimer); pollTimer = null; showError(result.message || "Steam authentication failed.");
    }
  } catch (e) { if (pollTimer) clearInterval(pollTimer); pollTimer = null; showError(e.message); }
}
async function createBackup(showMessage = true) {
  const data = await browser.storage.local.get(["steamAccount", "steamBackups"]);
  if (!validAccount(data.steamAccount)) throw new Error("Connect a Steam account before creating a backup.");
  const backups = Array.isArray(data.steamBackups) ? data.steamBackups : [];
  backups.unshift({ schema: 1, createdAt: new Date().toISOString(), account: data.steamAccount });
  await browser.storage.local.set({ steamBackups: backups.slice(0, 25) });
  if (showMessage) $("status").textContent = "Backup snapshot created locally.";
  await render();
}
async function exportData() {
  const data = await browser.storage.local.get(["steamAccount", "steamBackups"]);
  if (!validAccount(data.steamAccount)) throw new Error("No valid saved Steam account.");
  downloadJson({ schema: 1, exportedAt: new Date().toISOString(), account: data.steamAccount, backups: data.steamBackups || [] }, "nasa-steam-account-backup.json");
}
function downloadJson(value, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
  const a = document.createElement("a"); a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function importData(file) {
  const parsed = JSON.parse(await file.text());
  const account = parsed && parsed.schema === 1 ? parsed.account : null;
  if (!validAccount(account)) throw new Error("Invalid backup: expected schema 1 with a valid SteamID64 and matching profile URL.");
  const current = await browser.storage.local.get("steamBackups");
  const backups = Array.isArray(current.steamBackups) ? current.steamBackups : [];
  await browser.storage.local.set({ steamAccount: { ...account, importedAt: new Date().toISOString() }, steamBackups: backups });
  $("status").textContent = "Backup imported. Account reference restored locally.";
  await render();
}
async function disconnect() {
  await browser.storage.local.remove(["steamAccount", "steamBackups"]);
  try { await request("/auth/logout", { method: "POST", body: "{}" }); } catch (_) {}
  $("status").textContent = "Local account backup data cleared.";
  await render();
}
async function scanCurrentTab() {
  showError(""); $("scan").disabled = true; $("audit").textContent = "Scanning storage key names…";
  try {
    const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !/^https:\/\/(steamcommunity\.com|store\.steampowered\.com)\//i.test(tab.url || "")) throw new Error("Open a Steam Community or Steam Store tab, then scan again.");
    const result = await browser.tabs.sendMessage(tab.id, { type: "NASA_STEAM_STORAGE_AUDIT" });
    if (!result || !Array.isArray(result.stores)) throw new Error("No audit response. Refresh the Steam tab and try again.");
    const categories = {};
    for (const store of result.stores) for (const match of (store.matches || [])) categories[match.category] = (categories[match.category] || 0) + 1;
    const previous = (await browser.storage.local.get("lastSteamAudit")).lastSteamAudit;
    const summary = { schema: 1, origin: result.origin, checkedAt: result.checkedAt, matchCount: result.matchCount,
      stores: result.stores.map(s => ({ storage: s.storage, accessible: !!s.accessible, matchCount: (s.matches || []).length })),
      categories, changedSincePreviousScan: !!previous && JSON.stringify(previous.counts) !== JSON.stringify({ matchCount: result.matchCount, categories }) };
    await browser.storage.local.set({ lastSteamAudit: { counts: { matchCount: result.matchCount, categories }, checkedAt: result.checkedAt } });
    latestAudit = summary; $("exportAudit").disabled = false;
    const lines = Object.entries(categories).map(([name, count]) => name + ": " + count).join(" · ");
    $("audit").textContent = "Origin: " + result.origin + " · " + result.matchCount + " matching key name(s). " +
      (lines || "No matching key names detected.") + " · " +
      (summary.changedSincePreviousScan ? "Counts changed since previous scan." : "No count change detected or first scan.") +
      " · Values were not accessed.";
  } catch (e) { $("audit").textContent = e.message + " If the tab was already open when the extension loaded, refresh it first."; }
  finally { $("scan").disabled = false; }
}
$("connect").addEventListener("click", connect);
$("backup").addEventListener("click", () => createBackup().catch(e => showError(e.message)));
$("export").addEventListener("click", () => exportData().catch(e => showError(e.message)));
$("import").addEventListener("click", () => $("importFile").click());
$("importFile").addEventListener("change", async event => {
  const file = event.target.files && event.target.files[0]; if (!file) return;
  try { await importData(file); showError(""); } catch (e) { showError("Import failed: " + e.message); }
  finally { event.target.value = ""; }
});
$("disconnect").addEventListener("click", () => disconnect().catch(e => showError(e.message)));
$("scan").addEventListener("click", scanCurrentTab);
$("exportAudit").addEventListener("click", () => { if (latestAudit) downloadJson(latestAudit, "nasa-steam-security-audit.json"); });
checkCompanion(); render().catch(e => showError(e.message));
(async () => {
  try { const state = await request("/auth/status");
    if (state.status === "pending") { $("status").textContent = "Complete sign-in on Steam; waiting for confirmation…"; pollTimer = setInterval(pollAuth, 1200); }
    else if (state.status === "authenticated") await pollAuth();
  } catch (_) {}
})();