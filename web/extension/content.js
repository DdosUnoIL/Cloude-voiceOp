// Site-independent: type the sentence into the page's chat box, and read whatever new text grows on the page after a
// question is sent, by the program or by you.
(() => {
  if (window.__voiceOperator) return;
  window.__voiceOperator = true;
  // on these sites the script loads by itself and the button cannot switch it off
  const ALWAYS = /(^|\.)(gemini\.google\.com|chatgpt\.com|claude\.ai|copilot\.microsoft\.com|perplexity\.ai)$/.test(location.hostname);
  const BOX = "textarea,[contenteditable=''],[contenteditable=true],[role=textbox]";
  let on = false;                       // on other pages the first click of the button turns it on
  if (ALWAYS) on = true;
  const browser = globalThis.browser || globalThis.chrome;

  const QUIET_MS = 2500;       // no new text for this long = the answer is finished
  const LIMIT_MS = 180000;
  const SKIP = "nav,aside,header,footer,button,pre,code,table,form,textarea,input,select,script,style,svg," +
               "[contenteditable=''],[contenteditable=true],[role=textbox],[aria-hidden=true]";
  let watching = null;

  // labels for screen readers are 1px boxes: not part of the answer
  const visible = (el) => [...el.getClientRects()].some((r) => r.width > 2 && r.height > 2) &&
    getComputedStyle(el).visibility !== "hidden";
  // ponytail: the fixed notices under the chat, Italian and English only
  const NOTICE = /(AI|IA)\b.{0,40}(mistakes|errors|errori)|^(Accedi per|Sign in to) /i;
  const norm = (s) => s.replace(/\s+/g, " ").trim();

  function chatBox() {
    const boxes = [...document.querySelectorAll(BOX)].filter(visible);
    const active = boxes.find((b) => b === document.activeElement);
    // else the lowest one on screen: in chat pages the composer is at the bottom
    return active || boxes.sort((a, b) => b.getBoundingClientRect().bottom - a.getBoundingClientRect().bottom)[0];
  }

  function type(box, text) {
    box.focus();
    if (box.tagName === "TEXTAREA" || box.tagName === "INPUT") {
      const proto = box.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(box, text);
      box.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
      document.execCommand("selectAll");
      document.execCommand("insertText", false, text);
    }
  }

  const boxText = (box) => norm(box.value !== undefined ? box.value : box.textContent);

  const isSend = (b) => /send|invia|submit|enviar|envoyer|senden|שלח/i.test(
    [b.getAttribute("aria-label"), b.title, b.dataset.testid, b.className].join(" "));
  const reply = (text) => browser.runtime.sendMessage({ reply: text });

  function submit(box) {
    const key = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true };
    box.dispatchEvent(new KeyboardEvent("keydown", key));
    box.dispatchEvent(new KeyboardEvent("keyup", key));
    setTimeout(() => {                       // Enter ignored: press the send button
      if (!boxText(box)) return;
      const send = [...document.querySelectorAll("button,[role=button]")].filter(visible).find(isSend);
      if (send) send.click();
    }, 700);
  }

  // The new text nodes that make up the answer, in page order.
  function answer(nodes, prompt) {
    const fresh = [...nodes].filter((n) => {
      const el = n.parentElement;
      const t = norm(n.nodeValue);
      return n.isConnected && el && t && !el.closest(SKIP) && visible(el) && norm(el.textContent) !== prompt && !NOTICE.test(norm(el.textContent));   // not the echo of your sentence
    });
    const total = fresh.reduce((sum, n) => sum + n.nodeValue.length, 0);
    if (!total) return "";
    // the deepest element holding most of the new text: leaves out stray labels elsewhere on the page
    const weight = new Map();
    for (const n of fresh)
      for (let el = n.parentElement; el; el = el.parentElement) weight.set(el, (weight.get(el) || 0) + n.nodeValue.length);
    let root = document.body;
    for (let next = root; next; ) {
      root = next;
      next = [...root.children].find((c) => (weight.get(c) || 0) >= total * 0.7);
    }
    fresh.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
    let out = "";
    let block = null;
    for (const n of fresh.filter((n) => root.contains(n))) {
      const b = n.parentElement.closest("p,li,h1,h2,h3,h4,h5,h6,div,blockquote");
      if (out && b !== block) out = out.trimEnd() + (/[.!?:;,]$/.test(out.trimEnd()) ? " " : ". ");
      block = b;
      out += n.nodeValue;
    }
    // some pages repeat your sentence on top of the answer ("You said …"): cut it
    out = norm(out);
    const at = out.indexOf(prompt);
    return at >= 0 && at < 30 ? out.slice(at + prompt.length).replace(/^[\s.:]+/, "") : out;
  }

  function watch(prompt, done) {
    if (watching) watching.stop();
    const nodes = new Set();
    let quiet = null;
    const addText = (node) => {
      if (node.nodeType === 3) return nodes.add(node);
      const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) nodes.add(n);
    };
    const finish = (force) => {
      const text = answer(nodes, prompt);
      if (!text && !force) return;          // nothing yet (still thinking): keep waiting
      stop();
      if (text) done(text);
    };
    const observer = new MutationObserver((changes) => {
      for (const c of changes)
        if (c.type === "characterData") nodes.add(c.target);
        else c.addedNodes.forEach(addText);
      if (!answer(nodes, prompt)) return;   // only real answer text restarts the countdown
      const size = answer(nodes, prompt).length;
      if (size !== observer.size) {
        observer.size = size;
        clearTimeout(quiet);
        // a few characters ("Ecco") followed by a pause are the start of an answer, not the answer
        quiet = setTimeout(finish, size < 40 ? watching.quiet * 3 : watching.quiet);
      }
    });
    const limit = setTimeout(() => finish(true), LIMIT_MS);
    const stop = () => { observer.disconnect(); clearTimeout(quiet); clearTimeout(limit); watching = null; };
    observer.observe(document.body, { subtree: true, childList: true, characterData: true });
    watching = { stop, quiet: window.__voiceOperatorQuiet || QUIET_MS };
  }

  function say(text) {
    const box = chatBox();
    if (!box) return reply("Non trovo la casella di testo in questa pagina.");
    type(box, text);
    watch(norm(text), reply);
    submit(box);
  }

  // You sent something yourself (keyboard, mouse, or the program pressing Enter): read that answer too.
  // Our own synthetic events are not "trusted", so they are not counted twice.
  const yours = (e) => on && (e.isTrusted || window.__voiceOperatorTest);
  const sent = (box) => { const text = box && boxText(box); if (text) watch(text, reply); };
  window.addEventListener("keydown", (e) => {
    if (yours(e) && e.key === "Enter" && !e.shiftKey && !e.isComposing) sent(e.target.closest && e.target.closest(BOX));
  }, true);
  window.addEventListener("click", (e) => {
    const button = e.target.closest && e.target.closest("button,[role=button]");
    if (yours(e) && button && isSend(button)) sent(chatBox());
  }, true);

  browser.runtime.onMessage.addListener((msg, sender, respond) => {
    if (msg.say) say(msg.say);
    if (msg.toggle) {
      on = ALWAYS || !on;
      respond({ on });
    }
  });

  setInterval(async () => {
    if (!on || document.visibilityState !== "visible") return;
    try {
      const answerBack = await browser.runtime.sendMessage({ poll: true, site: location.hostname });
      if (answerBack && answerBack.text) say(answerBack.text);
    } catch (e) { /* the add-on was reloaded: this copy is orphaned */ }
  }, 1000);
})();
