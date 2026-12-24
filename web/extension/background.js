// On AI sites the content script loads by itself and stays on; the button switches voice on for any other page.
// The page asks once a second while it is visible: this keeps the worker alive and picks the tab you can see.
const api = globalThis.browser || globalThis.chrome;   // Firefox, Chrome, Edge
const BASE = "http://127.0.0.1:8765";
const HEADERS = { "X-Voice-Operator": "1" };

async function poll(tabId, site) {
  try {
    const res = await fetch(BASE + "/next", { headers: { ...HEADERS, "X-Voice-Site": site } });
    const { text } = await res.json();
    api.action.setBadgeText({ tabId, text: "ON" });
    return { text };
  } catch (e) {
    api.action.setBadgeText({ tabId, text: "!" });     // program not running
    return { text: "" };
  }
}

api.action.onClicked.addListener(async (tab) => {
  await api.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  const { on } = await api.tabs.sendMessage(tab.id, { toggle: true });
  if (!on) api.action.setBadgeText({ tabId: tab.id, text: "" });
});

api.runtime.onMessage.addListener((msg, sender, respond) => {
  if (msg.poll) {
    poll(sender.tab.id, msg.site).then(respond);
    return true;                                        // answer comes later
  }
  if (msg.reply)
    fetch(BASE + "/say", { method: "POST", headers: HEADERS, body: JSON.stringify({ text: msg.reply }) }).catch(() => {});
});
