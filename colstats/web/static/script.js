/* ColStats: lógica de la interfaz. Sin dependencias salvo Chart.js (en /static/vendor). */
(() => {
  const API = '/api/v1';
  const $ = (id) => document.getElementById(id);
  const estado = { indicadores: [], indicador: null, anio: null, ranking: [], seleccionado: null, perfil: null };
  let linea = null;
  const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---- Tema claro / oscuro ----
  function colorearGraficos() {
    if (typeof Chart === 'undefined') return;
    Chart.defaults.color = css('--muted');
    Chart.defaults.font.family = '"IBM Plex Mono", ui-monospace, monospace';
    Chart.defaults.font.size = 11;
    Chart.defaults.plugins.tooltip.backgroundColor = css('--text');
    Chart.defaults.plugins.tooltip.titleColor = css('--bg');
    Chart.defaults.plugins.tooltip.bodyColor = css('--bg');
    Chart.defaults.plugins.tooltip.cornerRadius = 0;
    Chart.defaults.plugins.tooltip.padding = 10;
    if (linea) {
      const [a, b] = linea.data.datasets;
      a.borderColor = css('--primary'); a.backgroundColor = css('--primary-fill'); b.borderColor = css('--chart-avg');
      linea.options.scales.y.grid.color = css('--chart-grid-soft');
      linea.update();
    }
  }
  function aplicarTema(t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('tema', t); } catch (e) {}
    colorearGraficos();
  }
  $('themeBtn').addEventListener('click', () => {
    aplicarTema(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
  });

  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const num = (n, dec = 0) => Number(n).toLocaleString('es-CO', { maximumFractionDigits: dec });
  const fmt = (valor, unidad) => (valor == null ? '—' : unidad === '%' ? `${num(valor, 1)}%` : num(valor));

  // Cuenta una cifra desde 0 hasta su valor (easeOutQuart). Sin movimiento si el usuario lo pide.
  function contar(el, hasta, unidad, dur = 900) {
    if (el._raf) cancelAnimationFrame(el._raf);
    const v = hasta == null ? null : Number(hasta);
    if (v == null || Number.isNaN(v) || quieto) { el.textContent = fmt(v, unidad); return; }
    const t0 = performance.now();
    const paso = (t) => {
      const p = Math.min(1, (t - t0) / dur);
      el.textContent = fmt(v * (1 - Math.pow(1 - p, 4)), unidad);
      if (p < 1) el._raf = requestAnimationFrame(paso);
    };
    el._raf = requestAnimationFrame(paso);
  }
  // Reinicia una animación CSS asociada a una clase.
  function reanimar(el, clase) {
    el.classList.remove(clase); void el.offsetWidth; el.classList.add(clase);
  }
  // ---- Animaciones ligadas al scroll ----
  const visor = 'IntersectionObserver' in window && !quieto ? new IntersectionObserver((entradas) => {
    entradas.forEach((e) => {
      if (!e.isIntersecting) return;
      visor.unobserve(e.target);
      e.target.classList.add('visto');
      if (e.target._alVer) e.target._alVer();
    });
  }, { threshold: 0.12, rootMargin: '0px 0px -6% 0px' }) : null;

  function observarLaminas() {
    document.querySelectorAll('#dashboard > .card').forEach((c) => {
      c.classList.remove('visto');
      if (visor) visor.observe(c);
      else { c.classList.add('visto'); if (c._alVer) c._alVer(); }
    });
  }

  // Barra de progreso de lectura (en navegadores sin scroll-timeline en CSS)
  const barra = $('scrollProgress');
  if (barra && !quieto && !(window.CSS && CSS.supports('animation-timeline', 'scroll()'))) {
    const act = () => {
      const h = document.documentElement.scrollHeight - innerHeight;
      barra.style.transform = `scaleX(${h > 0 ? scrollY / h : 0})`;
    };
    addEventListener('scroll', act, { passive: true }); act();
  }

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
  function pintarLista(entrada = false) {
    const q = $('sidebarSearch').value.trim().toLowerCase();
    const unidad = indicadorActual()?.unidad;
    const filtrados = estado.ranking.filter((m) => m.nombre.toLowerCase().includes(q));
    $('listMeta').textContent = `${filtrados.length} de ${estado.ranking.length} municipios · ordenados por ${indicadorActual()?.nombre.toLowerCase() ?? ''}`;
    const ul = $('municipioList');
    ul.classList.remove('entrada');
    if (entrada && !quieto) { void ul.offsetWidth; ul.classList.add('entrada'); }
    const max = Math.max(...estado.ranking.map((m) => Number(m.valor) || 0), 1);
    $('municipioList').innerHTML = filtrados.map((m) => `
      <li class="municipio-item ${m.divipola === estado.seleccionado ? 'active' : ''}" style="--i:${Math.min(m.posicion, 30)}" data-cod="${m.divipola}" title="DIVIPOLA ${m.divipola}">
        <span class="rank">${String(m.posicion).padStart(2, '0')}</span>
        <div class="municipio-info"><b>${m.nombre}</b><span class="bar"><i style="width:${Math.max(2, (Number(m.valor) || 0) / max * 100).toFixed(1)}%"></i></span></div>
        <span class="municipio-valor">${fmt(m.valor, unidad)}</span>
      </li>`).join('');
  }

  async function cargarRanking() {
    let d = await get(`/ranking?indicador=${estado.indicador}&anio=${estado.anio}&limit=100`);
    if (!d.total) {
      // Indicador sin datos en ese año (p. ej. una fuente de un solo corte): usa su año más reciente.
      d = await get(`/ranking?indicador=${estado.indicador}&limit=100`);
      if (d.anio != null) {
        estado.anio = d.anio;
        $('filterAnio').value = String(d.anio);
      }
    }
    estado.ranking = d.items;
    pintarLista(true);
  }

  /* ---------- Dashboard ---------- */
  function pintarPerfil(perfil, serie) {
    const ind = perfil.indicadores.find((i) => i.indicador_id === estado.indicador) ?? perfil.indicadores[0];
    const t = perfil.territorio;

    $('pNombre').textContent = t.nombre;
    $('pMeta').textContent = `Meta · DIVIPOLA ${t.divipola}`;
    $('pBadgePos').innerHTML = `<span id="posN">${ind.posicion}</span><small>/${ind.total}</small>`;
    contar($('posN'), ind.posicion, '', 700);
    $('pBadgeAnio').textContent = perfil.anio;
    $('statGrid').innerHTML = perfil.indicadores.map((i) =>
      `<div class="stat"><dt>${i.nombre}</dt><dd data-v="${i.valor ?? ''}" data-u="${i.unidad ?? ''}">${fmt(i.valor, i.unidad)}</dd></div>`).join('');
    $('statGrid').querySelectorAll('dd[data-v]').forEach((el) => contar(el, el.dataset.v === '' ? null : el.dataset.v, el.dataset.u));

    $('kpiTitulo').textContent = ind.nombre;
    $('kValor').textContent = fmt(ind.valor, ind.unidad);
    $('kPromedio').textContent = fmt(ind.promedio_meta, ind.unidad);
    $('kValor').closest('.card')._alVer = () => {
      contar($('kValor'), ind.valor, ind.unidad, 1100);
      contar($('kPromedio'), ind.promedio_meta, ind.unidad, 1100);
    };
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
    pintarPercentiles(perfil);
    pintarLinea(serie, ind);
    $('lineChart').closest('.card')._alVer = () => reanimar($('lineChart').parentElement, 'revela');
  }

  /* ---------- Grupo de perfil (clustering) ---------- */
  const cacheGrupos = {};
  async function pintarGrupo(cod) {
    const card = $('cardGrupo');
    try {
      cacheGrupos[estado.anio] ??= await get(`/grupos?anio=${estado.anio}`);
    } catch { card.classList.add('hidden'); return; }
    const d = cacheGrupos[estado.anio];
    const g = d.grupos.find((x) => x.municipios.some((m) => m.divipola === cod));
    if (!g) { card.classList.add('hidden'); return; }
    card.classList.remove('hidden');
    const calidad = d.silueta >= 0.5 ? 'clara' : d.silueta >= 0.25 ? 'moderada' : 'débil';
    $('grupoHint').textContent = `${d.n_municipios} municipios agrupados en ${d.k} perfiles según sus indicadores. Separación entre grupos: ${calidad} (silueta ${num(d.silueta, 2)}).`;
    $('grupoLetra').textContent = g.etiqueta;
    $('grupoResumen').textContent = `Grupo ${g.etiqueta} · ${g.tamano} de ${d.n_municipios} municipios`;
    $('grupoRasgos').innerHTML = g.rasgos.length
      ? g.rasgos.map((r) => `<li class="${r.direccion}">${r.nombre}</li>`).join('')
      : '<li class="ninguno">Perfil cercano al promedio del Meta</li>';
    $('grupoMiembros').innerHTML = g.municipios.map((m) =>
      `<li data-cod="${m.divipola}" class="${m.divipola === cod ? 'actual' : ''}">${m.nombre}</li>`).join('');
    $('grupoNota').textContent = d.nota;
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

  function pintarPercentiles(perfil) {
    const cont = $('percentiles');
    cont.innerHTML = perfil.indicadores.map((i) => {
      const p = Math.max(0, Math.min(100, Math.round(i.percentil)));
      return `<div class="pct" title="${i.nombre}: percentil ${p}">
        <div class="pct-top"><span>${i.nombre}</span><b>P${p}</b></div>
        <div class="pct-track"><i class="pct-fill" data-w="${p}"></i><i class="pct-dot" data-l="${p}"></i></div>
      </div>`;
    }).join('');
    requestAnimationFrame(() => requestAnimationFrame(() => {
      cont.querySelectorAll('.pct-fill').forEach((el) => { el.style.width = el.dataset.w + '%'; });
      cont.querySelectorAll('.pct-dot').forEach((el) => { el.style.left = el.dataset.l + '%'; });
    }));
  }

  function pintarLinea(serie, ind) {
    const anios = serie.promedio_meta.map((p) => p.anio);
    const porAnio = Object.fromEntries(serie.serie.map((p) => [p.anio, p.valor]));
    const data = {
      labels: anios,
      datasets: [
        { label: estado.perfil.territorio.nombre, data: anios.map((a) => porAnio[a] ?? null),
          borderColor: css('--primary'), backgroundColor: css('--primary-fill'), fill: true, tension: .25, pointRadius: 3, pointBackgroundColor: css('--primary'), borderWidth: 2 },
        { label: 'Promedio del Meta', data: serie.promedio_meta.map((p) => p.valor),
          borderColor: css('--chart-avg'), borderDash: [2, 5], tension: .25, pointRadius: 0, borderWidth: 2, fill: false },
      ],
    };
    $('serieRango').textContent = anios.length ? `${anios[0]}–${anios[anios.length - 1]}` : '';
    const opciones = {
      maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, pointStyle: 'line', boxWidth: 22, boxHeight: 2 } },
                 tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmt(c.parsed.y, ind.unidad)}` } } },
      scales: { x: { grid: { display: false }, border: { color: css('--chart-grid') } }, y: { grid: { color: css('--chart-grid-soft') }, ticks: { callback: (v) => fmt(v, ind.unidad) } } },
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
      await pintarGrupo(cod);
      reanimar($('dashboard'), 'reveal');
      observarLaminas();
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
    colorearGraficos();
    const [indicadores, anios, info] = await Promise.all([get('/indicadores'), get('/anios'), get('/estado')]);
    estado.indicadores = indicadores;
    estado.indicador = indicadores.some((i) => i.indicador_id === 'poblacion') ? 'poblacion' : indicadores[0]?.indicador_id;
    estado.anio = anios[0];

    $('filterIndicador').innerHTML = indicadores.map((i) => `<option value="${i.indicador_id}">${i.nombre}</option>`).join('');
    $('filterAnio').innerHTML = anios.map((a) => `<option value="${a}">${a}</option>`).join('');
    $('filterIndicador').value = estado.indicador;
    $('filterAnio').value = estado.anio;

    $('demoBanner').classList.toggle('hidden', !info.demo);
    // Con datos mezclados, el aviso dice exactamente cuáles indicadores siguen siendo sintéticos.
    if (info.demo && info.indicadores_demo.length < indicadores.length) {
      const nombres = indicadores.filter((i) => info.indicadores_demo.includes(i.indicador_id)).map((i) => i.nombre);
      $('demoTexto').textContent = `Sintéticos: ${nombres.join(', ')}. Los demás indicadores son datos oficiales.`;
    }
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
    $('grupoMiembros').addEventListener('click', (e) => { const el = e.target.closest('li:not(.actual)'); if (el) clic(e); });

    await cargarRanking();
  }

  init().catch((e) => {
    $('emptyState').querySelector('p').textContent =
      `No se pudo cargar la información (${e.message}). ¿Ya corriste "seed-demo" o el pipeline?`;
  });
})();
