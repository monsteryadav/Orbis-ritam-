const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

class OrbisRitamSDK {
  constructor(memoryFile = '.orbis-memory.json') {
    this.memoryFile = path.resolve(memoryFile);
  }

  getGitContext() {
    const git = (...args) => execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    try {
      return { branch: git('rev-parse', '--abbrev-ref', 'HEAD'), commit: git('rev-parse', '--short', 'HEAD'), dirty: Boolean(git('status', '--porcelain')) };
    } catch { return { branch: 'no-git', commit: 'none', dirty: false }; }
  }

  load() {
    if (!fs.existsSync(this.memoryFile)) return [];
    const data = JSON.parse(fs.readFileSync(this.memoryFile, 'utf8'));
    if (!Array.isArray(data)) throw new Error('Orbis memory must be a JSON array');
    return data;
  }

  record(entry) {
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)) throw new TypeError('entry must be an object');
    const history = this.load();
    const record = { timestamp: new Date().toISOString(), git: this.getGitContext(), ...entry };
    history.push(record);
    fs.mkdirSync(path.dirname(this.memoryFile), { recursive: true });
    const temp = `${this.memoryFile}.${process.pid}.${Date.now()}.tmp`;
    try {
      fs.writeFileSync(temp, JSON.stringify(history, null, 2), { encoding: 'utf8', flag: 'wx' });
      fs.renameSync(temp, this.memoryFile);
    } finally { if (fs.existsSync(temp)) fs.unlinkSync(temp); }
    return record;
  }

  note(content, source = 'node-sdk') { return this.record({ type: 'CHAT_FACT', source, content: String(content) }); }
  cycle(step, output, status = 'SUCCESS') { return this.record({ type: 'CYCLE', step, status, output }); }
  ask(query, limit = 20) {
    const terms = String(query).toLowerCase().split(/\s+/).filter(Boolean);
    return this.load().filter(item => { const text = JSON.stringify(item).toLowerCase(); return terms.every(term => text.includes(term)); }).slice(-Math.max(1, Math.min(Number(limit) || 20, 100)));
  }
}
module.exports = { OrbisRitamSDK };
