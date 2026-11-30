let current; let timer;
export function stopMusic() {
  if (current) { current.pause(); current.currentTime = 0; }
  clearTimeout(timer); timer = null;
}
export function renderMusic(parent, tracks, onPlay = () => {}) {
  if (!tracks?.length || parent.querySelector('.music-cards')) return;
  const group = document.createElement('section'); group.className = 'music-cards'; group.setAttribute('aria-label', '小伴推荐的声音');
  for (const track of tracks) {
    const card = document.createElement('article'); card.className = 'music-card';
    const title = document.createElement('strong'); title.textContent = track.title;
    const desc = document.createElement('p'); desc.textContent = `${track.kind} · ${track.seconds} 秒 · 可循环播放\n${track.description}`;
    const audio = document.createElement('audio'); audio.controls = true; audio.preload = 'none'; audio.loop = true; audio.volume = 0.3;
    // Only the app's own catalog audio routes may become playback sources.
    if (!/^\/api\/music\/audio\/[a-z-]+\.ogg$/.test(track.url)) continue;
    audio.src = track.url; audio.setAttribute('aria-label', '播放 ' + track.title);
    const label = document.createElement('label'); label.textContent = '自动停止 ';
    const select = document.createElement('select');
    for (const minutes of [5, 10, 20]) { const o = document.createElement('option'); o.value = String(minutes); o.textContent = `${minutes} 分钟`; select.append(o); }
    const status = document.createElement('p'); status.className = 'music-status'; status.textContent = '点击播放 · 初始音量 30%';
    const schedule = () => { clearTimeout(timer); timer = setTimeout(() => { audio.pause(); status.textContent = '这一段声音结束了，随时可以再听。'; }, Number(select.value) * 60000); };
    audio.onplay = () => { if (current && current !== audio) current.pause(); current = audio; schedule(); status.textContent = `正在播放 · ${select.value} 分钟后停止`; onPlay(); };
    audio.onpause = () => { if (current === audio) clearTimeout(timer); status.textContent = '已暂停 · 可以继续播放'; };
    audio.onerror = () => { status.textContent = '声音暂时无法播放，请重试。'; };
    select.onchange = () => { if (!audio.paused) { schedule(); status.textContent = `正在播放 · ${select.value} 分钟后停止`; } };
    label.append(select); const credit = document.createElement('small'); credit.textContent = track.credit;
    const source = document.createElement('a'); source.textContent = '原始录音与作者'; source.href = track.source; source.target = '_blank'; source.rel = 'noreferrer';
    const license = document.createElement('a'); license.textContent = track.license; license.href = track.licenseUrl; license.target = '_blank'; license.rel = 'noreferrer';
    const changes = document.createElement('small'); changes.textContent = track.changes;
    card.append(title, desc, audio, label, status, credit, source, license, changes); group.append(card);
  }
  parent.append(group);
}
window.addEventListener('pagehide', stopMusic);
