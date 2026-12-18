const http = require('http');
const { OrbisRitamSDK } = require('./index');
module.exports = (port = 4321) => {
  const sdk = new OrbisRitamSDK();
  const page = `<body style="background:#0B0F19;color:#F8FAFC;font-family:sans-serif;padding:20px"><h2 style="color:#6366F1">◉ ORBIS RITAM • Context Graph</h2><input id="n" placeholder="Add fact..." style="padding:8px;width:65%;background:#111827;color:#fff;border:1px solid #374151"><button onclick="fetch('/m',{method:'POST',body:n.value}).then(()=>{n.value='';load()})" style="padding:8px 14px;background:#6366F1;color:#fff;border:0">Save</button><div id="f"></div><script>const load=async()=>{const d=await(await fetch('/m')).json();f.innerHTML=d.reverse().map(x=>'<p><b>['+(x.type||'CYCLE')+']</b> '+(x.content||x.output||'')+'</p>').join('')};load();</script></body>`;
  http.createServer((req, res) => {
    if (req.url === '/m' && req.method === 'POST') { let b = ''; req.on('data', c => b += c); return req.on('end', () => { sdk.note(b, 'web-ui'); res.end('ok'); }); }
    res.writeHead(200, { 'Content-Type': req.url === '/m' ? 'application/json' : 'text/html' });
    res.end(req.url === '/m' ? JSON.stringify(sdk.load()) : page);
  }).listen(port, () => console.log('✔ Live UI: http://localhost:' + port));
};
