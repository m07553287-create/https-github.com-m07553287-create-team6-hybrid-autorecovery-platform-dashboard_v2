/**
 * FIGTEAM Workflow Showcase & Presentation Engine
 * Hallmark v2.0 - Theme Wayfind
 */

(function () {
  'use strict';

  const TOTAL_SLIDES = 8;
  let currentSlide = 1;
  let currentMode = 'slide'; // 'slide' | 'doc'

  // DOM Elements
  const body = document.body;
  const slideSections = document.querySelectorAll('.slide-section');
  const btnPrev = document.getElementById('deck-prev');
  const btnNext = document.getElementById('deck-next');
  const counterCurrent = document.getElementById('deck-current');
  const counterTotal = document.getElementById('deck-total');
  const progressFill = document.getElementById('deck-progress-fill');
  const btnModeSlide = document.getElementById('btn-mode-slide');
  const btnModeDoc = document.getElementById('btn-mode-doc');

  // Guide Demo Step Data
  const DEMO_STEPS = {
    1: {
      badge: 'Step 1 / 4',
      title: '유형 및 대상 문서 선택',
      desc: '왼쪽 최상단 바에서 생성(create), 수정(update), 순서 편집(reorder) 중 작업 종류를 고르고, 대상 인스턴스(os-a, db-01 등)나 서비스 영역을 선택합니다.',
      code: `// 1. 유형 선택
const taskType = 'reorder'; // [create | update | reorder]
const targetDoc = 'area-03-dr-sync';

// 선택된 인스턴스: kt-edge-01, os-a-k3s, db-01, aws-dr
console.log("작업 범위 설정 완료: " + targetDoc);`
    },
    2: {
      badge: 'Step 2 / 4',
      title: '지침 전체 복사 (원클릭)',
      desc: '현재 열려 있는 인스턴스의 메타데이터, 허용 필드 규격, 비밀값 마스킹 규칙 및 예시 JSON이 포함된 완성형 AI 질의 프롬프트를 원클릭으로 클립보드에 복사합니다.',
      code: `[FIGTEAM 인프라 설정 표준 지침 v1]
- 규격: fig-cfg-v1
- 보안: 비밀값(비밀번호, 토큰, 프라이빗 키)은 반드시 *** 마스킹
- 컨텍스트:
  * 인스턴스: kt-edge-01 (10.100.1.10)
  * 서비스: MySQL 8.4 GTID 복제 핸드셰이크
- 요청: 복제 복구 순서를 L1 ➔ L2 ➔ L3 사다리 순으로 재정렬`
    },
    3: {
      badge: 'Step 3 / 4',
      title: '결과 붙여넣기 & 자동 Diff 검증',
      desc: 'AI(Claude, ChatGPT)가 반환한 마크다운 코드블록이나 raw JSON을 그대로 붙여넣습니다. 엔진이 자동으로 JSON을 추출하고, 비밀값 누락 검사와 변경사항 Diff 미리보기를 렌더링합니다.',
      code: `// 엔진 자동 추출 결과
{
  "schema": "fig-cfg-v1",
  "op": "reorder",
  "docId": "inst-5",
  "steps": [
    { "order": 1, "action": "k8s_pod_restart", "target": "minwon-app" },
    { "order": 2, "action": "ansible_vm_heal", "target": "db-01" },
    { "order": 3, "action": "orchestrator_promote_dr", "target": "aws-dr" }
  ],
  "validation": "PASS (비밀값 없음, 순서 멱등성 검증 완료)"
}`
    },
    4: {
      badge: 'Step 4 / 4',
      title: '즉시 적용 및 Redis 서버 영속화',
      desc: '검증 통과를 확인한 뒤 [즉시 적용]을 클릭하면 백엔드 Wiki API(PUT /api/docs/{id})를 통해 Redis에 즉시 저장되며, 전체 팀원의 포털 화면에 실시간으로 순서가 동기화됩니다.',
      code: `HTTP/1.1 200 OK
Content-Type: application/json

{
  "status": "success",
  "docId": "inst-5",
  "version": 4,
  "updatedAt": "2026-11-29T10:45:00+09:00",
  "broadcast": "Redis PUB/SUB ➔ 팀 전원 실시간 반영 완료"
}`
    }
  };

  function updateSlide(index) {
    if (index < 1) index = 1;
    if (index > TOTAL_SLIDES) index = TOTAL_SLIDES;
    currentSlide = index;

    // Update classes
    slideSections.forEach((section, i) => {
      const slideNum = i + 1;
      if (slideNum === currentSlide) {
        section.classList.add('is-active');
        section.setAttribute('aria-hidden', 'false');
      } else {
        section.classList.remove('is-active');
        section.setAttribute('aria-hidden', 'true');
      }
    });

    // Update deck UI
    if (counterCurrent) counterCurrent.textContent = String(currentSlide).padStart(2, '0');
    if (counterTotal) counterTotal.textContent = String(TOTAL_SLIDES).padStart(2, '0');
    if (progressFill) {
      const pct = (currentSlide / TOTAL_SLIDES) * 100;
      progressFill.style.width = pct + '%';
    }

    if (btnPrev) btnPrev.disabled = currentSlide === 1;
    if (btnNext) btnNext.disabled = currentSlide === TOTAL_SLIDES;

    // Update URL Hash
    history.replaceState(null, '', '#slide-' + currentSlide);

    // Scroll to top of stage in slide mode
    if (currentMode === 'slide') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  function setMode(mode) {
    currentMode = mode;
    if (mode === 'slide') {
      body.classList.remove('mode-doc');
      body.classList.add('mode-slide');
      btnModeSlide.classList.add('is-active');
      btnModeDoc.classList.remove('is-active');
      updateSlide(currentSlide);
    } else {
      body.classList.remove('mode-slide');
      body.classList.add('mode-doc');
      btnModeDoc.classList.add('is-active');
      btnModeSlide.classList.remove('is-active');
      slideSections.forEach(sec => {
        sec.classList.remove('is-active');
        sec.setAttribute('aria-hidden', 'false');
      });
    }
  }

  // Demo Step Switcher
  function initDemoTabs() {
    const tabs = document.querySelectorAll('.demo-tab-btn');
    const badgeEl = document.getElementById('demo-step-badge');
    const titleEl = document.getElementById('demo-step-title');
    const descEl = document.getElementById('demo-step-desc');
    const codeEl = document.getElementById('demo-code-text');

    tabs.forEach(tab => {
      tab.addEventListener('click', () => {
        const stepNum = parseInt(tab.getAttribute('data-step'), 10);
        tabs.forEach(t => t.classList.remove('is-active'));
        tab.classList.add('is-active');

        const data = DEMO_STEPS[stepNum];
        if (data) {
          if (badgeEl) badgeEl.textContent = data.badge;
          if (titleEl) titleEl.textContent = data.title;
          if (descEl) descEl.textContent = data.desc;
          if (codeEl) codeEl.textContent = data.code;
        }
      });
    });
  }

  // Keyboard navigation for presentation
  function initKeyboardNav() {
    window.addEventListener('keydown', (e) => {
      // Don't intercept if user is typing in an input
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;

      if (currentMode === 'slide') {
        if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ' || e.key === 'Enter') {
          if (currentSlide < TOTAL_SLIDES) {
            e.preventDefault();
            updateSlide(currentSlide + 1);
          }
        } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
          if (currentSlide > 1) {
            e.preventDefault();
            updateSlide(currentSlide - 1);
          }
        } else if (e.key === 'Home') {
          e.preventDefault();
          updateSlide(1);
        } else if (e.key === 'End') {
          e.preventDefault();
          updateSlide(TOTAL_SLIDES);
        }
      }
    });
  }

  // Event Listeners
  if (btnPrev) btnPrev.addEventListener('click', () => updateSlide(currentSlide - 1));
  if (btnNext) btnNext.addEventListener('click', () => updateSlide(currentSlide + 1));
  if (btnModeSlide) btnModeSlide.addEventListener('click', () => setMode('slide'));
  if (btnModeDoc) btnModeDoc.addEventListener('click', () => setMode('doc'));

  // Init
  const initialHash = window.location.hash;
  if (initialHash && initialHash.startsWith('#slide-')) {
    const s = parseInt(initialHash.replace('#slide-', ''), 10);
    if (!isNaN(s)) currentSlide = s;
  }

  setMode('slide');
  initDemoTabs();
  initKeyboardNav();

})();
