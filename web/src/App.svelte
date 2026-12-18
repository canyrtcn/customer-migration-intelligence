<script lang="ts">
import {onMount,tick} from 'svelte'
import Flow from './Flow.svelte'
import Cohorts from './Cohorts.svelte'
import Help from './Help.svelte'
import AISettings from './AISettings.svelte'
import AIReport from './AIReport.svelte'
import ImportMapper from './ImportMapper.svelte'
import SegmentHelp from './SegmentHelp.svelte'
import PeriodControls from './PeriodControls.svelte'
import coverArt from '../../docs/cmi-cover.png?url'
import ModelResults from './ModelResults.svelte'
import Settings from './Settings.svelte'
import Icon from './Icon.svelte'
import './style.css'
import './guide.css'
import {lang,locale,t,percent as percentLabel,serverText} from './i18n'
async function changeLanguage(next:string){
 await safe(async()=>{
  const result=await api('/api/language',{language:next})
  document.documentElement.lang=result.language
  $lang=result.language
  chatNotice='';notice=''
 })
}
let titles:Record<string,string>
$: titles={flow:$t("Portfolio flow","Portföy akışı"),matrix:$t("Transition matrix","Geçiş matrisi"),cohort:$t("Cohorts","Kohortlar"),models:$t("Experiments","Deneyler"),aiReport:$t('AI report','AI raporu'),sources:$t("Data sources","Veri kaynakları"),report:$t("Executive report","Yönetici raporu"),settings:$t("Settings","Ayarlar"),history:$t("Activity log","İşlem geçmişi"),updates:$t("Updates","Güncellemeler")}
const ids='HACD'
$: states=[$t("Highly active","Yüksek aktif"),$t("Active","Aktif"),$t("Cooling","Soğuyan"),$t("Dormant","Hareketsiz")]
let actions:Record<string,string>
$: actions={import:$t("Create data version","Veri sürümü oluştur"),switch:$t("Switch version","Sürüm değiştir"),view:$t("Save view","Görünümü kaydet"),analyze:$t("Run analysis","Analizi çalıştır")}
let timeMode:'month'|'range'|'all'='month',rangeStart=0,rangeEnd=0
let s:any,idx=0,view='flow',pick='',percent=true,chat=false,question='',reply:any,plan:any,error='',job='',busy=false,notice='',filter='',sort=false
let active=45,source='csv',start='',end='',g1='',g2='',peer='',topic='migration',resume=false
let importFile:File|undefined,inspection:any=null,mapping:Record<string,number>={}
let currency:'TRY'|'USD'|'EUR'|'GBP'|null=null,decimals:'dot'|'comma'='dot'
$: localImport=['csv','xlsx'].includes(source)
$: importReady=!localImport||(inspection&&['customer','invoice','at','amount'].every(k=>mapping[k]!=null)
 &&(mapping.currency!=null||currency!=null)&&new Set(Object.values(mapping)).size===Object.keys(mapping).length)
let chart=true,details=true,explanation=true,dedup=false,dmy=false,delimiter=','
let panel:HTMLDialogElement,input:HTMLInputElement,launcher:HTMLButtonElement
let qualityLabels:Record<string,string>
$: qualityLabels={
 raw:$t("Rows read","Okunan satır"),accepted:$t("Rows included","Analize alınan satır"),customers:$t("Distinct customers","Farklı müşteri"),invoices:$t("Sales invoices","Satış belgesi"),first:$t("First event","İlk olay"),last:$t("Last event","Son olay"),currency:$t("Currency","Para birimi"),dedup:$t("Isolate exact duplicates","Özdeş tekrarları ayır"),identical:$t("Duplicates set aside","Ayrılan tekrar"),delimiter:$t("CSV delimiter","CSV ayırıcı"),dmy:$t("Day-first conversion","Gün önce tarih dönüşümü"),
 purchase:$t("Purchase rows","Satış satırı"),refund:$t("Refund rows","İade satırı"),missing_id:$t("Missing customer ID","Müşteri kimliği eksik"),non_activity:$t("Non-qualifying transactions","Hareket sayılmayan işlem"),excluded_code:$t("Excluded product codes","Kapsam dışı ürün kodu"),nonpositive_price:$t("Zero or negative prices","Fiyatı sıfır veya negatif"),overlap:$t("Rows shared by two sheets","İki sayfada ortak satır"),
 raw_minor:$t("Total amount","Toplam tutar"),inactive_minor:$t("Non-qualifying amount","Faaliyet dışı tutar"),net_minor:$t("Net purchases","Net alışveriş tutarı"),missing_minor:$t("Amount without customer ID","Kimliksiz işlem tutarı")
}
const num=(n:number|null)=>n==null?'—':n.toLocaleString($locale,{maximumFractionDigits:2})
const pct=(n:number|null)=>n==null?'—':$percentLabel(num(n*100))
const date=(d:string)=>new Date(d+'T00:00:00').toLocaleDateString($locale,{month:'short',year:'numeric',day:'numeric'})
const sum=(a:number[])=>a.reduce((x,y)=>x+y,0)
const tag=(src:string)=>src==='demo'?$t("Synthetic cards","Sentetik kart"):src==='uci'?'UCI Online Retail II':src.toUpperCase()
$: data=s?.data
$: months=data?.months??[]
$: m=months[timeMode==='month'?idx:timeMode==='all'?months.length-1:rangeEnd]
$: fromMonth=timeMode==='range'?months[rangeStart]?.t:undefined
$: rangeDashboard=timeMode!=='month'&&['flow','matrix','report'].includes(view)
$: periodPage=['flow','matrix','report','cohort','models','aiReport'].includes(view)
$: prev=months[idx-1]
$: selected=pick&&m?.matrix?m.matrix[ids.indexOf(pick[0])][ids.indexOf(pick[1])]:null
$: rows=m?.matrix?m.matrix.flatMap((row:number[],i:number)=>row.map((n,j)=>({
 code:ids[i]+ids[j],from:states[i],to:states[j],n,den:m.kpi.denominators[i],rate:m.kpi.rates[i][j]
}))).filter((r:any)=>(!pick||pick===r.code)&&(r.from+' '+r.to+' '+r.code).toLocaleLowerCase($locale).includes(filter.toLocaleLowerCase($locale))).sort((a:any,b:any)=>sort?b.n-a.n:0):[]
function signed(x:number){return (x>0?'+':'')+num(x)}
function spark(arr:any[],i:number){
 const values=arr.map(x=>x.stock?.[i]??null),max=Math.max(...values,1)
 return values.map((v,k)=>v===null?'':((k&&values[k-1]!=null?'L':'M')+(k*110/Math.max(1,values.length-1))+','+(31-v*29/max))).join(' ')
}
async function api(path:string,body?:any,raw=false,headers:Record<string,string>={}){
 const opt:RequestInit=body===undefined?{}:{method:'POST',headers:{'x-cmi':'1','Content-Type':raw?'application/octet-stream':'application/json',...headers},body:raw?body:JSON.stringify(body)}
 if(path==='/api/report/generate')opt.signal=AbortSignal.timeout(175000)
 else if(path==='/api/ask'||path==='/api/chart')opt.signal=AbortSignal.timeout(75000)
 else if(path.startsWith('/api/ai/')||path.startsWith('/api/models/'))opt.signal=AbortSignal.timeout(22000)
 else if(path.startsWith('/api/integrations/')||path==='/api/mcp')opt.signal=AbortSignal.timeout(32000)
 let r:Response
 try{r=await fetch(path,opt)}catch(e:any){
   throw new Error(e.name==='TimeoutError'?$t("Request timed out. No automatic retry.","Yanıt zaman aşımına uğradı. İstek tekrarlanmadı."):$t("Cannot reach CMI. Check that the launcher is running.","CMI sunucusuna erişilemiyor. Başlatıcı penceresinin açık olduğunu kontrol edin."))
 }
 if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(typeof e.detail==='string'?serverText(e.detail,$lang):r.status===401?$t("Open a fresh launch link.","Yeni başlatma bağlantısı gerekli."):$t("Check parameters and permissions.","Parametreleri veya erişimi kontrol edin."))}
 return r.status===204?null:(path.includes('/export/')||path==='/api/report/export')?r.blob():r.json()
}
async function safe(fn:()=>Promise<any>){
 if(busy)return
 busy=true;error='';notice=''
 try{await fn()}catch(e:any){error=e.message}finally{busy=false}
}
async function refresh(keep=false){
 const next=await api('/api/state')
 const changed=!keep||s?.run!==next.run||s?.ai?.revision!==next.ai.revision
 if(!keep||s?.run!==next.run){chart=true;details=true;explanation=true;idx=next.data.months.length-1;rangeStart=0;rangeEnd=idx;timeMode='month';active=next.data.policy.active;percentile=next.data.policy.percentile??75;top=next.data.policy.top_percent??10;first='';offset=1;period='';band=null;focusTask='inactivity';engine='rules';turns=[];question='';resume=false;reply=null;pick='';filter=''}
 s=next
 if(!['csv','xlsx',...next.connections].includes(source))source='csv'
 if(changed){engine=next.ai.provider;turns=[];resume=false}
}
onMount(()=>{safe(async()=>{
 const key=location.hash.slice(1)
 if(key){history.replaceState(null,'',location.pathname);await api('/unlock',key,true)}
 await refresh()
})})
function go(next:string){
 view=next;filter='';notice='';question=''
 if(next==='history'&&!busy)safe(()=>refresh(true))
 if(!['flow','matrix'].includes(next))pick=''
 if(next==='models'){period=data.models.inactivity?.detail.find((r:any)=>r.model===data.models.inactivity.candidate)?.t||'';band=null;focusTask='inactivity'}
 window.scrollTo(0,0)
}
function connectionsSaved(result:any){
 s={...s,integrations:result.info,connections:result.connections,external:['operator','http'].includes(result.info.mcp)}
 if(!['csv','xlsx',...s.connections].includes(source))source='csv'
 peer=''
}
function openSource(kind:'sqlite'|'rest'){resetFile();source=kind;go('sources')}
async function openSettings(section?:string){
 go('settings')
 if(section){
   await tick()
   document.getElementById(section)?.scrollIntoView({behavior:'auto',block:'start'})
 }
}
async function mcpCounts(){return (await api('/api/mcp',{})).stock}
function timeChanged(){pick='';reply=null;filter='';first='';offset=1}
function choose(p:string){pick=pick===p?'':p;filter=''}
function openPlan(body:any){return safe(async()=>{plan=await api('/api/plan',body);panel.showModal()})}
function resetFile(){importFile=undefined;inspection=null;mapping={};currency=null;decimals='dot'}
function setFile(file?:File){
 resetFile()
 if(!file)return
 importFile=file
 source=/\.xlsx$/i.test(file.name)?'xlsx':'csv'
 inspectFile()
}
function inspectFile(sheet=0,detect=true){
 const file=importFile
 if(!file)return
 safe(async()=>{
   inspection=null
   if(file.size>12_000_000)throw new Error($t('Choose a file smaller than 12 MB.','12 MB’den küçük bir dosya seçin.'))
   const result=await api('/api/import/columns?source='+source+'&sheet='+sheet+'&detect='+detect+'&delimiter='+encodeURIComponent(delimiter),file,true)
   if(file!==importFile)return
   inspection=result
   mapping=result.columns
   delimiter=result.delimiter
   if(mapping.event_id==null)dedup=false
 })
}
function reportUsage(result:any){s={...s,live:result.live,ai:{...s.ai,used:result.used}}}
function stage(){
 safe(async()=>{
 if(!start||!end)throw new Error($t("Enter coverage dates.","Kapsam tarihlerini belirtin."))
 const local=['csv','xlsx'].includes(source)
 if(local&&(!importFile||!importReady))throw new Error($t('Match the required columns and check currency before importing.','İçe aktarmadan önce zorunlu sütunları ve para birimini eşleştirin.'))
 if(!local&&!confirm($t("Connect to the configured source in read-only mode?","Yapılandırılmış kaynağa salt okunur bağlantı kurulacak. Devam edilsin mi?")))return
 const options:Record<string,string>={}
 if(local)options['x-cmi-mapping']=JSON.stringify({columns:mapping,sheet:inspection.sheet,digest:inspection.digest,currency,decimals})
 plan=await api('/api/stage?source='+source+'&start='+start+'&end='+end+'&dmy='+(local&&dmy)+'&dedup='+(local&&dedup)+'&delimiter='+encodeURIComponent(source==='csv'?delimiter:',')+(g1?'&gap_start='+g1+'&gap_end='+g2:''),local?importFile:'',true,options)
 panel.showModal()
 })
}
async function accept(){
 await safe(async()=>{
  const kind=plan.plan.kind
  job=await api('/api/confirm',{id:plan.id,fingerprint:plan.fingerprint})
  panel.close()
  try{
    for(;;){
      await new Promise(r=>setTimeout(r,300))
      const [st,result]=await api('/api/jobs/'+job)
      if(st==='failed')throw new Error(serverText(result,$lang))
      if(st==='done')break
    }
    await refresh(kind==='view')
    if(kind!=='view')go(kind==='analyze'?'models':'flow')
    notice=kind==='view'?$t("View saved to history.","Görünüm geçmişe kaydedildi."):$t("Verified version opened.","Doğrulanmış sürüm açıldı.")
  }finally{job=''}
 })
}
function dismiss(){panel.close();if(plan)safe(()=>api('/api/dismiss/'+plan.id,{}))}
let first='',offset=1,percentile=75,top=10
let focusTask='inactivity',period='',band:number|null=null
let turns:any[]=[],conversation:HTMLDivElement
let engine='rules',from:HTMLElement|null=null
let connections:AISettings,pending:any=null,chatNotice=''
$: engineName=engine==='local'?$t("Local model","Yerel model"):engine==='rules'?$t("Built-in explanations","Yerel açıklama"):engine==='go'?'OpenCode Go':engine==='codex'?'ChatGPT · Codex':'OpenAI API'
$: modelName=engine==='codex'?[(s?.ai.codex.model||$t("Automatic","Otomatik")),s?.ai.codex.effort].filter(Boolean).join(' · '):engine==='local'?s?.local_model:s?.ai.api_model
$: chartName=provider==='go'?'OpenCode Go · '+s?.ai.api_model:provider==='openai'?'OpenAI API · '+s?.ai.api_model:
 provider==='gemini'?'Antigravity · '+(s?.ai.chart_model||$t("Automatic","Otomatik")):
 provider==='codex'?'Codex · '+(s?.ai.codex.model||$t("Automatic","Otomatik")):s?.providers[provider]
$: externalMode=['codex','openai','go'].includes(engine)
$: blockedReason=rangeDashboard?$t('Use the AI report for this date range or switch to a monthly view for chat.','Bu tarih aralığı için AI raporunu, sohbet için Ay ay görünümünü kullanın.'):externalMode?(!available?$t("Choose an analysis for commentary.","Yorum için bir analiz seçin."):!['demo','uci'].includes(s?.run)?$t("External models are disabled for this dataset.","Bu veri sürümünde dış model kapalı."):s?.live===0?$t("Request limit reached. Review AI settings.","İstek sınırı doldu. AI Ayarlarını kontrol edin."):''):''
function configured(delta:any){
 s={...s,...delta,cached:[],resumable:[]}
 engine=delta.ai.provider;resume=false;turns=[];question='';reply=null
 if(!available&&engine!=='rules')go('flow')
 chatNotice=engine==='rules'?$t("Models disconnected.","Model bağlantıları kapatıldı."):$t("Settings applied. You will be asked before each message.","Ayarlar uygulandı. Her mesaj için onayınız istenecek.")
 openAnalysis()
}
let width=1440
let paneWidth=356
let dragging:{id:number,x:number,w:number}|null=null
$: paneMax=Math.max(320,Math.min(760,width>1180?width-760:width-56))
$: paneMin=Math.min(320,width)
$: paneDisplay=width<520?width:Math.max(paneMin,Math.min(paneMax,paneWidth))
function resizeStart(e:PointerEvent){
 if(e.button!==0||width<520)return
 const target=e.currentTarget as HTMLElement
 target.setPointerCapture(e.pointerId)
 dragging={id:e.pointerId,x:e.clientX,w:paneDisplay}
 e.preventDefault()
}
function resizeMove(e:PointerEvent){
 if(dragging?.id===e.pointerId)paneWidth=Math.max(paneMin,Math.min(paneMax,dragging.w+dragging.x-e.clientX))
}
function resizeEnd(){dragging=null}
function resizeKey(e:KeyboardEvent){
 const next=e.key==='ArrowLeft'?paneDisplay+24:e.key==='ArrowRight'?paneDisplay-24:e.key==='Home'?paneMin:e.key==='End'?paneMax:null
 if(next===null)return
 paneWidth=Math.max(paneMin,Math.min(paneMax,next))
 e.preventDefault()
}
$: available=!rangeDashboard&&['flow','matrix','cohort','models','sources','report'].includes(view)
$: context=available?{view,selected:['flow','matrix','report'].includes(view)?pick:'',
 first:view==='cohort'?first:'',offset:view==='cohort'?offset:1,
 task:view==='models'?focusTask:'inactivity',period:view==='models'?period:'',band:view==='models'?band:null}:null
$: thread=JSON.stringify([s?.run,m?.t,context??view,$lang,s?.ai.revision])
$: visible=turns.filter(t=>t.thread===thread)
$: contextLabel=view==='models'?(focusTask==='inactivity'?$t("Inactivity","Hareketsizlik"):$t("Distribution","Dağılım"))+(period?' · '+period.slice(0,7):'')+(band!==null?' · '+$percentLabel(band*20+'–'+(band+1)*20):''):
 view==='cohort'&&first?first.slice(0,7)+' · +'+offset+$t(' months',' ay'):pick?pick[0]+' → '+pick[1]:m?date(m.t):''
$: examples=available?[$t("Explain this analysis","Bu analizi açıkla"),$t("What can we infer?","Çıkarım yap"),$t("Explain the rows and columns","Satır ve sütunları açıkla"),
 ...(view==='models'?(focusTask==='inactivity'?[$t("What is Brier score?","Brier ne demek?"),$t("What is ROC-AUC?","ROC-AUC nedir?"),$t("What is lift?","Lift nedir?"),$t("Can I trust the decision?","Karara güvenebilir miyim?")]:[$t("How is error calculated?","Hata nasıl hesaplanır?"),$t("Can I trust the decision?","Karara güvenebilir miyim?")]):
 view==='cohort'?[$t("How is this rate calculated?","Bu oran nasıl hesaplanıyor?"),$t("What should I check next?","Sonra neye bakayım?")]:
 view==='sources'?[$t("Clean the data","Veriyi temizle"),$t("Show missing records","Eksik kayıtları göster")]:[$t("Which group grew?","Hangi grup arttı?"),$t("What is the return rate?","Geri dönüş oranı nedir?"),$t("How is this calculated?","Nasıl hesaplanıyor?")])]:
 [$t("Which group grew?","Hangi grup arttı?"),$t("Clean the data","Veriyi temizle"),$t("Start a new analysis","Yeni analiz başlat"),$t("Suggest a method","Yöntem öner"),$t("Prepare a report","Rapor hazırla")]
function preview(){
 openPlan({kind:'analyze',active,percentile,top_percent:top})
}
function focusModel(binary:boolean,t:string,b:number|null,open:boolean){
 focusTask=binary?'inactivity':'migration';period=t;band=b
 if(open)openAnalysis(true)
}
async function openAnalysis(explain=false){
 if(!chat)from=document.activeElement as HTMLElement
 chat=true;await tick();input?.focus({preventScroll:true})
 if(conversation)conversation.scrollTop=conversation.scrollHeight
 if(explain&&!busy)ask($t("Explain this analysis","Bu analizi açıkla"))
}
async function logTurn(entry:any){
 turns=[...turns.slice(-23),entry];await tick()
 if(conversation)conversation.scrollTop=conversation.scrollHeight
}
function clearChat(){
 const id=visible.find(t=>t.conversation)?.conversation
 const current=thread
 safe(async()=>{
   if(id)await api('/api/chat/clear',{conversation:id})
   turns=turns.filter(t=>t.thread!==current)
   question='';chatNotice='';reply=null
 })
}
async function ask(text=question){
 text=text.trim()
 if(!text||busy)return
 chatNotice=''
 if(/[@\\]|(?:[\w.-]+\/){2,}|[\w.-]+\/[\w.-]+\.[a-z]{2,8}\b|(?:^|[\s"'(:=])(?:\/|~\/|\.\.?\/)|https?[:/]|file:|[a-z]:[\\/]|(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AIza|AKIA|bearer\s|eyJ)[\w.-]{6,}|(?:api[ _-]?key|password|token|secret|şifre|anahtar)\s*[:=]|[\w-]{32,}|\d{7,}/i.test(text.normalize('NFKC'))){
    question='';chatNotice=$t("Remove file paths, credentials and private information.","Dosya yolu, anahtar veya özel bilgi yazmayın.");return
 }
 if(blockedReason){chatNotice=blockedReason;return}
 const localModel=engine==='local',useApi=engine==='openai'||engine==='go',external=externalMode
 const destination=engineName+' · '+modelName+(useApi?$t(" · Charges may apply. Continue?"," · Ücret oluşabilir. Devam edilsin mi?"):$t(" · May use your subscription quota. Continue?"," · Abonelik kotası kullanılabilir. Devam edilsin mi?"))
 const prompt=external?$t("This sends your question, up to three previous exchanges for this selection and aggregate sample results. Omit personal information. ","Sorunuz, aynı seçime ait son üç mesaj çifti ve örneğin toplu bulguları gönderilecek. Özel bilgi yazmayın. ")+destination:
  $t("Send your question and allowed response types to the local model? Tables stay in CMI.","Sorunuz ve izinli yanıt türleri yerel model sunucusuna gönderilecek. Tablolar gönderilmez. Devam edilsin mi?")
 if((external||localModel)&&!confirm(prompt)){chatNotice=$t("Cancelled. Message was not sent.","İptal edildi. Mesaj gönderilmedi.");return}
 const key=thread,info=contextLabel
 const body={run:s.run,text,date:m.t,local_model:localModel,context,codex:engine==='codex',language:$lang,
  conversation:external?(visible.find(t=>t.conversation)?.conversation??crypto.randomUUID().replaceAll('-','')):undefined,
  openai:engine==='openai',go:engine==='go',api_consent:external||localModel,ai_revision:s.ai.revision}
 question=''
 pending={thread:key,text,source:engineName}
 await safe(async()=>{
   await tick()
   if(conversation)conversation.scrollTop=conversation.scrollHeight
   try{
    const result=await api('/api/ask',body)
    if(external&&result.used!=null)s={...s,live:result.live,ai:{...s.ai,used:result.used}}
    reply=result;pending=null
    await logTurn({thread:key,text,info,result,conversation:body.conversation})
   }catch(e:any){
    if(external){try{await refresh(true)}catch(update:any){chatNotice=update.message}}
    pending=null
    await logTurn({thread:key,text,info,result:{action:'denied',failed:true,message:e.message}})
   }finally{
    if(key!==thread)chatNotice=$t("Return to the previous selection and date to see the answer.","Yanıt önceki seçiminiz altında. Aynı döneme ve seçime dönerek görebilirsiniz.")
   }
 })
 input?.focus({preventScroll:true})
}
function follow(a:string){
 if(a==='save'){
   if(['sources','integrations','history','updates','settings'].includes(view))go('report')
   save('assistant');return
 }
 if(a==='export'){download();return}
 if(a==='experiment'&&reply.days){
   openPlan({kind:'analyze',active:reply.days,channel:'assistant'});return
 }
 if(a==='sources'){
  if(reply.source&&['csv','xlsx',...s.connections].includes(reply.source))source=reply.source
  dedup=!!reply.dedup
 }
 if(reply.selected)pick=reply.selected
 go(({experiment:'models',methods:'models',restore:'history',quality:'sources',stock:'flow'} as any)[a]||a)
 if(innerWidth<=1180)chat=false
}
function save(channel='manual'){openPlan({kind:'view',date:m.t,view,selected:pick,percent,chart,details,explanation,channel})}
function download(){
 if(confirm($t("Download the aggregate tables and manifest as a ZIP file?","Toplu tablolar ve manifest ZIP olarak bu cihaza indirilecek. Devam edilsin mi?")))safe(async()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(await api('/api/export/'+s.run,{}));a.download='CMI-'+s.run+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
 })
}
async function toggle(){
 if(!chat){await openAnalysis();return}
 chat=false;await tick();(from?.isConnected?from:launcher)?.focus({preventScroll:true})
}
$: provider=s?.ai.chart??'codex'
$: canResume=s?.resumable.includes(provider)
$: cached=!resume&&s?.cached.includes(provider+'/'+topic)
let release:any=null
function updates(action:'check'|'install'|'rollback'){
 const info=s.updates
 if(action==='install'&&!confirm('v'+release.version+$t(" will be downloaded from GitHub, verified and used on next launch. Continue?"," paketi GitHub’dan indirilecek ve doğrulandıktan sonra sonraki açılışta çalışacak. Devam edilsin mi?")))return
 if(action==='rollback'&&!confirm($t("Use v","Sonraki açılış için v")+info.previous+$t(" at the next launch? Data stays unchanged."," seçilsin mi? Veriler değişmez.")))return
 safe(async()=>{
  const body=action==='install'?{token:release.token}:action==='rollback'?{target:info.target}:{}
  release=null
  const result=await api('/api/updates/'+action,body)
  await refresh(true)
  if(action==='check')release=result
  else notice=$t("Use v","Sonraki açılış için v")+result.target+$t(" selected."," seçildi.")
 })
}
function suggest(){
 const name=chartName
 if(!cached&&!confirm(name+$t(" will receive a chart design request. Check that additional billing is off. Continue?"," için bir grafik türü sorusu gönderilecek. Oturum bağlamı kotadan düşebilir. İşlem geri alınamaz. Ek ücretin kapalı olduğunu kontrol ettiniz mi?")))return
 safe(async()=>{
  try{
   const r=await api('/api/chart',{provider,topic,resume,cached_only:cached,consent:!cached,run:s.run,ai_revision:s.ai.revision})
   reply={message:$t("Suggested chart · ","Önerilen grafik türü · ")+titles[r.view],action:r.view,evidence:name+(r.cached?$t(" · cached"," · önbellekten"):$t(" · new response"," · yeni yanıt"))}
   await logTurn({thread,text:$t("Suggest a chart","Grafik öner"),result:reply})
  }finally{await refresh(true)}
 })
}
function heat(i:number,j:number,n:number,den:number){
 return !den?'—':!data.policy.late&&['HD','AD','DC'].includes(ids[i]+ids[j])?'×':percent?pct(m.kpi.rates[i][j]):num(n)
}
</script>
<svelte:window bind:innerWidth={width} on:keydown={(e)=>{if(e.key==='Escape'&&chat&&!document.querySelector('dialog[open]'))toggle()}}/>
<dialog bind:this={panel} on:cancel|preventDefault={dismiss}>
 {#if plan}
 <div class="eyebrow">{$t("Preview · valid for 10 minutes","İşlem önizlemesi · 10 dakika")}</div>
 <h2>{actions[plan.plan.kind]??$t("Confirm","Onay")}</h2>
 <p>{$t("Source version ·","Kaynak sürüm ·")} {plan.plan.run} / {plan.plan.rev}</p>
 {#if plan.plan.kind==='import'}
 <p>{tag(plan.plan.source)} · {plan.plan.start} — {plan.plan.end}</p>
 <p>{num(plan.plan.quality.raw)} {$t("rows read,","satırdan")} {num(plan.plan.quality.accepted)} {$t("accepted. Missing IDs in","satır alınacak. Kimliksiz")} {num(plan.plan.quality.missing_id||0)}{$t(", non-qualifying events in",", faaliyet dışı")} {num(plan.plan.quality.non_activity||0)} {$t("rows.","satır ayrılacak.")}</p>
 <p>{num(plan.plan.quality.customers)} {$t("customers ·","müşteri ·")} {num(plan.plan.quality.invoices)} {$t("invoices ·","satış belgesi ·")} {num(plan.plan.quality.refund||0)} {$t("refund rows","iade satırı")}<br/>{plan.plan.quality.first} — {plan.plan.quality.last}</p>
 <p>{$t("Exact duplicates ·","Özdeş tekrarlar ·")} {plan.plan.quality.dedup?num(plan.plan.quality.identical||0)+$t(" rows isolated"," satır ayrıldı"):$t("Reject duplicate keys","Yinelenen anahtar reddedilir")}</p>
 {#if plan.plan.gaps.length}<p>{$t("Coverage gap ·","Boşluk ·")} {plan.plan.gaps[0].join(' — ')}</p>{/if}
 <p>{$t("Net volume","Net hacim")} {num(plan.plan.quality.net_minor/100)} {plan.plan.quality.currency}{$t(". Refunds remain negative. Items on one invoice count as one purchase.",". Negatif iade tutarı korunur. Aynı belgenin kalemleri bir alışveriş sayılır.")}</p>
 {:else if plan.plan.kind==='switch'}<p>{$t("Target ·","Hedef ·")} {plan.plan.target}</p>
 {:else if plan.plan.kind==='view'}<p>{titles[plan.plan.view]} · {plan.plan.date} · {plan.plan.selected||$t("All flows","Tüm akışlar")}</p>
 {:else}
 <p>{$t("Activity threshold","Aktiflik eşiği")} {data.policy.active} → {plan.plan.active} {$t("days","gün")}<br/>
 {$t("Highly active threshold","Yüksek aktif eşiği")} {data.policy.percentile??75} → {plan.plan.percentile}{$t(" percentile",". yüzdelik")}<br/>
 {$t("Risk list","Risk listesi")} {$percentLabel(data.policy.top_percent??10)} → {$percentLabel(plan.plan.top_percent)}</p>
 <p>{$t("All periods will be recalculated. Model results will be marked as exploratory.","Seçili kaynağın tüm dönemleri yeniden hesaplanacak. Model sonuçları keşif amaçlı işaretlenecek.")}</p>{/if}
 {#if plan.plan.channel==='assistant'}<p>{$t("Analyst suggestion · awaiting your approval.","Analist önerisi · Kullanıcı onayı bekleniyor.")}</p>{/if}
 <p>{$t("The previous version is retained. Your source stays unchanged.","Önceki sürüm korunur. Kaynak sistem değişmez.")}</p>
 <small>{$t("Plan ·","Plan ·")} {plan.fingerprint}</small>
 {#if error}<p role="alert">{error}</p>{/if}
 <div class="bar"><button disabled={busy} on:click={dismiss}>{$t("Cancel","Vazgeç")}</button><button class="primary" disabled={busy} on:click={accept}>{$t("Confirm and apply","Onayla ve uygula")}</button></div>
 {/if}
</dialog>
{#if error}<div class="alert" role="alert">{error} <button on:click={()=>error=''}>{$t("Close","Kapat")}</button></div>{/if}
{#if m&&s}
{#key $lang}
<AISettings bind:this={connections} state={s} {api} saved={configured} openIntegrations={()=>openSettings('settings-integrations')}/>
<header inert={chat&&width<=1180}>
 <button class="brand" on:click={()=>go('flow')} aria-label={$t('CMI home','CMI ana sayfa')}>
 <span class="brand-wordmark" aria-hidden="true" style:background-image={'url('+coverArt+')'}></span>
 </button>
 <span class="subtitle">Customer Migration Intelligence</span>
 <div class="spacer"></div>
 <select aria-label={$t("Data version","Veri sürümü")} disabled={busy} value={s.run} on:change={e=>{openPlan({kind:'switch',target:e.currentTarget.value}); e.currentTarget.value=s.run}}>
 {#each s.runs as run}<option value={run[0]}>{tag(run[1])}{run[0].length>5?' · '+run[0].slice(0,6):''}</option>{/each}
 </select>
 <select class="language" aria-label="Language / Dil" value={$lang} disabled={busy} on:change={e=>changeLanguage(e.currentTarget.value)}>
  <option value="en" lang="en">EN</option><option value="tr" lang="tr">TR</option>
 </select>
 <button class="gear" class:chosen={view==='settings'} aria-label={$t("Settings","Ayarlar")} title={$t("Settings","Ayarlar")} disabled={busy} on:click={()=>openSettings()}><Icon name="gear"/></button>
 <button class="primary" bind:this={launcher} aria-expanded={chat} on:click={toggle}><Icon name="ai"/>{$t("Analyst","Analist")}</button>
</header>
<div class="layout" class:chat class:resizing={!!dragging} style:--assistant-width={paneDisplay+'px'}>
<nav inert={chat&&width<=1180}>
 {#each Object.entries(titles) as [k,title]}
 <button class:chosen={view===k} aria-current={view===k?'page':undefined} on:click={()=>go(k)}><Icon name={k==='aiReport'?'ai':k}/>{title}</button>
 {/each}
 <button class="config-link" disabled={busy} on:click={()=>connections.open()}><Icon name="gear"/>{$t("AI settings","AI Ayarları")}</button>
 <div class="sideinfo"><b>{data.quality.currency}</b> · {data.policy.active} {$t("/ 90 days","/ 90 gün")}<br/>{$t("Coverage starts","Kapsam başlangıcı")}<br/>{data.policy.start}<br/>{$t("End (exclusive)","Bitiş (hariç)")}<br/>{data.policy.end}
 {#if s.about}
  <div class="side-license">
   <button class="side-link" on:click={()=>openSettings('settings-license')}>v{s.about.version} · {s.about.license}</button>
   <a href={s.about.repo_url} target="_blank" rel="noopener noreferrer">github.com/{s.about.author}</a>
  </div>
 {/if}
 </div>
</nav>
<main inert={chat&&width<=1180}>
{#if busy}<div class="progress" role="status">{$t("Working…","İşleniyor…")} {#if job}<button on:click={()=>api('/api/stop/'+job,{})}>{$t("Cancel","İptal et")}</button>{/if}</div>{/if}
{#if notice}<div class="progress" role="status">{notice}</div>{/if}
<div class="top">
 <div><div class="eyebrow">{tag(data.source)} · {data.quality.currency}</div><h1>{titles[view]}</h1></div>
 <div class="bar">
 {#if available}<button class="ai-trigger" class:chosen={chat} aria-expanded={chat} on:click={()=>openAnalysis()}><Icon name="ai"/>{$t("AI analysis","AI Analiz")}</button>{/if}
 {#if periodPage}
  <PeriodControls {months} bind:mode={timeMode} bind:index={idx} bind:start={rangeStart} bind:end={rangeEnd}
   showMonth={view!=='models'} disabled={busy} changed={timeChanged}/>
  {#if timeMode==='month'&&['flow','matrix','cohort','report'].includes(view)}
   <button aria-label={$t('Save view','Görünümü kaydet')} title={$t('Save','Kaydet')} on:click={()=>save()}><Icon name="save"/></button>
  {/if}
 {/if}
 <button disabled={busy} class="bi" aria-label="BI" on:click={download} title={$t('Download the full dataset BI package','Tüm veri setinin BI paketini indir')}><Icon name="download"/><span>BI</span></button>
 </div>
</div>
{#if data.policy.late||data.policy.gaps.length}<p class="warn">{$t("Late records or coverage gaps detected. Forecasting is disabled.","Geç kayıt veya veri boşluğu var. Tahmin kapalı.")}</p>{/if}
{#if rangeDashboard}
 <AIReport state={s} at={m.t} mode={timeMode} {fromMonth} {api} overview showFlow={view==='flow'}
  openReport={()=>go('aiReport')} settings={()=>connections.open()} usage={reportUsage}/>
{:else if ['flow','matrix','report'].includes(view)}
 {#if m.stock}
 {#if view==='report'}
 <div class="customize"><span>{$t("Report contents","Rapor bileşenleri")}</span>
 <label><input type="checkbox" bind:checked={explanation}/> {$t("Commentary","Yorum")}</label>
 <label><input type="checkbox" bind:checked={chart}/> {$t("Flow","Akış")}</label>
 <label><input type="checkbox" bind:checked={details}/> {$t("Table","Tablo")}</label>
 <button on:click={()=>window.print()}>{$t("Print / PDF","Yazdır / PDF")}</button></div>
 {/if}
 <div class="numbers">
 {#each states as name,i}
 <div><div class="cap"><b>{ids[i]}</b>{name}
 <SegmentHelp index={i} {name} policy={data.policy} currency={data.quality.currency}/>
 </div><strong>{num(m.stock[i])}</strong>
 <div class="delta">{m.kpi&&prev?.stock?signed(m.kpi.delta[i])+$t(" customers"," kişi"):$t("First snapshot","İlk kesit")}</div>
 <svg viewBox="0 0 110 32" aria-hidden="true"><path d={spark(months.slice(0,idx+1),i)} fill="none" stroke="#002FA7" stroke-width="2"/></svg>
 </div>
 {/each}
 </div>
 {:else}<p>{$t("Insufficient coverage. There are","Bu tarihte kapsam yetersiz. Durumu bilinmeyen")} {m.unknown} {$t("unclassified records.","kayıt var.")}</p>{/if}
 {#if m.matrix}
 {@const total=sum(m.stock)}
 {@const paired=m.kpi.paired}
 {@const ret=m.kpi.returning}
 <div class="chartHead"><div><h2>{pick?states[ids.indexOf(pick[0])]+' → '+states[ids.indexOf(pick[1])]:$t("Segment movements","Segment hareketleri")}</h2>
 <span>{selected!=null?num(selected)+$t(" selected"," kişi seçildi"):num(paired)+$t(" matched customers"," eşleşen müşteri")} · {num(total)} {$t("customers now","kişi son stok")}</span>
 <Help title={$t("Customer movements","Müşteri hareketleri")} meaning={$t("Follow each band from last month on the left to this month on the right. Wider bands represent more customers.","Solda önceki ay, sağda seçilen ay vardır. Kalın bağlantılar daha fazla müşteriyi gösterir. İlk gözlemler ayrı eklenir.")} formula={$t("Current total = matched + first seen + observed again","Son stok = eşleşenler + ilk gözlem + yeniden gözlenenler")} example={num(total)+' = '+num(paired)+' + '+num(sum(m.flow.new))+' + '+num(sum(m.flow.back))}/></div>
 <div class="bar">
 {#if pick}<button on:click={()=>choose('')}>{$t("All","Tümü")}</button>{/if}
 <button class:chosen={view==='flow'} on:click={()=>go('flow')}>{$t("Flow","Akış")}</button><button class:chosen={view==='matrix'} on:click={()=>go('matrix')}>{$t("Matrix","Matris")}</button>
 </div></div>
 {#if pick}
 {@const denominator=m.kpi.denominators[ids.indexOf(pick[0])]}
 <div class="reading">{#if denominator}
 {$t(`Of ${num(denominator)} matched customers, ${num(selected)} are now in the ${states[ids.indexOf(pick[1])].toLowerCase()} group.`,`Başlangıçtaki ${num(denominator)} eşleşen kişiden ${num(selected)} kişi ${states[ids.indexOf(pick[1])]} grubunda.`)}
 <Help title={$t("Selected transition","Seçilen geçiş")} meaning={$t("Use all customers in the starting group seen in both months. Filtering the destination leaves this number unchanged.","Payda, başlangıç grubundaki iki ayda da izlenebilen kişilerdir. Hedefe göre filtreleme bu sayıyı değiştirmez.")} formula={num(selected)+' ÷ '+num(denominator)+' × 100 = '+pct(selected/denominator)}/>
 {:else}{$t("No matched customers in this group. The rate is undefined.","Bu grupta izlenebilen müşteri olmadığı için oran hesaplanamıyor.")}{/if}</div>
 {:else if view!=='report'}<p class="reading">{$t(`The dormant group changed from ${num(prev.stock[3])} to ${num(m.stock[3])} customers (${signed(m.kpi.delta[3])}).`,`Hareketsiz müşteri sayısı geçen ay ${num(prev.stock[3])}, bu ay ${num(m.stock[3])}. Değişim ${signed(m.kpi.delta[3])} kişi.`)} {#if m.kpi.return_rate!=null}{$t("Out of every 100 previously dormant customers, about","Daha önce hareketsiz olan her 100 kişiden yaklaşık")} {Math.round(100*m.kpi.return_rate)} {$t("became active again.","kişi yeniden aktif oldu.")}{/if}</p>
 {/if}
 {#if view==='report'&&explanation}
 <article>
 <p>{$t(`On ${date(m.t)}, ${num(m.kpi.entering_d)} customers became dormant and ${num(ret)} returned to activity. The dormant group changed by ${signed(m.kpi.delta[3])} customers.`,`${date(m.t)} tarihinde ${num(m.kpi.entering_d)} kişi hareketsiz oldu. ${num(ret)} kişi yeniden aktif oldu. Hareketsiz müşteri sayısındaki net değişim ${signed(m.kpi.delta[3])} kişi.`)}</p>
 <p>{$t("In total,","Toplam")} {sum(m.flow.new)} {$t("first seen,","ilk gözlem,")} {sum(m.flow.exit)} {$t("confirmed exits,","kesin çıkış,")} {sum(m.flow.lost)} {$t("lost to follow-up and","izlem kaybı ve")} {sum(m.flow.back)} {$t("observed again. First observations alone cannot prove acquisition. Movement does not establish cause.","yeniden gözlem var. İlk gözlem edinimi kanıtlamaz. Hareketler davranışın nedenini belirlemez.")}</p>
 <div>{$t("Observed net volume ·","Gözlenen net hacim ·")} {num(sum(m.volume)/100)} {data.quality.currency} {$t("/ 90 days","/ 90 gün")} <Help title={$t("Net volume","Net hacim")} meaning={$t("Includes sales and refunds over the last 90 days for customers classified at this snapshot.","Bu kesitte sınıflandırılmış müşterilerin son 90 günde görülen satış ve iadelerini kapsar.")} formula={$t("Net volume = sales − absolute value of refunds","Net hacim = satış tutarları toplamı − iadelerin mutlak tutarı")} example={$t("Refunds reduce volume without resetting the last purchase date.","İade hacmi azaltır, son alışveriş tarihini değiştirmez.")}/></div>
 <p class="fine">{$t("Snapshot ·","Kesit ·")} {m.t} / {s.run} · {data.policy.active} {$t("and 90 days.","ve 90 gün.")} {data.source==='uci'?$t("Events assumed known when they occurred.","Olay zamanında bilindiği varsayıldı."):''}</p>
 </article>
 {/if}
 {#if view!=='matrix'}
 {#if view!=='report'||chart}<div class="dates"><span>{date(prev.t)} · {num(sum(prev.stock))}</span><span>{date(m.t)} · {num(total)}</span></div>
 <Flow snapshot={m} selected={pick} choose={choose}/>{/if}
 {:else}
 <div class="legend"><span>{$t("H · Highly active","H · Yüksek aktif")}</span><span>{$t("A · Active","A · Aktif")}</span><span>{$t("C · Cooling","C · Soğuyan")}</span><span>{$t("D · Dormant","D · Hareketsiz")}</span></div>
 <div class="heat">
 <button on:click={()=>percent=!percent}>{percent?$t("% → Count","% → Adet"):$t("Count → %","Adet → %")}</button>
 {#each ids.split('') as id}<b>{id}</b>{/each}
 {#each m.matrix as row,i}
 <b>{ids[i]}</b>
 {#each row as n,j}
 {@const rate=m.kpi.rates[i][j]??0}
 <button aria-label={states[i]+' → '+states[j]+', '+n+$t(" customers"," kişi")} class:marked={pick===ids[i]+ids[j]} style:background={'rgba(0,47,167,'+(.035+rate*.96)+')'} style:color={rate>.56?'white':'#101525'} on:click={()=>choose(ids[i]+ids[j])}>{heat(i,j,n,sum(row))}</button>
 {/each}{/each}
 </div>
 <p class="fine">{$t("Rows show last month, columns show this month. A cross means a move is impossible in one month. A dash means there is no denominator. Percentages always use the whole row.","Satır geçen ayki, sütun bu ayki gruptur. × işareti bu geçişin tek ayda mümkün olmadığını, çizgi ise oran için yeterli gözlem bulunmadığını gösterir. Yüzdeyi hesaplarken satırın tamamı kullanılır.")}</p>
 {/if}
 {@const newCount=sum(m.flow.new)}
 <div class="factline">
  <span>{$t("First seen","İlk gözlem")} <b>{num(newCount)}</b>
   <Help title={$t("First seen","İlk gözlem")}
    meaning={$t(`Count each customer whose first recorded purchase falls between ${date(prev.t)} (included) and ${date(m.t)} (excluded). Someone who only changed groups was already in the data.`,`${date(prev.t)} dahil, ${date(m.t)} hariç olmak üzere bu aralıkta ilk alışveriş kaydı görülen kişileri birer kez sayarız. Zaten izlediğimiz birinin grup değiştirmesi bu sayıyı artırmaz.`)}
    formula={$t(`${num(total)} in this snapshot − ${num(paired)} present in both − ${num(sum(m.flow.back))} observed again = ${num(newCount)} first seen`,`Bu ay izlenen ${num(total)} − iki ayda da izlenen ${num(paired)} − yeniden izlenebilen ${num(sum(m.flow.back))} = ilk kez görülen ${num(newCount)} kişi`)}
    example={newCount?$t('An earlier purchase outside this dataset is possible. This count alone cannot measure acquisition.','Kişi veri kapsamı dışında daha önce alışveriş yapmış olabilir. Bu sayı tek başına yeni kazanılan müşteri sayısını göstermez.'):$t('Zero means no first recorded purchases in this interval. Existing customers may still have shopped or returned.','Sıfır, bu aralıkta ilk kez gördüğümüz kimse olmadığı anlamına gelir. Mevcut müşteriler alışveriş yapmış veya geri dönmüş olabilir.')}/>
  </span>
  <span>{$t("Newly dormant","Hareketsizliğe geçiş")} <b>{num(m.kpi.entering_d)}</b>
   <Help title={$t("Newly dormant","Hareketsizliğe geçiş")}
    meaning={$t('These people had bought within the previous 90 days at the last snapshot. By this snapshot, more than 90 days had passed since their last purchase. Count only people observed both times.','Önceki ay son alışverişinin üzerinden en fazla 90 gün geçmişken bu ay 90 günü aşan kişileri sayarız. İki ayda da izlenenler hesaba girer.')}
    formula={states.slice(0,3).map((state,i)=>state+' ('+num(m.matrix[i][3])+')').join(' + ')+' = '+num(m.kpi.entering_d)}
    example={$t(`The dormant group now has ${num(m.stock[3])} customers. ${num(m.matrix[3][3])} were already dormant, ${num(m.kpi.entering_d)} just became dormant and ${num(m.flow.back[3]+m.flow.new[3])} had no previous classification.`,`Bu ay toplam ${num(m.stock[3])} kişi hareketsiz. Bunların ${num(m.matrix[3][3])} kişisi zaten hareketsizdi, ${num(m.kpi.entering_d)} kişisi bu ay hareketsiz oldu. Önceki ay grubu bilinmeyenlerin sayısı ${num(m.flow.back[3]+m.flow.new[3])}.`)}/>
  </span>
  <span>{$t("Reactivated","Geri dönüş")} <b>{num(ret)} · {pct(m.kpi.return_rate)}</b>
   <Help title={$t("Reactivation rate","Geri dönüş oranı")}
    meaning={$t('Start with the customers who were dormant last month and can still be followed. How many have returned to either active group?','Geçen ay hareketsiz olup bu ay da izlenebilen müşterilerden kaçı yeniden aktif veya yüksek aktif gruba geçti?')}
    formula={m.kpi.denominators[3]?'('+num(m.matrix[3][0])+' + '+num(m.matrix[3][1])+') ÷ '+num(m.kpi.denominators[3])+' × 100 ≈ '+pct(m.kpi.return_rate):$t('No matched customers were dormant last month. The rate is undefined.','Önceki ayda izlenebilen hareketsiz müşteri yok. Bu yüzden oran hesaplanamaz.')}
    example={m.kpi.denominators[3]?$t(`Of ${num(m.kpi.denominators[3])} customers, ${num(m.matrix[3][0])} are now highly active and ${num(m.matrix[3][1])} active. That makes ${num(ret)} returns.`,`${num(m.kpi.denominators[3])} kişiden ${num(m.matrix[3][0])} kişi yüksek aktif, ${num(m.matrix[3][1])} kişi aktif oldu. Böylece ${num(ret)} kişi geri döndü.`):''}/>
  </span>
 </div>
 {#if view!=='report'||details}
 <div class="chartHead"><h2>{$t("Transition table","Geçiş tablosu")} <Help title={$t("Transition table","Geçiş tablosu")} meaning={$t("Each row represents one path from a starting group to a destination, including customers who stayed in place.","Her satır bir başlangıç grubundan bir hedef grubuna geçen ya da aynı grupta kalan müşterileri gösterir.")} formula={$t("Denominator = all matched customers from this starting group","Payda = aynı başlangıç grubundan tüm hedeflere giden kişi sayılarının toplamı")} example={$t("If a group starts with 50 matched customers, all four destinations use 50 as the denominator.","Payda 50 ise, aynı başlangıca ait dört satırın da paydası 50 kalır.")}/></h2><input placeholder={$t("Search segments","Segment ara")} aria-label={$t("Search segments","Segment ara")} bind:value={filter}/></div>
 <div class="table"><table><thead><tr><th>{$t("Start","Başlangıç")}</th><th>{$t("Destination","Hedef")}</th><th><button on:click={()=>sort=!sort}>{$t("Customers","Kişi")} {sort?'↓':''}</button></th><th>{$t("Denominator","Payda")}</th><th>{$t("Rate","Oran")}<Help title={$t("Transition rate","Geçiş oranı")} meaning={$t("The share of a starting group that arrived at the selected destination.","Başlangıç grubunun hangi bölümünün belirtilen hedefe geçtiğini gösterir.")} formula={$t("Customers arriving ÷ matched starting customers × 100","Hedefe giden kişi ÷ başlangıç grubunda eşleşen kişi × 100")} example={$t("If 10 out of 50 move to cooling, the rate is 20%.","50 kişiden 10 kişi soğuyan gruba geçtiyse oran %20 olur.")}/></th></tr></thead>
 <tbody>{#each rows as r}<tr><td><button on:click={()=>choose(r.code)}>{r.from}</button></td><td>{r.to}</td><td>{num(r.n)}</td><td>{num(r.den)}</td><td>{pct(r.rate)}</td></tr>{/each}</tbody></table></div>
 {/if}
 {:else}<p>{$t("No comparable prior snapshot for this month.","Bu kesitte karşılaştırılabilir önceki ay bulunmuyor.")}</p>{/if}
 <p class="fine">{$t("H threshold ·","H eşiği ·")} {data.policy.f??'—'} {$t("invoices and","belge ve")} {num(data.policy.m/100)} {data.quality.currency} {$t("· A/H within","· A/H son")} {data.policy.active} {$t("days · C through 90 days · D over 90 days.","gün · C en çok 90 gün · D 90 günden uzun.")}</p>
{:else if view==='cohort'}
<Cohorts {data} cutoff={m.t} start={fromMonth} bind:first bind:offset ask={()=>openAnalysis(true)}/>
{:else if view==='settings'}
<Settings state={s} policy={data.policy} bind:active bind:percentile bind:top {preview} {busy}
 canRestore={['demo','uci'].includes(data.source)&&s.run!==data.source}
 restore={()=>openPlan({kind:'switch',target:data.source})}
 {api} saved={connectionsSaved} {openSource} {download} counts={mcpCounts}
 openAI={()=>connections.open()} openUpdates={()=>go('updates')} {changeLanguage}/>
{:else if view==='models'}
<div class="experiment-bar">
 <div><b>{$t("Experiment settings","Deney ayarları")}</b>
 <p class="fine">{$t("Active for","Aktiflik")} {data.policy.active} {$t("days ·","gün ·")} {data.policy.percentile??75}{$t(" percentile · Risk list",". yüzdelik · Risk listesi")} {$percentLabel(data.policy.top_percent??10)}</p></div>
 <button on:click={()=>openSettings('settings-parameters')}><Icon name="settings"/>{$t("Edit parameters","Ayarları düzenle")}</button>
</div>
{#if data.models.test_start}<p class="fine">{$t("Validation starts","Doğrulama başlangıcı")} {date(data.models.validation_start)} {$t("· Final test starts","· Son test başlangıcı")} {date(data.models.test_start)}{$t(". Each experiment has its own test period.",". Her deneyin kendi test ayları vardır.")}</p>{/if}
{#if !data.models.migration}
<section>
<h2>{$t("New experiment","Yeni deney")}</h2>
<p>{$t("Requires at least 21 complete monthly snapshots, uninterrupted coverage and mature test outcomes. Shorter series support segmentation only.","En az 21 tam aylık kesit, kesintisiz gözlem ve sonuçları bilinen test ayları gerekir. Kısa serilerde yalnız segmentler hesaplanır.")}</p>
<label>{$t("Maximum days since purchase for active customers","Aktif kabul edilen en uzun süre (gün)")}<input type="number" min="32" max="59" bind:value={active}/></label>
<button class="primary" disabled={busy} on:click={preview}>{$t("Preview","Önizle")}</button>
</section>
{/if}
{#if data.models.exploratory}<p class="warn">{$t("Reusing the same periods makes this exploratory. Validate on fresh data.","Aynı dönemleri yeniden kullanan bu deney keşif amaçlıdır. Yeni veriyle doğrulanmalıdır.")}</p>{/if}
{#key s.run}
{#each ['migration','inactivity'] as k}
{#if data.models[k]}
<ModelResults task={data.models[k]} binary={k==='inactivity'} exploratory={data.models.exploratory} top={data.policy.top_percent??10} from={fromMonth} through={timeMode==='range'?m.t:undefined} showTrend={timeMode!=='month'} focus={focusModel}/>
{/if}
{/each}
{/key}
{:else if view==='aiReport'}
<AIReport state={s} at={m.t} mode={timeMode} {fromMonth} {api} settings={()=>connections.open()} usage={reportUsage}/>
{:else if view==='sources'}
<section><div class="chartHead"><h2>{$t("Import and validate","Veri al ve doğrula")}</h2>
 <button on:click={()=>openSettings('settings-integrations')}>{$t('Manage connections','Bağlantıları yönet')}</button></div>
<p>{$t("The current version is preserved. Only CMI changes. Dates are local and the end date is exclusive.","Mevcut sürüm korunur. Güncelleme yalnız CMI içinde uygulanır. Tarihler yerel, bitiş hariç.")}</p>
<div class="form"><label>{$t("Source","Kaynak")}<select bind:value={source} disabled={busy} on:change={resetFile}>{#each ['csv','xlsx',...s.connections] as option}<option value={option}>{option.toUpperCase()}</option>{/each}</select></label>
{#if localImport}<label>{$t('Choose a CSV or Excel file','CSV veya Excel dosyası seçin')}<input type="file" accept=".csv,.xlsx" disabled={busy} on:change={e=>setFile(e.currentTarget.files?.[0])}/></label>{/if}
<label>{$t("Start","Başlangıç")}<input type="date" bind:value={start}/></label><label>{$t("End","Bitiş")}<input type="date" bind:value={end}/></label>
<label>{$t("Gap start (optional)","Varsa veri boşluğu başlangıcı")}<input type="date" bind:value={g1}/></label><label>{$t("Gap end","Boşluk bitişi")}<input type="date" bind:value={g2}/></label></div>
{#if localImport&&inspection}
 <ImportMapper info={inspection} bind:columns={mapping} bind:currency bind:decimals {busy} selectSheet={sheet=>inspectFile(sheet,false)}/>
 <details><summary>{$t('File and date options','Dosya ve tarih seçenekleri')}</summary>
  <div class="form">
   {#if source==='csv'}<label>{$t('CSV delimiter','CSV ayırıcı')}<select bind:value={delimiter} disabled={busy} on:change={()=>inspectFile(0,false)}><option value=",">{$t('Comma','Virgül')}</option><option value=";">{$t('Semicolon','Noktalı virgül')}</option></select></label>{/if}
   <label>{$t('Transaction date format','İşlem tarihi biçimi')}<select bind:value={dmy}><option value={false}>ISO · YYYY-MM-DD</option><option value={true}>DD.MM.YYYY</option></select></label>
   {#if mapping.event_id!=null}<label><input type="checkbox" bind:checked={dedup}/>{$t('Set aside exact duplicate events','Özdeş olay tekrarlarını ayır')}</label>{/if}
  </div>
 </details>
{:else if localImport}
 <p class="fine">{$t('Select your file to review the suggested column matches.','Önerilen sütun eşleşmelerini görmek için dosyayı seçin.')}</p>
{/if}
<button class="primary" disabled={busy||!importReady} on:click={stage}>{$t("Review quality","Kaliteyi incele")}</button>
</section>
<h2>{$t("Quality checks for current data","Etkin verinin kalite kaydı")}<Help title={$t("Data quality","Veri kalitesi")} meaning={$t("Excluded records do not enter the analysis. An invoice can contain multiple rows for the same customer.","Ayrılan kayıtlar analize girmez. Bir müşterinin aynı belgede birden çok satırı olabilir.")} formula={$t("Rows read = rows accepted + rows set aside","Satır sayısı = kabul edilen + ayrılan satırlar")} example={$t("An invoice with three items counts as three rows and one invoice.","Bir faturada üç kalem varsa üç satır ama yalnız bir satış belgesi sayılır.")}/></h2>
<p>{data.source==='uci'?$t("UCI events are assumed known when they occurred. ","UCI verisinde kayıtların olay anında bilindiği varsayıldı. "):''}{data.policy.late} {$t("late records ·","geç kayıt ·")} {data.policy.gaps.length} {$t("known gaps. Missing identifiers are isolated.","bilinen boşluk. Eksik kimlikler ayrı tutuldu.")}</p>
<div class="table"><table><tbody>{#each Object.entries(data.quality.rows||data.quality) as [key,v]}<tr><td>{qualityLabels[key]||key}</td><td>{typeof v==='number'?(key.endsWith('_minor')?num(v/100)+' '+data.quality.currency:num(v)):typeof v==='boolean'?(v?$t("Yes","Evet"):$t("No","Hayır")):v??'—'}</td></tr>{/each}</tbody></table></div>
<section><h2>{$t("MCP connection","MCP bağlantısı")}</h2><p>{s.external?$t("Local program configured by the administrator","Yönetici tarafından seçilmiş yerel program"):$t("Separate CMI process","Ayrı süreçte yerel CMI örneği")} {$t("· Aggregate segment counts only.","· Yalnız toplu stok sayıları.")}</p>
<button on:click={()=>safe(async()=>{peer=(await mcpCounts()).join(' / ')})}>{$t("Fetch counts","Stok getir")}</button>
{#if peer}<p>H / A / C / D · {peer}</p>{/if}</section>
{:else if view==='updates'}
{@const info=s.updates}
<section>
 <div class="eyebrow">{$t("GitHub Releases · Pinned repository","GitHub Releases · Sabitlenen depo")}</div>
 <h2>Customer Migration Intelligence · v{info.running}</h2>
 <p style="overflow-wrap:anywhere"><a class="repo-link" href={'https://github.com/'+info.repo} target="_blank" rel="noopener noreferrer">{info.repo}</a>{#if s.about} · <a class="repo-link" href={s.about.license_url} target="_blank" rel="noopener noreferrer">{s.about.license}</a>{/if}</p>
 <p>{$t("GitHub CLI checks for a stable release only on request. No analysis data is sent.","Yalnızca siz istediğinizde GitHub CLI ile en son kararlı sürüm sorgulanır. Veri ve analitik sonuçlarınız gönderilmez.")}</p>
 {#if info.damaged}
 <p class="warn">{$t("Cannot read the release record. Using the safe base version.","Yerel sürüm kaydı okunamadı. Güvenli başlangıç sürümü kullanılıyor.")}</p>
 {:else if info.running!==info.target}
 <p class="warn" role="status">v{info.target} {$t("is ready. Stop the server and restart the app.","hazır. Sunucuyu kapatıp uygulamayı yeniden başlatın.")}</p>
 {:else}
 <button class="primary" disabled={busy} on:click={()=>updates('check')}>{$t("Check for updates","Güncellemeleri denetle")}</button>
 {/if}
 {#if release?.available}
 <article aria-live="polite">
  <h2>{$t("New version · v","Yeni sürüm · v")}{release.version}</h2>
  <p>{num(release.size/1024)} {$t("KiB · valid for 10 minutes","KiB · 10 dakika geçerli")}</p>
  <p style="overflow-wrap:anywhere">SHA-256 · <code>{release.digest}</code></p>
  {#if info.writable}
  <button class="primary" disabled={busy} on:click={()=>updates('install')}>{$t("Download and verify","İndir ve doğrula")}</button>
  {:else}<p>{$t("A Python virtual environment is required.","Yerel kurulum için Python sanal ortamı gerekli.")}</p>{/if}
 </article>
 {:else if release}<p role="status">{release.version?$t("The app is up to date.","Uygulama güncel."):$t("No stable release yet.","Henüz kararlı sürüm yayımlanmadı.")}</p>{/if}
</section>
{#if info.previous}
 <div class="record"><b>{$t("Previous version · v","Önceki sürüm · v")}{info.previous}</b>
 <button disabled={busy||!info.writable} on:click={()=>updates('rollback')}>{info.running===info.previous?$t("Cancel update","Güncellemeyi iptal et"):$t("Restore previous version","Önceki sürüme dön")}</button></div>
{/if}
<p class="fine">{$t("Installation verifies the pinned repository, version, SHA-256 digest and dependencies. Manage data versions separately in the activity log.","Kurulum sabitlenen depoyu, sürümü, SHA-256 özetini ve bağımlılıkları denetler. Değişiklik yalnız uygulamayı etkiler. Veri sürümleri işlem geçmişinden yönetilir.")}</p>
{:else}
<h2>{$t("Data versions","Veri sürümleri")}</h2>
{#each s.runs as r}<div class="record"><b>{tag(r[1])}</b><span>{r[0]}</span><button disabled={busy||r[0]===s.run} on:click={()=>openPlan({kind:'switch',target:r[0]})}>{r[0]===s.run?$t("Current","Etkin"):$t("Restore version","Bu sürüme dön")}</button></div>{/each}
<h2>{$t("Saved views","Kaydedilen görünümler")}</h2>
{#each s.views as v}<div class="record">{titles[v[2].view]} · {v[2].date} · {v[1]}<button disabled={s.run!==v[1]} on:click={()=>{timeMode='month';go(v[2].view);idx=months.findIndex((o:any)=>o.t===v[2].date);pick=v[2].selected;percent=v[2].percent;chart=v[2].chart??true;details=v[2].details??true;explanation=v[2].explanation??true}}>{$t("Open","Aç")}</button></div>
{:else}<p>{$t("No saved views yet.","Henüz kayıt yok.")}</p>{/each}
<h2>{$t("Last 60 actions","Son 60 işlem")}</h2>
{#each s.logs as l}<div class="record">{new Date(l[0]*1000).toLocaleString($locale)} <b>{l[1]}</b><span>{l[2]} · {l[3]}</span></div>{/each}
{/if}
</main>
{#if chat}
<aside id="assistant-panel" aria-label={$t("AI analysis chat","AI analiz sohbeti")}>
{#if width>=520}
 <!-- svelte-ignore a11y_no_noninteractive_tabindex a11y_no_noninteractive_element_interactions (Focusable window splitter with keyboard resizing.) -->
 <div class="chat-resize" role="separator" tabindex="0" aria-controls="assistant-panel"
  aria-label={$t('Resize AI chat','AI sohbet genişliği')} aria-orientation="vertical"
  aria-valuemin={paneMin} aria-valuemax={paneMax} aria-valuenow={Math.round(paneDisplay)}
  on:pointerdown={resizeStart} on:pointermove={resizeMove} on:pointerup={resizeEnd}
  on:pointercancel={resizeEnd} on:lostpointercapture={resizeEnd} on:keydown={resizeKey}></div>
{/if}
<div class="chat-title" role="group" aria-label={$t("Selected analysis and period","Seçili analiz ve dönem")}><div><h2><Icon name="ai"/>{$t("Analyst","Analist")}</h2><span class="fine">{titles[view]} · {contextLabel}</span></div>
<div class="chat-tools">
<button disabled={busy} on:click={()=>connections.open()} title={$t("AI settings","AI Ayarları")} aria-label={$t("Open chat settings","Sohbet ayarlarını aç")}><Icon name="gear"/></button>
<button on:click={toggle} aria-label={$t("Close","Kapat")}><Icon name="close"/></button></div></div>
 <div class="engine">
 <strong>{engineName}</strong>{#if modelName}<span class="fine"> · {modelName}</span>{/if}
 {#if blockedReason}<div class="chat-notice" role="status">{blockedReason}</div>
 {:else if engine==='local'}<div class="fine">{$t("The local model selects an explanation or action without receiving tables.","Yerel model açıklama veya işlem seçer. Tablolar gönderilmez.")}</div>
 {:else if engine==='rules'}<div class="fine">{$t("Built-in explanations are active. No language model is connected.","Hazır açıklamalar açık. Dil modeli kullanılmıyor.")}</div>
 {:else if s.live!=null}<div class="fine">{$t("Requests left ·","Kalan istek ·")} {s.live}</div>{/if}
 <button class="open-settings" aria-label={$t("Open AI settings","AI Ayarlarını aç")} disabled={busy} on:click={()=>connections.open()}>{$t("AI settings","AI Ayarları")}</button>
 {#if chatNotice}<span class="fine chat-notice" role="status">{chatNotice}</span>{/if}
 </div>
<div class="chat-scroll" bind:this={conversation}>
 {#if !visible.length&&!pending}
 <div class="hello"><b>{available?$t("What does this result mean?","Bu sonuç ne anlatıyor?"):$t("How can I help?","Nasıl yardımcı olabilirim?")}</b>
 <p>{view==='cohort'?$t("Select a cell to see who came back and when.","Tablodan bir hücre seçin. Birlikte kimlerin ne zaman geri döndüğünü okuyalım."):view==='models'?$t("Select a test month or a risk band to compare forecasts with observations.","Bir test ayı veya risk aralığı seçin. Tahminle gözlemi karşılaştıralım."):$t("Write a question or start with a suggestion below.","Bir soru yazın veya aşağıdaki önerilerden başlayın.")}</p></div>
 {/if}
 <div role="log" aria-live="polite" aria-label={$t("Conversation","Konuşma")}>
 {#each visible as turn,i}
 <div class="bubble">{turn.text}</div>
 <article class:failed={turn.result.failed}><b class="who">{turn.result.failed?$t("No response","Yanıt alınamadı"):turn.result.comment?(turn.result.router==='openai'?'OpenAI API':turn.result.router==='go'?'OpenCode Go':'Codex')+$t(" · AI interpretation"," · AI yorumu"):turn.result.router==='evidence'?$t('Calculated evidence','Hesaplanan bulgu'):turn.result.router==='scope'?$t('Check selection','Seçimi kontrol edin'):turn.result.router==='local'?$t("Local model · Analyst","Yerel model · Analist"):$t("Built-in explanations","Yerel açıklama")}</b>
 {#if turn.result.comment}<p class="chat-message">{turn.result.comment}</p><b class="who">{$t("Calculated evidence","Hesaplanan bulgu")}</b>{/if}
 {#if turn.result.warning}<p class="chat-notice">{turn.result.warning}</p>{/if}
 <div class="chat-message">{turn.result.message}</div>
 {#if turn.result.failed}<button disabled={busy} on:click={()=>{question=turn.text;input?.focus()}}>{$t("Restore question","Soruyu geri getir")}</button>{/if}
 {#if turn.result.evidence}<div class="evidence">{turn.result.evidence}</div>{/if}
 {#if i===visible.length-1&&!['denied','clarify','explain'].includes(turn.result.action)}<button on:click={()=>{reply=turn.result;follow(turn.result.action)}}>{turn.result.days?$t("Review plan","Planı incele"):$t("Open action","İşleme git")}</button>{/if}</article>
 {/each}
 {#if pending&&pending.thread===thread}
 <div class="bubble">{pending.text}</div>
 <div class="waiting" role="status">{pending.source} {$t("is responding…","yanıtı bekleniyor…")}</div>
 {:else if busy}<div class="fine" role="status">{$t("Working…","İşleniyor…")}</div>{/if}
 </div>
</div>
<div class="chat-bottom">
 <div class="prompts" aria-label={$t("Suggested questions","Önerilen sorular")}>{#each examples as ex}<button class="example" disabled={busy} on:click={()=>ask(ex)}>{ex}</button>{/each}</div>
 <form on:submit|preventDefault={()=>ask()}><input bind:this={input} bind:value={question} maxlength="300" placeholder={busy?$t("Waiting for a reply…","Yanıt bekleniyor…"):$t("Ask about this result…","Bu sonuç hakkında sor…")} aria-label={$t("Ask the analyst","Analiste sor")}/><button class="primary" disabled={busy||!question.trim()} aria-label={$t("Send","Gönder")}><Icon name="send"/></button></form>
 <div class="chat-actions">
 <button on:click={clearChat} disabled={!visible.length||busy}>{$t("Clear chat","Sohbeti temizle")}</button>
 <span class="fine">{$t('Session only','Yalnız bu oturumda')}</span></div>
 <details class="ai-options"><summary>{$t("AI chart suggestion","Model ile grafik önerisi")}</summary>
 <p>{chartName} {$t("· Sends a fixed chart question. Reuses cached suggestions for this version and topic.","· Sabit bir grafik sorusu gönderilir. Aynı sürüm ve konu için önbellek kullanılır.")}</p>
<select aria-label={$t("Topic","Konu")} disabled={busy} bind:value={topic}><option value="migration">{$t("Flow","Akış")}</option><option value="cohorts">{$t("Cohort","Kohort")}</option><option value="model evaluation">{$t("Experiment","Deney")}</option></select>
{#if ['deepseek','ember'].includes(provider)}<label><input type="checkbox" disabled={busy||!canResume} bind:checked={resume}/> {$t("Continue the current Go conversation","Mevcut Go konuşmasına devam et")}</label>{/if}
{#if !['demo','uci'].includes(data.source)}<p>{$t("External models are disabled for private datasets.","Özel sürümlerde dış model çağrısı kapalı.")}</p>
{:else if s.live===0&&!cached}<p>{$t("Live requests are off. Built-in actions remain available.","Canlı istek kapalı. Yerel komutlar kullanılabilir.")}</p>{/if}
<button disabled={(s.live===0&&!cached)||busy||!['demo','uci'].includes(data.source)} on:click={suggest}>{cached?$t("Open cached suggestion","Önbellekten aç"):$t("Get suggestion","Öneri al")}</button></details>
</div>
</aside>
{/if}
</div>
{/key}
{:else}<p class="loading">{$t("CMI · Opening workspace…","CMI · Yerel çalışma alanı açılıyor…")}</p>{/if}
