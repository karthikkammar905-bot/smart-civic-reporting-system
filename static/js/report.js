/* Complaint form: live AI assistant, GPS, map picker, voice input, photo preview and the
   duplicate-confirmation dialog. */
(function () {
  var form = document.getElementById('report-form');
  if (!form) return;

  var T = window.I18N || { names: {} };
  var csrf = document.querySelector('meta[name="csrf-token"]').content;
  var $ = function (id) { return document.getElementById(id); };
  var el = { title: $('title'), desc: $('description'), loc: $('location'), lat: $('latitude'), lng: $('longitude') };
  var panel = $('ai-panel'), body = $('ai-body');
  var latest = null, timer = null, seq = 0, confirmed = false;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function nm(x) { return (T.names && T.names[x]) || x; }
  function pct(p) { return Math.round(p * 100); }

  /* ------------------------------------------------------------ AI panel */
  function render(d) {
    if (d.empty) { body.innerHTML = '<p class="muted small">' + esc(T.hint) + '</p>'; return; }
    var cat = d.category, pri = d.priority, html = '';
    html += '<div><div class="small muted">' + esc(T.detectedCategory) + '</div>' +
      '<div class="row"><b style="font-size:1.1rem">' + esc(nm(cat.category)) + '</b>' +
      (cat.uncertain ? ' <span class="pill low">' + esc(T.notSure) + '</span>' : '') + '</div></div>';
    html += '<div class="stack" style="gap:6px">' + cat.top.map(function (t) {
      return '<div class="conf"><div><div class="small">' + esc(nm(t.category)) + '</div><div class="bar"><i class="in" style="--w:' +
        pct(t.p) + '%;width:' + pct(t.p) + '%"></i></div></div><b>' + pct(t.p) + '%</b></div>';
    }).join('') + '</div>';
    if (cat.keywords && cat.keywords.length) {
      html += '<div class="small muted">' + esc(T.keywords) + ': ' + cat.keywords.map(esc).join(', ') + '</div>';
    }
    html += '<div class="row"><span class="small muted">' + esc(T.detectedPriority) + '</span><span class="pill ' +
      pri.priority.toLowerCase() + '">' + esc(nm(pri.priority)) + '</span></div>';
    if (pri.matched && pri.matched.length) {
      html += '<div class="small muted">' + esc(T.because) + ': ' + pri.matched.map(esc).join(', ') + '</div>';
    }
    html += '<div class="small"><span class="muted">' + esc(T.sentTo) + ':</span> <b>' + esc(nm(cat.department)) + '</b></div>';
    if (d.language === 'kn') html += '<span class="pill ai">ಕನ್ನಡ</span>';

    var longEnough = el.desc.value.trim().length >= 25;
    if (longEnough && d.suspicion && d.suspicion.flags.length) {
      html += '<div class="flag-list">' + d.suspicion.flags.map(function (f) {
        return '<span class="pill flag">' + esc(f.label) + '</span>';
      }).join('') + '</div>';
    }
    if (d.duplicates && d.duplicates.length) {
      html += '<div class="small" style="font-weight:600">' + esc(T.similar) + '</div>';
      d.duplicates.forEach(function (x) {
        html += '<div class="dup ' + esc(x.level) + '"><div><b>CMP-' + x.id + '</b> &middot; ' + esc(x.title) +
          '<br><span class="small">' + esc(x.location) + ' &middot; ' + pct(x.score) + '% ' + esc(T.match) +
          (x.distance_m != null ? ' &middot; ' + x.distance_m + ' m' : '') + '</span></div>' +
          '<form method="post" action="/complaint/' + x.id + '/support"><input type="hidden" name="csrf_token" value="' + csrf +
          '"><button class="btn sm" type="submit">' + esc(T.support) + '</button></form></div>';
      });
    }
    body.innerHTML = html;
  }

  function analyze() {
    var title = el.title.value.trim(), desc = el.desc.value.trim();
    if (!title && !desc) { latest = null; render({ empty: true }); return; }
    panel.classList.add('loading');
    var mine = ++seq;
    fetch('/api/ai/analyze', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
      body: JSON.stringify({ title: title, description: desc, location: el.loc.value,
                             latitude: el.lat.value, longitude: el.lng.value })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (mine !== seq) return;
      latest = d; render(d);
    }).catch(function () {
      body.innerHTML = '<p class="muted small">' + esc(T.offline) + '</p>';
    }).then(function () { if (mine === seq) panel.classList.remove('loading'); });
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(analyze, 450); }
  ['title', 'desc', 'loc'].forEach(function (k) { el[k].addEventListener('input', schedule); });
  render({ empty: true });

  /* ------------------------------------------------------- location (GPS) */
  var geoMsg = $('geo-msg'), map = null, marker = null;
  function setPoint(lat, lng, pan) {
    el.lat.value = lat.toFixed(6);
    el.lng.value = lng.toFixed(6);
    if (!el.loc.value.trim()) el.loc.value = 'GPS: ' + lat.toFixed(4) + ', ' + lng.toFixed(4);
    if (map) {
      if (!marker) marker = L.marker([lat, lng]).addTo(map); else marker.setLatLng([lat, lng]);
      if (pan) map.setView([lat, lng], 16);
    }
    schedule();
  }
  $('gps-btn').addEventListener('click', function () {
    if (!navigator.geolocation) { geoMsg.textContent = ' ' + T.noGps; return; }
    geoMsg.textContent = ' ' + T.locating;
    navigator.geolocation.getCurrentPosition(function (p) {
      setPoint(p.coords.latitude, p.coords.longitude, true);
      geoMsg.textContent = ' ✓ ' + T.located;
    }, function () { geoMsg.textContent = ' ' + T.gpsFailed; }, { enableHighAccuracy: true, timeout: 12000 });
  });
  var mapEl = $('mini-map');
  if (window.L) {
    map = L.map(mapEl).setView([15.3173, 75.7139], 7);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
    map.on('click', function (e) { setPoint(e.latlng.lat, e.latlng.lng, false); geoMsg.textContent = ' ✓ ' + T.located; });
  } else {
    mapEl.style.display = 'none';
  }

  /* ------------------------------------------------------- voice dictation */
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var mic = $('mic-btn'), micLang = $('mic-lang'), micMsg = $('mic-msg'), rec = null, listening = false, base = '';
  if (!SR) {
    mic.addEventListener('click', function () { micMsg.textContent = T.noVoice; });
  } else {
    mic.addEventListener('click', function () {
      if (listening) { rec.stop(); return; }
      rec = new SR();
      rec.lang = micLang.value;
      rec.interimResults = true;
      rec.continuous = true;
      base = el.desc.value.trim();
      rec.onresult = function (ev) {
        var fin = '', interim = '';
        for (var i = 0; i < ev.results.length; i++) {
          if (ev.results[i].isFinal) fin += ev.results[i][0].transcript; else interim += ev.results[i][0].transcript;
        }
        el.desc.value = (base ? base + ' ' : '') + fin + interim;
        schedule();
      };
      rec.onend = function () { listening = false; mic.classList.remove('on'); mic.textContent = '🎙 ' + T.speak; micMsg.textContent = ''; };
      rec.onerror = function () { micMsg.textContent = T.voiceError; };
      rec.start();
      listening = true;
      mic.classList.add('on');
      mic.textContent = '■ ' + T.stop;
      micMsg.textContent = T.listening;
    });
  }

  /* --------------------------------------------------------- photo preview */
  var fileInput = $('image'), preview = $('preview');
  fileInput.addEventListener('change', function () {
    var f = fileInput.files && fileInput.files[0];
    if (f && f.type.indexOf('image/') === 0) {
      preview.src = URL.createObjectURL(f);
      preview.hidden = false;
    } else { preview.hidden = true; }
  });

  /* ---------------------------------------------- duplicate confirmation */
  var modal = $('dup-modal');
  form.addEventListener('submit', function (e) {
    var likely = latest && latest.duplicates && latest.duplicates.filter(function (d) { return d.level === 'likely'; })[0];
    if (likely && !confirmed) {
      e.preventDefault();
      $('dup-text').innerHTML = '<b>CMP-' + likely.id + '</b> &middot; ' + esc(likely.title) + '<br><span class="small muted">' +
        esc(likely.location) + ' &middot; ' + pct(likely.score) + '% ' + esc(T.match) + '</span>';
      $('dup-support-form').action = '/complaint/' + likely.id + '/support';
      modal.hidden = false;
      $('dup-support-btn').focus();
    }
  });
  $('dup-anyway').addEventListener('click', function () { confirmed = true; modal.hidden = true; form.requestSubmit(); });
  $('dup-cancel').addEventListener('click', function () { modal.hidden = true; });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') modal.hidden = true; });
})();
