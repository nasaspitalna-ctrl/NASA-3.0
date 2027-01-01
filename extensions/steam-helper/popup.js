const STORAGE_KEY = "steamHelperData";
const $ = (id) => document.getElementById(id);

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").style.color = isError ? "#ff9aa8" : "#8fd7aa";
}

function isSteamProfileUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" &&
      (url.hostname === "steamcommunity.com" || url.hostname === "www.steamcommunity.com") &&
      /^\/(id|profiles)\/[A-Za-z0-9_-]+\/?$/.test(url.pathname);
  } catch {
    return false;
  }
}

async function loadData() {
  const stored = await chrome.storage.local.get(STORAGE_KEY);
  const data = stored[STORAGE_KEY] || {};
  $("profileUrl").value = typeof data.profileUrl === "string" ? data.profileUrl : "";
  $("status").textContent = data.profileUrl ? "Profile saved" : "Not connected";
}

$("saveProfile").addEventListener("click", async () => {
  const profileUrl = $("profileUrl").value.trim();
  if (!isSteamProfileUrl(profileUrl)) {
    showMessage("Enter a valid Steam community profile URL.", true);
    return;
  }
  await chrome.storage.local.set({ [STORAGE_KEY]: { profileUrl, updatedAt: new Date().toISOString() } });
  $("status").textContent = "Profile saved";
  showMessage("Steam profile link saved locally.");
});

$("exportData").addEventListener("click", async () => {
  const stored = await chrome.storage.local.get(STORAGE_KEY);
  const payload = { schemaVersion: 1, exportedAt: new Date().toISOString(), data: stored[STORAGE_KEY] || {} };
  const blobUrl = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }));
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = "steam-helper-data.json";
  anchor.click();
  URL.revokeObjectURL(blobUrl);
  showMessage("Export prepared.");
});

$("importData").addEventListener("click", () => $("fileInput").click());
$("fileInput").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    if (file.size > 1024 * 1024) throw new Error("File is larger than 1 MB.");
    const parsed = JSON.parse(await file.text());
    const data = parsed?.data;
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Invalid backup format.");
    if (data.profileUrl && !isSteamProfileUrl(data.profileUrl)) throw new Error("Backup contains an invalid Steam profile URL.");
    const safeData = {};
    if (typeof data.profileUrl === "string") safeData.profileUrl = data.profileUrl;
    if (typeof data.updatedAt === "string") safeData.updatedAt = data.updatedAt;
    await chrome.storage.local.set({ [STORAGE_KEY]: safeData });
    await loadData();
    showMessage("Backup imported.");
  } catch (error) {
    showMessage(error.message || "Could not import backup.", true);
  } finally {
    event.target.value = "";
  }
});

$("clearData").addEventListener("click", async () => {
  await chrome.storage.local.remove(STORAGE_KEY);
  await loadData();
  showMessage("Saved data cleared.");
});

loadData().catch(() => showMessage("Could not load extension data.", true));
