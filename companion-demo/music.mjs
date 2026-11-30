import { readFileSync, existsSync } from 'node:fs';
const sources = JSON.parse(readFileSync(new URL('./music-sources.json', import.meta.url), 'utf8'));
export const tracks = sources.filter(t => existsSync(new URL('./data/music/' + t.file, import.meta.url))).map(t => ({ ...t, url: `/api/music/audio/${t.id}.ogg`, credit: `${t.author} · ${t.license}`, loop: true }));
export function recommendMusic(text, previous = []) {
  const s = text.trim();
  if (!tracks.length) return { action: 'none', tracks: [] };
  if (/(?:停止|暂停|关掉|关闭|别放|不要放|不想听|不听了|不要推荐|别推荐).{0,8}(?:音乐|歌|声音|雨声|海浪)|(?:音乐|歌|雨声|海浪).{0,8}(?:停止|暂停|关掉|关闭)|^(?:停一下|停止播放|暂停播放|别放了|关掉吧)[。！!\s]*$/.test(s)) return { action: 'stop', tracks: [] };
  const topic = /音乐|冥想|白噪音|雨声|海浪|轻音乐|纯音乐|音景/.test(s);
  const request = /推荐|想听|放点|来点|放一|播放|听点|听一|来一|给我|帮我|适合|有.*吗/.test(s);
  const next = previous.length && /换一(?:首|个)|换点|还有别的|再推荐/.test(s);
  if (!next && !(topic && request)) return { action: 'none', tracks: [] };
  let ordered = /雨|白噪音/.test(s) ? [tracks[0], tracks[1]] : /海|睡|入眠/.test(s) ? [tracks[1], tracks[0]] : tracks;
  if (next) ordered = [...ordered.filter(t => t.id !== previous[0]), ...ordered.filter(t => t.id === previous[0])];
  if (/(?:不要|别放|不喜欢).{0,3}雨/.test(s)) ordered = ordered.filter(t => t.id !== 'rain');
  if (/(?:不要|别放|不喜欢).{0,3}海浪/.test(s)) ordered = ordered.filter(t => t.id !== 'ocean');
  return { action: 'recommend', tracks: ordered.slice(0, 2) };
}
export function musicPrompt(result) {
  if (result.action === 'none') return '';
  if (result.action === 'stop') return '\n【播放器事件】页面会暂停当前声音。简短回应，不再推荐其他声音，不声称已控制硬件。';
  return '\n【本轮真实声音推荐】' + JSON.stringify(result.tracks.map(({ id, title, kind, description }) => ({ id, title, kind, description }))) + '\n页面将展示这些可播放卡片。用一两句自然中文介绍最合适的一项，告诉用户可点击播放；不要输出链接或编造其他曲目，不声称已经开始播放。这些是已下载的真实自然录音，可循环播放；不是流行歌曲或医疗干预，不许诺助眠或治疗效果。';
}

export function audioFor(id) {
  const track = tracks.find(t => t.id === id);
  return track ? readFileSync(new URL('./data/music/' + track.file, import.meta.url)) : null;
}
