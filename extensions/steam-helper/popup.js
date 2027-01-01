const API = "http://127.0.0.1:8767";
const $ = (id) => document.getElementById(id);
let pollTimer = null;
async function request(path, options = {}) {
  const response = await fetch(API + path, { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  if (!response.ok) throw new Error("Companion returned HTTP " + response.status);
  return response.json();
}
function showError(message) { $("error").textContent = message || ""; }
async function render() {
  const saved = await browser.storage.local.get("steamAccount"), account = saved.steamAccount;
  $("account").hidden = !account; $("connect").hidden = !!account;
  if (account) { $("steamid").textContent = account.steamid; $("profile").href = account.profileUrl; }
}
async function checkCompanion() {
  try { await request("/health"); $("status").textContent = "Local companion online"; return true; }
  catch (_) { $("status").textContent = "Companion offline — start steam_auth_server.py"; return false; }
}
async function connect() {
  showError(""); $("connect").disabled = true;
  try {
    if (!(await checkCompanion())) throw new Error("Start the local companion first. See README.md.");
    const result = await request("/auth/start"); await browser.tabs.create({ url: result.auth_url });
    $("status").textContent = "Complete sign-in on Steam; waiting for confirmation…"; pollTimer = setInterval(pollAuth, 1200);
  } catch (e) { showError(e.message); } finally { $("connect").disabled = false; }
}
async function pollAuth() {
  try {
    const result = await request("/auth/status");
    if (result.status === "authenticated") {
      clearInterval(pollTimer); const steamid = String(result.steamid);
      if (!/^7656119\d{10}$/.test(steamid)) throw new Error("Steam returned an invalid account identifier.");
      await browser.storage.local.set({ steamAccount: { steamid, profileUrl: "https://steamcommunity.com/profiles/" + steamid, savedAt: new Date().toISOString() } });
      $("status").textContent = "Steam account connected and saved locally."; await render();
    } else if (result.status === "error") { clearInterval(pollTimer); showError(result.message || "Steam authentication failed."); }
  } catch (e) { clearInterval(pollTimer); showError(e.message); }
}
async function exportData() {
  const saved = await browser.storage.local.get("steamAccount"); if (!saved.steamAccount) return;
  const blob = new Blob([JSON.stringify({ schema: 1, account: saved.steamAccount }, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob), a = document.createElement("a"); a.href = url; a.download = "steam-account-backup.json"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function disconnect() {
  await browser.storage.local.remove("steamAccount"); try { await request("/auth/logout", { method: "POST", body: "{}" }); } catch (_) {}
  $("status").textContent = "Local account data cleared."; await render();
}
async function scanCurrentTab() {
  showError(""); $("scan").disabled = true; $("audit").textContent = "Scanning key names…";
  try {
    const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !/^https:\/\/(steamcommunity\.com|store\.steampowered\.com)\//i.test(tab.url || "")) throw new Error("Open a Steam Community or Steam Store tab, then run the scan again.");
    const result = await browser.tabs.sendMessage(tab.id, { type: "NASA_STEAM_STORAGE_AUDIT" });
    const details = result.stores.map(s => s.storage + ": " + (s.accessible ? s.matches.length + " matching key name(s)" : "not accessible")).join(" · ");
    $("audit").textContent = result.matchCount === 0 ? "No token/session-like storage key names detected. " + details : result.matchCount + " potentially sensitive key name(s) detected. " + details + ". Values were not accessed.";
  } catch (e) { $("audit").textContent = e.message + " If the tab was already open when the extension loaded, refresh the Steam tab first."; }
  finally { $("scan").disabled = false; }
}
$("connect").addEventListener("click", connect); $("export").addEventListener("click", exportData);
$("disconnect").addEventListener("click", disconnect); $("scan").addEventListener("click", scanCurrentTab);
checkCompanion(); render();
(async () => { try { const state = await request("/auth/status"); if (state.status === "pending") { $("status").textContent = "Complete sign-in on Steam; waiting for confirmation…"; if (!pollTimer) pollTimer = setInterval(pollAuth, 1200); } else if (state.status === "authenticated") await pollAuth(); } catch (_) {} })();