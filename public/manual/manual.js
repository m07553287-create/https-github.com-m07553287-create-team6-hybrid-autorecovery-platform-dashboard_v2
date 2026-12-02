// Hallmark Wayfind Manual — Real Screenshot Callout Overlay + Tab Switcher + Two-Way Sync
(function () {
  var FALLBACK_COORDS = {
    '01-overview-nav.png': [
      { id: 1, box: { left: 85.28, top: 1.28, width: 4.96, height: 3.11 }, pin: { x: 85.28, y: 4.39 } },
      { id: 2, box: { left: 0.69, top: 18.67, width: 20.76, height: 13.33 }, pin: { x: 2.0, y: 18.67 } },
      { id: 3, box: { left: 0.69, top: 68.48, width: 20.76, height: 31.52 }, pin: { x: 2.0, y: 68.48 } },
      { id: 4, box: { left: 26.11, top: 7.56, width: 71.39, height: 4.56 }, pin: { x: 26.11, y: 7.56 } }
    ],
    '02-area-builder.png': [
      { id: 1, box: { left: 90.43, top: 11.97, width: 5.89, height: 2.56 }, pin: { x: 90.43, y: 11.97 } },
      { id: 2, box: { left: 28.06, top: 18.85, width: 67.5, height: 2.56 }, pin: { x: 28.06, y: 18.85 } },
      { id: 3, box: { left: 87.35, top: 22.85, width: 7.44, height: 2.44 }, pin: { x: 87.35, y: 22.85 } },
      { id: 4, box: { left: 26.11, top: 5.78, width: 71.39, height: 4.56 }, pin: { x: 26.11, y: 5.78 } }
    ],
    '03-terminal-safety.png': [
      { id: 1, box: { left: 30.63, top: 31.69, width: 38.75, height: 5.33 }, pin: { x: 30.63, y: 31.69 } },
      { id: 2, box: { left: 31.74, top: 38.81, width: 36.53, height: 6.61 }, pin: { x: 31.74, y: 38.81 } },
      { id: 3, box: { left: 31.74, top: 50.08, width: 36.53, height: 10.44 }, pin: { x: 31.74, y: 50.08 } },
      { id: 4, box: { left: 59.92, top: 63.75, width: 8.34, height: 3.22 }, pin: { x: 59.92, y: 63.75 } }
    ],
    '04-guide-studio.png': [
      { id: 1, box: { left: 9.79, top: 14.44, width: 80.42, height: 5.89 }, pin: { x: 9.79, y: 14.44 } },
      { id: 2, box: { left: 10.9, top: 27.33, width: 37.92, height: 2.89 }, pin: { x: 10.9, y: 27.33 } },
      { id: 3, box: { left: 51.11, top: 25.67, width: 37.99, height: 18.33 }, pin: { x: 51.11, y: 25.67 } },
      { id: 4, box: { left: 74.45, top: 88.0, width: 14.51, height: 4.56 }, pin: { x: 74.45, y: 88.0 } }
    ],
    '05-wiki-editor.png': [
      { id: 1, box: { left: 27.15, top: 19.06, width: 69.31, height: 2.33 }, pin: { x: 27.15, y: 19.06 } },
      { id: 2, box: { left: 27.15, top: 22.5, width: 69.31, height: 2.89 }, pin: { x: 27.15, y: 22.5 } },
      { id: 3, box: { left: 27.15, top: 26.5, width: 69.31, height: 12.22 }, pin: { x: 27.15, y: 26.5 } },
      { id: 4, box: { left: 27.15, top: 39.83, width: 69.31, height: 4.56 }, pin: { x: 27.15, y: 39.83 } }
    ],
    '06-steps-and-zoom.png': [
      { id: 1, box: { left: 11.22, top: 23.44, width: 9.9, height: 3.78 }, pin: { x: 11.22, y: 23.44 } },
      { id: 2, box: { left: 2.71, top: 48.3, width: 18.75, height: 5.07 }, pin: { x: 2.71, y: 48.3 } },
      { id: 3, box: { left: 26.11, top: 14.11, width: 71.39, height: 2.67 }, pin: { x: 84.0, y: 15.44 } },
      { id: 4, box: { left: 26.11, top: 29.06, width: 71.39, height: 10.6 }, pin: { x: 26.11, y: 29.06 } }
    ]
  };

  function pinCoords(item) {
    var box = item.box || {};
    var left = typeof box.left === 'number' ? box.left : 10;
    var top = typeof box.top === 'number' ? box.top : 10;
    var width = typeof box.width === 'number' ? box.width : 10;
    var height = typeof box.height === 'number' ? box.height : 5;
    // Clamp inside 3.5..96.5% so 28px square pin plate never clips on container border
    var x = Math.min(96.5, Math.max(3.5, left));
    var y = top < 4 ? Math.min(96.5, Math.max(3.5, top + height)) : Math.min(96.5, Math.max(3.5, top));
    if (item.pin && item.pin.x > left + width * 0.7 && width > 50) {
      x = Math.min(96.5, Math.max(3.5, item.pin.x));
    }
    return { x: x, y: y };
  }

  function setStep(group, stepId) {
    var items = document.querySelectorAll('.route-list[data-route-group="' + group + '"] .route-item');
    items.forEach(function (it) {
      it.classList.toggle('is-active', String(it.getAttribute('data-step')) === String(stepId));
    });
    var stage = document.querySelector('.shot-stage[data-route-group="' + group + '"]');
    if (!stage) return;
    stage.querySelectorAll('.shot-box, .shot-pin').forEach(function (el) {
      el.classList.toggle('is-active', String(el.getAttribute('data-step')) === String(stepId));
    });
  }

  function mountOverlays(coordsMap) {
    document.querySelectorAll('.shot-stage[data-screen]').forEach(function (stage) {
      var screen = stage.getAttribute('data-screen');
      var group = stage.getAttribute('data-route-group');
      var items = coordsMap[screen] || FALLBACK_COORDS[screen];
      if (!items) return;

      stage.querySelectorAll('.shot-box, .shot-pin').forEach(function (n) { n.remove(); });
      items.forEach(function (item, idx) {
        var boxEl = document.createElement('div');
        boxEl.className = 'shot-box' + (idx === 0 ? ' is-active' : '');
        boxEl.setAttribute('data-step', String(item.id));
        boxEl.setAttribute('data-keep', '1');
        boxEl.style.left = item.box.left + '%';
        boxEl.style.top = item.box.top + '%';
        boxEl.style.width = item.box.width + '%';
        boxEl.style.height = item.box.height + '%';
        stage.appendChild(boxEl);

        var pos = pinCoords(item);
        var pin = document.createElement('button');
        pin.type = 'button';
        pin.className = 'shot-pin' + (idx === 0 ? ' is-active' : '');
        pin.setAttribute('data-step', String(item.id));
        pin.setAttribute('data-keep', '1');
        pin.setAttribute('aria-label', item.id + '번 위치 강조');
        pin.style.left = pos.x + '%';
        pin.style.top = pos.y + '%';
        pin.textContent = String(item.id);
        pin.addEventListener('click', function () {
          if (group) {
            setStep(group, item.id);
            var targetBtn = document.querySelector('.route-list[data-route-group="' + group + '"] .route-item[data-step="' + item.id + '"] .route-trigger');
            if (targetBtn) targetBtn.focus({ preventScroll: true });
          } else {
            stage.querySelectorAll('.shot-box, .shot-pin').forEach(function (el) {
              el.classList.toggle('is-active', String(el.getAttribute('data-step')) === String(item.id));
            });
          }
        });
        stage.appendChild(pin);
      });
    });
  }

  function initRouteLists() {
    document.querySelectorAll('.route-list[data-route-group]').forEach(function (list) {
      var group = list.getAttribute('data-route-group');
      list.querySelectorAll('.route-item').forEach(function (item) {
        var stepId = item.getAttribute('data-step');
        var btn = item.querySelector('.route-trigger');
        item.addEventListener('click', function () { setStep(group, stepId); });
        if (btn) btn.addEventListener('focus', function () { setStep(group, stepId); });
      });
    });
  }

  function initSwitchers() {
    document.querySelectorAll('[data-switch]').forEach(function (sw) {
      var tabs = Array.prototype.slice.call(sw.querySelectorAll('[role="tab"]'));
      var panels = Array.prototype.slice.call(sw.querySelectorAll('[role="tabpanel"]'));
      function activate(idx) {
        tabs.forEach(function (t, i) {
          var on = i === idx;
          t.setAttribute('aria-selected', on ? 'true' : 'false');
          if (on) t.removeAttribute('tabindex');
          else t.setAttribute('tabindex', '-1');
        });
        panels.forEach(function (p, i) {
          p.hidden = i !== idx;
        });
      }
      tabs.forEach(function (tab, idx) {
        tab.addEventListener('click', function () { activate(idx); });
        tab.addEventListener('keydown', function (e) {
          if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            var next = e.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
            activate(next);
            tabs[next].focus();
          }
        });
      });
    });
  }

  function initSidebarNav() {
    var sidebarLinks = Array.prototype.slice.call(document.querySelectorAll('.sidebar-link'));
    var targets = [];
    sidebarLinks.forEach(function (link) {
      var href = link.getAttribute('href');
      if (href && href.startsWith('#')) {
        var el = document.querySelector(href);
        if (el) targets.push({ id: href.substring(1), el: el, link: link });
      }
    });

    // Check initial hash on page load
    var initialHash = window.location.hash;
    if (initialHash && initialHash.startsWith('#')) {
      var initialId = initialHash.substring(1);
      sidebarLinks.forEach(function (lnk) {
        var matches = lnk.getAttribute('href') === '#' + initialId;
        lnk.classList.toggle('is-active', matches);
      });
      var initEl = document.getElementById(initialId);
      if (initEl) {
        setTimeout(function () {
          initEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 120);
      }
    }

    if ('IntersectionObserver' in window && targets.length > 0) {
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            var activeId = entry.target.id;
            sidebarLinks.forEach(function (lnk) {
              var matches = lnk.getAttribute('href') === '#' + activeId;
              lnk.classList.toggle('is-active', matches);
            });
          }
        });
      }, { rootMargin: '-10% 0px -75% 0px', threshold: 0 });

      targets.forEach(function (t) { observer.observe(t.el); });
    }

    // Smooth scroll and mobile close on click
    sidebarLinks.forEach(function (link) {
      link.addEventListener('click', function (e) {
        var href = link.getAttribute('href');
        if (href && href.startsWith('#')) {
          var target = document.querySelector(href);
          if (target) {
            sidebarLinks.forEach(function (lnk) { lnk.classList.remove('is-active'); });
            link.classList.add('is-active');
            var sidebar = document.getElementById('manual-sidebar');
            var backdrop = document.getElementById('sidebar-backdrop');
            if (sidebar && sidebar.classList.contains('is-open')) {
              sidebar.classList.remove('is-open');
              if (backdrop) backdrop.classList.remove('is-open');
            }
          }
        }
      });
    });
  }

  function initMobileSidebar() {
    var toggleBtn = document.getElementById('sidebar-toggle');
    var sidebar = document.getElementById('manual-sidebar');
    var backdrop = document.getElementById('sidebar-backdrop');
    if (!toggleBtn || !sidebar) return;

    toggleBtn.addEventListener('click', function () {
      var isOpen = sidebar.classList.toggle('is-open');
      if (backdrop) backdrop.classList.toggle('is-open', isOpen);
    });

    if (backdrop) {
      backdrop.addEventListener('click', function () {
        sidebar.classList.remove('is-open');
        backdrop.classList.remove('is-open');
      });
    }
  }

  function initSidebarSearch() {
    var searchInput = document.getElementById('sidebar-search');
    if (!searchInput) return;
    searchInput.addEventListener('input', function () {
      var q = searchInput.value.trim().toLowerCase();
      var groups = document.querySelectorAll('.sidebar-group');
      groups.forEach(function (grp) {
        var links = grp.querySelectorAll('.sidebar-link');
        var anyVisible = false;
        links.forEach(function (lnk) {
          var txt = lnk.textContent.toLowerCase();
          var match = !q || txt.indexOf(q) !== -1;
          lnk.style.display = match ? 'flex' : 'none';
          if (match) anyVisible = true;
        });
        var title = grp.querySelector('.sidebar-group-title');
        if (title) title.style.display = anyVisible ? 'flex' : 'none';
      });
    });
  }

  /* ==========================================================================
     Integrated Presentation Deck Engine (Slide Mode)
     ========================================================================== */
  var TOTAL_SLIDES = 8;
  var currentSlide = 1;
  var currentViewMode = 'web'; // 'pt' | 'web'

  var DEMO_STEPS = {
    1: {
      badge: 'Step 1 / 4',
      title: '유형 및 대상 문서 선택',
      desc: '왼쪽 최상단 바에서 생성(create), 수정(update), 순서 편집(reorder) 중 작업 종류를 고르고, 대상 인스턴스(os-a, db-01 등)나 서비스 영역을 선택합니다.',
      code: '// 1. 유형 선택\nconst taskType = "reorder"; // [create | update | reorder]\nconst targetDoc = "area-03-dr-sync";\n\n// 선택된 인스턴스: kt-edge-01, os-a-k3s, db-01, aws-dr\nconsole.log("작업 범위 설정 완료: " + targetDoc);'
    },
    2: {
      badge: 'Step 2 / 4',
      title: '지침 전체 복사 (원클릭)',
      desc: '현재 열려 있는 인스턴스의 메타데이터, 허용 필드 규격, 비밀값 마스킹 규칙 및 예시 JSON이 포함된 완성형 AI 질의 프롬프트를 원클릭으로 클립보드에 복사합니다.',
      code: '[FIGTEAM 인프라 설정 표준 지침 v1]\n- 규격: fig-cfg-v1\n- 보안: 비밀값(비밀번호, 토큰, 프라이빗 키)은 반드시 *** 마스킹\n- 컨텍스트:\n  * 인스턴스: kt-edge-01 (10.100.1.10)\n  * 서비스: MySQL 8.4 GTID 복제 핸드셰이크\n- 요청: 복제 복구 순서를 L1 ➔ L2 ➔ L3 사다리 순으로 재정렬'
    },
    3: {
      badge: 'Step 3 / 4',
      title: '결과 붙여넣기 & 자동 Diff 검증',
      desc: 'AI(Claude, ChatGPT)가 반환한 마크다운 코드블록이나 raw JSON을 그대로 붙여넣습니다. 엔진이 자동으로 JSON을 추출하고, 비밀값 누락 검사와 변경사항 Diff 미리보기를 렌더링합니다.',
      code: '// 엔진 자동 추출 결과\n{\n  "schema": "fig-cfg-v1",\n  "op": "reorder",\n  "docId": "inst-5",\n  "steps": [\n    { "order": 1, "action": "k8s_pod_restart", "target": "minwon-app" },\n    { "order": 2, "action": "ansible_vm_heal", "target": "db-01" },\n    { "order": 3, "action": "orchestrator_promote_dr", "target": "aws-dr" }\n  ],\n  "validation": "PASS (비밀값 없음, 순서 멱등성 검증 완료)"\n}'
    },
    4: {
      badge: 'Step 4 / 4',
      title: '즉시 적용 및 Redis 서버 영속화',
      desc: '검증 통과를 확인한 뒤 [즉시 적용]을 클릭하면 백엔드 Wiki API(PUT /api/docs/{id})를 통해 Redis에 즉시 저장되며, 전체 팀원의 포털 화면에 실시간으로 순서가 동기화됩니다.',
      code: 'HTTP/1.1 200 OK\nContent-Type: application/json\n\n{\n  "status": "success",\n  "docId": "inst-5",\n  "version": 4,\n  "updatedAt": "2026-11-29T10:45:00+09:00",\n  "broadcast": "Redis PUB/SUB ➔ 팀 전원 실시간 반영 완료"\n}'
    }
  };

  function updateSlide(index) {
    if (index < 1) index = 1;
    if (index > TOTAL_SLIDES) index = TOTAL_SLIDES;
    currentSlide = index;

    var slides = document.querySelectorAll('.slide-section');
    slides.forEach(function (s, i) {
      var num = i + 1;
      var active = num === currentSlide;
      s.classList.toggle('is-active', active);
      s.setAttribute('aria-hidden', active ? 'false' : 'true');
    });

    var curEl = document.getElementById('deck-current');
    var totEl = document.getElementById('deck-total');
    var fillEl = document.getElementById('deck-progress-fill');
    var prevBtn = document.getElementById('deck-prev');
    var nextBtn = document.getElementById('deck-next');

    if (curEl) curEl.textContent = String(currentSlide).padStart(2, '0');
    if (totEl) totEl.textContent = String(TOTAL_SLIDES).padStart(2, '0');
    if (fillEl) fillEl.style.width = ((currentSlide / TOTAL_SLIDES) * 100) + '%';
    if (prevBtn) prevBtn.disabled = currentSlide === 1;
    if (nextBtn) nextBtn.disabled = currentSlide === TOTAL_SLIDES;

    if (currentViewMode === 'pt') {
      history.replaceState(null, '', '#slide-' + currentSlide);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  function setViewMode(mode) {
    currentViewMode = mode;
    var btnPt = document.getElementById('btn-view-slide');
    var btnWeb = document.getElementById('btn-view-manual');

    if (mode === 'pt') {
      document.body.classList.remove('mode-web');
      document.body.classList.add('mode-pt');
      if (btnPt) { btnPt.classList.add('is-active'); btnPt.setAttribute('aria-selected', 'true'); }
      if (btnWeb) { btnWeb.classList.remove('is-active'); btnWeb.setAttribute('aria-selected', 'false'); }
      updateSlide(currentSlide);
    } else {
      document.body.classList.remove('mode-pt');
      document.body.classList.add('mode-web');
      if (btnWeb) { btnWeb.classList.add('is-active'); btnWeb.setAttribute('aria-selected', 'true'); }
      if (btnPt) { btnPt.classList.remove('is-active'); btnPt.setAttribute('aria-selected', 'false'); }
      if (!window.location.hash || window.location.hash.startsWith('#slide-')) {
        history.replaceState(null, '', '#overview');
      }
    }
  }

  function initDemoTabs() {
    var tabs = document.querySelectorAll('.demo-tab-btn');
    var badgeEl = document.getElementById('demo-step-badge');
    var titleEl = document.getElementById('demo-step-title');
    var descEl = document.getElementById('demo-step-desc');
    var codeEl = document.getElementById('demo-code-text');

    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        var stepNum = parseInt(tab.getAttribute('data-step'), 10);
        tabs.forEach(function (t) { t.classList.remove('is-active'); });
        tab.classList.add('is-active');

        var data = DEMO_STEPS[stepNum];
        if (data) {
          if (badgeEl) badgeEl.textContent = data.badge;
          if (titleEl) titleEl.textContent = data.title;
          if (descEl) descEl.textContent = data.desc;
          if (codeEl) codeEl.textContent = data.code;
        }
      });
    });
  }

  function initDeckNavigation() {
    var prevBtn = document.getElementById('deck-prev');
    var nextBtn = document.getElementById('deck-next');
    var btnPt = document.getElementById('btn-view-slide');
    var btnWeb = document.getElementById('btn-view-manual');
    var sidebarPtBtn = document.getElementById('sidebar-jump-to-pt');

    if (prevBtn) prevBtn.addEventListener('click', function () { updateSlide(currentSlide - 1); });
    if (nextBtn) nextBtn.addEventListener('click', function () { updateSlide(currentSlide + 1); });
    if (btnPt) btnPt.addEventListener('click', function () { setViewMode('pt'); });
    if (btnWeb) btnWeb.addEventListener('click', function () { setViewMode('web'); });
    if (sidebarPtBtn) sidebarPtBtn.addEventListener('click', function () { setViewMode('pt'); });

    window.addEventListener('keydown', function (e) {
      if (['INPUT', 'TEXTAREA'].indexOf(document.activeElement.tagName) !== -1) return;
      if (currentViewMode === 'pt') {
        if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ' || e.key === 'Enter') {
          if (currentSlide < TOTAL_SLIDES) { e.preventDefault(); updateSlide(currentSlide + 1); }
        } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
          if (currentSlide > 1) { e.preventDefault(); updateSlide(currentSlide - 1); }
        } else if (e.key === 'Home') {
          e.preventDefault(); updateSlide(1);
        } else if (e.key === 'End') {
          e.preventDefault(); updateSlide(TOTAL_SLIDES);
        }
      }
    });
  }

  // Initial Hash Detection (Slide PT vs Manual WEB)
  var hash = window.location.hash || '';
  if (hash.startsWith('#slide-')) {
    var parsedSlide = parseInt(hash.replace('#slide-', ''), 10);
    if (!isNaN(parsedSlide)) currentSlide = parsedSlide;
    setViewMode('pt');
  } else {
    setViewMode('web');
  }

  initSwitchers();
  initRouteLists();
  initSidebarNav();
  initMobileSidebar();
  initSidebarSearch();
  initDemoTabs();
  initDeckNavigation();
  mountOverlays(FALLBACK_COORDS);

  fetch('/manual/screens/coords.json', { cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) { if (data) mountOverlays(data); })
    .catch(function () {});
})();
