/* Site-wide behaviour: theme toggle, mobile menu, scroll reveal, count-up numbers,
   animated bars, toasts, button ripple, confetti and the notification badge. */
(function () {
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var root = document.documentElement;

  /* ---- theme (light / dark) ---- */
  var themeBtn = document.getElementById('theme-toggle');
  function isDark() {
    var t = root.getAttribute('data-theme');
    if (t) return t === 'dark';
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  }
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = isDark() ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('civic-theme', next); } catch (e) { /* storage may be blocked */ }
      document.dispatchEvent(new Event('civic-theme'));
    });
  }

  /* ---- mobile menu ---- */
  var menuBtn = document.getElementById('menu-toggle');
  if (menuBtn) {
    menuBtn.addEventListener('click', function () {
      var open = document.getElementById('topbar').classList.toggle('open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  /* ---- scroll reveal ---- */
  var reveals = [].slice.call(document.querySelectorAll('.reveal'));
  function show(el) { el.classList.add('in'); }
  if ('IntersectionObserver' in window && !reduce) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { show(e.target); io.unobserve(e.target); } });
    }, { threshold: 0.12 });
    reveals.forEach(function (el, i) { if (!el.style.getPropertyValue('--d')) el.style.setProperty('--d', i % 5); io.observe(el); });
    setTimeout(function () { reveals.forEach(show); }, 2500); /* safety net */
  } else {
    reveals.forEach(show);
  }

  /* ---- animated bars and stepper ---- */
  function arm(selector) {
    var els = [].slice.call(document.querySelectorAll(selector));
    if (!('IntersectionObserver' in window) || reduce) { els.forEach(function (e) { e.classList.add('in'); }); return; }
    var o = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); o.unobserve(e.target); } });
    }, { threshold: 0.2 });
    els.forEach(function (e) { o.observe(e); });
    setTimeout(function () { els.forEach(function (e) { e.classList.add('in'); }); }, 2500);
  }
  arm('.bar i');
  arm('.stepper');

  /* ---- count-up numbers ---- */
  function countUp(el) {
    var target = parseFloat(el.getAttribute('data-count'));
    if (isNaN(target)) return;
    var decimals = parseInt(el.getAttribute('data-decimals') || '0', 10);
    if (reduce) { el.textContent = target.toFixed(decimals); return; }
    var start = null, dur = 1100;
    function step(ts) {
      if (start === null) start = ts;
      var p = Math.min(1, (ts - start) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (target * eased).toFixed(decimals);
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  var counters = [].slice.call(document.querySelectorAll('[data-count]'));
  if ('IntersectionObserver' in window) {
    var co = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { countUp(e.target); co.unobserve(e.target); } });
    }, { threshold: 0.3 });
    counters.forEach(function (c) { co.observe(c); });
  } else {
    counters.forEach(countUp);
  }

  /* ---- toasts ---- */
  function dismiss(el) {
    el.classList.add('leaving');
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 320);
  }
  [].slice.call(document.querySelectorAll('.flash')).forEach(function (el) {
    var btn = el.querySelector('button');
    if (btn) btn.addEventListener('click', function () { dismiss(el); });
    setTimeout(function () { dismiss(el); }, el.classList.contains('danger') ? 11000 : 7000);
  });

  /* ---- button ripple ---- */
  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.btn') : null;
    if (!btn || reduce) return;
    var r = btn.getBoundingClientRect(), size = Math.max(r.width, r.height);
    var s = document.createElement('span');
    s.className = 'ripple';
    s.style.cssText = 'width:' + size + 'px;height:' + size + 'px;left:' + (e.clientX - r.left - size / 2) +
      'px;top:' + (e.clientY - r.top - size / 2) + 'px';
    btn.appendChild(s);
    setTimeout(function () { if (s.parentNode) s.parentNode.removeChild(s); }, 650);
  });

  /* ---- confetti (after a complaint is submitted) ---- */
  if (document.body.hasAttribute('data-confetti') && !reduce) {
    var box = document.createElement('div');
    box.id = 'confetti';
    document.body.appendChild(box);
    var colors = ['#F5C400', '#0E4A78', '#1B9B4A', '#E5322D', '#7B4FD1', '#5BAEE8'];
    for (var i = 0; i < 70; i++) {
      var p = document.createElement('i');
      p.style.cssText = 'position:absolute;top:-20px;width:8px;height:14px;border-radius:2px;left:' +
        Math.random() * 100 + '%;background:' + colors[i % colors.length] + ';animation:drop ' +
        (2 + Math.random() * 2.2) + 's ease-in ' + Math.random() * 0.8 + 's forwards';
      box.appendChild(p);
    }
    setTimeout(function () { if (box.parentNode) box.parentNode.removeChild(box); }, 5500);
  }

  /* ---- notification badge refresh ---- */
  var bell = document.getElementById('bell');
  if (bell && window.fetch) {
    setInterval(function () {
      fetch('/api/notifications/count', { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d) return;
          var dot = bell.querySelector('.badge-dot');
          if (d.unread > 0) {
            if (!dot) { dot = document.createElement('span'); dot.className = 'badge-dot'; bell.appendChild(dot); }
            dot.textContent = d.unread;
          } else if (dot) { dot.parentNode.removeChild(dot); }
        }).catch(function () { /* offline: ignore */ });
    }, 60000);
  }
})();


if ('serviceWorker' in navigator) {
  window.addEventListener('load', function () { navigator.serviceWorker.register('/sw.js').catch(function () {}); });
}
