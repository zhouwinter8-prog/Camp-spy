import test from 'node:test';
import assert from 'node:assert/strict';
import { recommendMusic, audioFor, tracks } from './music.mjs';
test('music requires an explicit listening request and supports stop and rotation', { skip: tracks.length < 2 }, () => {
  for (const text of ['我今天很难过', '音乐课有点无聊', '我喜欢音乐']) assert.equal(recommendMusic(text).action, 'none');
  assert.equal(recommendMusic('推荐一点冥想音乐').action, 'recommend');
  assert.equal(recommendMusic('我想听雨声').tracks[0].id, 'rain');
  assert.equal(recommendMusic('来点海浪声音').tracks[0].id, 'ocean');
  assert.equal(recommendMusic('换一个', ['rain', 'ocean']).tracks[0].id, 'ocean');
  assert.deepEqual(recommendMusic('推荐放松音乐，不要雨声').tracks.map(t => t.id), ['ocean']);
  assert.equal(recommendMusic('停止播放').action, 'stop');
  assert.equal(recommendMusic('不想听音乐了').action, 'stop');
});
test('catalog audio is bounded by known IDs and keeps credits', () => {
  assert.equal(audioFor('../.env'), null);
  for (const track of tracks) {
    assert.ok(track.author && track.license && track.source && track.changes);
    assert.equal(audioFor(track.id).subarray(0, 4).toString(), 'OggS');
  }
});
