import test from 'node:test';
import assert from 'node:assert/strict';
import { buildWsProtocols, NON_RETRYABLE_CLOSE_CODES } from '../src/services/websocket.js';

test('buildWsProtocols attaches jwt subprotocol without putting token in URL', () => {
  assert.deepEqual(buildWsProtocols(null), ['geopactum']);
  assert.deepEqual(buildWsProtocols(''), ['geopactum']);
  assert.deepEqual(buildWsProtocols('abc.def.ghi'), ['geopactum', 'jwt.abc.def.ghi']);
});

test('NON_RETRYABLE_CLOSE_CODES stops reconnect loops on capacity and rate-limit codes', () => {
  assert.equal(NON_RETRYABLE_CLOSE_CODES.has(1000), true);
  assert.equal(NON_RETRYABLE_CLOSE_CODES.has(1013), true);
  assert.equal(NON_RETRYABLE_CLOSE_CODES.has(4029), true);
  assert.equal(NON_RETRYABLE_CLOSE_CODES.has(4003), true);
  assert.equal(NON_RETRYABLE_CLOSE_CODES.has(1006), false);
});

