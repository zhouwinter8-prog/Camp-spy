import test from 'node:test';
import assert from 'node:assert/strict';
import { Readable } from 'node:stream';
import { createServer } from 'node:http';
import { decodeSSE, chat, endpoint } from './llm.mjs';
import { ExpressionDecoder, explicitMemory, buildPersona } from './companion.mjs';

test('expression prefix is never leaked when split at every character', () => {
  const decoder = new ExpressionDecoder(); let output = ''; let expression;
  for (const c of '[[happy]]\n这件事很值得开心。\n\n替你高兴。') {
    const part = decoder.push(c); output += part.text; expression ||= part.expression;
  }
  output += decoder.push('', true).text;
  assert.equal(expression, 'happy'); assert.equal(output.trim(), '这件事很值得开心。\n\n替你高兴。');
});
test('missing or invalid expressions preserve text and cannot issue unknown actions', () => {
  const plain = new ExpressionDecoder(); assert.equal(plain.push('你好').text, '你好');
  const invalid = new ExpressionDecoder(); const item = invalid.push('[[move_motor]]\n你好');
  assert.equal(item.expression, 'gentle'); assert.equal(item.text, '你好');
  const partial = new ExpressionDecoder(); partial.push('[[unfinished'); assert.equal(partial.push('', true).text, '[[unfinished');
});
test('only explicit remember requests become personal memories', () => {
  assert.equal(explicitMemory('请帮我记住：我喜欢简短的回答'), '我喜欢简短的回答');
  assert.equal(explicitMemory('今天心情不好'), null);
  assert.equal(explicitMemory('你还记住了什么？'), null);
  assert.ok(buildPersona('quiet').includes('不提问题'));
  assert.ok(buildPersona('invalid').includes('倾听模式'));
});

test('UTF-8 split across every byte and CRLF SSE preserve Chinese; DONE terminates', async () => {
  const bytes = Buffer.from(': ping\r\ndata: {"choices":[{"delta":{"content":"你好，小伴"}}]}\r\n\r\ndata: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\ndata: invalid\n');
  const result = []; for await (const part of decodeSSE(Readable.from([...bytes].map(b => Buffer.from([b]))))) result.push(part);
  assert.equal(result.map(x => x.text).join(''), '你好，小伴'); assert.equal(result[1].finish, 'stop');
});
test('provider stream errors propagate', async () => {
  await assert.rejects(async () => { for await (const p of decodeSSE(Readable.from([Buffer.from('data: {"error":{"message":"private"}}\n')]))) void p; }, /模型流返回错误/);
});
test('base URL path retained and invalid protocols rejected', () => {
  assert.equal(endpoint('https://example.com/v1/'), 'https://example.com/v1/chat/completions'); assert.throws(() => endpoint('file:///x'));
});
test('HTTP adapter sends auth, stream, model; provider secrets not exposed on errors', async () => {
  let status = 200;
  const server = createServer(async (req, res) => {
    assert.equal(req.url, '/v1/chat/completions'); assert.equal(req.headers.authorization, 'Bearer test-key');
    let data = ''; for await (const c of req) data += c;
    const input = JSON.parse(data); assert.equal(input.model, 'test-model'); assert.equal(input.stream, true); assert.equal(input.temperature, 0.7);
    res.writeHead(status, { 'Content-Type': status === 200 ? 'text/event-stream' : 'application/json' });
    res.end(status === 200 ? 'data: {"choices":[{"delta":{"content":"在呢"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n' : '{"error":"private-provider-body"}');
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  try {
    const input = { baseUrl: `http://127.0.0.1:${server.address().port}/v1`, apiKey: 'test-key', model: 'test-model', messages: [{ role: 'user', content: '你好' }] };
    let text = ''; for await (const p of chat(input)) text += p.text; assert.equal(text, '在呢');
    status = 401;
    await assert.rejects(async () => { for await (const p of chat(input)) void p; }, { message: 'API 密钥无效' });
  } finally { await new Promise(resolve => server.close(resolve)); }
});
