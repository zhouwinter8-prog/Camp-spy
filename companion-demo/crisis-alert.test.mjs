import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createCrisisNotifier } from './crisis-alert.mjs';

const risk = { stage: 'confirm', temporal: 'ongoing', immediate: true, subject: 'self', evidence: [{ quote: 'PRIVATE_CRISIS_TEXT' }] };

test('alert is disabled unless gateway, user opt-in, and recipient consent are all explicit', async () => {
  let sends = 0;
  const notifier = createCrisisNotifier({ enabled: true, userOptIn: true, recipientConsent: false, endpoint: 'http://127.0.0.1:8000/v1/incidents', apiKey: 'test', fetchImpl: async () => { sends++; } });
  assert.equal((await notifier.notify(risk, { idempotencyId: 'event-1' })).status, 'off');
  assert.equal(sends, 0);
});

test('only confirmed ongoing immediate risk is sent, with a minimal private payload and stable idempotency key', async () => {
  const requests = [];
  const notifier = createCrisisNotifier({ enabled: true, userOptIn: true, recipientConsent: true, endpoint: 'http://127.0.0.1:8000/v1/incidents', apiKey: 'test-key', fetchImpl: async (url, init) => { requests.push({ url, init }); return new Response(JSON.stringify({ created: true }), { status: 202 }); } });
  assert.equal((await notifier.notify({ ...risk, immediate: false }, { idempotencyId: 'event-1' })).status, 'not-eligible');
  assert.equal((await notifier.notify({ ...risk, temporal: 'past' }, { idempotencyId: 'event-1' })).status, 'not-eligible');
  assert.equal((await notifier.notify(risk, { idempotencyId: 'event-1' })).status, 'accepted');
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url.href, 'http://127.0.0.1:8000/v1/incidents');
  assert.equal(requests[0].init.headers['X-API-Key'], 'test-key');
  const payload = JSON.parse(requests[0].init.body);
  assert.deepEqual(payload, { severity: 'P1', subject: 'companion-user', policy_id: 'default' });
  assert.ok(!JSON.stringify(payload).includes('PRIVATE_CRISIS_TEXT'));
  assert.equal(requests[0].init.headers['Idempotency-Key'], createHash('sha256').update('bramble-crisis-v1:event-1').digest('hex'));
});

test('remote HTTP endpoints, missing credentials, and gateway failures never leak response details', async () => {
  const unsafe = createCrisisNotifier({ enabled: true, userOptIn: true, recipientConsent: true, endpoint: 'http://example.com/incidents', apiKey: 'secret', fetchImpl: async () => { throw new Error('PRIVATE'); } });
  assert.equal(unsafe.status.enabled, false);
  assert.equal((await unsafe.notify(risk)).status, 'off');
  const failed = createCrisisNotifier({ enabled: true, userOptIn: true, recipientConsent: true, endpoint: 'https://alerts.example.com/v1/incidents', apiKey: 'secret', fetchImpl: async () => new Response('PRIVATE', { status: 500 }) });
  assert.deepEqual(await failed.notify(risk, { idempotencyId: 'event-2' }), { status: 'failed' });
});
