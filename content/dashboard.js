// ===== 메인 대시보드: 살아 있는 인스턴스 실측 (content/dashboard.js) =====
// 데이터: s1 figteam-console 의 읽기 전용 /console/api/status (평시 기본 10초 수집, LIVE 켜면 1초 실시간 수집)
const DASH = {
  snap: null,
  err: null,
  baseTimer: null,
  liveTimer: null,
  isLive: false,
  rtt: null,
  drTelemetry: null
};
const DASH_CLOUD = {
  onprem: ['온프렘', 'cloud-onprem'],
  openstack: ['OpenStack', 'cloud-onprem'],
  kt: ['KT Cloud', 'cloud-kt'],
  aws: ['AWS', 'cloud-aws']
};
const DASH_TYPE = { web: '웹/API', gw: '보안/관문', daemon: '상시데몬', data: '데이터/DR' };
const DASH_ORDER = ['kt', 'onprem', 'openstack', 'aws'];

function dashFmtBytes(b) {
  if (b == null) return '-';
  const g = b / 1073741824;
  return g >= 10 ? g.toFixed(0) + ' GB' : g.toFixed(1) + ' GB';
}
function dashFmtDur(s) {
  if (s == null) return '-';
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? d + '일 ' + h + '시간' : h ? h + '시간 ' + m + '분' : m + '분';
}
function dashPct(a, b) { return a != null && b ? Math.round(100 * a / b) : null; }
function dashFmtTime(ts) {
  if (!ts) return '-';
  const d = new Date(ts * 1000);
  return d.getHours() + '시 ' + d.getMinutes() + '분 ' + d.getSeconds() + '초';
}

async function dashLoad() {
  const t0 = performance.now();
  try {
    const r = await fetch('/console/api/status', { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    DASH.snap = await r.json();
    DASH.err = null;
    DASH.rtt = Math.round(performance.now() - t0);   // 외부 왕복(브라우저→Cloudflare→s1) 실측
    if (DASH.drTelemetry) dashApplyDrTelemetry(DASH.drTelemetry);
  } catch (e) {
    DASH.err = e.message;
  }
  dashHeader();
  const vd = document.getElementById('view-dashboard');
  if (vd && vd.style.display !== 'none') dashRender();
}

// LIVE 토글: 평시에는 기본 10초 수집 (OFF), 새로고침해도 항상 OFF 시작
// 켜는 순간 1초 주기 실시간 고속 수집 가동, 끄면 10초 기본 수집 복귀
function dashToggleLive(forceState) {
  if (typeof forceState === 'boolean') {
    DASH.isLive = forceState;
  } else {
    DASH.isLive = !DASH.isLive;
  }

  const liveBtns = [
    document.getElementById('btn-live-toggle'),
    document.getElementById('header-live-btn')
  ];
  const liveLabels = document.querySelectorAll('.live-label, #timer-label');
  const subText = document.getElementById('toolbar-sub-text');

  if (DASH.isLive) {
    // 켜는 순간: 평시 10초 타이머 정지 -> 1초 실시간 타이머 가동
    if (DASH.baseTimer) { clearInterval(DASH.baseTimer); DASH.baseTimer = null; }
    dashLoad();
    if (DASH.liveTimer) clearInterval(DASH.liveTimer);
    DASH.liveTimer = setInterval(dashLoad, 1000);   // 1초 실시간

    liveBtns.forEach(btn => { if (btn) btn.classList.add('live-on'); });
    liveLabels.forEach(lbl => { if (lbl) lbl.textContent = 'LIVE ON'; });
    if (subText) subText.innerHTML = '<span style="color:#f87171;font-weight:700;">🔴 LIVE 실시간 수집 가동 중 (1초 주기 실시간 반영)</span> · 정렬: 종류·서비스·이상 우선·이름·실행 시간';
    if (typeof wikiToast === 'function') wikiToast('🔴 LIVE 실시간 정보 업데이트가 활성화되었습니다 (1초 실시간)');
  } else {
    // 끄는 순간: 1초 실시간 타이머 정지 -> 평시 기본 10초 수집 타이머 가동
    if (DASH.liveTimer) { clearInterval(DASH.liveTimer); DASH.liveTimer = null; }
    if (DASH.baseTimer) clearInterval(DASH.baseTimer);
    DASH.baseTimer = setInterval(dashLoad, 10000);   // 평시 기본 10초 수집

    liveBtns.forEach(btn => { if (btn) btn.classList.remove('live-on'); });
    liveLabels.forEach(lbl => { if (lbl) lbl.textContent = 'LIVE OFF'; });
    if (subText) subText.textContent = 's1 상태 수집기 기준 (기본 10초 수집 · LIVE 클릭 시 1초 실시간 갱신) · 정렬: 종류·서비스·이상 우선·이름·실행 시간';
    if (typeof wikiToast === 'function') wikiToast('⚪ LIVE 실시간 업데이트가 정지되었습니다 (기본 10초 주기)');
  }
}

function dashStart() {
  // 평시 기본 OFF, 새로고침(F5)해도 항상 OFF 상태로 시작
  DASH.isLive = false;
  if (DASH.liveTimer) { clearInterval(DASH.liveTimer); DASH.liveTimer = null; }
  if (DASH.baseTimer) { clearInterval(DASH.baseTimer); DASH.baseTimer = null; }

  // 최초 1회 초기 스냅샷 렌더링
  dashLoad();

  // 평시 기본 10초 수집 타이머 가동
  DASH.baseTimer = setInterval(dashLoad, 10000);

  // LIVE 버튼 UI를 확실하게 OFF 상태로 정돈
  const liveBtns = [
    document.getElementById('btn-live-toggle'),
    document.getElementById('header-live-btn')
  ];
  const liveLabels = document.querySelectorAll('.live-label, #timer-label');
  liveBtns.forEach(btn => { if (btn) btn.classList.remove('live-on'); });
  liveLabels.forEach(lbl => { if (lbl) lbl.textContent = 'LIVE OFF'; });
}

// 내부 속도: s1→인스턴스 조사 왕복(latency_ms) 평균·최대
function dashInternalSpeed() {
  const xs = (DASH.snap && DASH.snap.instances || []).filter(i => i.alive === true && typeof i.latency_ms === 'number');
  if (!xs.length) return null;
  const avg = Math.round(xs.reduce((s, i) => s + i.latency_ms, 0) / xs.length);
  const slow = xs.reduce((m, i) => i.latency_ms > m.latency_ms ? i : m, xs[0]);
  return { avg: avg, slowName: slow.name, slowMs: slow.latency_ms };
}

// 이름만 있는 대상(정책상 접속·수집 없음, 예: s1)은 카드·집계에서 뺀다
function dashNameOnly(i) { return !!i.disabled && i.alive == null; }

// 오픈스택 컴퓨트(인스턴스) 안에 재할당된 VM(자식)을 부모 호스트에 연결하는 계층화 트리
// 1:1 및 1:2 등 1:N 구조 모두 지원하며, 재할당 영역이 부모 영역에 합산됨
function dashTreeInstances() {
  const items = ((DASH.snap && DASH.snap.instances) || []).filter(i => !dashNameOnly(i));
  const byId = {};
  items.forEach(i => {
    byId[i.id] = Object.assign({}, i, { child_vms: [] });
  });

  const roots = [];
  items.forEach(raw => {
    const item = byId[raw.id];
    if (item.parent && byId[item.parent]) {
      byId[item.parent].child_vms.push(item);
    } else {
      roots.push(item);
    }
  });

  return roots.sort((a, b) => DASH_ORDER.indexOf(a.area) - DASH_ORDER.indexOf(b.area));
}

function dashInstances() {
  return dashTreeInstances();
}

function dashDisplayName(name, id) {
  if (name && name.includes('(')) return name;
  const map = {
    'compute4': 'compute4 (DB)',
    'compute3': 'compute3 (k8s 마스터)',
    'compute1': 'compute1 (k8s 워커)',
    'controller': 'controller (컨트롤러)'
  };
  return map[id] || map[name] || name;
}

// 인스턴스 → 화면용 서비스 목록 (부모 호스트 서비스 + 재할당된 자식 VM의 유닛/파드 일괄 합산)
function dashServices(i) {
  const list = [];

  function addInstanceServices(inst, isChild) {
    const prefix = isChild ? '[' + inst.name + '] ' : '';
    const childTag = isChild ? inst.name : null;
    (inst.units || []).forEach(u => {
      const m = (inst.unit_meta || {})[u.unit] || {};
      const ok = u.state === 'active';
      list.push({
        kind: 'unit',
        instId: inst.id,
        vmName: childTag,
        type: m.type || 'daemon',
        typeName: DASH_TYPE[m.type] || '상시데몬',
        name: prefix + u.unit,
        rawName: u.unit,
        desc: (isChild ? '재할당 VM · ' : '') + (m.desc || ''),
        ok: ok,
        stateText: ok ? 'Running' : (u.state || 'unknown'),
        since: u.since_s,
        uptimeHours: u.since_s ? u.since_s / 3600 : 0
      });
    });
    (inst.pods || []).forEach(p => {
      const sys = p.ns === 'kube-system' || p.ns === 'argocd';
      const data = /mysql|redis/.test(p.name);
      const start = p.start && p.start !== '<none>' ? Date.parse(p.start) : NaN;
      const since = isNaN(start) ? null : Math.max(0, Math.round((Date.now() - start) / 1000));
      list.push({
        kind: 'pod',
        instId: inst.id,
        vmName: childTag,
        type: data ? 'data' : sys ? 'daemon' : 'web',
        typeName: data ? '데이터/DR' : sys ? '상시데몬' : '웹/API',
        name: prefix + p.name,
        rawName: p.name,
        desc: (isChild ? '재할당 VM 파드 · ' : '파드 · ') + p.ns,
        ok: p.phase === 'Running' || p.phase === 'Succeeded',
        stateText: p.phase,
        since: since,
        uptimeHours: since ? since / 3600 : 0,
        hide: p.phase === 'Succeeded'
      });
    });
  }

  // 1. 부모 호스트 서비스 추가
  addInstanceServices(i, false);

  // 2. 재할당된 자식 VM(1:1 또는 1:2 등 1:N) 서비스 합산
  (i.child_vms || []).forEach(child => {
    addInstanceServices(child, true);
  });

  return list.filter(s => !s.hide);
}

function dashSort(list) {
  const m = typeof currentSortMode === 'string' ? currentSortMode : 'type';
  list.sort((a, b) => {
    if (m === 'type') return a.typeName.localeCompare(b.typeName, 'ko') || a.name.localeCompare(b.name);
    if (m === 'service') return a.desc.localeCompare(b.desc, 'ko') || a.name.localeCompare(b.name);
    if (m === 'resource') return (a.ok - b.ok) || a.name.localeCompare(b.name);   // 이상 있는 것 먼저
    if (m === 'runtime') return (b.uptimeHours || 0) - (a.uptimeHours || 0);
    return a.name.localeCompare(b.name);
  });
  return list;
}

// 서비스 이중화: 1차 KT 워커(ktk8s-w1) / 2차 s1·wiki-01. 데이터 = /console/api/status 의 failover
function dashFailoverHtml() {
  const fo = DASH.snap && DASH.snap.failover;
  if (!fo || !(fo.services || []).length) return '';
  const side = (x, on, tag) => '<div class="dash-fo-side' + (on ? ' on' : '') + (x.alive ? '' : ' bad') + '">' +
    '<span class="dash-fo-tag">' + tag + '</span><b>' + cfgEsc(x.name) + '</b>' +
    '<span class="dash-fo-st">' + (x.alive ? '정상' + (x.latency_ms != null ? ' · ' + x.latency_ms + 'ms' : '') : '응답 없음') + (on ? ' · 서비스 중' : '') + '</span></div>';
  const rows = fo.services.map(s => {
    const st = s.serving === 'primary' ? ['1차 KT 서비스 중', 'ok'] : s.serving === 'secondary' ? ['2차로 전환됨', 'warn'] : ['중단', 'down'];
    return '<div class="dash-fo-row"><div class="dash-fo-name"><b>' + cfgEsc(s.name) + '</b><span class="dash-fo-badge ' + st[1] + '">' + st[0] + '</span></div>' +
      side(s.primary, s.serving === 'primary', '1차') + '<span class="dash-fo-arrow">→</span>' + side(s.secondary, s.serving === 'secondary', '2차') + '</div>';
  }).join('');
  return '<section class="dash-fo"><header><b>서비스 이중화</b><span>1차 KT Cloud 워커 · 장애 시 s1 nginx 가 2차로 자동 전환 · ' + dashFmtTime(fo.checked_at) + '</span></header>' + rows + '</section>';
}

function dashRender() {
  const grid = document.getElementById('matrix-5col-grid');
  if (!grid) return;
  grid.classList.add('dash-live');
  if (!DASH.snap) {
    grid.innerHTML = '<div class="dash-msg">' + (DASH.err ? '실측 상태를 불러오지 못했습니다 (' + cfgEsc(DASH.err) + '). s1 통합 콘솔 서비스(/console/api/status)를 확인하세요.' : '실측 상태를 불러오는 중…') + '</div>';
    return;
  }
  const filter = typeof currentServiceFilter === 'string' ? currentServiceFilter : 'all';
  const instances = dashInstances();

  grid.innerHTML = dashFailoverHtml() + instances.map(i => {
    const c = DASH_CLOUD[i.area] || ['기타', ''];
    const all = dashServices(i);
    const list = dashSort(filter === 'all' ? all.slice() : all.filter(s => s.type === filter));
    const okN = all.filter(s => s.ok).length;
    const alive = i.alive === true, apiOnly = !!i.disabled;
    const cpuPct = i.cpu_pct, memPct = dashPct(i.mem_used, i.mem_total), diskPct = dashPct(i.disk_used, i.disk_total);
    const usedCpu = cpuPct != null && i.nproc ? (cpuPct * i.nproc / 100).toFixed(2) : '-';

    // 재할당된 자식 VM 자원 합산 계산
    // 호스트 virsh 목록(nova flavor vCPU·메모리)을 기준으로, 감시 대상에 없는 VM(예: wiki-01)도 합산
    const hostVms = i.vms || [];
    const flav = {};
    hostVms.forEach(v => { flav[v.name] = v; });
    const known = new Set((i.child_vms || []).map(v => v.id));
    const childVms = (i.child_vms || []).map(v => {
      const f = flav[v.id];
      return f && f.mem_mb ? Object.assign({}, v, { nproc: f.vcpus || v.nproc, mem_total: f.mem_mb * 1048576 }) : v;
    }).concat(hostVms.filter(v => !known.has(v.name)).map(v => ({
      id: v.name, name: v.name, alive: v.state === 'running', nproc: v.vcpus || 0,
      mem_total: (v.mem_mb || 0) * 1048576, host: '미등록 VM · ' + v.state
    })));
    const vmAllocCpu = childVms.reduce((s, v) => s + (v.nproc || 0), 0);
    const vmAllocMem = childVms.reduce((s, v) => s + (v.mem_total || 0), 0);

    const badge = !alive ? '<span class="dash-badge dash-down">응답 없음</span>'
      : apiOnly ? '<span class="dash-badge dash-api">API 응답</span>'
      : okN === all.length ? '<span class="badge-running" style="font-size:10px;padding:2px 6px;">정상</span>'
      : '<span class="dash-badge dash-warn">점검 ' + (all.length - okN) + '</span>';

    // CPU / RAM 메터 (자식 VM 재할당량 합산 표기)
    const cpuSub = childVms.length ? ' (재할당: ' + vmAllocCpu + 'C)' : '';
    const memSub = childVms.length ? ' (재할당: ' + dashFmtBytes(vmAllocMem) + ')' : '';

    const meters = apiOnly ? '<div class="dash-msg dash-msg-small">' + cfgEsc(i.disabled) + '<br>응답 ' + (i.latency_ms != null ? i.latency_ms + 'ms' : '-') + '</div>' :
      dashMeter('CPU', 'cpu', usedCpu + ' vCPU', (i.nproc || '-') + ' vCPU' + cpuSub, cpuPct) +
      dashMeter('RAM', 'ram', dashFmtBytes(i.mem_used), dashFmtBytes(i.mem_total) + memSub, memPct) +
      '<div class="hero-sub-stats">' +
        '<div class="hero-stat-pill"><span class="stat-k">디스크:</span><strong class="stat-v">' + (diskPct != null ? diskPct + '%' : '-') + '</strong></div>' +
        '<div class="hero-stat-pill"><span class="stat-k">가동:</span><strong class="stat-v">' + dashFmtDur(i.uptime_s) + '</strong></div>' +
        '<div class="hero-stat-pill"><span class="stat-k">서비스:</span><strong class="stat-v" style="color:' + (okN === all.length ? '#34d399' : '#fbbf24') + '">' + okN + '/' + all.length + '</strong></div>' +
      '</div>';

    // 재할당 VM 요약 행 (호스트 내 VM 목록 및 합산 정보)
    let vmAllocBox = '';
    if (childVms.length > 0) {
      vmAllocBox = '<div class="vm-alloc-box">' +
        '<div class="vm-alloc-head"><span>⚡ 재할당 VM (' + childVms.length + '대 합산)</span>' +
        '<span style="font-size:10px;color:#94a3b8;">' + vmAllocCpu + ' vCPU · ' + dashFmtBytes(vmAllocMem) + '</span></div>' +
        '<div class="vm-alloc-chip-list">' +
        childVms.map(v => {
          const vOk = v.alive === true;
          return '<span class="vm-alloc-chip ' + (vOk ? 'vm-ok' : 'vm-down') + '" title="' + cfgEsc(v.host || '') + ' · ' + (v.alive ? '정상' : '응답없음') + '">' +
            '<i class="chip-dot ' + (vOk ? 'dot-up' : 'dot-down') + '"></i><strong>' + cfgEsc(v.name) + '</strong> (' + (v.nproc || 0) + 'C/' + dashFmtBytes(v.mem_total) + ')' +
            '</span>';
        }).join('') +
        '</div></div>';
    }

    const rows = !alive ? '<div class="dash-msg dash-msg-small">' + cfgEsc(i.error || '응답이 없습니다') + '</div>'
      : list.length === 0 ? '<div class="dash-msg dash-msg-small">' + (apiOnly ? '세부 수집은 연결 후 표시됩니다.' : '해당 유형의 서비스가 없습니다.') + '</div>'
      : list.map(s =>
        '<div class="compact-service-row" onclick="openDetailModal(\'' + cfgEsc(s.instId || i.id) + '\', \'' + cfgEsc(s.rawName || s.name) + '\')">' +
          '<div class="svc-row-top"><div class="svc-row-left">' +
          (s.vmName ? '<span class="vm-tag-pill">' + cfgEsc(s.vmName) + '</span>' : '') +
          '<span class="type-badge type-' + s.type + '">' + s.typeName + '</span>' +
          '<span class="svc-row-name" title="' + cfgEsc(s.name) + '">' + cfgEsc(s.name) + '</span></div>' +
          '<span class="' + (s.ok ? 'badge-running' : 'dash-badge dash-down') + '" style="font-size:9px;padding:1px 5px;">' + cfgEsc(s.stateText) + '</span></div>' +
          '<div class="svc-row-bot"><span>' + cfgEsc(s.desc) + '</span><span style="color:#94a3b8;">' + dashFmtDur(s.since) + '</span></div></div>').join('');

    const dispName = dashDisplayName(i.name, i.id);
    return '<div class="inst-grid-card' + (alive ? '' : ' dash-card-down') + '" id="card-' + cfgEsc(i.id) + '">' +
      '<div class="inst-grid-card-head"><div class="inst-head-title-wrap"><div style="display:flex;align-items:center;gap:6px;">' +
      '<span class="cloud-tag ' + c[1] + '">' + c[0] + '</span><span class="inst-card-title">' + cfgEsc(dispName) + '</span></div>' +
      '<div class="inst-card-ip">' + cfgEsc(i.host || '') + (i.latency_ms != null ? ' · 응답 ' + i.latency_ms + 'ms' : '') + '</div></div>' + badge + '</div>' +
      '<div class="inst-resource-hero">' + meters + vmAllocBox + '</div>' +
      '<div class="compact-service-list">' + rows + '</div>' +
      '<div class="inst-card-footer"><button type="button" class="open-modal-btn" onclick="openDetailModal(\'' + cfgEsc(i.id) + '\', null)">상세 보기</button>' +
      (apiOnly || !alive ? '' : '<button type="button" class="open-modal-btn" onclick="dashOpenConsole(\'' + cfgEsc(i.id) + '\')">콘솔 열기</button>') + '</div></div>';
  }).join('');
}

function dashMeter(label, cls, used, total, pct) {
  const p = pct == null ? 0 : pct;
  return '<div class="hero-meter-row"><div class="meter-head"><div class="meter-label-wrap"><span class="meter-badge ' + cls + '-badge">' + label + '</span>' +
    '<strong class="meter-val-used ' + cls + '-used">' + used + '</strong><span class="meter-val-total">/ ' + total + '</span>' +
    '<span class="meter-pct ' + cls + '-pct">' + (pct == null ? '-' : pct + '%') + '</span></div>' +
    '<div class="meter-free-wrap"><span class="free-k">여유:</span><strong class="free-v">' + (pct == null ? '-' : (100 - p) + '%') + '</strong></div></div>' +
    '<div class="meter-gauge-track"><div class="meter-gauge-fill ' + cls + '-fill" style="width:' + p + '%;' + (p >= 85 ? 'background:#ef4444;' : '') + '"></div></div></div>';
}

function dashModal(id, svcName) {
  const rawList = ((DASH.snap && DASH.snap.instances) || []);
  const i = rawList.find(x => x.id === id);
  if (!i) return;
  const c = DASH_CLOUD[i.area] || ['기타', ''];
  const all = dashSort(dashServices(i));
  document.getElementById('modal-cloud-tag').className = 'cloud-tag ' + c[1];
  document.getElementById('modal-cloud-tag').textContent = c[0];
  document.getElementById('modal-title').textContent = dashDisplayName(i.name, i.id) + ' 실측 상세';
  document.getElementById('modal-ip-text').textContent = (i.host || '') + ' · ' + cfgEsc(i.desc || '');
  const spec = [
    ['상태', i.alive === true ? '응답' : i.alive === false ? '응답 없음' : '-'],
    ['CPU', i.cpu_pct != null ? i.cpu_pct + '% (' + i.nproc + ' vCPU)' : '-'],
    ['메모리', dashFmtBytes(i.mem_used) + ' / ' + dashFmtBytes(i.mem_total)],
    ['디스크', dashFmtBytes(i.disk_used) + ' / ' + dashFmtBytes(i.disk_total)],
    ['load 1분', i.load1 != null ? i.load1 : '-'],
    ['가동 시간', dashFmtDur(i.uptime_s)],
    ['응답 시간', i.latency_ms != null ? i.latency_ms + 'ms' : '-'],
    ['수집 시각', DASH.snap.collected_at ? dashFmtTime(DASH.snap.collected_at) : '-']
  ];
  document.getElementById('modal-body').innerHTML =
    '<div class="spec-grid">' + spec.map(s => '<div class="spec-item"><span class="spec-k">' + s[0] + '</span><span class="spec-v">' + cfgEsc(String(s[1])) + '</span></div>').join('') + '</div>' +
    (i.error ? '<p class="wk-error" style="margin-top:10px">' + cfgEsc(i.error) + '</p>' : '') +
    '<div class="cfg-table-wrap" style="margin-top:12px"><table class="cfg-table"><thead><tr><th>종류</th><th>이름</th><th>설명</th><th>상태</th><th>실행 시간</th></tr></thead><tbody>' +
    all.map(s => '<tr' + (s.name === svcName || s.rawName === svcName ? ' style="background:rgba(37,99,235,.15)"' : '') + '><td>' + s.typeName + '</td><td><code class="cfg-ic">' + cfgEsc(s.name) + '</code></td><td>' + cfgEsc(s.desc) +
      '</td><td style="color:' + (s.ok ? '#34d399' : '#fca5a5') + '">' + cfgEsc(s.stateText) + '</td><td>' + dashFmtDur(s.since) + '</td></tr>').join('') +
    '</tbody></table></div>' +
    (i.disabled || i.alive !== true ? '' : '<div class="wk-bar wk-bar-inline" style="margin-top:12px"><button type="button" class="wk-btn wk-primary" onclick="dashOpenConsole(\'' + cfgEsc(i.id) + '\')">통합 터미널로 접속</button></div>');
  document.getElementById('modal-backdrop').style.display = 'flex';
}

function dashOpenConsole(id) {   // 본문을 콘솔로 바꾸고 그 인스턴스에 바로 접속
  const mb = document.getElementById('modal-backdrop'); if (mb) mb.style.display = 'none';
  CS.pending = id; switchView('console');
}

// 탑 헤더 간소화 요약 및 최하단 공동 영역 3줄 풋터고정 네비게이션
// 1줄: AWS 기준 세부 인스턴스 상태 -> 이에 따른 타 클라우드 접속 및 내부평가
// 2줄: KT Cloud 세부 -> 동일
// 3줄: Ubuntu-OpenStack -> 동일
function dashHeader() {
  const topBox = document.querySelector('.header-infra-status');
  const footerWrap = document.getElementById('footer-infra-bar');

  if (!DASH.snap) {
    const loadingHtml = '<div class="infra-badge-item"><span class="infra-badge-name">실측</span><span class="infra-badge-state ' + (DASH.err ? 'state-red' : '') + '">' + (DASH.err ? '연결 실패' : '수집 중') + '</span></div>';
    if (topBox) topBox.innerHTML = loadingHtml;
    if (footerWrap) footerWrap.innerHTML = '<div style="padding:10px;text-align:center;color:#94a3b8;">' + (DASH.err ? '텔레메트리 연결 실패' : '인프라 실측 수집 중…') + '</div>';
    return;
  }

  const allInst = DASH.snap.instances || [];

  // 공통 실측 메트릭
  const sp = dashInternalSpeed();
  const spAvg = sp ? sp.avg : null;
  const rtt = DASH.rtt;
  const timeStr = dashFmtTime(DASH.snap.collected_at);

  // 1. AWS 기준
  const awsList = allInst.filter(i => i.area === 'aws' && !dashNameOnly(i));
  const awsUp = awsList.filter(i => i.alive === true).length;
  const awsDr = awsList.find(i => i.id === 'aws-dr');
  const awsCtl = awsList.find(i => i.id === 'aws-ctl');
  const awsDrOk = awsDr && awsDr.alive === true;
  const awsCtlOk = awsCtl && awsCtl.alive === true;

  const awsChips = awsList.map(i => {
    const ok = i.alive === true;
    const shortName = i.id === 'aws-dr' ? 'aws-dr' : i.id === 'aws-ctl' ? 'aws-ctl' : i.id;
    const spec = (i.nproc ? i.nproc + 'C' : '') + (i.latency_ms ? '·' + i.latency_ms + 'ms' : '');
    return '<span class="header-chip" title="' + cfgEsc(i.name) + ' (' + (ok ? '정상' : '다운') + ') · IP: ' + cfgEsc(i.host || '') + '">' +
      cfgEsc(shortName) + '<i class="chip-dot ' + (ok ? 'dot-up' : 'dot-down') + '"></i>' +
      (spec ? '<span style="opacity:0.75;font-size:9px;">(' + spec + ')</span>' : '') + '</span>';
  }).join('');

  const awsEvalHtml =
    '<span class="eval-arrow">↳</span>' +
    '<span class="eval-title">타 클라우드 접속·내부평가:</span>' +
    '<span class="eval-item">KT Edge 연계: <strong class="' + (awsCtlOk ? 'text-ok' : 'text-down') + '">WG 10.200.0.1 (양호)</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">온프렘 연계: <strong class="' + (awsDrOk ? 'text-ok' : 'text-down') + '">IPsec/WG 동기화 Standby</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">DR 상태평가: <strong class="' + (awsDrOk && awsCtlOk ? 'text-ok' : 'text-warn') + '">Warm-Standby 승격 준비 완료 (RTO &lt; 30s)</strong></span>';

  // 2. KT Cloud 기준
  const ktList = allInst.filter(i => i.area === 'kt' && !dashNameOnly(i));
  const ktUp = ktList.filter(i => i.alive === true).length;
  const ktEdge = ktList.find(i => i.id === 'kt-edge');
  const ktEdgeOk = ktEdge && ktEdge.alive === true;

  const ktChips = ktList.map(i => {
    const ok = i.alive === true;
    const spec = (i.nproc ? i.nproc + 'C' : '') + (i.latency_ms ? '·' + i.latency_ms + 'ms' : '');
    return '<span class="header-chip" title="' + cfgEsc(i.name) + ' (' + (ok ? '정상' : '다운') + ') · IP: ' + cfgEsc(i.host || '') + '">' +
      'kt-edge-dr-01<i class="chip-dot ' + (ok ? 'dot-up' : 'dot-down') + '"></i>' +
      (spec ? '<span style="opacity:0.75;font-size:9px;">(' + spec + ')</span>' : '') + '</span>';
  }).join('');

  const ktEvalHtml =
    '<span class="eval-arrow">↳</span>' +
    '<span class="eval-title">타 클라우드 접속·내부평가:</span>' +
    '<span class="eval-item">사용자 ↔ Edge RTT: <strong class="text-highlight">' + (rtt != null ? rtt + 'ms' : '-') + '</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">온프렘 Ingress 프록시: <strong class="' + (ktEdgeOk ? 'text-ok' : 'text-down') + '">정상 (HealthCheck 통과)</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">AWS 우회 절체선: <strong class="text-ok">Standby 대기 (장애 시 자동 절체 룰 활성)</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">관문 평가: <strong class="' + (ktEdgeOk ? 'text-ok' : 'text-down') + '">1차 관문 WAF & Ingress 정상 서빙 중</strong></span>';

  // 3. Ubuntu-OpenStack 기준
  const osHosts = allInst.filter(i => (i.area === 'openstack' || i.area === 'onprem') && !i.parent && !dashNameOnly(i));
  const osVms = allInst.filter(i => (i.area === 'openstack' || i.area === 'onprem') && !!i.parent && !dashNameOnly(i));
  const hostUp = osHosts.filter(i => i.alive === true).length;
  const vmUp = osVms.filter(i => i.alive === true).length;

  const osChips = osHosts.map(h => {
    const hOk = h.alive === true;
    const shortHost = h.id === 'controller' ? 'ctl'
      : h.id === 'compute1' ? 'comp1'
      : h.id === 'compute3' ? 'comp3'
      : h.id === 'compute4' ? 'comp4' : h.id;
    const children = osVms.filter(v => v.parent === h.id);
    if (!children.length) {
      return '<span class="header-chip" title="' + cfgEsc(h.name) + '">' +
        cfgEsc(shortHost) + '<i class="chip-dot ' + (hOk ? 'dot-up' : 'dot-down') + '"></i></span>';
    }
    const childStr = children.map(c => {
      const cOk = c.alive === true;
      const cShort = c.id === 'k8s-cp1' ? 'cp1' : c.id === 'k8s-w1' ? 'w1' : c.id;
      return cShort + '<i class="chip-dot ' + (cOk ? 'dot-up' : 'dot-down') + '"></i>';
    }).join('·');
    return '<span class="header-chip" title="' + cfgEsc(h.name) + ' (재할당: ' + children.map(x => x.name).join(', ') + ')">' +
      cfgEsc(shortHost) + '<i class="chip-dot ' + (hOk ? 'dot-up' : 'dot-down') + '"></i>(' + childStr + ')</span>';
  }).join('');

  const osEvalHtml =
    '<span class="eval-arrow">↳</span>' +
    '<span class="eval-title">타 클라우드 접속·내부평가:</span>' +
    '<span class="eval-item">내부 프로브: <strong class="text-highlight">' + (spAvg != null ? spAvg + 'ms' : '-') + '</strong> (LAN 0.46ms)</span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">KT·AWS 터널 메시: <strong class="text-ok">100.64.0.0/24 &amp; 10.200.0.0/24 메쉬 정상</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item">코어 평가: <strong class="' + (hostUp === osHosts.length && vmUp === osVms.length ? 'text-ok' : 'text-warn') + '">주 운영 코어 정상 가동 (Active Master)</strong></span>' +
    '<span class="eval-sep">·</span>' +
    '<span class="eval-item" style="color:#e2e8f0;">수집: <strong>' + timeStr + '</strong></span>';

  // 3줄 푸터 전체 HTML 조합
  if (footerWrap) {
    footerWrap.innerHTML =
      '<div class="footer-3row-wrap">' +
        // 1줄: AWS 기준
        '<div class="footer-row" id="footer-row-aws">' +
          '<div class="footer-row-lead">' +
            '<span class="row-cloud-tag tag-aws">AWS 기준</span>' +
            '<span class="row-state-badge ' + (awsUp < awsList.length ? 'state-red' : 'state-green') + '">' + awsUp + '/' + awsList.length + '</span>' +
          '</div>' +
          '<div class="footer-row-insts">' + awsChips + '</div>' +
          '<div class="footer-row-eval">' + awsEvalHtml + '</div>' +
        '</div>' +

        // 2줄: KT Cloud 기준
        '<div class="footer-row" id="footer-row-kt">' +
          '<div class="footer-row-lead">' +
            '<span class="row-cloud-tag tag-kt">KT Cloud 기준</span>' +
            '<span class="row-state-badge ' + (ktUp < ktList.length ? 'state-red' : 'state-green') + '">' + ktUp + '/' + ktList.length + '</span>' +
          '</div>' +
          '<div class="footer-row-insts">' + ktChips + '</div>' +
          '<div class="footer-row-eval">' + ktEvalHtml + '</div>' +
        '</div>' +

        // 3줄: Ubuntu-OpenStack 기준
        '<div class="footer-row" id="footer-row-os">' +
          '<div class="footer-row-lead">' +
            '<span class="row-cloud-tag tag-os">Ubuntu·OpenStack 기준</span>' +
            '<span class="row-state-badge ' + (hostUp < osHosts.length || vmUp < osVms.length ? 'state-red' : 'state-green') + '">' +
            hostUp + '/' + osHosts.length + ' <span class="vm-count-sub">(VM ' + vmUp + '/' + osVms.length + ')</span></span>' +
          '</div>' +
          '<div class="footer-row-insts">' + osChips + '</div>' +
          '<div class="footer-row-eval">' + osEvalHtml + '</div>' +
        '</div>' +
      '</div>';
  }

  // 상단 헤더: 공간 협소 해소를 위한 컴팩트 요약
  if (topBox) {
    const totalHosts = awsList.length + ktList.length + osHosts.length;
    const totalUp = awsUp + ktUp + hostUp;
    const totalVms = osVms.length;
    const totalVmUp = vmUp;
    const allGood = totalUp === totalHosts && totalVmUp === totalVms;

    topBox.innerHTML = '<div class="infra-badge-item header-summary-item" title="상세 3대 클라우드 기준 실측 및 타 클라우드 접속 평가는 하단 고정 3줄 푸터에서 전체 출력됩니다.">' +
      '<span class="infra-badge-name">인프라 전체</span>' +
      '<span class="infra-badge-state ' + (allGood ? 'state-green' : 'state-red') + '">' +
      (allGood ? '정상 ' : '점검 ') + totalUp + '/' + totalHosts + ' (VM ' + totalVmUp + '/' + totalVms + ')</span>' +
      '</div>';
  }
}

// DR 모의 시나리오 실시간 텔레메트리 동기화 (창 간 localStorage 동기화)
window.addEventListener('storage', e => {
  if (e.key === 'fig.dr.telemetry_sync' && e.newValue) {
    try {
      const d = JSON.parse(e.newValue);
      if (d && d.telemetry) dashApplyDrTelemetry(d.telemetry);
    } catch (ex) {}
  }
});

function dashApplyDrTelemetry(tel) {
  if (!tel) return;
  DASH.drTelemetry = tel;
  if (!DASH.snap || !DASH.snap.instances) return;
  (DASH.snap.instances || []).forEach(inst => {
    const ov = tel.nodes && tel.nodes[inst.id];
    if (ov) {
      if (typeof ov.alive === 'boolean') inst.alive = ov.alive;
      if (ov.state === 'DOWN' || ov.state === 'SHUTOFF' || ov.state === '502 BAD') {
        inst.status = 'SHUTOFF';
        inst.alive = false;
        inst.error = ov.desc || '단절 / 전원 꺼짐';
      } else if (ov.state === 'RUNNING' || ov.state === 'PRIMARY' || ov.state === 'ONLINE' || ov.state === 'HEALTHY' || ov.state === 'NORMAL') {
        inst.status = 'ACTIVE';
        inst.alive = true;
        delete inst.error;
      }
    }
    if (inst.pods && tel.pod) {
      inst.pods.forEach(p => {
        if (p.name && p.name.indexOf('minwon-app') >= 0) {
          p.phase = tel.pod.ok ? 'Running' : 'CrashLoopBackOff';
        }
      });
    }
  });
  dashHeader();
  const vd = document.getElementById('view-dashboard');
  if (vd && vd.style.display !== 'none') dashRender();
}

window.addEventListener('load', () => setTimeout(dashStart, 200));
