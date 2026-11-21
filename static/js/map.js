/* Public issue map: Leaflet + OpenStreetMap. Markers are coloured by status; hotspots
   (areas with several open complaints) can be switched on as red circles. */
(function () {
  var el = document.getElementById('map');
  if (!el) return;
  if (!window.L) {
    el.innerHTML = '<div class="fallback">The map library could not be loaded. Check your internet connection and refresh.</div>';
    return;
  }
  var COLORS = { 'Pending': '#d9a400', 'Verified': '#7b4fd1', 'In Progress': '#0b6bcb', 'Resolved': '#1b9b4a' };
  var T = window.I18N || { names: {} };
  function nm(x) { return (T.names && T.names[x]) || x; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  var map = L.map(el).setView([15.3173, 75.7139], 7); /* Karnataka */
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
  var markers = L.layerGroup().addTo(map), hot = L.layerGroup().addTo(map);
  var data = { complaints: [], hotspots: [] }, first = true;

  function draw() {
    markers.clearLayers();
    hot.clearLayers();
    var statuses = [].slice.call(document.querySelectorAll('[data-status]:checked')).map(function (c) { return c.getAttribute('data-status'); });
    var cat = document.getElementById('map-cat').value;
    var pts = [];
    data.complaints.forEach(function (c) {
      if (statuses.indexOf(c.status) < 0 || (cat && c.category !== cat)) return;
      var icon = L.divIcon({ className: '', iconSize: [18, 18], iconAnchor: [9, 9],
        html: '<div class="pin-marker" style="background:' + (COLORS[c.status] || '#555') + '"></div>' });
      var m = L.marker([c.latitude, c.longitude], { icon: icon }).addTo(markers);
      m.bindPopup('<b>CMP-' + c.id + '</b><br>' + esc(c.title) + '<br><span class="small">' + esc(nm(c.category)) +
        ' &middot; ' + esc(nm(c.status)) + ' &middot; ' + esc(nm(c.priority)) + '<br>' + esc(c.location) +
        '</span><br><a href="/track?id=' + c.id + '">' + esc(T.open) + '</a>');
      pts.push([c.latitude, c.longitude]);
    });
    if (document.getElementById('map-hot').checked) {
      data.hotspots.forEach(function (h) {
        L.circle([h.lat, h.lng], { radius: 250 + h.count * 70, color: '#e5322d', weight: 2, fillColor: '#e5322d', fillOpacity: 0.22 })
          .addTo(hot).bindPopup('<b>' + esc(T.hotspot) + '</b><br>' + h.count + ' ' + esc(T.openComplaints) + '<br>' +
            esc(nm(h.top_category)) + ' &middot; ' + esc(h.place));
      });
    }
    if (first && pts.length) { map.fitBounds(pts, { padding: [40, 40], maxZoom: 14 }); first = false; }
    document.getElementById('map-count').textContent = pts.length;
  }

  fetch('/api/map-data').then(function (r) { return r.json(); }).then(function (d) { data = d; draw(); });
  [].slice.call(document.querySelectorAll('[data-status], #map-cat, #map-hot')).forEach(function (c) { c.addEventListener('change', draw); });
})();
