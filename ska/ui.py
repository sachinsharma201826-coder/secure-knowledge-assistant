"""Minimal demo page served at GET / (calls POST /ask with the key the user types)."""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Secure Knowledge Assistant</title>
<style>
:root{--bg:#f7f7f5;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#e3e2dc;--accent:#2f5d50;--warn:#8a5a00}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--muted:#a3a29b;--card:#20201e;--line:#34332f;--accent:#7fc2ae;--warn:#e0b050}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,sans-serif}
main{max-width:760px;margin:0 auto;padding:32px 16px}h1{font-size:22px;margin:0 0 4px}p.sub{color:var(--muted);margin:0 0 24px}
label{display:block;font-size:13px;color:var(--muted);margin:12px 0 4px}
input,textarea,select{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);font:inherit}
button{margin-top:12px;padding:10px 18px;border:0;border-radius:8px;background:var(--accent);color:var(--bg);font-weight:600;cursor:pointer}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-top:20px}
.cite{font-size:13px;color:var(--muted);border-top:1px solid var(--line);margin-top:12px;padding-top:8px}
.refused{color:var(--warn)}code{font-size:12px}
</style></head><body><main>
<h1>Secure Knowledge Assistant</h1>
<p class="sub">Answers come only from documents your API key's team may see, with citations.</p>
<label for="k">API key</label><input id="k" type="password" placeholder="e.g. the general demo key" autocomplete="off">
<label for="q">Question</label><textarea id="q" rows="2">How long must passwords be?</textarea>
<button id="go">Ask</button>
<div id="out"></div>
</main><script>
const out=document.getElementById('out');
document.getElementById('go').onclick=async()=>{
  out.innerHTML='<div class="card">Thinking…</div>';
  const r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json','X-API-Key':document.getElementById('k').value},
    body:JSON.stringify({question:document.getElementById('q').value})});
  const card=document.createElement('div');card.className='card';
  if(!r.ok){card.textContent=r.status+' '+((await r.json()).detail||'');out.replaceChildren(card);return}
  const d=await r.json();const a=document.createElement('div');a.textContent=d.answer;if(d.refused)a.className='refused';card.append(a);
  if(d.citations.length){const c=document.createElement('div');c.className='cite';
    c.textContent='Sources: '+d.citations.map(x=>x.citation).join(' · ');card.append(c)}
  out.replaceChildren(card)};
</script></body></html>"""
