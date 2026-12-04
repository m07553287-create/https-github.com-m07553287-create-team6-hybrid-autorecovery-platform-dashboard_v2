// Cloudflare Pages Function — 순수 정적 사이트 서빙 (10.10.10.8 백엔드 직접 의존 제거)
// - 모든 정적 페이지(/, /network/, /manual/, /workflow/, /term/, /ppt/, /ppt-decks/)를
//   Cloudflare Pages ASSETS에서 직접 제공한다.
// - 존재하지 않는 경로는 404.html (HTTP 404)로 응답한다.
// - 동적 백엔드 경로(/api/, /console/, /mcp/, /md/, /sso/)는 서비스 점검 안내(HTTP 503)로 응답한다.

const DYNAMIC_PREFIX = /^\/(api|console|mcp|md|sso|uploads)(\/|$)/;

async function serveAsset(env, request, assetPath, status) {
  if (env.ASSETS) {
    try {
      const res = await env.ASSETS.fetch(new URL(assetPath, request.url));
      if (res.status === 200) {
        return new Response(res.body, {
          status,
          headers: {
            'Content-Type': 'text/html; charset=utf-8',
            'Cache-Control': 'no-store',
          },
        });
      }
    } catch (_) {}
  }
  return new Response(status === 404 ? '404 Not Found' : '503 Service Unavailable', {
    status,
    headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const url = new URL(request.url);
  const p = url.pathname;

  // 슬래시 없는 주요 페이지 경로 정리
  if (p === '/manual' || p === '/workflow' || p === '/network' || p === '/term' || p === '/ppt') {
    return Response.redirect(new URL(p + '/' + url.search, url).toString(), 301);
  }

  // 동적 백엔드 경로는 10.10.10.8 호출 없이 점검 안내 반환
  if (DYNAMIC_PREFIX.test(p)) {
    const accept = (request.headers.get('Accept') || '').toLowerCase();
    if (request.method === 'GET' && accept.includes('text/html') && !accept.includes('application/json')) {
      return serveAsset(env, request, '/503.html', 503);
    }
    return new Response(JSON.stringify({
      status: 'maintenance',
      error: 'SERVICE_MAINTENANCE',
      message: '현재 서비스 점검/대기 모드입니다. 온프렘 서버 연결이 비활성화되어 있습니다.',
    }), {
      status: 503,
      headers: {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'no-store',
      },
    });
  }

  // 정적 파일 / 페이지 서빙
  const res = await next();
  if (res.status === 404) {
    return serveAsset(env, request, '/404.html', 404);
  }
  return res;
}
