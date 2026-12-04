/**
 * ktci5.kr Edge Router & Offline/Maintenance Guard (Cloudflare Worker)
 *
 * ORIGIN_MODE:
 * - "static" (기본 · 10.10.10.8 / 공인 IP 연결 완전 차단):
 *     * figteam.ktci5.kr 정적 페이지(/, /network/, /manual/, /workflow/, /term/, /ppt/, /ppt-decks/)
 *       → Cloudflare Pages(GitHub main 동기화)에서 직접 서빙 (10.10.10.8 호출 0건)
 *     * 없는 경로 → Cloudflare Pages 404.html (HTTP 404)
 *     * 동적 백엔드 경로(/api/, /console/, /mcp/, /md/, /sso/, /uploads/) 및
 *       관리/백엔드 서브도메인(figteam-api, argocd, grafana, horizon, kt-edge, aws-ctl, minwon)
 *       → 오리진 연결 없이 즉시 서비스 점검중(HTTP 503) 반환
 * - "live" (추후 서버 ON 시 1줄 전환):
 *     * 모든 요청을 원래 오리진(Cloudflare Tunnel / Edge)으로 투명 패스스루
 *     * 오리진이 OFF(502/503/504/520~530)이면 자동으로 대기/점검 페이지(HTTP 503) 반환
 */

const OFFLINE_STATUSES = new Set([
  502, 503, 504,
  520, 521, 522, 523, 524, 525, 526, 527, 530,
]);

// static 모드에서 10.10.10.8 백엔드 호출을 차단하고 점검중(503)으로 응답할 경로
const DYNAMIC_BACKEND_PREFIX = /^\/(api|console|mcp|md|sso|uploads)(\/|$)/;

// 브라우저가 직접 여는 HTML 경로(경로가 /api/로 시작해도 HTML 요청이면 점검 페이지를 표시)
const HTML_CAPABLE_API_PATHS = /^\/api\/ai\/hub(\/|$)/;

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function isApiOrMachineRequest(request, pathname) {
  if (request.method !== "GET" && request.method !== "HEAD") return true;
  const accept = (request.headers.get("Accept") || "").toLowerCase();
  const wantsHtml = accept.includes("text/html");

  if (HTML_CAPABLE_API_PATHS.test(pathname) && wantsHtml) {
    return false;
  }
  if (
    pathname.startsWith("/api/") ||
    pathname.startsWith("/mcp/") ||
    pathname.startsWith("/md/")
  ) {
    return true;
  }
  if (
    (accept.includes("application/json") || accept.includes("text/event-stream")) &&
    !wantsHtml
  ) {
    return true;
  }
  const xrw = (request.headers.get("X-Requested-With") || "").toLowerCase();
  if (xrw === "xmlhttprequest") return true;
  return false;
}

function reasonLabel(code, isMaintenance) {
  if (isMaintenance) {
    return {
      code: "HTTP 503 · SERVICE MAINTENANCE",
      summary: "현재 서비스 점검 및 보안 대기 모드입니다. 온프렘 서버 연결이 일시 차단되어 있으며, 정적 페이지(GitHub/Cloudflare)만 열람할 수 있습니다.",
    };
  }
  switch (code) {
    case 530:
      return {
        code: "HTTP 530 · TUNNEL OFF (1033)",
        summary: "호스트 서버가 꺼져 있거나 Cloudflare 터널 연결이 중단되었습니다.",
      };
    case 502:
      return {
        code: "HTTP 502 · BAD GATEWAY",
        summary: "백엔드 서비스가 중지되었거나 응답하지 않습니다.",
      };
    case 503:
      return {
        code: "HTTP 503 · SERVICE UNAVAILABLE",
        summary: "서비스가 일시적으로 대기 또는 점검 상태입니다.",
      };
    case 504:
    case 524:
      return {
        code: `HTTP ${code} · GATEWAY TIMEOUT`,
        summary: "오리진 서버 응답 시간이 초과되었습니다.",
      };
    case 521:
    case 522:
    case 523:
      return {
        code: `HTTP ${code} · ORIGIN UNREACHABLE`,
        summary: "오리진 서버에 연결할 수 없습니다.",
      };
    case 0:
      return {
        code: "ORIGIN UNREACHABLE",
        summary: "서버에 연결할 수 없습니다 (전원 OFF 또는 네트워크 단절).",
      };
    default:
      return {
        code: `HTTP ${code} · SERVER OFFLINE`,
        summary: "서버가 일시적으로 응답할 수 없는 상태입니다.",
      };
  }
}

function formatKst(date) {
  try {
    return new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).format(date) + " KST";
  } catch {
    return date.toISOString();
  }
}

function buildMaintenanceHtml({
  hostname,
  statusCode,
  pathname,
  search = "",
  retrySec,
  serviceName,
  preview = false,
  isMaintenance = false,
}) {
  const info = reasonLabel(statusCode, isMaintenance);
  const nowKst = formatKst(new Date());
  const safeHost = escapeHtml(hostname);
  const safePath = escapeHtml(pathname);
  const safeService = escapeHtml(serviceName);
  const safeCode = escapeHtml(info.code);
  const safeSummary = escapeHtml(info.summary);
  const probeTarget = preview ? "/" : (pathname + search);
  const probeTargetJs = JSON.stringify(probeTarget).replace(/</g, "\\u003c");
  const badgeText = preview
    ? "PREVIEW MODE"
    : (isMaintenance ? "MAINTENANCE" : "SERVER OFFLINE");
  const headlineText = isMaintenance
    ? "현재 서비스 점검 중입니다"
    : "서버가 현재 오프라인(대기) 상태입니다";

  return `<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>서비스 점검 중 · ${safeService}</title>
  <style>
    :root {
      --bg: #090d16;
      --surface: #0f172a;
      --card: #141e33;
      --border: #1e293b;
      --border-strong: #334155;
      --text: #f8fafc;
      --sub: #94a3b8;
      --muted: #64748b;
      --blue: #38bdf8;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --amber: #f59e0b;
      --red: #f87171;
      --green: #10b981;
      --mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      --sans: 'Pretendard', -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body { height: 100%; }
    body {
      min-height: 100vh;
      background-color: var(--bg);
      background-image:
        radial-gradient(circle at 20% 15%, rgba(37, 99, 235, 0.14), transparent 45%),
        radial-gradient(circle at 80% 85%, rgba(245, 158, 11, 0.08), transparent 45%),
        linear-gradient(rgba(148, 163, 184, 0.04) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.04) 1px, transparent 1px);
      background-size: auto, auto, 32px 32px, 32px 32px;
      color: var(--text);
      font-family: var(--sans);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
      -webkit-font-smoothing: antialiased;
    }
    .panel {
      width: 100%;
      max-width: 680px;
      background: rgba(15, 23, 42, 0.94);
      border: 1px solid var(--border-strong);
      border-radius: 16px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
      overflow: hidden;
      backdrop-filter: blur(10px);
    }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 22px;
      background: rgba(9, 13, 22, 0.7);
      border-bottom: 1px solid var(--border);
      font-family: var(--mono);
      font-size: 12px;
      color: var(--sub);
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 600;
      color: var(--text);
      letter-spacing: 0.04em;
    }
    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--amber);
      box-shadow: 0 0 12px rgba(245, 158, 11, 0.75);
      animation: pulse 1.6s ease-in-out infinite;
      flex-shrink: 0;
    }
    .dot.ok {
      background: var(--green);
      box-shadow: 0 0 12px rgba(16, 185, 129, 0.75);
      animation: none;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.35; transform: scale(0.85); }
    }
    .badge {
      padding: 3px 10px;
      border-radius: 999px;
      border: 1px solid rgba(248, 113, 113, 0.35);
      background: rgba(248, 113, 113, 0.12);
      color: var(--red);
      font-weight: 600;
      font-size: 11px;
      letter-spacing: 0.05em;
      white-space: nowrap;
    }
    .badge.preview {
      border-color: rgba(56, 189, 248, 0.4);
      background: rgba(56, 189, 248, 0.12);
      color: var(--blue);
    }
    .body {
      padding: 32px 28px 26px;
    }
    .kicker {
      font-family: var(--mono);
      font-size: 12px;
      color: var(--amber);
      letter-spacing: 0.06em;
      margin-bottom: 10px;
    }
    h1 {
      font-size: 24px;
      font-weight: 700;
      line-height: 1.35;
      margin-bottom: 12px;
      letter-spacing: -0.02em;
    }
    .desc {
      font-size: 14.5px;
      line-height: 1.65;
      color: var(--sub);
      margin-bottom: 24px;
    }
    .diag {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px 18px;
      margin-bottom: 24px;
    }
    .diag-item {
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
    }
    .diag-label {
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
      letter-spacing: 0.04em;
    }
    .diag-value {
      font-family: var(--mono);
      font-size: 12.5px;
      color: var(--text);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .diag-value.warn { color: var(--amber); }
    .actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }
    .btn {
      appearance: none;
      border: 1px solid transparent;
      border-radius: 9px;
      padding: 10px 18px;
      font-size: 13.5px;
      font-weight: 600;
      font-family: var(--sans);
      cursor: pointer;
      transition: background 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }
    .btn-primary {
      background: var(--primary);
      color: #fff;
    }
    .btn-primary:hover { background: var(--primary-hover); }
    .btn-primary:disabled { opacity: 0.6; cursor: wait; }
    .btn-ghost {
      background: transparent;
      border-color: var(--border-strong);
      color: var(--sub);
    }
    .btn-ghost:hover { border-color: var(--blue); color: var(--text); }
    .status-line {
      margin-left: auto;
      font-family: var(--mono);
      font-size: 12px;
      color: var(--sub);
    }
    .footer {
      padding: 12px 22px;
      background: rgba(9, 13, 22, 0.55);
      border-top: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      gap: 12px;
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
    }
    @media (max-width: 600px) {
      .body { padding: 24px 18px 20px; }
      h1 { font-size: 20px; }
      .diag { grid-template-columns: 1fr; }
      .status-line { margin-left: 0; width: 100%; margin-top: 4px; }
      .footer { flex-direction: column; gap: 4px; }
    }
  </style>
</head>
<body>
  <main class="panel" role="main">
    <div class="topbar">
      <div class="brand">
        <span class="dot" id="status-dot"></span>
        <span>FIGTEAM · ${safeHost}</span>
      </div>
      <span class="badge ${preview ? "preview" : ""}">${badgeText}</span>
    </div>

    <div class="body">
      <div class="kicker">${safeCode}</div>
      <h1 id="headline">${headlineText}</h1>
      <p class="desc" id="desc">
        ${safeSummary}<br>
        서비스가 재개되면 이 화면에서 자동으로 원래 페이지로 전환됩니다.
      </p>

      <section class="diag" aria-label="진단 정보">
        <div class="diag-item">
          <span class="diag-label">TARGET</span>
          <span class="diag-value">${safeHost}${safePath}</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">STATUS</span>
          <span class="diag-value warn" id="diag-status">${safeCode}</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">EDGE GUARD</span>
          <span class="diag-value">Cloudflare Edge (Standby)</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">LAST CHECK</span>
          <span class="diag-value" id="last-check">${escapeHtml(nowKst)}</span>
        </div>
      </section>

      <div class="actions">
        <button type="button" class="btn btn-primary" id="btn-retry">지금 다시 확인</button>
        <a href="https://figteam.ktci5.kr/" class="btn btn-ghost">포털 홈으로 이동</a>
        <span class="status-line" id="countdown">${preview ? "미리보기 화면 (자동 새로고침 비활성)" : `자동 재확인까지 ${retrySec}초`}</span>
      </div>
    </div>

    <div class="footer">
      <span>${safeService}</span>
      <span>Cloudflare Edge Maintenance Guard</span>
    </div>
  </main>

  <script>
    (function () {
      const PREVIEW = ${preview ? "true" : "false"};
      const RETRY_SEC = ${Number(retrySec) || 15};
      const PROBE_URL = ${probeTargetJs};

      const btn = document.getElementById("btn-retry");
      const cd = document.getElementById("countdown");
      const lastEl = document.getElementById("last-check");
      const dot = document.getElementById("status-dot");
      const diagStatus = document.getElementById("diag-status");
      const headline = document.getElementById("headline");

      let left = RETRY_SEC;
      let checking = false;

      function nowText() {
        try {
          return new Intl.DateTimeFormat("ko-KR", {
            timeZone: "Asia/Seoul",
            year: "numeric", month: "2-digit", day: "2-digit",
            hour: "2-digit", minute: "2-digit", second: "2-digit",
            hour12: false
          }).format(new Date()) + " KST";
        } catch {
          return new Date().toISOString();
        }
      }

      async function checkServer() {
        if (checking) return;
        checking = true;
        btn.disabled = true;
        btn.textContent = "연결 확인 중...";
        try {
          const sep = PROBE_URL.includes("?") ? "&" : "?";
          const res = await fetch(PROBE_URL + sep + "_edge_probe=" + Date.now(), {
            method: "HEAD",
            cache: "no-store",
            redirect: "manual"
          });
          const offlineHdr = res.headers.get("X-Figteam-Offline");
          if (offlineHdr !== "1" && res.status < 500) {
            dot.classList.add("ok");
            diagStatus.textContent = "HTTP " + res.status + " · ONLINE";
            diagStatus.style.color = "var(--green)";
            headline.textContent = "서비스 연결이 복구되었습니다";
            cd.textContent = "페이지로 이동 중...";
            location.replace(PROBE_URL);
            return;
          }
          diagStatus.textContent = "HTTP " + res.status + " · MAINTENANCE";
        } catch (_) {
          diagStatus.textContent = "ORIGIN UNREACHABLE";
        } finally {
          lastEl.textContent = nowText();
          btn.disabled = false;
          btn.textContent = "지금 다시 확인";
          left = RETRY_SEC;
          checking = false;
        }
      }

      btn.addEventListener("click", checkServer);

      if (!PREVIEW) {
        setInterval(function () {
          if (checking) return;
          left -= 1;
          if (left <= 0) {
            checkServer();
          } else {
            cd.textContent = "자동 재확인까지 " + left + "초";
          }
        }, 1000);
      }
    })();
  </script>
</body>
</html>`;
}

function buildOfflineResponse(request, url, statusCode, env, { preview = false, isMaintenance = false } = {}) {
  const pathname = url.pathname;
  const search = url.search || "";
  const retrySec = Number(env.RETRY_SECONDS || 15);
  const serviceName = env.SERVICE_NAME || "FIGTEAM 하이브리드 멀티클라우드 플랫폼";
  const httpStatus = preview ? 200 : 503;

  if (!preview && isApiOrMachineRequest(request, pathname)) {
    const info = reasonLabel(statusCode, isMaintenance);
    const body = JSON.stringify({
      status: isMaintenance ? "maintenance" : "offline",
      error: isMaintenance ? "SERVICE_MAINTENANCE" : "SERVER_OFFLINE",
      origin_status: statusCode,
      code: info.code,
      message: info.summary,
      host: url.hostname,
      path: pathname,
      checked_at: new Date().toISOString(),
    });
    return new Response(request.method === "HEAD" ? null : body, {
      status: 503,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store, no-cache, must-revalidate",
        "Retry-After": String(retrySec),
        "X-Figteam-Offline": "1",
        "X-Figteam-Mode": isMaintenance ? "static-blocked" : "origin-offline",
        "X-Figteam-Origin-Status": String(statusCode),
      },
    });
  }

  const html = buildMaintenanceHtml({
    hostname: url.hostname,
    statusCode,
    pathname,
    search,
    retrySec,
    serviceName,
    preview,
    isMaintenance,
  });
  return new Response(request.method === "HEAD" ? null : html, {
    status: httpStatus,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store, no-cache, must-revalidate",
      "Retry-After": String(retrySec),
      "X-Figteam-Offline": preview ? "preview" : "1",
      "X-Figteam-Mode": isMaintenance ? "static-blocked" : "origin-offline",
      "X-Figteam-Origin-Status": String(statusCode),
    },
  });
}

async function serveFromStaticPages(request, url, env) {
  const staticOrigin = (env.STATIC_PAGES_ORIGIN || "https://figteam-dashboard.pages.dev").replace(/\/+$/, "");
  const targetUrl = new URL(url.pathname + url.search, staticOrigin);

  const reqHeaders = new Headers(request.headers);
  reqHeaders.delete("host");
  reqHeaders.delete("cookie");

  const init = {
    method: request.method === "HEAD" ? "HEAD" : "GET",
    headers: reqHeaders,
    redirect: "manual",
  };

  try {
    const res = await fetch(targetUrl.toString(), init);
    const outHeaders = new Headers(res.headers);
    const loc = outHeaders.get("Location");
    if (loc) {
      if (loc.startsWith(staticOrigin)) {
        outHeaders.set("Location", url.origin + loc.slice(staticOrigin.length));
      } else if (loc.startsWith("/")) {
        outHeaders.set("Location", url.origin + loc);
      }
    }
    outHeaders.set("X-Figteam-Served-By", "cloudflare-pages");
    outHeaders.set("X-Figteam-Mode", "static");

    return new Response(request.method === "HEAD" ? null : res.body, {
      status: res.status,
      statusText: res.statusText,
      headers: outHeaders,
    });
  } catch {
    return buildOfflineResponse(request, url, 503, env, { isMaintenance: true });
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const hostname = url.hostname.toLowerCase();
    const pathname = url.pathname;
    const mode = String(env.ORIGIN_MODE || "static").toLowerCase();

    // 1. 대기/점검 페이지 사전 미리보기
    if (pathname === "/__offline" || pathname === "/__maintenance") {
      return buildOfflineResponse(request, new URL("/", url.origin), 503, env, {
        preview: true,
        isMaintenance: mode === "static",
      });
    }

    // 2. STATIC 모드 (기본): 10.10.10.8 터널 및 공인 IP 오리진 연결 완전 차단
    if (mode !== "live") {
      // figteam.ktci5.kr 이외 관리/백엔드 서브도메인 → 즉시 서비스 점검중(503)
      if (hostname !== "figteam.ktci5.kr") {
        return buildOfflineResponse(request, url, 503, env, { isMaintenance: true });
      }

      // figteam.ktci5.kr 동적 백엔드 경로(/api/, /console/, /mcp/, /md/, /sso/, /uploads/) → 점검중(503)
      if (DYNAMIC_BACKEND_PREFIX.test(pathname)) {
        return buildOfflineResponse(request, url, 503, env, { isMaintenance: true });
      }

      // 그 외 모든 페이지 및 정적 파일 → Cloudflare Pages(Git 동기화)에서 직접 서빙 (없는 경로는 404.html)
      if (request.method !== "GET" && request.method !== "HEAD") {
        return buildOfflineResponse(request, url, 503, env, { isMaintenance: true });
      }
      return serveFromStaticPages(request, url, env);
    }

    // 3. LIVE 모드 (추후 서버 ON 시 정상 서비스 복구)
    const upgrade = (request.headers.get("Upgrade") || "").toLowerCase();
    if (upgrade === "websocket") {
      try {
        return await fetch(request);
      } catch {
        return new Response("Server Offline", {
          status: 503,
          headers: { "X-Figteam-Offline": "1" },
        });
      }
    }

    try {
      const originRes = await fetch(request);

      if (OFFLINE_STATUSES.has(originRes.status)) {
        try {
          await originRes.body?.cancel();
        } catch {}
        return buildOfflineResponse(request, url, originRes.status, env, { isMaintenance: false });
      }

      return originRes;
    } catch {
      return buildOfflineResponse(request, url, 0, env, { isMaintenance: false });
    }
  },
};
