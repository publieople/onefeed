"""Read-only full-route Agent composer regression; use a disposable demo server.
Run with ONEFEED_PROBE_URL=http://127.0.0.1:18879 uv run python probes/check_composer_routes.py.
Optional index 0–3 selects a viewport/motion combination; never sends a write to the backend.
"""
from playwright.sync_api import sync_playwright
from multiprocessing import Process
import json,sys,os
from urllib.parse import urlparse
from urllib.request import urlopen
BASE=os.environ.get('ONEFEED_PROBE_URL','http://127.0.0.1:18879').rstrip('/')
API=os.environ.get('ONEFEED_PROBE_API_URL',BASE).rstrip('/')
NAV='nav[aria-label="主导航"]'
INPUT='input[aria-label="向 OneFeed 提问"]'
PATHS={
 'feed':'/', 'rss':'/?p=rss',
 **{f'following-{x}':'/following'+('?tab='+x if x!='feed' else '') for x in ['feed','accounts','tasks','inbox']},
 **{f'collect-{x}':'/collect'+('?tab='+x if x!='favorites' else '') for x in ['favorites','saved','platform','summaries']},
 **{f'agent-{x}':'/agent'+('?view='+x if x!='chat' else '') for x in ['chat','discover','memory','drafts']},
 **{f'settings-{x}':'/settings?section=sources&view='+x for x in ['subscriptions','connections','plugins','market']},
 **{f'settings-{x}':'/settings?section='+x for x in ['ai','appearance','advanced']}
}
LEGACY={'/sources':'/settings?section=sources','/market':'/settings?section=sources&view=market','/workbench':'/following?tab=tasks','/workbench?tab=inbox':'/following?tab=inbox','/workbench?tab=memory':'/agent?view=memory','/workbench?tab=drafts':'/agent?view=drafts','/settings?section=auth':'/settings?section=auth','/settings?section=plugins':'/settings?section=plugins','/settings?section=agent':'/settings?section=agent','/settings?section=status':'/settings?section=status','/settings?section=collect':'/settings?section=collect'}

def run(w,h,reduced):
 failures=[];cases=[];blocked=[];errs=[]
 def note(*a):print(w,reduced,*a,flush=True)
 def step(label,fn):
  try:fn();cases.append(label);note('PASS',label)
  except Exception as e:failures.append((label,str(e).split('Call log:')[0][:1450]));note('FAIL',label,failures[-1][1])
 with sync_playwright() as p:
  chrome=os.environ.get('ONEFEED_PROBE_CHROME','/usr/bin/google-chrome-stable')
  b=p.chromium.launch(executable_path=chrome if os.path.isfile(chrome) else None,headless=True,args=['--no-sandbox'])
  ctx=b.new_context(viewport={'width':w,'height':h},reduced_motion=reduced)
  def api(r):
   try:
    if r.request.method=='GET':r.fulfill(response=r.fetch(url=r.request.url.replace(BASE,API,1)))
    else:blocked.append(r.request.method+' '+r.request.url.split('/api/')[-1]);r.abort()
   except Exception:pass
  ctx.route(BASE+'/api/**',api)
  page=ctx.new_page();page.set_default_timeout(6000);page.on('pageerror',lambda e:errs.append(str(e)))
  def at(path):page.wait_for_function('(path)=>location.pathname+location.search===path',arg=path,timeout=6000)
  def check(identity=True):
   page.wait_for_function('''()=>{const e=document.querySelector('#onefeed-shared-composer');const i=e?.querySelector('input');if(!e||!i||e.inert)return false;let r=i.getBoundingClientRect();return getComputedStyle(e).visibility==='visible'&&r.width>20&&r.height>15&&r.top>=0&&r.bottom<=innerHeight+1&&r.right<=innerWidth+1&&r.left>=0}''',timeout=6000)
   page.wait_for_timeout(300)
   result=page.evaluate('''()=>{const e=document.querySelector('#onefeed-shared-composer');const i=e.querySelector('input');const r=i.getBoundingClientRect();const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
   return {mode:e.dataset.composerMode,identity:window.__composer===i,count:document.querySelectorAll('input[aria-label="向 OneFeed 提问"]').length,visibility:getComputedStyle(e).visibility,hit:e.contains(hit),overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth,rect:[r.left,r.top,r.right,r.bottom],inert:e.inert,value:i.value}}''')
   assert result['count']==1 and result['hit'] and result['overflow']<=1 and not result['inert'],result
   if identity:assert result['identity'],result
   return result
  def reset_identity():page.evaluate("window.__composer=document.querySelector('#onefeed-shared-composer input')")
  def nav(path):page.locator(NAV+f' a[href="{path}"]').click();page.wait_for_function('(path)=>location.pathname===path',arg=path)
  def settings():page.locator('header a[href="/settings"]').first.click();page.wait_for_function("()=>location.pathname==='/settings'")
  def tab(label,id):page.locator(f'nav[aria-label="{label}"] [data-pill-value="{id}"]').click()
  def pick(label,id):
   tab(label,id);page.locator(f'nav[aria-label="{label}"] [data-pill-value="{id}"][aria-current="page"]').wait_for();check()
  page.goto(BASE);page.wait_for_selector('#onefeed-shared-composer input',state='attached')
  reset_identity();step('feed initial',check)
  def state():
   page.locator(INPUT).fill('matrix-unsent');assert check()['value']=='matrix-unsent'
  step('draft retained seed',state)
  def following():
   nav('/following');check()
  step('following default via top nav',following)
  for id in ['accounts','tasks','inbox','feed']:
   step('following tab '+id,lambda id=id:pick('关注列表分类',id))
  step('collect default via top nav',lambda:(nav('/collect'),check()))
  for id in ['saved','platform','summaries','favorites']:step('collect tab '+id,lambda id=id:pick('收藏分类',id))
  step('Agent chat via top nav',lambda:(nav('/agent'),check()))
  for id in ['discover','memory','drafts','chat']:step('Agent view '+id,lambda id=id:pick('Agent 工具',id))
  step('settings default via top nav',lambda:(settings(),check()))
  for id in ['connections','plugins','market','subscriptions']:
   step('settings source '+id,lambda id=id:pick('来源设置',id))
  for id in ['ai','appearance','advanced','sources']:
   step('settings category '+id,lambda id=id:pick('设置分类',id))
  def draft_focus_dirty():
   pick('设置分类','appearance')
   sel=page.locator('label:has-text("默认排序") select');sel.wait_for()
   old=sel.input_value();new='engagement' if old=='freshness' else 'freshness'
   sel.select_option(new)
   discard=page.get_by_role('button',name='放弃',exact=True);discard.wait_for()
   page.locator(INPUT).focus()
   page.wait_for_timeout(350)
   out=page.evaluate('''()=>{const e=document.querySelector('#onefeed-shared-composer'),r=e.getBoundingClientRect(),d=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='放弃'),s=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='保存');const rect=x=>x.getBoundingClientRect();const overlap=b=>Math.max(0,Math.min(r.right,b.right)-Math.max(r.left,b.left))*Math.max(0,Math.min(r.bottom,b.bottom)-Math.max(r.top,b.top));return {focused:e.contains(document.activeElement),discard:overlap(rect(d)),save:overlap(rect(s)),rect:r.toJSON(),dirty:rect(d).toJSON()}}''')
   note('dirty geometry',json.dumps(out,ensure_ascii=False));assert out['focused'] and out['discard']==0 and out['save']==0,out
   assert discard.evaluate("el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))}")
   check();discard.click();discard.wait_for(state='hidden');assert sel.input_value()==old
  step('dirty settings focus and discard only',draft_focus_dirty)
  def history():
   nav('/following');check();pick('关注列表分类','accounts');nav('/collect');check();pick('收藏分类','saved')
   page.go_back();at('/collect');check();page.go_back();at('/following?tab=accounts');check();page.go_forward();at('/collect');check()
  step('browser back/forward SPA identity',history)
  def sidebar():
   nav('/following');check()
   if w<960:
    page.locator('button[aria-controls="onefeed-left-workbench"]').click()
   else:
    rail=page.locator('[data-shell-layer="rail"][data-on="true"]')
    if rail.count():rail.get_by_role('button',name='展开 Agent 工作台').click()
   side=page.locator('[data-shell-layer="full"][data-on="true"]')
   if w>=960:
    side.get_by_label('搜索对话').fill('no-match-matrix')
    assert check()['identity']
    side.get_by_label('搜索对话').fill('')
   side.locator('a[href="/settings"]').click()
   page.wait_for_function("()=>location.pathname==='/settings'")
   check()
  step('global sidebar settings link',sidebar)
  def popup():
   nav('/following');check()
   page.locator(INPUT).click()
   page.wait_for_selector('[data-agent-surface="sheet"]',state='visible')
   check()
   page.get_by_role('button',name='收起',exact=True).click()
   page.wait_for_selector('[data-agent-surface="sheet"]',state='detached')
   check();assert page.locator(INPUT).input_value()=='matrix-unsent'
  step('composer popup open close and draft preservation',popup)
  # All legacy addresses and all primary/secondary views hard-load in fresh documents (new node expected).
  for name,path in list(PATHS.items())+[(f'legacy {x}',x) for x in LEGACY]:
   expected=LEGACY.get(path,path)
   def direct(path=path,expected=expected):
    page.goto(BASE+path,wait_until='domcontentloaded');at(expected);page.locator('[data-route-motion] h1').first.wait_for();check(False)
   step('direct '+name,direct)
  note('RESULT',json.dumps({'passed':len(cases),'failed':failures,'blocked_writes':blocked,'pageerrors':errs},ensure_ascii=False))
  b.close()
  if failures or blocked or errs:sys.exit(1)

if __name__=='__main__':
 for url in (BASE,API):
  if urlparse(url).hostname not in ('127.0.0.1','localhost','::1'):
   sys.exit('Use a local disposable demo server only')
 with urlopen(API+'/api/health',timeout=5) as response:
  if not json.load(response).get('demo'):sys.exit('Refusing to probe a non-demo backend')
 args=[(1440,960,'no-preference'),(390,844,'no-preference'),(390,844,'reduce'),(1440,960,'reduce')]
 if len(sys.argv)>1:args=[args[int(sys.argv[1])]]
 ps=[Process(target=run,args=x) for x in args]
 for p in ps:p.start()
 for p in ps:p.join()
 sys.exit(1 if any(p.exitcode for p in ps) else 0)
