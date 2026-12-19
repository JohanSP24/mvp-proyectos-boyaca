// Buscador en el navegador sobre datos/indice.json (sin servidor).
(function () {
  var q = document.getElementById("q"), out = document.getElementById("resultados"), idx = null, cargando = false;
  function norm(s) { return (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
  function cargar(cb) {
    if (idx) return cb();
    if (cargando) return; cargando = true;
    out.textContent = "Cargando índice…";
    fetch("datos/indice.json").then(function (r) { return r.json(); }).then(function (d) {
      var nom = {};
      d.m.forEach(function (m) { m.n = norm(m[1]); nom[m[0]] = m.n; });
      d.p.forEach(function (p) { p.n = norm(p[1]) + " " + (nom[p[2]] || ""); });  // el municipio también cuenta
      idx = d; cb();
    }).catch(function () { out.textContent = "No se pudo cargar el índice."; });
  }
  function esc(s) { var e = document.createElement("span"); e.textContent = s; return e.innerHTML; }
  function buscar() {
    var t = norm(q.value.trim());
    if (t.length < 3) { out.innerHTML = ""; return; }
    cargar(function () {
      var partes = t.split(/\s+/), mun = {}, html = [];
      idx.m.forEach(function (m) { mun[m[0]] = m[1]; });
      var ms = idx.m.filter(function (m) { return partes.every(function (x) { return m.n.indexOf(x) >= 0; }); }).slice(0, 10);
      var ps = idx.p.filter(function (p) {
        return p[0].indexOf(t) === 0 || partes.every(function (x) { return p.n.indexOf(x) >= 0; });
      });
      ms.forEach(function (m) { html.push('<li><a href="municipio/' + m[0] + '.html"><strong>' + esc(m[1]) + '</strong></a> <span class="nota">municipio</span></li>'); });
      ps.slice(0, 40).forEach(function (p) {
        html.push('<li><a href="proyecto.html?b=' + p[0] + '">' + esc(p[1]) + '</a><br><span class="nota">BPIN ' + p[0] + ' · ' + esc(mun[p[2]] || "") + '</span></li>');
      });
      var total = ms.length + ps.length;
      out.innerHTML = total ? '<p class="nota">' + total.toLocaleString("es-CO") + ' resultados' + (ps.length > 40 ? ' (se muestran los primeros 40 proyectos)' : '') + '</p><ul>' + html.join("") + "</ul>"
                            : '<p>Sin resultados para «' + esc(q.value) + '».</p>';
    });
  }
  var timer; q.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(buscar, 200); });
})();
