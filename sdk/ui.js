const fs = require('fs'), http = require('http');
module.exports = (port = 4321) => {
  const page = `<body style="background:#0B0F19;color:#F8FAFC;font-family:sans-serif;padding:20px">
<h2 style="color:#6366F1">◉ ORBIS RITAM <span style="color:#F59E0B;font-size:14px">• Context Graph</span></h2>
<input id="n" placeholder="Add fact..." style="padding:8px;width:65%;background:#111827;color:#fff;border:1px solid #374151">
<button onclick="add()" style="padding:8px 14px;background:#6366F1;color:#fff;border:0">Save</button><div id="f"></div>
<script>
const load=async()=>{const d=await(await fetch('/m')).json();document.getElementById('f').innerHTML=d.reverse().map(x=>'<p style="border-left:3px solid #F59E0B;padding-left:8px"><b>['+(x.type||'CYCLE')+']</b> '+(x.content||x.message||x.output||'')+'</p>').join('')};
const add=async()=>{const v=document.getElementById('n').value;if(!v)return;await fetch('/m',{method:'POST',body:v});document.getElementById('n').value='';load()};
load();setInterval(load,3000);
</script></body>`;
  http.createServer((req, res) => {
    if (req.url === '/m' && req.method === 'POST') {
      let b = ''; req.on('data', c => b += c);
      return req.on('end', () => {
        const h = fs.existsSync('.orbis-memory.json') ? JSON.parse(fs.readFileSync('.orbis-memory.json')) : [];
        h.push({ timestamp: new Date().toISOString(), type: 'CHAT_FACT', source: 'web-ui', content: b });
        fs.writeFileSync('.orbis-memory.json', JSON.stringify(h, null, 2)); res.end('ok');
      });
    }
    res.writeHead(200, { 'Content-Type': req.url === '/m' ? 'application/json' : 'text/html' });
    res.end(req.url === '/m' ? (fs.existsSync('.orbis-memory.json') ? fs.readFileSync('.orbis-memory.json') : '[]') : page);
  }).listen(port, () => console.log(`\x1b[38;2;245;158;11m✔ Live UI:\x1b[0m http://localhost:${port}`));
};
