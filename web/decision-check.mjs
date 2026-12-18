// Exercise the real application endpoints with an in-process Go transport fixture.
import {chromium} from 'playwright-core'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import {mkdtempSync,rmSync,existsSync,readFileSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'

const root=fileURLToPath(new URL('../',import.meta.url))
const home=mkdtempSync(join(tmpdir(),'cmi-decision-'))
const exe=join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python')
const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('CMI_')))
const fixture=`
from unittest.mock import patch
from cmi.server import main
from cmi.ai_settings import GO, GO_MODELS, GO_COMPLETIONS

reports_generated=0

def send(url, **options):
    if url==GO_MODELS:
        return {'data':[{'id':'deepseek-v4.1-flash','name':'DeepSeek V4.1 Flash','type':'chat',
                         'recommended_api':'chat-completions','modalities':{'output':['text']},
                         'capabilities':{'reasoning':{'effort':['low','high']}}}]}
    if url==GO+'/v1/usage':
        return {'usage':{p:{'status':'ok','percent':1} for p in ('rolling','weekly','monthly')}}
    assert url==GO_COMPLETIONS and options['session']
    body=options['body']
    is_report='[summary]' in body['messages'][0]['content']
    global reports_generated
    if is_report:
        reports_generated+=1
        assert body['reasoning_effort']=='low' and body['max_tokens']==16384
        reply=('[summary]\\nDormancy rose for part of the portfolio even as active groups recovered. '
               'Review new dormancy and reactivation together before choosing a retention intervention.\\n'
               '[findings]\\n77 customers became dormant and 82 reactivated. The reactivation rate uses the prior '
               'dormant customers who can be matched across both snapshots.\\n'
               '[actions]\\nAsk customer analytics to examine which earlier group contributed the most entries. '
               'Run a retention pilot with a holdout and measure incremental return and contact opt-outs.\\n'
               '[limits]\\nMovement describes customer activity. Confirm coverage and monitor a later cohort before scaling.')
        if reports_generated==1:reply+=' A cut-off idea would'
    else:
        reply='## How to read this snapshot\\n1. **77** customers moved into dormancy. Compare transitions with the prior snapshot.'
    return {'choices':[{'finish_reason':'length' if is_report and reports_generated==1 else 'stop','message':{'content':reply}}]}

with patch('cmi.ai_settings.request_json',side_effect=send):
    main()
`
let browser,service
async function start(){
 service=spawn(existsSync(exe)?exe:'python',['-c',fixture,'--no-browser','--watch-stdin'],{
   cwd:root,env:{...env,CMI_HOME:home},windowsHide:true,stdio:['pipe','pipe','inherit']})
 const url=await new Promise((resolve,reject)=>{
   service.stdout.once('data',data=>resolve(data.toString().trim()))
   service.once('exit',()=>reject(Error('CMI launch failed')))
 })
 return url
}
async function stop(){
 if(service?.exitCode===null){
   const exited=once(service,'exit')
   service.stdin.end()
   await exited
 }
}
try{
 browser=await chromium.launch({channel:'chrome',headless:true})
 const page=await browser.newPage({viewport:{width:1440,height:1060}})
 page.setDefaultTimeout(9500)
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 const button=name=>page.getByRole('button',{name,exact:true}).first()
 const click=name=>button(name).click()
 const shot=async(name)=>{
   if(process.env.CMI_ASSETS==='1')await page.screenshot({path:join(root,'docs',name+'.png'),animations:'disabled',fullPage:name==='ai-decision-report'})
 }
 await page.goto(await start())
 await page.getByRole('heading',{name:'Portfolio flow'}).waitFor()
 assert.match(await page.locator('.brand-wordmark').evaluate(el=>getComputedStyle(el).backgroundImage),/cmi-cover/ )
 await click('AI settings')
 const settings=page.getByRole('dialog',{name:'AI settings'})
 await settings.getByRole('button',{name:'OpenCode Go',exact:true}).click()
 await settings.getByLabel('Available models',{exact:true}).selectOption('deepseek-v4.1-flash')
 const testKey='fixture-only-'+'x'.repeat(30)
 await settings.getByLabel('API key',{exact:true}).fill(testKey)
 if(process.platform==='win32')assert(await settings.getByRole('checkbox',{name:'Remember this key on this computer'}).isChecked())
 await click('Use in chat')
 await settings.waitFor({state:'hidden'})
 const panel=page.locator('#assistant-panel')
 const handle=panel.getByRole('separator',{name:'Resize AI chat'})
 const before=(await panel.boundingBox()).width
 const h=await handle.boundingBox()
 await page.mouse.move(h.x+4,h.y+h.height/2)
 await page.mouse.down()
 await page.mouse.move(h.x-120,h.y+h.height/2,{steps:9})
 await page.mouse.up()
 assert((await panel.boundingBox()).width>before+85)
 await handle.focus()
 await page.keyboard.press('ArrowRight')
 assert((await panel.boundingBox()).width>before+60)
 page.once('dialog',d=>d.accept())
 await click('Explain this analysis')
 await panel.getByText(/77 customers moved into dormancy/).waitFor()
 await panel.getByText('Calculated evidence').waitFor()
 await page.keyboard.press('Escape')
 await click('AI report')
 const report=page.locator('.decision-report')
 await report.getByRole('heading',{name:'Segment distribution'}).waitFor()
 assert(await report.getByText('690',{exact:true}).isVisible())
 page.once('dialog',d=>d.accept())
 await click('Request AI report')
 await report.getByRole('heading',{name:'AI recommendations'}).waitFor()
 await report.getByText(/provider ended the reply early/).waitFor()
 assert(!await report.innerText().then(text=>text.includes('A cut-off idea would')))
 await report.getByText(/holdout and measure incremental return/).waitFor()
 assert(await report.getByRole('table',{name:'Transition counts'}).isVisible())
 const downloading=page.waitForEvent('download')
 await click('Excel')
 const workbook=await downloading
 await workbook.saveAs(join(home,'decision.xlsx'))
 assert.equal(readFileSync(join(home,'decision.xlsx')).subarray(0,2).toString(),'PK')
 const pdf=await page.pdf({format:'A4',printBackground:true})
 assert.equal(pdf.subarray(0,4).toString(),'%PDF')
 if(process.env.CMI_ASSETS==='1'){
   page.once('dialog',d=>d.accept())
   await click('Request AI report')
   await report.getByText(/provider ended the reply early/).waitFor({state:'hidden'})
 }
 await shot('ai-decision-report')
 const time=page.getByLabel('Time view',{exact:true})
 await time.selectOption('range')
 await page.getByLabel('Start month',{exact:true}).selectOption({index:18})
 await page.getByLabel('End month (inclusive)',{exact:true}).selectOption({index:20})
 await report.getByText(/3\/3 observed months/).waitFor()
 await report.getByText(/2\/2 comparable month pairs/).waitFor()
 await report.getByRole('img',{name:'Monthly segment counts',exact:true}).waitFor()
 assert.equal(await report.getByRole('heading',{name:'AI commentary',exact:true}).count(),0)
 await time.selectOption('all')
 await report.getByText(/21\/21 observed months/).waitFor()
 await click('Portfolio flow')
 await report.getByRole('img',{name:'Sum of adjacent monthly customer flows'}).waitFor()
 await click('Transition matrix')
 await report.getByRole('table',{name:'Transition counts'}).waitFor()
 await click('Experiments')
 await page.getByRole('img',{name:'Distribution error by test month'}).waitFor()
 await time.selectOption('range')
 await page.getByLabel('Start month',{exact:true}).selectOption({index:3})
 await page.getByLabel('End month (inclusive)',{exact:true}).selectOption({index:5})
 await page.getByText('There are no observed values in this period.').first().waitFor()
 await click('Cohorts')
 await page.getByText(/Rows start within the selected months/).waitFor()
 await click('Data sources')
 const custom='Client ID;Invoice No;Transaction Date;Net Amount;Currency\n' +
              'D001;A101;2024-01-05;145.50;TRY\nD002;A102;2024-05-10;120.00;TRY\n'
 await page.locator('input[type=file]').setInputFiles({name:'example-transactions.csv',mimeType:'text/csv',buffer:Buffer.from(custom)})
 await page.getByRole('heading',{name:'Match your columns'}).waitFor()
 assert.equal(await page.getByLabel('Customer ID',{exact:true}).inputValue(),'0')
 assert.equal(await page.getByLabel('Invoice or order ID',{exact:true}).inputValue(),'1')
 assert.equal(await page.getByLabel('Transaction date',{exact:true}).inputValue(),'2')
 assert.equal(await page.getByLabel('Transaction amount',{exact:true}).inputValue(),'3')
 await page.getByLabel('Start',{exact:true}).fill('2024-01-01')
 await page.getByLabel('End',{exact:true}).fill('2024-07-01')
 await page.getByRole('heading',{name:'Match your columns'}).click()
 await shot('guided-import')
 await click('Review quality')
 await page.getByRole('dialog').getByText(/2 rows read/).waitFor()
 await click('Cancel')
 if(process.platform==='win32'){
   await stop()
   await page.goto(await start())
   await click('Analyst')
   await panel.locator('.engine strong').getByText('OpenCode Go').waitFor()
   await panel.getByText('· deepseek-v4.1-flash',{exact:true}).waitFor()
   assert(!readFileSync(join(home,'.ai-credentials.dpapi')).includes(Buffer.from(testKey)))
 }
 assert.deepEqual(errors,[])
 console.log('Protected key restore, resizable chat, provider response, AI report, XLSX/PDF, period ranges and guided upload passed')
}finally{
 if(browser)await browser.close()
 await stop()
 rmSync(home,{recursive:true,force:true,maxRetries:5,retryDelay:120})
}
