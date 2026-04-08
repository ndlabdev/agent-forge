(function() {
  var script = document.currentScript;
  if (!script) return;

  var key = script.getAttribute('data-widget-key');
  if (!key) { console.error('[AgentForge] Missing data-widget-key attribute'); return; }

  var position = script.getAttribute('data-position') || 'right';
  var base = script.src.substring(0, script.src.lastIndexOf('/widget/'));
  var isRight = position !== 'left';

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

  /* ── Create iframe (hidden) ─────────── */
  var frame = document.createElement('iframe');
  frame.src = base + '/widget/embed/' + key;
  frame.className = 'af-w-frame';
  frame.style[isRight ? 'right' : 'left'] = '20px';
  frame.allow = 'clipboard-write';
  frame.setAttribute('loading', 'lazy');
  document.body.appendChild(frame);

  /* ── Toggle button ──────────────────── */
  var btn = document.createElement('button');
  btn.className = 'af-w-toggle';
  btn.style[isRight ? 'right' : 'left'] = '20px';
  btn.style.background = '#6366f1';
  btn.setAttribute('aria-label', 'Open chat');
  btn.innerHTML = '\
<svg class="ic-open" viewBox="0 0 24 24"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>\
<svg class="ic-close" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>';
  document.body.appendChild(btn);

  btn.addEventListener('click', function() {
    var open = frame.classList.toggle('open');
    btn.classList.toggle('active', open);
    btn.setAttribute('aria-label', open ? 'Close chat' : 'Open chat');
  });

  /* ── Match button color to config ──── */
  fetch(base + '/widget/' + key + '/config')
    .then(function(r) { return r.json(); })
    .then(function(res) {
      if (res.data && res.data.config && res.data.config.primary_color) {
        btn.style.background = res.data.config.primary_color;
      }
    }).catch(function() {});
})();
