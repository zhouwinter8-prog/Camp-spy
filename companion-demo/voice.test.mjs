import test from 'node:test';
import assert from 'node:assert/strict';
import { validateAudioType, createVoiceService } from './voice.mjs';
import { mergeTranscript, micError } from './public/voice-input.js';

test('voice drafts append once, retain existing text, handle silence and enforce input limit', () => {
  assert.deepEqual(mergeTranscript('已有的想法', '  你好小伴  '), { text: '已有的想法\n你好小伴', truncated: false });
  assert.equal(mergeTranscript('已有的想法\n', '你好').text, '已有的想法\n你好');
  assert.equal(mergeTranscript('保留草稿', '   ').text, '保留草稿');
  assert.equal(mergeTranscript('12345', '6789', 7).truncated, true);
  assert.equal(mergeTranscript('', '你好').text, '你好');
});
test('only supported audio types are accepted; permission failures explain recovery', () => {
  for (const type of ['audio/webm;codecs=opus', 'audio/wav', 'audio/ogg', 'audio/mp4', 'audio/mpeg']) assert.equal(validateAudioType(type), true);
  for (const type of ['application/json', 'text/html', 'audio/webm-malicious', '']) assert.equal(validateAudioType(type), false);
  assert.ok(micError({ name: 'NotAllowedError' }).includes('权限'));
  assert.ok(micError({ name: 'NotFoundError' }).includes('音频文件'));
});
test('an unloaded recognizer rejects work instead of claiming a transcript', async () => {
  const service = createVoiceService();
  await assert.rejects(service.transcribe(Buffer.alloc(100)), /尚未就绪/); service.close();
});
