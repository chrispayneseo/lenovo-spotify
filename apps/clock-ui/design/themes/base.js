// Shared by every option: gradient strokes for the ring faces (SVG strokes need a <linearGradient>; its stops follow the theme variables).
(function () {
  var ns = 'http://www.w3.org/2000/svg';
  function add(svg, id) {
    if (!svg || svg.querySelector('#' + id)) return;
    var d = document.createElementNS(ns, 'defs');
    d.innerHTML = '<linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:var(--accent)"/><stop offset="1" style="stop-color:var(--accent2)"/></linearGradient>';
    svg.insertBefore(d, svg.firstChild);
  }
  add(document.getElementById('rgsvg'), 'gRing');
  add(document.querySelector('#fring svg'), 'gFocus');
  var a = document.getElementById('rgarc'), b = document.getElementById('farc');
  if (a) a.style.stroke = 'url(#gRing)';
  if (b) b.style.stroke = 'url(#gFocus)';
})();
