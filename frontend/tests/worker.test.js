import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { isAllowedSpaRoute } from '../worker.js';

function createMockEnv() {
  const fetchedUrls = [];
  return {
    fetchedUrls,
    ASSETS: {
      async fetch(req) {
        fetchedUrls.push(req.url);
        return new Response('<html>SPA</html>', {
          status: 200,
          headers: { 'Content-Type': 'text/html; charset=utf-8' },
        });
      },
    },
  };
}

test('isAllowedSpaRoute accepts defined React Router routes only', () => {
  const allowed = [
    '/',
    '/how-to-play',
    '/how-to-play/',
    '/jak-grac',
    '/lobby',
    '/game',
    '/game/',
    '/summary',
    '/summary/room-123',
    '/privacy',
    '/polityka-prywatnosci',
  ];
  for (const path of allowed) {
    assert.equal(isAllowedSpaRoute(path), true, `Expected ${path} to be allowed`);
  }

  const disallowed = [
    '/cokolwiek',
    '/admin',
    '/wp-login.php',
    '/summary/room-123/extra',
    '/game/123',
    '/assets/missing.js',
  ];
  for (const path of disallowed) {
    assert.equal(isAllowedSpaRoute(path), false, `Expected ${path} to be disallowed`);
  }
});

test('worker serves SPA index via "/" for whitelisted routes with no-cache header', async () => {
  const env = createMockEnv();
  const res = await worker.fetch(new Request('https://geopactum.pl/game'), env);

  assert.equal(res.status, 200);
  assert.equal(res.headers.get('Cache-Control'), 'no-cache, no-store, must-revalidate');
  assert.equal(await res.text(), '<html>SPA</html>');
  assert.deepEqual(env.fetchedUrls, ['https://geopactum.pl/']);
});

test('worker returns HTML 404 (never 0 KB empty response) for unknown routes', async () => {
  const env = createMockEnv();
  const res = await worker.fetch(new Request('https://geopactum.pl/losowy-endpoint'), env);

  assert.equal(res.status, 404);
  assert.equal(res.headers.get('Content-Type'), 'text/html; charset=utf-8');
  assert.equal(res.headers.get('X-Content-Type-Options'), 'nosniff');
  const body = await res.text();
  assert.ok(body.includes('404'));
  assert.deepEqual(env.fetchedUrls, []);
});

test('worker rejects non-GET/HEAD requests with 405', async () => {
  const env = createMockEnv();
  const res = await worker.fetch(new Request('https://geopactum.pl/game', { method: 'POST' }), env);
  assert.equal(res.status, 405);
  assert.deepEqual(env.fetchedUrls, []);
});

