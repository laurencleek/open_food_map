# web_app.py  — run with: python web_app.py
from flask import Flask, request, jsonify, render_template_string
from src.agent.chatbot import chat

app = Flask(__name__)

PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Open Food Map Assistant</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🍽️</text></svg>">
<style>
  :root {
    --bg: #0e0f13;
    --panel: #171921;
    --panel-2: #1f2230;
    --border: #2a2e3d;
    --text: #e8e9ee;
    --muted: #8b8f9e;
    --accent: #ff6b35;
    --accent-2: #ffb703;
    --user-bubble: linear-gradient(135deg, #ff6b35, #ff8c42);
    --bot-bubble: #1f2230;
    --shadow: 0 8px 32px rgba(0,0,0,.35);
    --radius: 14px;
  }

  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--bg);
    color: var(--text);
    display: flex;
    justify-content: center;
    align-items: stretch;
    min-height: 100vh;
    background-image:
      radial-gradient(1000px 600px at 20% -10%, rgba(255,107,53,.08), transparent 60%),
      radial-gradient(800px 500px at 100% 100%, rgba(255,183,3,.06), transparent 60%);
  }

  .shell {
    width: 100%;
    max-width: 900px;
    display: flex;
    flex-direction: column;
    height: 100vh;
    padding: 16px;
    gap: 12px;
  }

  /* ---------- Header ---------- */
  header {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 14px 18px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
  }
  .logo {
    width: 44px; height: 44px;
    display: grid; place-items: center;
    font-size: 22px;
    border-radius: 12px;
    background: linear-gradient(135deg, #ff6b35, #ffb703);
    box-shadow: 0 4px 16px rgba(255,107,53,.35);
    flex-shrink: 0;
  }
  .titles h1 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: -0.2px;
  }
  .titles p {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--muted);
  }
  .status {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--muted);
    padding: 6px 10px;
    border-radius: 20px;
    background: rgba(255,255,255,.03);
    border: 1px solid var(--border);
  }
  .dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: #22c55e;
    box-shadow: 0 0 0 3px rgba(34,197,94,.18);
    animation: pulse 2s infinite;
  }
  @keyframes pulse {
    0%,100% { opacity: 1; }
    50% { opacity: .5; }
  }

  /* ---------- Chat log ---------- */
  #log {
    flex: 1;
    overflow-y: auto;
    padding: 20px 8px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    scroll-behavior: smooth;
  }
  #log::-webkit-scrollbar { width: 8px; }
  #log::-webkit-scrollbar-thumb {
    background: var(--border); border-radius: 4px;
  }
  #log::-webkit-scrollbar-thumb:hover { background: #3a3f52; }

  /* ---------- Messages ---------- */
  .row {
    display: flex;
    gap: 10px;
    max-width: 88%;
    animation: fadeUp .35s ease both;
  }
  .row.user { align-self: flex-end; flex-direction: row-reverse; }
  .row.bot  { align-self: flex-start; }

  @keyframes fadeUp {
    from { opacity: 0; transform: translateY(6px); }
    to   { opacity: 1; transform: none; }
  }

  .avatar {
    width: 34px; height: 34px;
    border-radius: 10px;
    display: grid; place-items: center;
    font-size: 16px;
    flex-shrink: 0;
    margin-top: 2px;
  }
  .row.user .avatar {
    background: linear-gradient(135deg,#ff6b35,#ff8c42);
    box-shadow: 0 4px 12px rgba(255,107,53,.3);
  }
  .row.bot .avatar {
    background: var(--panel-2);
    border: 1px solid var(--border);
  }

  .bubble {
    padding: 12px 16px;
    border-radius: 14px;
    font-size: 14px;
    line-height: 1.55;
    white-space: pre-wrap;
    word-wrap: break-word;
    overflow-wrap: anywhere;
  }
  .row.user .bubble {
    background: var(--user-bubble);
    color: white;
    border-bottom-right-radius: 4px;
    box-shadow: 0 4px 16px rgba(255,107,53,.25);
  }
  .row.bot .bubble {
    background: var(--bot-bubble);
    border: 1px solid var(--border);
    border-bottom-left-radius: 4px;
  }

  /* Restaurant list inside a bot bubble looks nicer with soft styling */
  .bubble strong { color: var(--accent-2); font-weight: 600; }
  .bubble em { color: #c9cbd6; font-style: italic; }

  /* ---------- Suggestion chips ---------- */
  .suggestions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding: 0 4px 4px;
  }
  .chip {
    padding: 8px 14px;
    font-size: 13px;
    color: var(--text);
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 20px;
    cursor: pointer;
    transition: all .2s;
    user-select: none;
  }
  .chip:hover {
    border-color: var(--accent);
    color: var(--accent);
    transform: translateY(-1px);
  }

  /* ---------- Typing indicator ---------- */
  .typing {
    display: flex;
    gap: 4px;
    padding: 4px 0;
  }
  .typing span {
    width: 7px; height: 7px;
    background: var(--muted);
    border-radius: 50%;
    animation: bounce 1.2s infinite;
  }
  .typing span:nth-child(2) { animation-delay: .15s; }
  .typing span:nth-child(3) { animation-delay: .3s; }
  @keyframes bounce {
    0%,60%,100% { transform: translateY(0); opacity: .5; }
    30% { transform: translateY(-5px); opacity: 1; }
  }

  /* ---------- Input bar ---------- */
  form {
    display: flex;
    gap: 10px;
    padding: 12px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    align-items: flex-end;
  }
  textarea {
    flex: 1;
    padding: 12px 14px;
    font-family: inherit;
    font-size: 14px;
    color: var(--text);
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 10px;
    outline: none;
    resize: none;
    max-height: 140px;
    min-height: 44px;
    line-height: 1.5;
    transition: border-color .2s, box-shadow .2s;
  }
  textarea:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(255,107,53,.15);
  }
  textarea::placeholder { color: var(--muted); }

  button.send {
    padding: 0;
    width: 44px; height: 44px;
    display: grid; place-items: center;
    background: linear-gradient(135deg, #ff6b35, #ff8c42);
    border: none;
    border-radius: 10px;
    cursor: pointer;
    color: white;
    transition: transform .15s, box-shadow .2s, opacity .2s;
    box-shadow: 0 4px 14px rgba(255,107,53,.3);
    flex-shrink: 0;
  }
  button.send:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 6px 20px rgba(255,107,53,.4);
  }
  button.send:disabled {
    opacity: .5; cursor: not-allowed;
  }
  button.send svg { width: 18px; height: 18px; }

  .hint {
    text-align: center;
    font-size: 11px;
    color: var(--muted);
    padding-bottom: 4px;
  }
  .hint kbd {
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 1px 5px;
    font-family: inherit;
    font-size: 10.5px;
  }

  @media (max-width: 640px) {
    .shell { padding: 10px; }
    .row { max-width: 95%; }
    .titles p { display: none; }
    .status span { display: none; }
  }
</style>
</head>
<body>
  <div class="shell">

    <header>
      <div class="logo">🍽️</div>
      <div class="titles">
        <h1>Open Food Map Assistant</h1>
        <p>Real restaurant data for London, Amsterdam, Dublin, New York &amp; Miami</p>
      </div>
      <div class="status">
        <div class="dot"></div>
        <span>Online</span>
      </div>
    </header>

    <div id="log"></div>

    <div class="suggestions" id="suggestions">
      <div class="chip" data-q="What are the best restaurants in Amsterdam?">Best in Amsterdam</div>
      <div class="chip" data-q="Show me hidden gems in London">Hidden gems in London</div>
      <div class="chip" data-q="What are the top Italian restaurants in New York?">Italian in New York</div>
      <div class="chip" data-q="Give me stats for Dublin">Dublin overview</div>
      <div class="chip" data-q="Best Korean places in Amsterdam">Korean food</div>
    </div>

    <form id="f">
      <textarea id="q" rows="1"
        placeholder="Ask about restaurants... (Enter to send, Shift+Enter for new line)"
        autocomplete="off" autofocus></textarea>
      <button class="send" type="submit" id="sendBtn" aria-label="Send">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
             stroke-linecap="round" stroke-linejoin="round">
          <line x1="22" y1="2" x2="11" y2="13"></line>
          <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
        </svg>
      </button>
    </form>
    <div class="hint">Powered by Gemini · <kbd>Enter</kbd> to send</div>
  </div>

<script>
  const log = document.getElementById('log');
  const form = document.getElementById('f');
  const q = document.getElementById('q');
  const sendBtn = document.getElementById('sendBtn');
  const suggestions = document.getElementById('suggestions');
  let history = [];
  let busy = false;

  // ---- Helpers ----
  function el(tag, cls, html) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html !== undefined) e.innerHTML = html;
    return e;
  }
  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, c => ({
      '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
    }[c]));
  }
  function scrollDown() {
    requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  }

  // ---- Message rendering ----
  function addMessage(role, text) {
    const row = el('div', 'row ' + role);
    const avatar = el('div', 'avatar', role === 'user' ? '👤' : '🤖');
    const bubble = el('div', 'bubble');

    // light formatting: bold **x**, italic *x*
    let html = escapeHtml(text);
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/(?<!\*)\*([^*\n]+?)\*(?!\*)/g, '<em>$1</em>');
    bubble.innerHTML = html;

    row.appendChild(avatar);
    row.appendChild(bubble);
    log.appendChild(row);
    scrollDown();
    return bubble;
  }

  function addTyping() {
    const row = el('div', 'row bot');
    row.id = 'typing-row';
    const avatar = el('div', 'avatar', '🤖');
    const bubble = el('div', 'bubble');
    bubble.innerHTML = '<div class="typing"><span></span><span></span><span></span></div>';
    row.appendChild(avatar);
    row.appendChild(bubble);
    log.appendChild(row);
    scrollDown();
  }
  function removeTyping() {
    const t = document.getElementById('typing-row');
    if (t) t.remove();
  }

  // ---- Send handler ----
  async function send(text) {
    if (busy || !text.trim()) return;
    busy = true;
    sendBtn.disabled = true;

    if (suggestions) suggestions.style.display = 'none';

    addMessage('user', text);
    addTyping();

    try {
      const r = await fetch('/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, history })
      });
      const j = await r.json();
      removeTyping();
      addMessage('bot', j.reply);
      history.push({ role: 'user', text });
      history.push({ role: 'model', text: j.reply });
    } catch (e) {
      removeTyping();
      addMessage('bot', 'Error: ' + e.message);
    } finally {
      busy = false;
      sendBtn.disabled = false;
      q.focus();
    }
  }

  // ---- Events ----
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = q.value.trim();
    if (!text) return;
    q.value = '';
    autoResize();
    send(text);
  });

  q.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  function autoResize() {
    q.style.height = 'auto';
    q.style.height = Math.min(q.scrollHeight, 140) + 'px';
  }
  q.addEventListener('input', autoResize);

  // suggestion chips
  document.querySelectorAll('.chip').forEach(chip => {
    chip.addEventListener('click', () => {
      send(chip.dataset.q);
    });
  });

  // welcome message
  addMessage('bot',
    "Hi! I'm your restaurant guide. Ask me about top-rated spots, hidden gems, " +
    "cuisines, or neighbourhoods in London, Amsterdam, Dublin, New York, or Miami.\n\n" +
    "Try one of the suggestions below to get started."
  );

  q.focus();
</script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(PAGE)

@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json()
    try:
        reply = chat(data["message"], data.get("history", []))
    except Exception as e:
        reply = f"Error: {e}"
    return jsonify({"reply": reply})

if __name__ == "__main__":
    app.run(debug=True, port=5000)