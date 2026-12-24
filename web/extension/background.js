// One tab at a time: click the button to turn voice on in it. While on, ask the local program for sentences.
const api = globalThis.browser || globalThis.chrome;   // Firefox, Chrome, Edge
const BASE = "http://127.0.0.1:8765";
const HEADERS = { "X-Voice-Operator": "1" };
let tabId = null;
let timer = null;
let site = "";

function off() {
  if (tabId !== null) api.action.setBadgeText({ tabId, text: "" }).catch(() => {});
  tabId = null;
  clearInterval(timer);
}

async function poll() {
  try {
    const res = await fetch(BASE + "/next", { headers: { ...HEADERS, "X-Voice-Site": site } });
    const { text } = await res.json();
    api.action.setBadgeText({ tabId, text: "ON" });
    if (text) await api.tabs.sendMessage(tabId, { say: text });
  } catch (e) {
    api.action.setBadgeText({ tabId, text: "!" }); // program not running
  }
}

api.action.onClicked.addListener(async (tab) => {
  const wasOn = tab.id === tabId;
  off();
  if (wasOn) return;
  await api.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  tabId = tab.id;
  site = new URL(tab.url).hostname;
  timer = setInterval(poll, 1000);
  poll();
});

api.runtime.onMessage.addListener((msg) => {
  if (msg.reply)
    fetch(BASE + "/say", { method: "POST", headers: HEADERS, body: JSON.stringify({ text: msg.reply }) }).catch(() => {});
});

api.tabs.onRemoved.addListener((id) => { if (id === tabId) off(); });
// A full page load removes the content script: turn off instead of pretending to listen.
api.tabs.onUpdated.addListener((id, info) => { if (id === tabId && info.status === "loading") off(); });
