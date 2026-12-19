// Filtro de la tabla de proyectos en la ficha del municipio.
(function () {
  var f = document.getElementById("filtro"), e = document.getElementById("estado"), s = document.getElementById("solo-senal");
  var filas = Array.prototype.slice.call(document.querySelectorAll("#tabla-proy tbody tr")), conteo = document.getElementById("conteo");
  function norm(x) { return (x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
  filas.forEach(function (tr) { tr._t = norm(tr.cells[0].textContent); });
  function aplicar() {
    var t = norm(f.value.trim()), est = e.value, sol = s.checked, n = 0;
    filas.forEach(function (tr) {
      var ok = (!t || tr._t.indexOf(t) >= 0) && (!est || tr.dataset.estado === est) && (!sol || tr.dataset.senal === "1");
      tr.hidden = !ok; if (ok) n++;
    });
    conteo.textContent = n.toLocaleString("es-CO") + " proyectos";
  }
  [f, e, s].forEach(function (el) { el.addEventListener("input", aplicar); el.addEventListener("change", aplicar); });
})();
