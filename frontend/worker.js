const STATIC_SPA_ROUTES = new Set([
  "/",
  "/how-to-play",
  "/jak-grac",
  "/lobby",
  "/game",
  "/summary",
  "/privacy",
  "/polityka-prywatnosci",
]);

const SUMMARY_ROOM_ROUTE_RE = /^\/summary\/[^/]+$/;

export function normalizePathname(pathname) {
  if (!pathname || pathname === "/") return "/";
  return pathname.length > 1 && pathname.endsWith("/")
    ? pathname.slice(0, -1)
    : pathname;
}

export function isAllowedSpaRoute(pathname) {
  const normalized = normalizePathname(pathname);
  return STATIC_SPA_ROUTES.has(normalized) || SUMMARY_ROOM_ROUTE_RE.test(normalized);
}

const NOT_FOUND_HTML = `<!DOCTYPE html>
<html lang="pl">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>404 — Nie znaleziono strony | Geopactum</title>
    <style>
      body {
        margin: 0;
        min-height: 100vh;
        display: flex;
        align-items: center;
        justify-content: center;
        background: #06080a;
        color: #cbd5e1;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        padding: 24px;
        text-align: center;
      }
      .card {
        max-width: 440px;
        width: 100%;
        border: 1px solid #1e293b;
        background: #0a0d14;
        padding: 32px 24px;
        border-radius: 8px;
      }
      .code {
        color: #f59e0b;
        font-size: 40px;
        font-weight: 800;
        letter-spacing: 0.1em;
        margin-bottom: 8px;
      }
      h1 {
        font-size: 15px;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        margin: 0 0 12px;
        color: #f8fafc;
      }
      p {
        font-size: 13px;
        line-height: 1.5;
        color: #94a3b8;
        margin: 0 0 24px;
      }
      a {
        display: inline-block;
        padding: 10px 20px;
        background: #f59e0b;
        color: #06080a;
        text-decoration: none;
        font-weight: 700;
        font-size: 12px;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        border-radius: 4px;
      }
    </style>
  </head>
  <body>
    <div class="card">
      <div class="code">404</div>
      <h1>Nie znaleziono strony</h1>
      <p>Podany adres nie istnieje w aplikacji Geopactum.</p>
      <a href="/">Wróć na stronę główną</a>
    </div>
  </body>
</html>`;

export default {
  async fetch(request, env) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method Not Allowed", {
        status: 405,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "X-Content-Type-Options": "nosniff",
        },
      });
    }

    const url = new URL(request.url);

    if (isAllowedSpaRoute(url.pathname)) {
      // Pobieramy "/" zamiast "/index.html", aby html_handling nie zwracało przekierowania 307
      const spaRequest = new Request(new URL("/", url), {
        method: request.method,
        headers: request.headers,
      });
      const response = await env.ASSETS.fetch(spaRequest);
      const headers = new Headers(response.headers);
      headers.set("Cache-Control", "no-cache, no-store, must-revalidate");
      return new Response(request.method === "HEAD" ? null : response.body, {
        status: response.status,
        headers,
      });
    }

    return new Response(request.method === "HEAD" ? null : NOT_FOUND_HTML, {
      status: 404,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
      },
    });
  },
};

