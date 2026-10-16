(function() {
  var script = document.currentScript;
  if (!script) return;

  var key = script.getAttribute('data-widget-key');
  if (!key) { console.error('[AgentForge] Missing data-widget-key attribute'); return; }

  var base = script.src.substring(0, script.src.lastIndexOf('/widget/'));
  var baseOrigin = new URL(base).origin;

  /* ── Inject styles ──────────────────── */
  var s = document.createElement('style');
  s.textContent = '\
.af-w-toggle{position:fixed;bottom:20px;z-index:2147483647;width:56px;height:56px;border-radius:50%;border:none;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 20px rgba(0,0,0,0.18);transition:transform .15s,box-shadow .15s;}\
.af-w-toggle:hover{transform:scale(1.08);box-shadow:0 6px 28px rgba(0,0,0,0.22);}\
.af-w-toggle:active{transform:scale(0.93);}\
.af-w-toggle svg{width:26px;height:26px;fill:none;stroke:#fff;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;transition:transform .25s,opacity .2s;position:absolute;}\
.af-w-toggle .ic-open{opacity:1;transform:rotate(0);}\
.af-w-toggle .ic-close{opacity:0;transform:rotate(-90deg);}\
.af-w-toggle.active .ic-open{opacity:0;transform:rotate(90deg);}\
.af-w-toggle.active .ic-close{opacity:1;transform:rotate(0);}\
.af-w-frame{position:fixed;bottom:88px;z-index:2147483646;width:380px;height:calc(100vh - 110px);max-height:600px;border:none;border-radius:16px;box-shadow:0 12px 48px rgba(0,0,0,0.15),0 2px 8px rgba(0,0,0,0.08);overflow:hidden;transition:opacity .2s ease,transform .25s cubic-bezier(.4,.0,.2,1);opacity:0;transform:translateY(12px) scale(0.95);pointer-events:none;}\
.af-w-frame.open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}\
@media(max-width:440px){\
.af-w-frame{left:10px!important;right:10px!important;width:95%!important;bottom:84px;max-height:calc(100vh - 96px);border-radius:14px;}\
.af-w-toggle{bottom:18px;width:50px;height:50px;}\
.af-w-toggle svg{width:23px;height:23px;}\
}\
@media(max-width:360px){\
.af-w-frame{left:6px!important;right:6px!important;bottom:78px;border-radius:12px;}\
.af-w-toggle{bottom:14px;width:46px;height:46px;}\
}\
@media(min-width:441px) and (max-width:768px){\
.af-w-frame{width:360px;}\
}\
  ';
  document.head.appendChild(s);

  /* ── Shown only for an active widget, the way its owner set it up ── */
  fetch(base + '/widget/' + key + '/config')
    .then(function(r) { return r.ok ? r.json() : null; })
    .then(function(res) {
      if (!res || !res.data) return;  // turned off, deleted, or not a widget: nothing on the page
      var c = res.data.config || {};
      var attr = script.getAttribute('data-position');
      var isRight = attr ? attr !== 'left' : c.position !== 'bottom-left';
      mount(isRight, c.primary_color || '#6366f1', res.data.agent_name || 'Chat');
    }).catch(function() {});

  function mount(isRight, color, name) {
    var frame = null;
    var btn = document.createElement('button');
    btn.className = 'af-w-toggle';
    btn.style[isRight ? 'right' : 'left'] = '20px';
    btn.style.background = color;
    btn.setAttribute('aria-label', 'Open chat');
    btn.setAttribute('aria-expanded', 'false');
    btn.innerHTML = '\
<svg class="ic-open" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>\
<svg class="ic-close" viewBox="0 0 24 24" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>';
    document.body.appendChild(btn);

    // The chat page loads on the first open, not on every page view.
    function ensureFrame() {
      if (frame) return frame;
      frame = document.createElement('iframe');
      frame.src = base + '/widget/embed/' + encodeURIComponent(key);
      frame.className = 'af-w-frame';
      frame.title = 'Chat with ' + name;
      frame.style[isRight ? 'right' : 'left'] = '20px';
      frame.allow = 'clipboard-write';
      document.body.appendChild(frame);
      frame.getBoundingClientRect();  // so the opening transition runs
      return frame;
    }

    function setOpen(open) {
      if (open) ensureFrame();
      if (!frame) return;
      frame.classList.toggle('open', open);
      btn.classList.toggle('active', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.setAttribute('aria-label', open ? 'Close chat' : 'Open chat');
      if (open) frame.focus(); else btn.focus();
    }

    btn.addEventListener('click', function() { setOpen(!(frame && frame.classList.contains('open'))); });
    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape' && frame && frame.classList.contains('open')) setOpen(false);
    });
    // Escape inside the chat: the page asks to be closed (only it may).
    window.addEventListener('message', function(e) {
      if (e.origin === baseOrigin && frame && e.source === frame.contentWindow
          && e.data && e.data.type === 'agentforge:close') setOpen(false);
    });
  }
})();
