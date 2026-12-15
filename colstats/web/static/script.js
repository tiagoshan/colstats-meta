/* ColStats: lógica de la interfaz. Sin dependencias salvo Chart.js (en /static/vendor). */
(() => {
  const API = '/api/v1';
  const $ = (id) => document.getElementById(id);
  const estado = { indicadores: [], indicador: null, anio: null, ranking: [], seleccionado: null, perfil: null };
  let radar = null, linea = null;

  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const num = (n, dec = 0) => Number(n).toLocaleString('es-CO', { maximumFractionDigits: dec });
  const fmt = (valor, unidad) => (valor == null ? '—' : unidad === '%' ? `${num(valor, 1)}%` : num(valor));
  const iniciales = (nombre) => nombre.split(/\s+/).filter((p) => p.length > 2).slice(0, 2).map((p) => p[0]).join('').toUpperCase() || nombre[0];

  // Parte un texto en líneas de hasta `max` caracteres (para etiquetas del radar).
  function lineas(texto, max = 14) {
    const out = [];
    texto.split(' ').forEach((p) => {
      if (out.length && (out[out.length - 1] + ' ' + p).length <= max) out[out.length - 1] += ' ' + p;
      else out.push(p);
    });
    return out;
  }

  async function get(ruta) {
    const r = await fetch(API + ruta);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `Error ${r.status}`);
    return r.json();
  }

  const indicadorActual = () => estado.indicadores.find((i) => i.indicador_id === estado.indicador);

  /* ---------- Sidebar ---------- */
  function pintarLista() {
    const q = $('sidebarSearch').value.trim().toLowerCase();
    const unidad = indicadorActual()?.unidad;
    const filtrados = estado.ranking.filter((m) => m.nombre.toLowerCase().includes(q));
    $('listMeta').textContent = `${filtrados.length} de ${estado.ranking.length} municipios · ordenados por ${indicadorActual()?.nombre.toLowerCase() ?? ''}`;
    $('municipioList').innerHTML = filtrados.map((m) => `
      <li class="municipio-item ${m.divipola === estado.seleccionado ? 'active' : ''}" data-cod="${m.divipola}">
        <span class="rank">${m.posicion}</span>
        <div class="municipio-info"><b>${m.nombre}</b><span>DIVIPOLA ${m.divipola}</span></div>
        <span class="municipio-valor">${fmt(m.valor, unidad)}</span>
      </li>`).join('');
  }

  async function cargarRanking() {
    const d = await get(`/ranking?indicador=${estado.indicador}&anio=${estado.anio}&limit=100`);
    estado.ranking = d.items;
    pintarLista();
  }

  /* ---------- Dashboard ---------- */
  function pintarPerfil(perfil, serie) {
    const ind = perfil.indicadores.find((i) => i.indicador_id === estado.indicador) ?? perfil.indicadores[0];
    const t = perfil.territorio;

    $('pAvatar').textContent = iniciales(t.nombre);
    $('pNombre').textContent = t.nombre;
    $('pMeta').textContent = `Meta · DIVIPOLA ${t.divipola}`;
    $('pBadgePos').textContent = `#${ind.posicion} de ${ind.total}`;
    $('pBadgeAnio').textContent = perfil.anio;
    $('statGrid').innerHTML = perfil.indicadores.map((i) =>
      `<div class="stat"><span>${i.nombre}</span><b>${fmt(i.valor, i.unidad)}</b></div>`).join('');

    $('kpiTitulo').textContent = ind.nombre;
    $('kValor').textContent = fmt(ind.valor, ind.unidad);
    $('kPromedio').textContent = fmt(ind.promedio_meta, ind.unidad);
    pintarVeredicto(ind);
    $('kDesc').textContent = ind.descripcion || '';

    $('thIndicador').textContent = ind.nombre;
    $('tablaSimilares').innerHTML = perfil.similares.map((s) => `
      <tr data-cod="${s.divipola}">
        <td><b>${s.nombre}</b></td>
        <td class="num">${num(s.valores.poblacion)}</td>
        <td class="num col-ind">${fmt(s.valores[ind.indicador_id], ind.unidad)}</td>
        <td class="num"><span class="sim-bar"><i style="width:${s.similitud}%"></i></span>${num(s.similitud, 1)}%</td>
      </tr>`).join('');

    document.querySelectorAll('.col-ind').forEach((el) => el.classList.toggle('hidden', ind.indicador_id === 'poblacion'));
    pintarRadar(perfil);
    pintarLinea(serie, ind);
  }

  function pintarVeredicto(ind) {
    const el = $('veredicto');
    const dif = ind.valor - ind.promedio_meta;
    const pct = ind.promedio_meta ? Math.abs(dif / ind.promedio_meta) * 100 : 0;
    let clase = 'neutral', texto = 'En línea con el promedio del Meta.';
    if (pct >= 1) {
      const arriba = dif > 0;
      texto = `${num(pct, 1)}% ${arriba ? 'por encima' : 'por debajo'} del promedio del Meta.`;
      if (ind.mayor_es_mejor === true) clase = arriba ? 'good' : 'bad';
      else if (ind.mayor_es_mejor === false) clase = arriba ? 'bad' : 'good';
    }
    el.className = `verdict ${clase}`;
    el.textContent = texto;
  }

  function pintarRadar(perfil) {
    const color = css('--primary');
    const data = {
      labels: perfil.indicadores.map((i) => lineas(i.nombre)),
      datasets: [{
        label: 'Percentil', data: perfil.indicadores.map((i) => i.percentil),
        backgroundColor: 'rgba(13,148,136,.18)', borderColor: color, pointBackgroundColor: color, borderWidth: 2,
      }],
    };
    if (radar) { radar.data = data; radar.update(); return; }
    radar = new Chart($('radarChart'), {
      type: 'radar', data,
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { r: { min: 0, max: 100, ticks: { display: false, stepSize: 25 },
                       grid: { color: '#e2e8f0' }, angleLines: { color: '#e2e8f0' },
                       pointLabels: { color: '#475569', font: { size: 12 } } } },
      },
    });
  }

  function pintarLinea(serie, ind) {
    const anios = serie.promedio_meta.map((p) => p.anio);
    const porAnio = Object.fromEntries(serie.serie.map((p) => [p.anio, p.valor]));
    const data = {
      labels: anios,
      datasets: [
        { label: estado.perfil.territorio.nombre, data: anios.map((a) => porAnio[a] ?? null),
          borderColor: css('--primary'), backgroundColor: 'rgba(13,148,136,.12)', fill: true, tension: .3, pointRadius: 3, borderWidth: 2.5 },
        { label: 'Promedio del Meta', data: serie.promedio_meta.map((p) => p.valor),
          borderColor: '#94a3b8', borderDash: [6, 5], tension: .3, pointRadius: 0, borderWidth: 2, fill: false },
      ],
    };
    $('serieRango').textContent = anios.length ? `${anios[0]}–${anios[anios.length - 1]}` : '';
    const opciones = {
      maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, pointStyle: 'rectRounded', boxWidth: 10, boxHeight: 10 } },
                 tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmt(c.parsed.y, ind.unidad)}` } } },
      scales: { x: { grid: { display: false } }, y: { grid: { color: '#eef2f6' }, ticks: { callback: (v) => fmt(v, ind.unidad) } } },
    };
    if (linea) { linea.data = data; linea.options = opciones; linea.update(); return; }
    linea = new Chart($('lineChart'), { type: 'line', data, options: opciones });
  }

  async function seleccionar(cod) {
    estado.seleccionado = cod;
    pintarLista();
    try {
      const [perfil, serie] = await Promise.all([
        get(`/municipios/${cod}?anio=${estado.anio}`),
        get(`/indicadores/${estado.indicador}/serie?divipola=${cod}`),
      ]);
      estado.perfil = perfil;
      $('emptyState').classList.add('hidden');
      $('dashboard').classList.remove('hidden');
      pintarPerfil(perfil, serie);
    } catch (e) {
      $('emptyState').classList.remove('hidden');
      $('dashboard').classList.add('hidden');
      $('emptyState').querySelector('p').textContent = e.message;
    }
  }

  async function alCambiarFiltros() {
    estado.indicador = $('filterIndicador').value;
    estado.anio = Number($('filterAnio').value);
    await cargarRanking();
    if (estado.seleccionado) await seleccionar(estado.seleccionado);
  }

  /* ---------- Arranque ---------- */
  async function init() {
    const [indicadores, anios, info] = await Promise.all([get('/indicadores'), get('/anios'), get('/estado')]);
    estado.indicadores = indicadores;
    estado.indicador = indicadores.some((i) => i.indicador_id === 'poblacion') ? 'poblacion' : indicadores[0]?.indicador_id;
    estado.anio = anios[0];

    $('filterIndicador').innerHTML = indicadores.map((i) => `<option value="${i.indicador_id}">${i.nombre}</option>`).join('');
    $('filterAnio').innerHTML = anios.map((a) => `<option value="${a}">${a}</option>`).join('');
    $('filterIndicador').value = estado.indicador;
    $('filterAnio').value = estado.anio;

    $('demoBanner').classList.toggle('hidden', !info.demo);
    $('footerFuente').textContent = 'Fuente: ' + (info.fuentes.map((f) => f.nombre).join(' · ') || 'datos abiertos (datos.gov.co, DANE)');

    $('sidebarSearch').addEventListener('input', pintarLista);
    $('toggleFilterBtn').addEventListener('click', (e) => {
      $('filterPanel').classList.toggle('hidden');
      e.currentTarget.classList.toggle('active');
    });
    $('filterIndicador').addEventListener('change', alCambiarFiltros);
    $('filterAnio').addEventListener('change', alCambiarFiltros);
    $('resetFiltersBtn').addEventListener('click', () => {
      $('filterIndicador').value = indicadores.some((i) => i.indicador_id === 'poblacion') ? 'poblacion' : indicadores[0].indicador_id;
      $('filterAnio').value = anios[0];
      $('sidebarSearch').value = '';
      alCambiarFiltros();
    });
    const clic = (e) => { const el = e.target.closest('[data-cod]'); if (el) seleccionar(el.dataset.cod); };
    $('municipioList').addEventListener('click', clic);
    $('tablaSimilares').addEventListener('click', clic);

    await cargarRanking();
  }

  init().catch((e) => {
    $('emptyState').querySelector('p').textContent =
      `No se pudo cargar la información (${e.message}). ¿Ya corriste "seed-demo" o el pipeline?`;
  });
})();
