// Conservative fallback when a model paraphrases a source but omits its marker.
export function matchingMemorySources(answer, query, sources) {
  const exact=sources.filter(source => {
    const runs = source.quote.match(/[\p{Script=Han}]{5,}/gu) || [];
    return runs.some(run => Array.from({length:run.length-4}, (_,i) => run.slice(i,i+5)).some(fragment => answer.includes(fragment) && !query.includes(fragment)));
  }).slice(0, 2);
  if(exact.length)return exact;
  // Event continuity often references a short exact detail such as “有点紧张”.
  // Require an explicit backward reference and a unique event source; never infer semantic use.
  if(!/之前.{0,4}(?:你|说)|你之前|你说过|前面你|当时你/.test(answer))return [];
  const events=sources.filter(source=>source.event&&(source.quote.match(/[\p{Script=Han}]{4,}/gu)||[]).some(run=>Array.from({length:run.length-3},(_,i)=>run.slice(i,i+4)).some(fragment=>answer.includes(fragment)&&!query.includes(fragment))));
  return events.length===1?events:[];
}
// Strip model-selected provenance markers before any text reaches the UI or TTS.
export class MemoryCitationDecoder {
  buffer = ''; used = new Set();
  constructor(sources) { this.sources = sources; }
  push(text, flush = false) {
    this.buffer += text; let output = '';
    while (this.buffer) {
      const start = this.buffer.indexOf('[[');
      if (start < 0) {
        const hold = !flush && this.buffer.endsWith('[') ? 1 : 0;
        output += this.buffer.slice(0, this.buffer.length - hold); this.buffer = hold ? '[' : ''; break;
      }
      output += this.buffer.slice(0, start); this.buffer = this.buffer.slice(start);
      const end = this.buffer.indexOf(']]');
      if (end < 0) {
        if (!flush && this.buffer.length < 80) break;
        if (!this.buffer.startsWith('[[memory:')) output += this.buffer;
        this.buffer = ''; break;
      }
      const marker = this.buffer.slice(0, end + 2), match = marker.match(/^\[\[memory:(R\d+)\]\]$/);
      if (match && this.sources.some(s => s.ref === match[1])) this.used.add(match[1]);
      else if (!marker.startsWith('[[memory:')) output += marker;
      this.buffer = this.buffer.slice(end + 2);
    }
    return output;
  }
  selected() { return this.sources.filter(s => this.used.has(s.ref)); }
}
