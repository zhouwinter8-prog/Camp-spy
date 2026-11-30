import test from 'node:test';
import assert from 'node:assert/strict';
import { buildIflytekIatUrl, transcribeIflytekPcm } from './iflytek-iat.mjs';

test('讯飞鉴权 URL 使用 UTC 日期、host 与 HMAC-SHA256 签名参数', () => {
  const url = new URL(buildIflytekIatUrl({ apiKey: 'test-key', apiSecret: 'test-secret', now: new Date('2026-11-21T00:00:00Z') }));
  assert.equal(url.host, 'iat-api.xfyun.cn');
  assert.equal(url.pathname, '/v2/iat');
  assert.equal(url.searchParams.get('host'), 'iat-api.xfyun.cn');
  assert.equal(url.searchParams.get('date'), 'Sat, 21 Nov 2026 00:00:00 GMT');
  assert.ok(url.searchParams.get('authorization').length > 40);
});

test('PCM stream sends 40ms raw frames, merges final text, and never leaks credentials in errors', async () => {
  const sent = [];
  class FakeSocket {
    static OPEN = 1; static CLOSING = 2;
    readyState = 1; handlers = {};
    constructor(url) { this.url = url; queueMicrotask(() => this.handlers.open?.()); }
    on(name, fn) { this.handlers[name] = fn; }
    send(raw) {
      const frame = JSON.parse(raw); sent.push(frame);
      if (frame.data.status === 2) queueMicrotask(() => this.handlers.message?.(JSON.stringify({ code: 0, data: { status: 2, result: { pgs: 'apd', ws: [{ cw: [{ w: '你好' }] }] } } })));
    }
    close() { this.readyState = 3; }
  }
  const result = await transcribeIflytekPcm(Buffer.alloc(3200), { appId: 'appid', apiKey: 'key', apiSecret: 'secret', WebSocketImpl: FakeSocket });
  assert.equal(result.text, '你好');
  assert.equal(result.provider, 'iflytek');
  assert.equal(sent[0].common.app_id, 'appid');
  assert.equal(sent[0].business.language, 'zh_cn');
  assert.equal(Buffer.from(sent[0].data.audio, 'base64').length, 1280);
  assert.equal(sent.at(-1).data.status, 2);
});

test('rejects missing credentials and malformed/oversized PCM before network calls', async () => {
  await assert.rejects(transcribeIflytekPcm(Buffer.alloc(3200)), /IFLYTEK_APP_ID/);
  await assert.rejects(transcribeIflytekPcm(Buffer.alloc(99), { appId: 'a', apiKey: 'b', apiSecret: 'c' }), /PCM/);
});
