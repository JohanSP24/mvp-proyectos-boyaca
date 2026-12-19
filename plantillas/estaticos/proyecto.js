// Ficha de proyecto: lee datos/p/<BPIN módulo 997>.json y muestra el proyecto y sus contratos.
(function () {
  var bpin = new URLSearchParams(location.search).get("b"), caja = document.getElementById("ficha");
  var API = "https://www.datos.gov.co/resource/";
  var SECOP = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?isFromPublicArea=True&isModal=False&noticeUID=";
  function esc(s) { var e = document.createElement("span"); e.textContent = s == null ? "" : String(s); return e.innerHTML.replace(/'/g, "&#39;").replace(/"/g, "&quot;"); }
  function pesos(v) { return v == null ? "sin dato" : "$" + Math.round(v).toLocaleString("es-CO"); }
  function fecha(f) { return f ? f.slice(0, 10) : "sin dato"; }
  function enlaceSecop(u) {
    if (!u) return "";
    var url = /^CO1\.NTC\.\d+$/.test(u) ? SECOP + u : (/^https:\/\/[a-z.]*secop\.gov\.co\//.test(u) ? u : "");
    return url ? " · <a href='" + esc(url) + "'>ver en SECOP</a>" : "";
  }
  if (!bpin || !/^\d{9,15}$/.test(bpin)) { caja.innerHTML = "<p>Falta un BPIN válido en la dirección.</p>"; return; }
  fetch("datos/p/" + ("00" + (Number(bpin) % 997)).slice(-3) + ".json").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
    var p = d[bpin];
    if (!p) { caja.innerHTML = "<p>No se encontró el BPIN " + esc(bpin) + ".</p>"; return; }
    var em = document.getElementById("enlace-mun"); em.href = "municipio/" + p.m + ".html"; em.textContent = p.mn;
    document.title = p.n.slice(0, 80) + " · Proyecto";
    var fuenteP = API + "cf9k-55fw.json?bpin=" + p.b, fuenteB = API + "d9na-abhe.json?codigo_bpin=" + p.b;
    var nota = p.va ? " (sin valor válido, fuera de totales)" : (p.fv === "valor vigente" ? " (valor vigente; el DNP reporta valor total 0)" : "");
    var h = [];
    h.push("<h1>" + esc(p.n) + "</h1><p class='corte'>Datos con corte al " + esc(window.CORTE) + "</p>");
    h.push("<dl class='datos'><dt>BPIN</dt><dd><a href='" + fuenteP + "'>" + esc(p.b) + "</a></dd>" +
      "<dt>Entidad responsable</dt><dd><a href='municipio/" + esc(p.m) + ".html'>" + esc(p.mn) + "</a></dd>" +
      "<dt>Sector</dt><dd>" + esc(p.s || "sin dato") + "</dd>" +
      "<dt>Estado en el DNP</dt><dd>" + esc(p.e) + (p.se ? " · " + esc(p.se) : "") + "</dd>" +
      "<dt>Horizonte</dt><dd>" + esc(p.h || "sin dato") + "</dd>" +
      "<dt>Valor del proyecto</dt><dd><a href='" + fuenteP + "'>" + pesos(p.v) + "</a>" + nota + "</dd>" +
      "<dt>Pagado según el DNP</dt><dd><a href='" + fuenteP + "'>" + pesos(p.vp) + "</a></dd>" +
      "<dt>Contratos ligados en SECOP II</dt><dd><a href='" + fuenteB + "'>" + p.nc + "</a> · " + pesos(p.vc) + "</dd></dl>");
    if (p.sg.length) h.push("<section class='senales'><h2>Señales para revisar</h2><ul><li>" + p.sg.map(esc).join("</li><li>") +
      "</li></ul><p class='nota'>Una señal no es una acusación: indica un dato que conviene verificar en la fuente. <a href='metodologia.html#senales'>Qué significa cada una</a>.</p></section>");
    h.push("<h2>Contratos ligados</h2>");
    if (!p.c.length) h.push("<p>No hay contratos de SECOP II ligados a este BPIN.</p>");
    else {
      h.push("<div class='tabla-desliza' tabindex='0' role='region' aria-label='Contratos ligados'><table><thead><tr><th scope='col'>Contrato</th><th scope='col'>Contratista</th><th scope='col'>Fechas</th><th scope='col'>Estado</th><th scope='col' class='num'>Valor</th></tr></thead><tbody>");
      p.c.forEach(function (c) {
        var s = [], fuenteC = API + "jbjy-vk9h.json?id_contrato=" + encodeURIComponent(c.id);
        if (c.s1) s.push("fin antes de inicio");
        if (c.s2) s.push("vencido sin cierre");
        if (c.np > 1) s.push("compartido con " + (c.np - 1) + " proyecto(s) más");
        h.push("<tr><td>" + esc(c.ob) + "<br><span class='nota'>" + esc(c.en) + " · <a href='" + fuenteC + "'>" + esc(c.id) + "</a>" + enlaceSecop(c.u) + "</span>" +
          (s.length ? "<br>" + s.map(function (x) { return "<span class='senal'>" + esc(x) + "</span>"; }).join(" ") : "") + "</td>" +
          "<td>" + esc(c.pr) + (c.nit ? "<br><span class='nota'>NIT " + esc(c.nit) + "</span>" : "") + "</td>" +
          "<td class='fechas'>Firma " + fecha(c.ff) + "<br>Inicio " + fecha(c.fi) + "<br>Fin " + fecha(c.ff2) + "</td>" +
          "<td>" + esc(c.es) + "</td><td class='num'><a href='" + fuenteC + "'>" + pesos(c.v) + "</a></td></tr>");
      });
      h.push("</tbody></table></div>");
    }
    caja.innerHTML = h.join("");
  }).catch(function () { caja.innerHTML = "<p>No se pudieron cargar los datos del proyecto.</p>"; });
})();
