"""Optional browser integration test (requires Playwright/Chromium). No live model inference."""
import pathlib,tempfile,threading,json
from playwright.sync_api import sync_playwright
from gridveri_studio.core import Studio,Store,investigate
from gridveri_studio.server import App,make_server
from gridveri_v7 import campaign as v
root=pathlib.Path(__file__).resolve().parents[1]
s=Studio(root)
# Only substitute model API boundary; the actual V7 proposal, critic and fusion are exercised.
s.check_models=lambda: s.config['models']
def ask(model,prompt,schema):
 if model==v.MODEL:
  ids=schema['properties']['ids']['items'].get('enum',[]);return {'label':'weather' if ids else 'uncertain','ids':ids[:1]},[]
 return {'verdict':'accept','retrieve':'weather' if 'weather' in schema['properties']['retrieve']['enum'] else 'none'},[]
def runner(c,p,g,emit):return investigate(c,p,g,emit,asker=ask,unload=lambda m:None)
with tempfile.TemporaryDirectory() as td:
 app=App(s,Store(pathlib.Path(td)),runner);server=make_server(app);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{server.server_port}'
 try:
  with sync_playwright() as w:
   b=w.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':1000},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);page.wait_for_function("document.querySelector('#model-status').textContent.includes('ready')");case=next(c for c in s.cases if c['split']=='test' and len(c['ranked'])>=4);page.locator('#search').fill(case['id']);page.wait_for_function("document.querySelectorAll('.case').length===1");page.locator('.case').click();page.locator('#replay').click();page.get_by_text('Archived V7 result · no new inference').wait_for();assert page.locator('#result').inner_text().find('Agent weight 0')>=0
   with page.expect_download() as dl:page.get_by_text('Download investigation report (JSON)').click()
   assert json.load(open(dl.value.path()))['mode']=='archived';page.locator('#run').click();page.get_by_text('New agent investigation',exact=True).wait_for(timeout=12000);assert 'additional retrieval' in page.locator('#activity').inner_text();page.locator('[data-tab="analytics"]').click();assert page.locator('#chart progress').count()==10;page.locator('[data-tab="history"]').click();page.get_by_text('Open report',exact=True).first.wait_for();assert page.get_by_text('Open report',exact=True).count()==2;page.locator('[data-tab="investigation"]').click();page.screenshot(path='/tmp/studio_preview.png',full_page=True);assert not errors,errors;b.close();print('Browser integration passed: search, archive replay, export, live pipeline with stubbed Ollama, analytics, history.')
 finally:server.shutdown();server.server_close()
