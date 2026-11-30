import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = process.env.VERIFY_BASE || 'http://127.0.0.1:8790';
const ids = [randomUUID(), randomUUID()];
async function json(path, method = 'GET', input) {
  const response = await fetch(base + path, { method, headers: { 'Content-Type': 'application/json' }, ...(input ? { body: JSON.stringify(input) } : {}) });
  if (!response.ok) throw Error('HTTP ' + response.status); return response.json();
}
const before = await json('/api/memory-agent');
try {
  for (const [i, message] of ['演示用的虚构偏好：我喜欢听山溪流水声。', '我之前提到的山溪流水声偏好，你还记得吗？'].entries()) {
    const response = await fetch(base + '/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ conversation: ids[i], message, mode: 'quiet', activity: 'companion' }) });
    const result = await response.text(); assert.match(result, /event: done/); assert.ok(!result.includes('event: error'));
    if(i===0) {
      let done=false;
      for(let attempt=0;attempt<60;attempt++) {
        const rows=await json('/api/memory-agent/search','POST',{query:'山溪流水声'});
        const row=rows.find(r=>r.conversation===ids[0]&&r.role==='user');
        if(row?.job==='done') {done=true;break;}
        await new Promise(resolve=>setTimeout(resolve,500));
      }
      assert.ok(done,'background extraction completed');
      const pending=await json('/api/memory-agent/proposals?conversation='+ids[0]);
      for(const proposal of pending) await json('/api/memory-agent/confirm','POST',{id:proposal.id,consent:true});
    }

  }
  const rows = await json('/api/memory-agent/search', 'POST', { query: '山溪流水声' });
  assert.ok(rows.some(r => r.conversation === ids[0] && r.role === 'user'));
  const history = await json('/api/history', 'POST', { conversation: ids[1] });
  assert.match(history[1].content, /山溪|流水/);
  assert.ok(history[1].memorySources.some(source => source.quote.includes('山溪流水声')));
  assert.ok(!history[1].content.includes('[[memory:'));
  assert.equal((await json('/api/memory-agent')).archive, before.archive + 4);
  console.log('PASS: two conversations / 4 archives without duplicates / retrieved source / live model reply');
} finally {
  for (const conversation of ids) await json('/api/history', 'DELETE', { conversation });
}
assert.equal((await json('/api/memory-agent')).archive, before.archive);
console.log('PASS: test-only conversations and all derived memory removed');
