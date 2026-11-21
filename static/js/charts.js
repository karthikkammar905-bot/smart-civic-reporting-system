/* Analytics charts (Chart.js). Data is embedded by the server as JSON in #analytics-data. */
(function () {
  var holder = document.getElementById('analytics-data');
  if (!holder) return;
  var data = JSON.parse(holder.textContent);
  var charts = [];

  var STATUS_COLORS = { 'Pending': '#d9a400', 'Verified': '#7b4fd1', 'In Progress': '#0b6bcb', 'Resolved': '#1b9b4a', 'Rejected': '#9aa5af' };
  var PRIORITY_COLORS = { 'High': '#e5322d', 'Medium': '#e07b00', 'Low': '#8a9aa6' };
  var PALETTE = ['#0b6bcb', '#1b9b4a', '#d9a400', '#7b4fd1', '#e5322d', '#e07b00', '#6b7785'];

  function fallback(id, msg) {
    var c = document.getElementById(id);
    if (c && c.parentNode) c.parentNode.innerHTML = '<div class="fallback">' + msg + '</div>';
  }
  function labels(rows) { return rows.map(function (r) { return r.label; }); }
  function counts(rows) { return rows.map(function (r) { return r.n; }); }

  function build() {
    charts.forEach(function (c) { c.destroy(); });
    charts = [];
    var css = getComputedStyle(document.documentElement);
    var ink = css.getPropertyValue('--muted').trim() || '#566876';
    var grid = css.getPropertyValue('--line').trim() || '#D3DCE2';
    Chart.defaults.color = ink;
    Chart.defaults.borderColor = grid;
    Chart.defaults.font.family = css.getPropertyValue('--font-body').trim();
    Chart.defaults.animation = { duration: 1100, easing: 'easeOutQuart' };

    function make(id, config) {
      var el = document.getElementById(id);
      if (el) charts.push(new Chart(el, config));
    }
    var legendBottom = { legend: { position: 'bottom', labels: { boxWidth: 12 } } };
    var noLegend = { legend: { display: false } };
    var ticks = { ticks: { precision: 0 }, beginAtZero: true };

    make('ch-status', { type: 'doughnut', data: { labels: labels(data.status), datasets: [{
      data: counts(data.status), backgroundColor: data.status.map(function (r) { return STATUS_COLORS[r.label] || '#999'; }),
      borderWidth: 2, borderColor: css.getPropertyValue('--surface').trim() }] },
      options: { maintainAspectRatio: false, cutout: '62%', plugins: legendBottom } });

    make('ch-priority', { type: 'doughnut', data: { labels: labels(data.priority), datasets: [{
      data: counts(data.priority), backgroundColor: data.priority.map(function (r) { return PRIORITY_COLORS[r.label] || '#999'; }),
      borderWidth: 2, borderColor: css.getPropertyValue('--surface').trim() }] },
      options: { maintainAspectRatio: false, cutout: '62%', plugins: legendBottom } });

    make('ch-category', { type: 'bar', data: { labels: labels(data.category), datasets: [{
      data: counts(data.category), backgroundColor: PALETTE, borderRadius: 6 }] },
      options: { maintainAspectRatio: false, plugins: noLegend, scales: { y: ticks } } });

    make('ch-department', { type: 'bar', data: { labels: labels(data.department), datasets: [{
      data: counts(data.department), backgroundColor: '#0E4A78', borderRadius: 6 }] },
      options: { indexAxis: 'y', maintainAspectRatio: false, plugins: noLegend, scales: { x: ticks } } });

    make('ch-trend', { type: 'line', data: { labels: data.trend.days, datasets: [
      { label: 'Reported', data: data.trend.created, borderColor: '#0b6bcb', backgroundColor: 'rgba(11,107,203,.15)', fill: true, tension: .35, pointRadius: 3 },
      { label: 'Resolved', data: data.trend.resolved, borderColor: '#1b9b4a', backgroundColor: 'rgba(27,155,74,.12)', fill: true, tension: .35, pointRadius: 3 }] },
      options: { maintainAspectRatio: false, plugins: legendBottom, scales: { y: ticks }, interaction: { mode: 'index', intersect: false } } });

    make('ch-district', { type: 'bar', data: { labels: labels(data.district), datasets: [{
      data: counts(data.district), backgroundColor: '#7b4fd1', borderRadius: 6 }] },
      options: { maintainAspectRatio: false, plugins: noLegend, scales: { y: ticks } } });

    make('ch-resolution', { type: 'bar', data: { labels: labels(data.resolution), datasets: [{
      label: 'Average hours to resolve', data: data.resolution.map(function (r) { return r.hours; }),
      backgroundColor: '#1b9b4a', borderRadius: 6 }] },
      options: { maintainAspectRatio: false, plugins: noLegend, scales: { y: { beginAtZero: true, title: { display: true, text: 'hours' } } } } });
  }

  if (!window.Chart) {
    ['ch-status', 'ch-priority', 'ch-category', 'ch-department', 'ch-trend', 'ch-district', 'ch-resolution'].forEach(function (id) {
      fallback(id, 'Chart library could not be loaded. Check your internet connection and refresh.');
    });
    return;
  }
  build();
  document.addEventListener('civic-theme', build);
})();
