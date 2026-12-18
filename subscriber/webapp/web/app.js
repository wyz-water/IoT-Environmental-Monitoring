/* 成员C 订阅端前端：原生 JS + Canvas，无外部依赖。 */
(() => {
  'use strict';

  const MAX_POINTS = 2400;
  const MAX_LOGS = 60;
  const RANGE_LABELS = { 300: '最近 5 分钟', 900: '最近 15 分钟', 3600: '最近 1 小时', 0: '全部数据' };
  const STATE_LABELS = {
    connected: '已连接',
    connecting: '连接中…',
    disconnected: '已断开 · 自动重连',
    stopped: '已停止',
    idle: '未启动',
  };

  const state = {
    metrics: [],
    series: {},
    latest: {},
    logs: [],
    subs: [],
    broker: {},
    simulator: {},
    stats: {},
    server: {},
    mode: 'demo',
    demo: false,
    allowSimulator: false,
    selected: 'temperature',
    range: 0,
    paused: false,
    sseState: 'connecting',
    hoverIndex: -1,
    chartPoints: [],
    chartGeom: null,
    dirty: false,
    kpiBuilt: false,
  };

  const $ = (id) => document.getElementById(id);
  const els = {};
  let es = null;
  let toastTimer = null;
  let clearArmed = false;
  let clearTimer = null;

  document.addEventListener('DOMContentLoaded', init);

  function init() {
    els.pauseBtn = $('pauseBtn');
    els.clearBtn = $('clearBtn');
    els.modeBadge = $('modeBadge');
    els.connPill = $('connPill');
    els.connText = $('connText');
    els.kpiGrid = $('kpiGrid');
    els.metricTabs = $('metricTabs');
    els.rangeTabs = $('rangeTabs');
    els.chart = $('chart');
    els.chartWrap = document.querySelector('.chart-wrap');
    els.chartTooltip = $('chartTooltip');
    els.chartEmpty = $('chartEmpty');
    els.chartFoot = $('chartFoot');
    els.chartSub = $('chartSub');
    els.logBody = $('logBody');
    els.logCount = $('logCount');
    els.brokerAddr = $('brokerAddr');
    els.clientId = $('clientId');
    els.reconnects = $('reconnects');
    els.brokerDetail = $('brokerDetail');
    els.brokerStateChip = $('brokerStateChip');
    els.brokerHost = $('brokerHost');
    els.brokerPort = $('brokerPort');
    els.reconnectBtn = $('reconnectBtn');
    els.demoHint = $('demoHint');
    els.subList = $('subList');
    els.subCount = $('subCount');
    els.subTopic = $('subTopic');
    els.subQos = $('subQos');
    els.subAddBtn = $('subAddBtn');
    els.simMode = $('simMode');
    els.simSpeed = $('simSpeed');
    els.simInterval = $('simInterval');
    els.simApplyBtn = $('simApplyBtn');
    els.simChip = $('simChip');
    els.simHint = $('simHint');
    els.simNotice = $('simNotice');
    els.simNoticeText = $('simNoticeText');
    els.statMessages = $('statMessages');
    els.statSamples = $('statSamples');
    els.statErrors = $('statErrors');
    els.statRate = $('statRate');
    els.statBytes = $('statBytes');
    els.statSent = $('statSent');
    els.uptimeChip = $('uptimeChip');
    els.footerTime = $('footerTime');
    els.toasts = $('toasts');
    els.ctx = els.chart.getContext('2d');

    bindControls();
    setupSSE();
    window.addEventListener('resize', () => {
      drawChart();
      drawSparklines();
    });
    setInterval(() => {
      els.footerTime.textContent = new Date().toLocaleString('zh-CN', { hour12: false });
    }, 1000);
  }

  /* ---------------- 交互绑定 ---------------- */

  function bindControls() {
    els.pauseBtn.addEventListener('click', () => {
      state.paused = !state.paused;
      els.pauseBtn.textContent = state.paused ? '继续' : '暂停';
      els.pauseBtn.classList.toggle('primary', state.paused);
      if (!state.paused) renderAll();
      toast(state.paused ? '已暂停界面刷新，后台仍在接收数据' : '已恢复实时刷新', '');
    });

    els.rangeTabs.addEventListener('click', (event) => {
      const btn = event.target.closest('button[data-range]');
      if (!btn) return;
      state.range = Number(btn.dataset.range);
      [...els.rangeTabs.querySelectorAll('button')].forEach((b) => b.classList.toggle('active', b === btn));
      state.hoverIndex = -1;
      hideTooltip();
      drawChart();
    });

    els.metricTabs.addEventListener('click', (event) => {
      const btn = event.target.closest('button[data-metric]');
      if (!btn) return;
      state.selected = btn.dataset.metric;
      state.hoverIndex = -1;
      hideTooltip();
      renderTabs();
      drawChart();
    });

    els.reconnectBtn.addEventListener('click', reconnect);
    els.subAddBtn.addEventListener('click', addSubscription);
    els.subTopic.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') addSubscription();
    });
    els.subList.addEventListener('click', (event) => {
      const btn = event.target.closest('button[data-remove]');
      if (!btn) return;
      removeSubscription(decodeURIComponent(btn.dataset.remove));
    });
    els.simApplyBtn.addEventListener('click', applySimulator);
    els.clearBtn.addEventListener('click', clearData);
    els.chart.addEventListener('mousemove', onChartMove);
    els.chart.addEventListener('mouseleave', () => {
      state.hoverIndex = -1;
      hideTooltip();
      drawChart();
    });
  }

  /* ---------------- SSE ---------------- */

  function setupSSE() {
    es = new EventSource('/api/stream');
    es.addEventListener('open', () => {
      state.sseState = 'open';
      renderConnection();
    });
    es.addEventListener('error', () => {
      const wasOpen = state.sseState === 'open';
      state.sseState = 'error';
      renderConnection();
      if (wasOpen) toast('实时通道中断，浏览器会自动重连…', 'bad');
    });
    es.addEventListener('snapshot', (event) => {
      state.sseState = 'open';
      applySnapshot(parseEvent(event));
    });
    es.addEventListener('points', (event) => {
      const data = parseEvent(event);
      if (data && Array.isArray(data.points)) addPoints(data.points);
    });
    es.addEventListener('missing', (event) => {
      const data = parseEvent(event);
      if (!data || !data.metric) return;
      state.latest[data.metric] = {
        t: data.t,
        v: null,
        ts: data.ts || '',
        topic: data.topic || '',
        unit: data.unit || unitOf(data.metric),
        missing: true,
        warn: data.note || '',
      };
      if (!state.paused) updateKpis();
      renderStats();
    });
    es.addEventListener('log', (event) => {
      const entry = parseEvent(event);
      if (!entry) return;
      state.logs.unshift(entry);
      if (state.logs.length > MAX_LOGS) state.logs.length = MAX_LOGS;
      renderLogs();
    });
    es.addEventListener('stats', (event) => {
      const data = parseEvent(event);
      if (!data) return;
      state.stats = data.stats || state.stats;
      state.simulator = data.simulator || state.simulator;
      state.broker = data.broker || state.broker;
      if (!state.paused) renderStats();
      renderSimulator();
      renderSimNotice();
      renderConnection();
    });
    es.addEventListener('status', (event) => {
      const data = parseEvent(event);
      if (data && data.broker) {
        state.broker = { ...state.broker, ...data.broker };
        renderConnection();
      }
    });
    es.addEventListener('subscriptions', (event) => {
      const data = parseEvent(event);
      if (data && Array.isArray(data.subscriptions)) {
        state.subs = data.subscriptions;
        renderSubs();
      }
    });
    es.addEventListener('simulator', (event) => {
      const data = parseEvent(event);
      if (data) {
        state.simulator = data;
        renderSimulator();
        renderSimNotice();
      }
    });
    es.addEventListener('clear', () => {
      clearLocal();
    });
  }

  function parseEvent(event) {
    try {
      return JSON.parse(event.data);
    } catch (err) {
      console.warn('SSE 数据解析失败', err);
      return null;
    }
  }

  /* ---------------- 数据 ---------------- */

  function applySnapshot(data) {
    if (!data) return;
    state.metrics = Array.isArray(data.metrics) ? data.metrics : state.metrics;
    state.mode = data.mode || state.mode;
    state.demo = Boolean(data.demo);
    state.allowSimulator = Boolean(data.allow_simulator);
    state.broker = data.broker || {};
    state.subs = Array.isArray(data.subscriptions) ? data.subscriptions : [];
    state.simulator = data.simulator || {};
    state.stats = data.stats || {};
    state.server = data.server || {};
    state.series = {};
    for (const metric of state.metrics) {
      const list = (data.series && data.series[metric.key]) || [];
      state.series[metric.key] = list.map(normalizePoint).filter(Boolean);
    }
    state.latest = data.latest || {};
    state.logs = Array.isArray(data.log) ? data.log.slice(0, MAX_LOGS) : [];
    if (!state.metrics.some((m) => m.key === state.selected) && state.metrics.length) {
      state.selected = state.metrics[0].key;
    }
    if (state.mode === 'demo') {
      els.brokerHost.value = state.broker.host || '';
      els.brokerPort.value = state.broker.port || '';
    } else if (document.activeElement !== els.brokerHost) {
      els.brokerHost.value = state.broker.host || '';
      els.brokerPort.value = state.broker.port || '';
    }
    renderAll();
  }

  function normalizePoint(raw) {
    if (!raw) return null;
    const t = Number(raw.t);
    const v = Number(raw.v);
    if (!Number.isFinite(t) || !Number.isFinite(v)) return null;
    return {
      t,
      v,
      metric: raw.metric,
      ts: raw.ts || '',
      topic: raw.topic || '',
      warn: raw.warn || '',
    };
  }

  function insertPoint(series, point) {
    const last = series[series.length - 1];
    if (!last || point.t > last.t) {
      series.push(point);
      if (series.length > MAX_POINTS) series.splice(0, series.length - MAX_POINTS);
      return;
    }
    if (point.t === last.t) {
      series[series.length - 1] = point;
      return;
    }
    let lo = 0;
    let hi = series.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (series[mid].t === point.t) {
        series[mid] = point;
        return;
      }
      if (series[mid].t < point.t) lo = mid + 1;
      else hi = mid - 1;
    }
    series.splice(lo, 0, point);
    if (series.length > MAX_POINTS) series.splice(0, series.length - MAX_POINTS);
  }

  function addPoints(points) {
    let added = false;
    for (const raw of points) {
      const point = normalizePoint(raw);
      if (!point) continue;
      const metric = point.metric;
      if (!state.series[metric]) state.series[metric] = [];
      insertPoint(state.series[metric], point);
      state.latest[metric] = {
        ...point,
        unit: unitOf(metric),
        warn: point.warn || '',
      };
      added = true;
    }
    if (!added) return;
    if (!state.paused) {
      updateKpis();
      requestDraw();
    }
    renderStats();
  }

  function clearLocal() {
    for (const metric of Object.keys(state.series)) state.series[metric] = [];
    state.latest = {};
    state.logs = [];
    state.chartPoints = [];
    state.hoverIndex = -1;
    hideTooltip();
    updateKpis();
    renderLogs();
    drawChart();
  }

  /* ---------------- 渲染：头部 / 连接 ---------------- */

  function renderAll() {
    renderModeBadge();
    renderConnection();
    ensureKpiCards();
    updateKpis();
    renderTabs();
    renderSubs();
    renderSimulator();
    renderStats();
    renderLogs();
    renderSimNotice();
    drawChart();
  }

  function renderModeBadge() {
    els.modeBadge.textContent = state.demo ? '演示模式 · 内置 Broker' : '真实 Broker';
    els.modeBadge.classList.toggle('real', !state.demo);
  }

  function renderConnection() {
    const broker = state.broker || {};
    const sseBroken = state.sseState === 'error';
    const brokerState = broker.state || 'idle';
    const displayState = sseBroken ? 'disconnected' : brokerState;
    els.connPill.className = `conn-pill state-${displayState}`;
    els.connText.textContent = sseBroken
      ? '页面通道断开'
      : STATE_LABELS[brokerState] || brokerState;
    els.brokerAddr.textContent = broker.host ? `${broker.host}:${broker.port}` : '-';
    els.clientId.textContent = broker.client_id || '-';
    els.reconnects.textContent = broker.reconnects != null ? broker.reconnects : '-';
    els.brokerDetail.textContent = broker.detail || '-';
    els.brokerStateChip.textContent = STATE_LABELS[brokerState] || brokerState;
    els.brokerStateChip.className = 'chip';
    if (brokerState === 'connected') els.brokerStateChip.classList.add('ok');
    else if (brokerState === 'connecting') els.brokerStateChip.classList.add('warn');
    else if (brokerState === 'disconnected') els.brokerStateChip.classList.add('bad');

    const demo = state.demo;
    els.brokerHost.disabled = demo;
    els.brokerPort.disabled = demo;
    els.reconnectBtn.disabled = demo;
    els.demoHint.classList.toggle('hidden', !demo);
  }

  /* ---------------- 渲染：KPI ---------------- */

  function ensureKpiCards() {
    if (!state.metrics.length) return;
    if (state.kpiBuilt) return;
    els.kpiGrid.innerHTML = state.metrics
      .map(
        (metric) => `
      <article class="kpi" data-kpi="${esc(metric.key)}" style="--m:${esc(metric.color)}">
        <div class="kpi-head">
          <div class="kpi-label"><span class="kpi-dot"></span>${esc(metric.label)}</div>
          <div class="kpi-time" data-role="time">-</div>
        </div>
        <div class="kpi-value-row">
          <span class="kpi-value" data-role="value">--</span>
          <span class="kpi-unit">${esc(metric.unit)}</span>
          <span class="kpi-delta flat" data-role="delta"></span>
        </div>
        <canvas class="kpi-spark" data-role="spark"></canvas>
        <div class="kpi-foot">
          <span>最低 <b data-role="min">-</b></span>
          <span>平均 <b data-role="avg">-</b></span>
          <span>最高 <b data-role="max">-</b></span>
        </div>
      </article>`
      )
      .join('');
    state.kpiBuilt = true;
  }

  function updateKpis() {
    if (!state.kpiBuilt || state.paused) return;
    for (const metric of state.metrics) {
      const card = els.kpiGrid.querySelector(`[data-kpi="${cssEscape(metric.key)}"]`);
      if (!card) continue;
      const series = state.series[metric.key] || [];
      const latest = state.latest[metric.key];
      const digits = metric.key === 'pressure' ? 1 : 1;
      const valueEl = card.querySelector('[data-role="value"]');
      const timeEl = card.querySelector('[data-role="time"]');
      const deltaEl = card.querySelector('[data-role="delta"]');
      if (latest && latest.missing) {
        valueEl.textContent = '缺失';
        valueEl.classList.add('missing');
        timeEl.textContent = formatTime(latest.t);
      } else if (latest && Number.isFinite(latest.v)) {
        valueEl.textContent = latest.v.toFixed(digits);
        valueEl.classList.remove('missing');
        timeEl.textContent = formatTime(latest.t);
      } else {
        valueEl.textContent = '--';
        valueEl.classList.remove('missing');
        timeEl.textContent = '-';
      }
      if (latest && latest.missing) {
        deltaEl.className = 'kpi-delta flat';
        deltaEl.textContent = '缺失值';
      } else if (series.length >= 2) {
        const last = series[series.length - 1].v;
        const prev = series[series.length - 2].v;
        const diff = last - prev;
        deltaEl.className = 'kpi-delta ' + (Math.abs(diff) < 0.05 ? 'flat' : diff > 0 ? 'up' : 'down');
        deltaEl.textContent = Math.abs(diff) < 0.05 ? '—' : `${diff > 0 ? '▲' : '▼'} ${Math.abs(diff).toFixed(1)}`;
      } else {
        deltaEl.className = 'kpi-delta flat';
        deltaEl.textContent = '';
      }
      if (series.length) {
        const values = series.map((p) => p.v);
        card.querySelector('[data-role="min"]').textContent = Math.min(...values).toFixed(digits);
        card.querySelector('[data-role="max"]').textContent = Math.max(...values).toFixed(digits);
        card.querySelector('[data-role="avg"]').textContent =
          (values.reduce((a, b) => a + b, 0) / values.length).toFixed(digits);
      } else {
        for (const role of ['min', 'max', 'avg']) {
          card.querySelector(`[data-role="${role}"]`).textContent = '-';
        }
      }
      drawSparkline(card.querySelector('[data-role="spark"]'), series, metric.color);
    }
  }

  function drawSparklines() {
    if (!state.kpiBuilt) return;
    for (const metric of state.metrics) {
      const card = els.kpiGrid.querySelector(`[data-kpi="${cssEscape(metric.key)}"]`);
      if (!card) continue;
      drawSparkline(card.querySelector('[data-role="spark"]'), state.series[metric.key] || [], metric.color);
    }
  }

  function drawSparkline(canvas, series, color) {
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth || 160;
    const height = canvas.clientHeight || 36;
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const points = series.slice(-40);
    if (points.length < 2) {
      ctx.strokeStyle = '#e2e8f0';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, height - 4);
      ctx.lineTo(width, height - 4);
      ctx.stroke();
      return;
    }
    const values = points.map((p) => p.v);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const pad = 4;
    const x = (i) => (i / (points.length - 1)) * width;
    const y = (v) => height - pad - ((v - min) / span) * (height - pad * 2);
    const gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, hexToRgba(color, 0.25));
    gradient.addColorStop(1, hexToRgba(color, 0));
    ctx.beginPath();
    ctx.moveTo(x(0), y(values[0]));
    for (let i = 1; i < points.length; i += 1) {
      const cx = (x(i - 1) + x(i)) / 2;
      ctx.quadraticCurveTo(x(i - 1), y(values[i - 1]), cx, (y(values[i - 1]) + y(values[i])) / 2);
    }
    ctx.lineTo(x(points.length - 1), y(values[values.length - 1]));
    ctx.lineTo(width, height);
    ctx.lineTo(0, height);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(x(0), y(values[0]));
    for (let i = 1; i < points.length; i += 1) {
      const cx = (x(i - 1) + x(i)) / 2;
      ctx.quadraticCurveTo(x(i - 1), y(values[i - 1]), cx, (y(values[i - 1]) + y(values[i])) / 2);
    }
    ctx.lineTo(x(points.length - 1), y(values[values.length - 1]));
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.6;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(x(points.length - 1), y(values[values.length - 1]), 2.6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }

  /* ---------------- 渲染：标签页 ---------------- */

  function renderTabs() {
    if (!state.metrics.length) return;
    els.metricTabs.innerHTML = state.metrics
      .map(
        (metric) =>
          `<button type="button" role="tab" data-metric="${esc(metric.key)}" class="${
            metric.key === state.selected ? 'active' : ''
          }">${esc(metric.label)}</button>`
      )
      .join('');
  }

  /* ---------------- 渲染：图表 ---------------- */

  function requestDraw() {
    if (state.dirty) return;
    state.dirty = true;
    requestAnimationFrame(() => {
      state.dirty = false;
      drawChart();
    });
  }

  function drawChart() {
    const canvas = els.chart;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    const ctx = els.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const metric = state.metrics.find((m) => m.key === state.selected) || state.metrics[0];
    if (!metric) return;
    const all = state.series[metric.key] || [];
    const points = filterRange(all);
    state.chartPoints = points;
    if (state.hoverIndex >= points.length) state.hoverIndex = -1;

    if (!points.length) {
      state.chartGeom = null;
      els.chartEmpty.textContent =
        state.simulator.running
          ? '模拟发布器运行中，等待第一条数据…'
          : '暂无数据：请检查 Broker 连接，或在右侧启用模拟数据。';
      els.chartEmpty.classList.remove('hidden');
      els.chartSub.textContent = `${metric.label} · ${RANGE_LABELS[state.range] || ''} · 暂无数据`;
      els.chartFoot.innerHTML = '<span>等待数据…</span>';
      return;
    }
    els.chartEmpty.classList.add('hidden');

    const padL = 48;
    const padR = 18;
    const padT = 16;
    const padB = 28;
    const innerW = Math.max(1, width - padL - padR);
    const innerH = Math.max(1, height - padT - padB);

    let min = 0;
    let max = 1;
    if (points.length) {
      const values = points.map((p) => p.v);
      min = Math.min(...values);
      max = Math.max(...values);
    }
    if (max - min < 1e-6) {
      const base = Math.abs(max) > 1 ? Math.abs(max) * 0.01 : 1;
      min -= base;
      max += base;
    }
    const padding = (max - min) * 0.12;
    min -= padding;
    max += padding;
    const tickStep = niceStep((max - min) / 4);
    const axisMin = Math.floor(min / tickStep) * tickStep;
    const axisMax = Math.ceil(max / tickStep) * tickStep;

    let tMin = points.length ? points[0].t : Date.now() - 60000;
    let tMax = points.length ? points[points.length - 1].t : Date.now();
    if (tMax - tMin < 1000) {
      tMin -= 30000;
      tMax += 30000;
    }

    const xFor = (t) => padL + ((t - tMin) / (tMax - tMin)) * innerW;
    const yFor = (v) => padT + (1 - (v - axisMin) / (axisMax - axisMin)) * innerH;
    state.chartGeom = { padL, padT, innerW, innerH, tMin, tMax, axisMin, axisMax, width, height, xFor, yFor };

    // 网格与坐标
    ctx.font = '11px "Segoe UI", "Microsoft YaHei UI", sans-serif';
    ctx.textBaseline = 'middle';
    const digits = metric.key === 'pressure' ? 0 : 1;
    for (let value = axisMin; value <= axisMax + tickStep * 0.01; value += tickStep) {
      const y = yFor(value);
      ctx.strokeStyle = '#eef2f7';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(width - padR, y);
      ctx.stroke();
      ctx.fillStyle = '#94a3b8';
      ctx.textAlign = 'right';
      ctx.fillText(value.toFixed(digits), padL - 8, y);
    }

    const ticks = 5;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    for (let i = 0; i <= ticks; i += 1) {
      const t = tMin + ((tMax - tMin) * i) / ticks;
      const x = xFor(t);
      if (i > 0 && i < ticks) {
        ctx.strokeStyle = '#f1f5f9';
        ctx.beginPath();
        ctx.moveTo(x, padT);
        ctx.lineTo(x, height - padB);
        ctx.stroke();
      }
      ctx.fillStyle = '#94a3b8';
      ctx.fillText(formatAxisTime(t, tMax - tMin), Math.min(width - padR - 16, Math.max(padL + 16, x)), height - padB + 8);
    }

    const color = metric.color;
    const coords = points.map((p) => [xFor(p.t), yFor(p.v)]);

    // 面积
    const gradient = ctx.createLinearGradient(0, padT, 0, height - padB);
    gradient.addColorStop(0, hexToRgba(color, 0.22));
    gradient.addColorStop(1, hexToRgba(color, 0.01));
    ctx.beginPath();
    ctx.moveTo(coords[0][0], height - padB);
    ctx.lineTo(coords[0][0], coords[0][1]);
    traceSmooth(ctx, coords);
    ctx.lineTo(coords[coords.length - 1][0], height - padB);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    // 曲线
    ctx.beginPath();
    ctx.moveTo(coords[0][0], coords[0][1]);
    traceSmooth(ctx, coords);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.stroke();

    // 最新点
    const last = coords[coords.length - 1];
    ctx.beginPath();
    ctx.arc(last[0], last[1], 7, 0, Math.PI * 2);
    ctx.fillStyle = hexToRgba(color, 0.16);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(last[0], last[1], 3.4, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = '#fff';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // 悬停十字线
    if (state.hoverIndex >= 0 && state.hoverIndex < points.length) {
      const hover = coords[state.hoverIndex];
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = 'rgba(100, 116, 139, 0.55)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(hover[0], padT);
      ctx.lineTo(hover[0], height - padB);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.arc(hover[0], hover[1], 4.5, 0, Math.PI * 2);
      ctx.fillStyle = '#fff';
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.stroke();
    }

    renderChartFoot(metric, points);
  }

  function traceSmooth(ctx, coords) {
    for (let i = 1; i < coords.length; i += 1) {
      const prev = coords[i - 1];
      const curr = coords[i];
      const midX = (prev[0] + curr[0]) / 2;
      const midY = (prev[1] + curr[1]) / 2;
      ctx.quadraticCurveTo(prev[0], prev[1], midX, midY);
      if (i === coords.length - 1) ctx.lineTo(curr[0], curr[1]);
    }
  }

  function renderChartFoot(metric, points) {
    const values = points.map((p) => p.v);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const avg = values.reduce((a, b) => a + b, 0) / values.length;
    const digits = metric.key === 'pressure' ? 1 : 1;
    const unit = metric.unit || unitOf(metric.key);
    els.chartSub.textContent = `${metric.label} · ${RANGE_LABELS[state.range] || ''} · ${points.length} 个采样点`;
    els.chartFoot.innerHTML = `
      <span>最新 <b>${values[values.length - 1].toFixed(digits)} ${esc(unit)}</b></span>
      <span>最高 <b>${max.toFixed(digits)}</b></span>
      <span>最低 <b>${min.toFixed(digits)}</b></span>
      <span>平均 <b>${avg.toFixed(digits)}</b></span>
      <span>主题 <b>${esc(points[points.length - 1].topic || '-')}</b></span>`;
  }

  function filterRange(points) {
    if (!state.range) return points;
    const cutoff = Date.now() - state.range * 1000;
    return points.filter((p) => p.t >= cutoff);
  }

  function onChartMove(event) {
    const geom = state.chartGeom;
    const points = state.chartPoints;
    if (!geom || !points || !points.length) return;
    const rect = els.chart.getBoundingClientRect();
    const mx = event.clientX - rect.left;
    const my = event.clientY - rect.top;
    let nearest = -1;
    let best = Infinity;
    for (let i = 0; i < points.length; i += 1) {
      const x = geom.xFor(points[i].t);
      const dist = Math.abs(x - mx);
      if (dist < best) {
        best = dist;
        nearest = i;
      }
    }
    if (nearest < 0 || best > 40) {
      if (state.hoverIndex !== -1) {
        state.hoverIndex = -1;
        hideTooltip();
        drawChart();
      }
      return;
    }
    state.hoverIndex = nearest;
    const point = points[nearest];
    const metric = state.metrics.find((m) => m.key === state.selected) || {};
    const x = geom.xFor(point.t);
    const y = geom.yFor(point.v);
    const unit = metric.unit || unitOf(metric.key);
    els.chartTooltip.innerHTML = `
      <div class="tt-time">${esc(point.ts || formatTime(point.t))}</div>
      <b>${point.v.toFixed(1)} ${esc(unit)}</b>`;
    els.chartTooltip.style.left = `${x}px`;
    els.chartTooltip.style.top = `${Math.max(28, y)}px`;
    els.chartTooltip.classList.remove('hidden');
    drawChart();
  }

  function hideTooltip() {
    els.chartTooltip.classList.add('hidden');
  }

  /* ---------------- 渲染：消息流 ---------------- */

  function renderLogs() {
    els.logCount.textContent = `${state.logs.length} 条`;
    if (!state.logs.length) {
      els.logBody.innerHTML = '<tr class="log-empty"><td colspan="6">尚未收到消息</td></tr>';
      return;
    }
    els.logBody.innerHTML = state.logs
      .map((entry) => {
        const metric = state.metrics.find((m) => m.key === entry.metric);
        const unit = entry.unit || (metric ? metric.unit : '');
        const value =
          entry.ok && entry.value != null
            ? `${Number(entry.value).toFixed(1)} <small>${esc(unit)}</small>`
            : '—';
        let status = '<span class="badge ok">正常</span>';
        if (entry.missing) status = '<span class="badge warn" title="quality_flag=missing">缺失</span>';
        else if (!entry.ok) status = `<span class="badge bad" title="${esc(entry.error || '解析失败')}">解析失败</span>`;
        else if (entry.note) status = `<span class="badge warn" title="${esc(entry.note)}">告警</span>`;
        const title = entry.error || entry.note || entry.topic || '';
        return `<tr class="${entry.ok ? '' : 'error-row'}" title="${esc(title)}">
          <td class="num">${esc(entry.time || formatTime(entry.t))}</td>
          <td class="topic">${esc(entry.topic || '-')}</td>
          <td class="val">${value}</td>
          <td class="num">Q${entry.qos != null ? entry.qos : '-'}${entry.retain ? ' · R' : ''}</td>
          <td class="num">${entry.bytes != null ? entry.bytes : '-'}</td>
          <td>${status}</td>
        </tr>`;
      })
      .join('');
  }

  /* ---------------- 渲染：订阅 ---------------- */

  function renderSubs() {
    els.subCount.textContent = `${state.subs.length} 个`;
    if (!state.subs.length) {
      els.subList.innerHTML = '<li class="sub-empty">还没有订阅主题</li>';
      return;
    }
    els.subList.innerHTML = state.subs
      .map(
        (item) => `<li class="sub-item">
          <span class="topic" title="${esc(item.topic)}">${esc(item.topic)}</span>
          <span class="qos">QoS ${item.qos}</span>
          <button type="button" class="btn sm danger" data-remove="${encodeURIComponent(item.topic)}" title="退订">退订</button>
        </li>`
      )
      .join('');
  }

  /* ---------------- 渲染：模拟器 / 统计 ---------------- */

  function renderSimulator() {
    const sim = state.simulator || {};
    const running = Boolean(sim.running);
    const mode = sim.mode || 'off';
    els.simChip.textContent = running
      ? mode === 'replay'
        ? `回放中 · ${sim.speed}×`
        : '合成中'
      : '关闭';
    els.simChip.className = 'chip' + (running ? ' ok' : '');
    if (document.activeElement !== els.simMode) els.simMode.value = running || mode === 'off' ? mode : 'off';
    if (document.activeElement !== els.simSpeed && sim.speed) els.simSpeed.value = sim.speed;
    if (document.activeElement !== els.simInterval && sim.interval_ms) els.simInterval.value = sim.interval_ms;
    if (!state.demo && !state.allowSimulator) {
      els.simHint.textContent = '当前连接真实 Broker，模拟发布器默认关闭（启动时加 --allow-simulator 可启用）。';
    } else {
      els.simHint.textContent =
        '合成模式按小时规律生成温湿度气压；回放模式使用课程数据包中的 2014 年历史数据。';
    }
    if (els.statSent) els.statSent.innerHTML = `${sim.sent || 0}<small> 条</small>`;
  }

  function renderSimNotice() {
    const sim = state.simulator || {};
    if (sim.running) {
      const modeText = sim.mode === 'replay' ? `历史数据回放（${sim.speed}× 倍速）` : '合成实时数据';
      els.simNoticeText.textContent = `当前图表数据来自模拟发布器：${modeText}，仅用于联调演示，并非真实传感器数据。`;
      els.simNotice.classList.remove('hidden');
    } else {
      els.simNotice.classList.add('hidden');
    }
  }

  function renderStats() {
    const stats = state.stats || {};
    els.statMessages.textContent = stats.messages != null ? stats.messages : 0;
    els.statSamples.textContent = stats.samples != null ? stats.samples : 0;
    els.statErrors.textContent = stats.errors != null ? stats.errors : 0;
    els.statRate.innerHTML = `${stats.rate != null ? stats.rate : 0}<small> 条/分</small>`;
    els.statBytes.innerHTML = `${formatBytes(stats.bytes || 0)}`;
    els.uptimeChip.textContent = formatUptime(stats.uptime || 0);
    if (state.simulator && els.statSent) {
      els.statSent.innerHTML = `${state.simulator.sent || 0}<small> 条</small>`;
    }
  }

  /* ---------------- 操作 ---------------- */

  async function reconnect() {
    const host = els.brokerHost.value.trim();
    const port = Number(els.brokerPort.value);
    if (!host) return toast('请填写 Broker 地址', 'bad');
    if (!Number.isInteger(port) || port < 1 || port > 65535) return toast('端口必须在 1~65535 之间', 'bad');
    els.reconnectBtn.disabled = true;
    els.reconnectBtn.textContent = '连接中…';
    try {
      const data = await postJSON('/api/connect', { host, port });
      if (data.snapshot) applySnapshot(data.snapshot);
      toast('已重新发起 MQTT 连接', 'ok');
    } catch (err) {
      toast(err.message, 'bad');
    } finally {
      els.reconnectBtn.disabled = state.demo;
      els.reconnectBtn.textContent = '重新连接';
    }
  }

  async function addSubscription() {
    const topic = els.subTopic.value.trim();
    if (!topic) return toast('请输入要订阅的主题', 'bad');
    els.subAddBtn.disabled = true;
    try {
      const data = await postJSON('/api/subscribe', { topic, qos: Number(els.subQos.value) });
      if (data.data && data.data.subscriptions) {
        state.subs = data.data.subscriptions;
        renderSubs();
      }
      els.subTopic.value = '';
      toast(`已订阅 ${topic}`, 'ok');
    } catch (err) {
      toast(err.message, 'bad');
    } finally {
      els.subAddBtn.disabled = false;
    }
  }

  async function removeSubscription(topic) {
    try {
      const data = await postJSON('/api/unsubscribe', { topic });
      if (data.data && data.data.subscriptions) {
        state.subs = data.data.subscriptions;
        renderSubs();
      }
      toast(`已退订 ${topic}`, 'ok');
    } catch (err) {
      toast(err.message, 'bad');
    }
  }

  async function applySimulator() {
    const mode = els.simMode.value;
    const speed = Number(els.simSpeed.value) || 900;
    const interval = Number(els.simInterval.value) || 2000;
    els.simApplyBtn.disabled = true;
    try {
      const data = await postJSON('/api/simulator', { mode, speed, interval_ms: interval });
      state.simulator = data.data || state.simulator;
      renderSimulator();
      renderSimNotice();
      toast(mode === 'off' ? '模拟发布器已关闭' : '模拟发布器已启动', 'ok');
    } catch (err) {
      toast(err.message, 'bad');
    } finally {
      els.simApplyBtn.disabled = false;
    }
  }

  async function clearData() {
    if (!clearArmed) {
      clearArmed = true;
      els.clearBtn.textContent = '确认清空？';
      els.clearBtn.classList.add('armed');
      clearTimer = setTimeout(() => {
        clearArmed = false;
        els.clearBtn.textContent = '清空';
        els.clearBtn.classList.remove('armed');
      }, 3000);
      return;
    }
    clearTimeout(clearTimer);
    clearArmed = false;
    els.clearBtn.textContent = '清空';
    els.clearBtn.classList.remove('armed');
    try {
      await postJSON('/api/clear', {});
      clearLocal();
      toast('已清空当前缓存数据', 'ok');
    } catch (err) {
      toast(err.message, 'bad');
    }
  }

  async function postJSON(url, body) {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    let data = {};
    try {
      data = await response.json();
    } catch (err) {
      /* ignore */
    }
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function toast(message, kind) {
    if (!message) return;
    const node = document.createElement('div');
    node.className = `toast ${kind || ''}`;
    node.textContent = message;
    els.toasts.appendChild(node);
    setTimeout(() => {
      node.style.opacity = '0';
      node.style.transition = 'opacity .25s';
      setTimeout(() => node.remove(), 260);
    }, 3200);
  }

  /* ---------------- 工具 ---------------- */

  function unitOf(metricKey) {
    const metric = state.metrics.find((m) => m.key === metricKey);
    return metric ? metric.unit : '';
  }

  function formatTime(t) {
    if (!Number.isFinite(t)) return '-';
    return new Date(t).toLocaleTimeString('zh-CN', { hour12: false });
  }

  function formatAxisTime(t, span) {
    const date = new Date(t);
    if (span > 6 * 3600 * 1000) {
      return `${date.getMonth() + 1}-${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(
        date.getMinutes()
      ).padStart(2, '0')}`;
    }
    return date.toLocaleTimeString('zh-CN', { hour12: false });
  }

  function formatBytes(bytes) {
    if (!bytes) return '0 <small>B</small>';
    if (bytes < 1024) return `${bytes} <small>B</small>`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} <small>KB</small>`;
    return `${(bytes / 1024 / 1024).toFixed(2)} <small>MB</small>`;
  }

  function formatUptime(seconds) {
    if (!seconds) return '0s';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h) return `${h}h ${m}m`;
    if (m) return `${m}m ${s}s`;
    return `${s}s`;
  }

  function niceStep(raw) {
    if (!Number.isFinite(raw) || raw <= 0) return 1;
    const exponent = Math.floor(Math.log10(raw));
    const fraction = raw / 10 ** exponent;
    let nice = 1;
    if (fraction > 5) nice = 10;
    else if (fraction > 2) nice = 5;
    else if (fraction > 1) nice = 2;
    return nice * 10 ** exponent;
  }

  function hexToRgba(hex, alpha) {
    const value = String(hex || '#2563eb').replace('#', '');
    const full = value.length === 3 ? value.split('').map((c) => c + c).join('') : value;
    const num = parseInt(full, 16);
    const r = (num >> 16) & 255;
    const g = (num >> 8) & 255;
    const b = num & 255;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => {
      switch (char) {
        case '&': return '&amp;';
        case '<': return '&lt;';
        case '>': return '&gt;';
        case '"': return '&quot;';
        default: return '&#39;';
      }
    });
  }

  function cssEscape(value) {
    return String(value).replace(/["\\]/g, '\\$&');
  }
})();
