/* Treeside Deal Finder — tiny app helpers (no framework, no localStorage) */
(function () {
  // Theme toggle via cookie (localStorage may be sandboxed)
  function setCookie(name, val, days) {
    var d = new Date(); d.setTime(d.getTime() + days * 864e5);
    document.cookie = name + '=' + val + ';expires=' + d.toUTCString() + ';path=/;SameSite=Lax';
  }
  window.toggleTheme = function () {
    var cur = document.documentElement.getAttribute('data-theme');
    if (!cur) {
      cur = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    var next = cur === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    setCookie('theme', next, 365);
  };

  // Rail collapse
  window.toggleRail = function () {
    var app = document.querySelector('.app');
    if (!app) return;
    app.classList.toggle('rail-collapsed');
    setCookie('rail', app.classList.contains('rail-collapsed') ? '1' : '0', 365);
  };

  // Toasts (HTMX can trigger via response header HX-Trigger: {"toast":"msg"})
  window.showToast = function (msg) {
    var host = document.getElementById('toast-host');
    if (!host) { host = document.createElement('div'); host.id = 'toast-host'; host.className = 'toast-host'; document.body.appendChild(host); }
    var t = document.createElement('div'); t.className = 'toast'; t.textContent = msg; host.appendChild(t);
    setTimeout(function () { t.style.opacity = '0'; t.style.transition = 'opacity .3s'; setTimeout(function () { t.remove(); }, 300); }, 2400);
  };
  document.body.addEventListener('toast', function (e) {
    if (e.detail && e.detail.value) window.showToast(e.detail.value);
    else if (typeof e.detail === 'string') window.showToast(e.detail);
  });

  // Command palette open via ⌘K / Ctrl-K
  document.addEventListener('keydown', function (e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      window.dispatchEvent(new CustomEvent('open-cmdk'));
    }
  });

  // Drawer: close on backdrop click or Escape
  window.closeDrawer = function () {
    var d = document.getElementById('drawer-host');
    if (d) d.innerHTML = '';
  };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') window.closeDrawer(); });

  // Register service worker for PWA
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/static/sw.js').catch(function () {});
    });
  }
})();
