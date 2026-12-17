<script lang="ts">
import {onMount,tick} from 'svelte'
import Flow from './Flow.svelte'
import Cohorts from './Cohorts.svelte'
import Help from './Help.svelte'
import AISettings from './AISettings.svelte'
import ModelResults from './ModelResults.svelte'
import Settings from './Settings.svelte'
import Icon from './Icon.svelte'
import './style.css'
import './guide.css'
const titles:Record<string,string>={flow:'Portföy akışı',matrix:'Geçiş matrisi',cohort:'Kohortlar',models:'Deneyler',sources:'Veri kaynakları',report:'Yönetici raporu',settings:'Parametreler',history:'İşlem geçmişi',updates:'Güncellemeler'}
const states=['Yüksek aktif','Aktif','Soğuyan','Hareketsiz'],ids='HACD'
const actions:Record<string,string>={import:'Veri sürümü oluştur',switch:'Sürüm değiştir',view:'Görünümü kaydet',analyze:'Analizi çalıştır'}
let s:any,idx=0,view='flow',pick='',percent=true,chat=false,question='',reply:any,plan:any,error='',job='',busy=false,notice='',filter='',sort=false
let active=45,source='csv',files:FileList,start='',end='',g1='',g2='',peer='',topic='migration',provider='deepseek',resume=false
let chart=true,details=true,explanation=true,dedup=false,dmy=false,delimiter=','
let panel:HTMLDialogElement,input:HTMLInputElement,launcher:HTMLButtonElement
const qualityLabels:Record<string,string>={
 raw:'Okunan satır',accepted:'Analize alınan satır',customers:'Farklı müşteri',invoices:'Satış belgesi',first:'İlk olay',last:'Son olay',currency:'Para birimi',dedup:'Özdeş tekrarları ayır',identical:'Ayrılan tekrar',delimiter:'CSV ayırıcı',dmy:'Gün önce tarih dönüşümü',
 purchase:'Satış satırı',refund:'İade satırı',missing_id:'Müşteri kimliği eksik',non_activity:'Hareket sayılmayan işlem',excluded_code:'Kapsam dışı ürün kodu',nonpositive_price:'Fiyatı sıfır veya negatif',overlap:'İki sayfada ortak satır',
 raw_minor:'Toplam tutar',inactive_minor:'Faaliyet dışı tutar',net_minor:'Net alışveriş tutarı',missing_minor:'Kimliksiz işlem tutarı'
}
const num=(n:number|null)=>n==null?'—':n.toLocaleString('tr-TR',{maximumFractionDigits:2})
const pct=(n:number|null)=>n==null?'—':'%'+num(n*100)
const date=(d:string)=>new Date(d+'T00:00:00').toLocaleDateString('tr-TR',{month:'short',year:'numeric',day:'numeric'})
const sum=(a:number[])=>a.reduce((x,y)=>x+y,0)
const tag=(src:string)=>src==='demo'?'Sentetik kart':src==='uci'?'UCI Online Retail II':src.toUpperCase()
$: data=s?.data
$: months=data?.months??[]
$: m=months[idx]
$: prev=months[idx-1]
$: selected=pick&&m?.matrix?m.matrix[ids.indexOf(pick[0])][ids.indexOf(pick[1])]:null
$: rows=m?.matrix?m.matrix.flatMap((row:number[],i:number)=>row.map((n,j)=>({
 code:ids[i]+ids[j],from:states[i],to:states[j],n,den:m.kpi.denominators[i],rate:m.kpi.rates[i][j]
}))).filter((r:any)=>(!pick||pick===r.code)&&(r.from+' '+r.to+' '+r.code).toLocaleLowerCase('tr').includes(filter.toLocaleLowerCase('tr'))).sort((a:any,b:any)=>sort?b.n-a.n:0):[]
function signed(x:number){return (x>0?'+':'')+num(x)}
function spark(arr:any[],i:number){
 const values=arr.map(x=>x.stock?.[i]??null),max=Math.max(...values,1)
 return values.map((v,k)=>v===null?'':((k&&values[k-1]!=null?'L':'M')+(k*110/Math.max(1,values.length-1))+','+(31-v*29/max))).join(' ')
}
async function api(path:string,body?:any,raw=false){
 const opt:RequestInit=body===undefined?{}:{method:'POST',headers:{'x-cmi':'1','Content-Type':raw?'application/octet-stream':'application/json'},body:raw?body:JSON.stringify(body)}
 if(path==='/api/ask'||path.startsWith('/api/ai/'))opt.signal=AbortSignal.timeout(path==='/api/ask'?75000:20000)
 let r:Response
 try{r=await fetch(path,opt)}catch(e:any){
   throw new Error(e.name==='TimeoutError'?'Yanıt zaman aşımına uğradı. İstek tekrarlanmadı.':'CMI sunucusuna erişilemiyor. Başlatıcı penceresinin açık olduğunu kontrol edin.')
 }
 if(!r.ok){const e=await r.json().catch(()=>({}));throw new Error(typeof e.detail==='string'?e.detail:r.status===401?'Yeni başlatma bağlantısı gerekli.':'Parametreleri veya erişimi kontrol edin.')}
 return r.status===204?null:path.includes('/export/')?r.blob():r.json()
}
async function safe(fn:()=>Promise<any>){
 if(busy)return
 busy=true;error='';notice=''
 try{await fn()}catch(e:any){error=e.message}finally{busy=false}
}
async function refresh(keep=false){
 const next=await api('/api/state')
 const changed=!keep||s?.run!==next.run||s?.ai?.revision!==next.ai.revision
 if(!keep||s?.run!==next.run){chart=true;details=true;explanation=true;idx=next.data.months.length-1;active=next.data.policy.active;percentile=next.data.policy.percentile??75;top=next.data.policy.top_percent??10;first='';offset=1;period='';band=null;focusTask='inactivity';engine='rules';turns=[];question='';resume=false;reply=null;pick='';filter=''}
 s=next
 if(changed)engine=next.ai.provider
 if(!canUse(engine,next))engine='rules'
}
onMount(()=>{safe(async()=>{
 const key=location.hash.slice(1)
 if(key){history.replaceState(null,'',location.pathname);await api('/unlock',key,true)}
 await refresh()
})})
function go(next:string){
 view=next;filter='';notice='';question=''
 if(!['flow','matrix'].includes(next))pick=''
 if(next==='models'){period=data.models.inactivity?.detail.find((r:any)=>r.model===data.models.inactivity.candidate)?.t||'';band=null;focusTask='inactivity'}
 window.scrollTo(0,0)
}
function choose(p:string){pick=pick===p?'':p;filter=''}
function openPlan(body:any){return safe(async()=>{plan=await api('/api/plan',body);panel.showModal()})}
function stage(){
 safe(async()=>{
 if(!start||!end)throw new Error('Kapsam tarihlerini belirtin.')
 const local=['csv','xlsx'].includes(source)
 if(local&&!files?.length)throw new Error('Dosya seçin.')
 if(!local&&!confirm('Yapılandırılmış kaynağa salt okunur bağlantı kurulacak. Devam edilsin mi?'))return
 plan=await api('/api/stage?source='+source+'&start='+start+'&end='+end+'&dmy='+(local&&dmy)+'&dedup='+(local&&dedup)+'&delimiter='+encodeURIComponent(source==='csv'?delimiter:',')+(g1?'&gap_start='+g1+'&gap_end='+g2:''),local?files[0]:'',true)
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
      if(st==='failed')throw new Error(result)
      if(st==='done')break
    }
    await refresh(kind==='view')
    if(kind!=='view')go(kind==='analyze'?'models':'flow')
    notice=kind==='view'?'Görünüm geçmişe kaydedildi.':'Doğrulanmış sürüm açıldı.'
  }finally{job=''}
 })
}
function dismiss(){panel.close();if(plan)safe(()=>api('/api/dismiss/'+plan.id,{}))}
let first='',offset=1,percentile=75,top=10
let focusTask='inactivity',period='',band:number|null=null
let turns:any[]=[],conversation:HTMLDivElement
let engine='rules',from:HTMLElement|null=null
let connections:AISettings,pending:any=null,chatNotice=''
function canUse(name:string,state:any){
 if(name==='rules')return true
 if(name==='local')return !!state.local_model
 return !!state.live&&['demo','uci'].includes(state.run)&&(name==='openai'?!!state.ai.api_model:!state.ai.api_model)
}
function configured(delta:any){
 s={...s,...delta}
 engine=canUse(delta.ai.provider,s)?delta.ai.provider:'rules'
 if(!available&&engine!=='rules')go('flow')
 chatNotice=engine!==delta.ai.provider?'Dış yorum için hazır demo veya UCI örneğini seçin.':
 engine==='rules'?'Model bağlantıları kapatıldı.':engine==='local'?'Yerel model seçildi. İlk mesajda onayınız istenecek.':
 engine==='openai'?'API ayarları uygulandı. Model yanıtı henüz sınanmadı.':'ChatGPT oturumu açık. Mesaj göndermeye hazırsınız.'
 openAnalysis()
}
let width=1440
$: available=['flow','matrix','cohort','models','sources','report'].includes(view)
$: context=available?{view,selected:['flow','matrix','report'].includes(view)?pick:'',
 first:view==='cohort'?first:'',offset:view==='cohort'?offset:1,
 task:view==='models'?focusTask:'inactivity',period:view==='models'?period:'',band:view==='models'?band:null}:null
$: thread=JSON.stringify([s?.run,m?.t,context??view])
$: visible=turns.filter(t=>t.thread===thread)
$: contextLabel=view==='models'?(focusTask==='inactivity'?'Hareketsizlik':'Dağılım')+(period?' · '+period.slice(0,7):'')+(band!==null?' · %'+band*20+'–'+(band+1)*20:''):
 view==='cohort'&&first?first.slice(0,7)+' · +'+offset+' ay':pick?pick[0]+' → '+pick[1]:m?date(m.t):''
$: examples=available?['Bu analizi açıkla','Çıkarım yap','Satır ve sütunları açıkla',
 ...(view==='models'?(focusTask==='inactivity'?['Brier ne demek?','ROC-AUC nedir?','Lift nedir?','Karara güvenebilir miyim?']:['Hata nasıl hesaplanır?','Karara güvenebilir miyim?']):
 view==='cohort'?['Bu oran nasıl hesaplanıyor?','Sonra neye bakayım?']:
 view==='sources'?['Veriyi temizle','Eksik kayıtları göster']:['Hangi grup arttı?','Geri dönüş oranı nedir?','Nasıl hesaplanıyor?'])]:
 ['Hangi grup arttı?','Veriyi temizle','Yeni analiz başlat','Yöntem öner','Rapor hazırla']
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
 if(explain&&!busy)ask('Bu analizi açıkla')
}
async function logTurn(entry:any){
 turns=[...turns.slice(-23),entry];await tick()
 if(conversation)conversation.scrollTop=conversation.scrollHeight
}
async function ask(text=question){
 text=text.trim()
 if(!text||busy)return
 chatNotice=''
 if(/(?:sk-|ghp_|bearer\s)[A-Za-z0-9_-]{10,}/i.test(text)){
    question='';chatNotice='Anahtarınızı sohbete yazmayın. AI Ayarları bölümünü kullanın.';return
 }
 const mode=available?engine:engine==='local'?'local':'rules'
 const localModel=mode==='local',useApi=mode==='openai',external=useApi||mode==='codex'
 if(!canUse(mode,s)){chatNotice='Bu sürümde seçilen bağlantı kullanılamıyor. AI Ayarlarını kontrol edin.';return}
 const destination=useApi?'OpenAI API · '+s.ai.api_model+' · ChatGPT dışında ayrıca ücret oluşabilir. Ücreti kabul ediyor musunuz?':
  'ChatGPT · Codex · Abonelik kotası kullanılabilir. Devam edilsin mi?'
 const prompt=external?'Sorunuz ve bu örneğin toplu bulguları gönderilecek. Önceki mesajlar gönderilmez. Kişisel bilgi yazmayın. Bir dış istek kullanılacak. '+destination:
  'Sorunuz ve izinli yanıt türleri yerel model sunucusuna gönderilecek. Tablolar gönderilmez. Devam edilsin mi?'
 if((external||localModel)&&!confirm(prompt)){chatNotice='İptal edildi. Mesaj gönderilmedi.';return}
 const key=thread,info=contextLabel
 const body={run:s.run,text,date:m.t,local_model:localModel,context,codex:mode==='codex',
  openai:useApi,api_consent:useApi,ai_revision:s.ai.revision}
 question=''
 pending={thread:key,text,source:useApi?'OpenAI API':external?'Codex':localModel?'Yerel model':'Analist'}
 await safe(async()=>{
   await tick()
   if(conversation)conversation.scrollTop=conversation.scrollHeight
   try{
    const result=await api('/api/ask',body)
    reply=result;pending=null
    await logTurn({thread:key,text,info,result})
   }catch(e:any){
    pending=null
    await logTurn({thread:key,text,info,result:{action:'denied',failed:true,message:e.message}})
   }finally{
    if(key!==thread)chatNotice='Yanıt önceki seçiminiz altında. Aynı döneme ve seçime dönerek görebilirsiniz.'
    if(external){
     try{
      await refresh(true)
      if(!s.live)chatNotice='Uygulamanın istek sınırı doldu. Yerel açıklamaya dönüldü. Sınırı AI Ayarları bölümünden kontrol edin.'
     }catch(e:any){engine='rules';chatNotice=e.message}
    }
   }
 })
 input?.focus({preventScroll:true})
}
function follow(a:string){
 if(a==='save'){
   if(['sources','history','updates','settings'].includes(view))go('report')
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
 if(confirm('Toplu tablolar ve manifest ZIP olarak bu cihaza indirilecek. Devam edilsin mi?'))safe(async()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(await api('/api/export/'+s.run,{}));a.download='CMI-'+s.run+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
 })
}
async function toggle(){
 if(!chat){await openAnalysis();return}
 chat=false;await tick();(from?.isConnected?from:launcher)?.focus({preventScroll:true})
}
$: canResume=s?.resumable.includes(provider)
$: cached=!resume&&s?.cached.includes(provider+'/'+topic)
let release:any=null
function updates(action:'check'|'install'|'rollback'){
 const info=s.updates
 if(action==='install'&&!confirm('v'+release.version+' paketi GitHub’dan indirilecek ve doğrulandıktan sonra sonraki açılışta çalışacak. Devam edilsin mi?'))return
 if(action==='rollback'&&!confirm('Sonraki açılış için v'+info.previous+' seçilsin mi? Veriler değişmez.'))return
 safe(async()=>{
  const body=action==='install'?{token:release.token}:action==='rollback'?{target:info.target}:{}
  release=null
  const result=await api('/api/updates/'+action,body)
  await refresh(true)
  if(action==='check')release=result
  else notice='Sonraki açılış için v'+result.target+' seçildi.'
 })
}
function suggest(){
 const name=s.providers[provider]
 if(!cached&&!confirm(name+' için bir grafik türü sorusu gönderilecek. Oturum bağlamı kotadan düşebilir. İşlem geri alınamaz. Ek ücretin kapalı olduğunu kontrol ettiniz mi?'))return
 safe(async()=>{
  try{
   const r=await api('/api/chart',{provider,topic,resume,cached_only:cached,run:s.run})
   reply={message:'Önerilen grafik türü · '+titles[r.view],action:r.view,evidence:name+(r.cached?' · önbellekten':' · yeni yanıt')}
   await logTurn({thread,text:'Grafik öner',result:reply})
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
 <div class="eyebrow">İşlem önizlemesi · 10 dakika</div>
 <h2>{actions[plan.plan.kind]??'Onay'}</h2>
 <p>Kaynak sürüm · {plan.plan.run} / {plan.plan.rev}</p>
 {#if plan.plan.kind==='import'}
 <p>{tag(plan.plan.source)} · {plan.plan.start} — {plan.plan.end}</p>
 <p>{num(plan.plan.quality.raw)} satırdan {num(plan.plan.quality.accepted)} satır alınacak. Kimliksiz {num(plan.plan.quality.missing_id||0)}, faaliyet dışı {num(plan.plan.quality.non_activity||0)} satır ayrılacak.</p>
 <p>{num(plan.plan.quality.customers)} müşteri · {num(plan.plan.quality.invoices)} satış belgesi · {num(plan.plan.quality.refund||0)} iade satırı<br/>{plan.plan.quality.first} — {plan.plan.quality.last}</p>
 <p>Özdeş tekrarlar · {plan.plan.quality.dedup?num(plan.plan.quality.identical||0)+' satır ayrıldı':'Yinelenen anahtar reddedilir'}</p>
 {#if plan.plan.gaps.length}<p>Boşluk · {plan.plan.gaps[0].join(' — ')}</p>{/if}
 <p>Net hacim {num(plan.plan.quality.net_minor/100)} {plan.plan.quality.currency}. Negatif iade tutarı korunur. Aynı belgenin kalemleri bir alışveriş sayılır.</p>
 {:else if plan.plan.kind==='switch'}<p>Hedef · {plan.plan.target}</p>
 {:else if plan.plan.kind==='view'}<p>{titles[plan.plan.view]} · {plan.plan.date} · {plan.plan.selected||'Tüm akışlar'}</p>
 {:else}
 <p>Aktiflik eşiği {data.policy.active} → {plan.plan.active} gün<br/>
 Yüksek aktif eşiği {data.policy.percentile??75} → {plan.plan.percentile}. yüzdelik<br/>
 Risk listesi %{data.policy.top_percent??10} → %{plan.plan.top_percent}</p>
 <p>Seçili kaynağın tüm dönemleri yeniden hesaplanacak. Model sonuçları keşif amaçlı işaretlenecek.</p>{/if}
 {#if plan.plan.channel==='assistant'}<p>Analist önerisi · Kullanıcı onayı bekleniyor.</p>{/if}
 <p>Önceki sürüm korunur. Kaynak sistem değişmez.</p>
 <small>Plan · {plan.fingerprint}</small>
 {#if error}<p role="alert">{error}</p>{/if}
 <div class="bar"><button disabled={busy} on:click={dismiss}>Vazgeç</button><button class="primary" disabled={busy} on:click={accept}>Onayla ve uygula</button></div>
 {/if}
</dialog>
{#if error}<div class="alert" role="alert">{error} <button on:click={()=>error=''}>Kapat</button></div>{/if}
{#if m&&s}
<AISettings bind:this={connections} state={s} {api} saved={configured}/>
<header inert={chat&&width<=1180}>
 <button class="brand" on:click={()=>go('flow')} aria-label="CMI ana sayfa"><svg width="33" height="32" viewBox="0 0 34 32" aria-hidden="true"><path d="M0 5h10c9 0 7 22 16 22h8M0 16h34M0 27h10c9 0 7-22 16-22h8" fill="none" stroke="#002FA7" stroke-width="5"/></svg>CMI</button>
 <span class="subtitle">Customer Migration Intelligence</span>
 <div class="spacer"></div>
 <select aria-label="Veri sürümü" value={s.run} on:change={e=>{openPlan({kind:'switch',target:e.currentTarget.value});e.currentTarget.value=s.run}}>
 {#each s.runs as run}<option value={run[0]}>{tag(run[1])}{run[0].length>5?' · '+run[0].slice(0,6):''}</option>{/each}
 </select>
 <button class="gear" aria-label="AI bağlantı ayarları" title="AI Ayarları" disabled={busy} on:click={()=>connections.open()}><Icon name="gear"/></button>
 <button class="primary" bind:this={launcher} aria-expanded={chat} on:click={toggle}><Icon name="ai"/>Analist</button>
</header>
<div class="layout" class:chat>
<nav inert={chat&&width<=1180}>
 {#each Object.entries(titles) as [k,title]}
 <button class:chosen={view===k} aria-current={view===k?'page':undefined} on:click={()=>go(k)}><Icon name={k}/>{title}</button>
 {/each}
 <button class="config-link" disabled={busy} on:click={()=>connections.open()}><Icon name="gear"/>AI Ayarları</button>
 <div class="sideinfo"><b>{data.quality.currency}</b> · {data.policy.active} / 90 gün<br/>Kapsam başlangıcı<br/>{data.policy.start}<br/>Bitiş (hariç)<br/>{data.policy.end}</div>
</nav>
<main inert={chat&&width<=1180}>
{#if busy}<div class="progress" role="status">İşleniyor… {#if job}<button on:click={()=>api('/api/stop/'+job,{})}>İptal et</button>{/if}</div>{/if}
{#if notice}<div class="progress" role="status">{notice}</div>{/if}
<div class="top">
 <div><div class="eyebrow">{tag(data.source)} · {data.quality.currency}</div><h1>{titles[view]}</h1></div>
 <div class="bar">
 {#if available}<button class="ai-trigger" class:chosen={chat} aria-expanded={chat} on:click={()=>openAnalysis()}><Icon name="ai"/>AI Analiz</button>{/if}
 {#if !['sources','history','updates','settings','models'].includes(view)}
 <select aria-label="Kesit tarihi" bind:value={idx} on:change={()=>{pick='';reply=null}}>
 {#each months as o,i}<option value={i}>{date(o.t)}</option>{/each}
 </select>
 <button aria-label="Görünümü kaydet" title="Kaydet" on:click={()=>save()}><Icon name="save"/></button>
 {/if}
 <button class="bi" aria-label="BI" on:click={download} title="BI paketini indir"><Icon name="download"/><span>BI</span></button>
 </div>
</div>
{#if data.policy.late||data.policy.gaps.length}<p class="warn">Geç kayıt veya veri boşluğu var. Tahmin kapalı.</p>{/if}
{#if ['flow','matrix','report'].includes(view)}
 {#if m.stock}
 {#if view==='report'}
 <div class="customize"><span>Rapor bileşenleri</span>
 <label><input type="checkbox" bind:checked={explanation}/> Yorum</label>
 <label><input type="checkbox" bind:checked={chart}/> Akış</label>
 <label><input type="checkbox" bind:checked={details}/> Tablo</label>
 <button on:click={()=>window.print()}>Yazdır / PDF</button></div>
 {/if}
 <div class="numbers">
 {#each states as name,i}
 <div><div class="cap"><b>{ids[i]}</b>{name}
 <Help title={name} meaning={['Yakın zamanda alışveriş yapan ve belge ile tutar koşullarını birlikte karşılayan kişiler.','Yakın zamanda alışveriş yapan ancak yüksek aktif koşullarından en az birini karşılamayan kişiler.','Yakın dönemde alışverişe ara veren, son 90 günde hâlâ alışverişi bulunan kişiler.','Daha önce alışveriş yapmış, son 90 günde yeni alışverişi görülmeyen kişiler. Müşterinin ayrıldığı kesin değildir.'][i]}
 formula={['R ≤ '+data.policy.active+' gün · '+(data.policy.f?('F ≥ '+data.policy.f+' belge · M ≥ '+num(data.policy.m/100)+' '+data.quality.currency):'Bu kesitte eşik oluşturulamadı'),'R ≤ '+data.policy.active+' gün ve H koşulları sağlanmıyor',data.policy.active+' < R ≤ 90 gün','R > 90 gün'][i]}
 example={'R son alışverişten beri geçen gün, F son 90 günün farklı satış belgesi sayısı, M aynı dönemde iadeler düşülmüş net tutar. '+(prev?.stock?num(m.stock[i])+' − '+num(prev.stock[i])+' = '+signed(m.kpi.delta[i])+' kişi.':'İlk karşılaştırılabilir ay henüz yok.')}/>
 </div><strong>{num(m.stock[i])}</strong>
 <div class="delta">{prev?.stock?signed(m.kpi.delta[i])+' kişi':'İlk kesit'}</div>
 <svg viewBox="0 0 110 32" aria-hidden="true"><path d={spark(months.slice(0,idx+1),i)} fill="none" stroke="#002FA7" stroke-width="2"/></svg>
 </div>
 {/each}
 </div>
 {:else}<p>Bu tarihte kapsam yetersiz. Durumu bilinmeyen {m.unknown} kayıt var.</p>{/if}
 {#if m.matrix}
 {@const total=sum(m.stock)}
 {@const paired=m.kpi.paired}
 {@const ret=m.kpi.returning}
 <div class="chartHead"><div><h2>{pick?states[ids.indexOf(pick[0])]+' → '+states[ids.indexOf(pick[1])]:'Segment hareketleri'}</h2>
 <span>{selected!=null?num(selected)+' kişi seçildi':num(paired)+' eşleşen müşteri'} · {num(total)} kişi son stok</span>
 <Help title="Müşteri hareketleri" meaning="Solda önceki ay, sağda seçilen ay vardır. Kalın bağlantılar daha fazla müşteriyi gösterir. İlk gözlemler ayrı eklenir." formula="Son stok = eşleşenler + ilk gözlem + yeniden gözlenenler" example={num(total)+' = '+num(paired)+' + '+num(sum(m.flow.new))+' + '+num(sum(m.flow.back))}/></div>
 <div class="bar">
 {#if pick}<button on:click={()=>choose('')}>Tümü</button>{/if}
 <button class:chosen={view==='flow'} on:click={()=>go('flow')}>Akış</button><button class:chosen={view==='matrix'} on:click={()=>go('matrix')}>Matris</button>
 </div></div>
 {#if pick}
 {@const denominator=m.kpi.denominators[ids.indexOf(pick[0])]}
 <div class="reading">{#if denominator}
 Başlangıçtaki {num(denominator)} eşleşen kişiden {num(selected)} kişi {states[ids.indexOf(pick[1])]} grubunda.
 <Help title="Seçilen geçiş" meaning="Payda, başlangıç grubundaki iki ayda da izlenebilen kişilerdir. Hedefe göre filtreleme bu sayıyı değiştirmez." formula={num(selected)+' ÷ '+num(denominator)+' × 100 = '+pct(selected/denominator)}/>
 {:else}Bu grupta izlenebilen müşteri olmadığı için oran hesaplanamıyor.{/if}</div>
 {:else if view!=='report'}<p class="reading">Hareketsiz müşteri sayısı {num(prev.stock[3])} kişiden {num(m.stock[3])} kişiye {m.kpi.delta[3]>0?'çıktı':m.kpi.delta[3]<0?'düştü':'geldi'}. {#if m.kpi.return_rate!=null}Daha önce hareketsiz olan her 100 kişiden yaklaşık {Math.round(100*m.kpi.return_rate)} kişi yeniden aktif oldu.{/if}</p>
 {/if}
 {#if view==='report'&&explanation}
 <article>
 <p>{date(m.t)} tarihinde hareketsiz gruba {num(m.kpi.entering_d)} kişi geçti. Hareketsiz gruptan aktifliğe dönenlerin sayısı {num(ret)} oldu. D grubunun net stok değişimi {signed(m.kpi.delta[3])} kişi.</p>
 <p>Toplam {sum(m.flow.new)} ilk gözlem, {sum(m.flow.exit)} kesin çıkış, {sum(m.flow.lost)} izlem kaybı ve {sum(m.flow.back)} yeniden gözlem var. İlk gözlem edinimi kanıtlamaz. Hareketler davranışın nedenini belirlemez.</p>
 <div>Gözlenen net hacim · {num(sum(m.volume)/100)} {data.quality.currency} / 90 gün <Help title="Net hacim" meaning="Bu kesitte sınıflandırılmış müşterilerin son 90 günde görülen satış ve iadelerini kapsar." formula="Net hacim = satış tutarları toplamı − iadelerin mutlak tutarı" example="İade hacmi azaltır, son alışveriş tarihini değiştirmez."/></div>
 <p class="fine">Kesit · {m.t} / {s.run} · {data.policy.active} ve 90 gün. {data.source==='uci'?'Olay zamanında bilindiği varsayıldı.':''}</p>
 </article>
 {/if}
 {#if view!=='matrix'}
 {#if view!=='report'||chart}<div class="dates"><span>{date(prev.t)} · {num(sum(prev.stock))}</span><span>{date(m.t)} · {num(total)}</span></div>
 <Flow snapshot={m} selected={pick} choose={choose}/>{/if}
 {:else}
 <div class="legend"><span>H · Yüksek aktif</span><span>A · Aktif</span><span>C · Soğuyan</span><span>D · Hareketsiz</span></div>
 <div class="heat">
 <button on:click={()=>percent=!percent}>{percent?'% → Adet':'Adet → %'}</button>
 {#each ids.split('') as id}<b>{id}</b>{/each}
 {#each m.matrix as row,i}
 <b>{ids[i]}</b>
 {#each row as n,j}
 {@const rate=m.kpi.rates[i][j]??0}
 <button aria-label={states[i]+' → '+states[j]+', '+n+' kişi'} class:marked={pick===ids[i]+ids[j]} style:background={'rgba(0,47,167,'+(.035+rate*.96)+')'} style:color={rate>.56?'white':'#101525'} on:click={()=>choose(ids[i]+ids[j])}>{heat(i,j,n,sum(row))}</button>
 {/each}{/each}
 </div>
 <p class="fine">Satır geçen ayki, sütun bu ayki gruptur. × işareti bu geçişin tek ayda mümkün olmadığını, çizgi ise oran için yeterli gözlem bulunmadığını gösterir. Yüzdeyi hesaplarken satırın tamamı kullanılır.</p>
 {/if}
 <div class="factline"><span>İlk gözlem <b>{num(sum(m.flow.new))}</b><Help title="İlk gözlem" meaning="İki kesit arasında ilk uygun alışverişi görülen kişilerdir. Kişi daha önce başka bir kanaldan alışveriş yapmış olabilir." formula="İlk gözlem = H, A, C ve D gruplarına ilk kez girenlerin toplamı"/></span><span>D grubuna giriş <b>{num(m.kpi.entering_d)}</b><Help title="Hareketsizliğe geçiş" meaning="Önceki ay hareketsiz olmayıp bu ay son alışverişinin üzerinden 90 günden fazla geçen kişilerdir." formula="H → D + A → D + C → D"/></span><span>Geri dönüş <b>{num(ret)} · {pct(m.kpi.return_rate)}</b><Help title="Geri dönüş oranı" meaning="Geçen ay hareketsiz olan ve bu ay da izlenebilen kişilerden yeniden aktif olanların payıdır." formula="(D → H + D → A) ÷ D satır toplamı × 100" example={m.kpi.denominators[3]?'('+num(m.matrix[3][0])+' + '+num(m.matrix[3][1])+') ÷ '+num(m.kpi.denominators[3])+' × 100 = '+pct(m.kpi.return_rate):'Payda sıfır olduğundan oran gösterilmez.'}/></span></div>
 {#if view!=='report'||details}
 <div class="chartHead"><h2>Geçiş tablosu <Help title="Geçiş tablosu" meaning="Her satır bir başlangıç grubundan bir hedef grubuna geçen ya da aynı grupta kalan müşterileri gösterir." formula="Payda = aynı başlangıç grubundan tüm hedeflere giden kişi sayılarının toplamı" example="Payda 50 ise, aynı başlangıca ait dört satırın da paydası 50 kalır."/></h2><input placeholder="Segment ara" aria-label="Segment ara" bind:value={filter}/></div>
 <div class="table"><table><thead><tr><th>Başlangıç</th><th>Hedef</th><th><button on:click={()=>sort=!sort}>Kişi {sort?'↓':''}</button></th><th>Payda</th><th>Oran<Help title="Geçiş oranı" meaning="Başlangıç grubunun hangi bölümünün belirtilen hedefe geçtiğini gösterir." formula="Hedefe giden kişi ÷ başlangıç grubunda eşleşen kişi × 100" example="50 kişiden 10 kişi soğuyan gruba geçtiyse oran %20 olur."/></th></tr></thead>
 <tbody>{#each rows as r}<tr><td><button on:click={()=>choose(r.code)}>{r.from}</button></td><td>{r.to}</td><td>{num(r.n)}</td><td>{num(r.den)}</td><td>{pct(r.rate)}</td></tr>{/each}</tbody></table></div>
 {/if}
 {:else}<p>Bu kesitte karşılaştırılabilir önceki ay bulunmuyor.</p>{/if}
 <p class="fine">H eşiği · {data.policy.f??'—'} belge ve {num(data.policy.m/100)} {data.quality.currency} · A/H son {data.policy.active} gün · C en çok 90 gün · D 90 günden uzun.</p>
{:else if view==='cohort'}
<Cohorts {data} cutoff={m.t} bind:first bind:offset ask={()=>openAnalysis(true)}/>
{:else if view==='settings'}
<Settings policy={data.policy} bind:active bind:percentile bind:top {preview} {busy}
 canRestore={['demo','uci'].includes(data.source)&&s.run!==data.source}
 restore={()=>openPlan({kind:'switch',target:data.source})}/>
{:else if view==='models'}
<div class="experiment-bar">
 <div><b>Deney ayarları</b>
 <p class="fine">Aktiflik {data.policy.active} gün · {data.policy.percentile??75}. yüzdelik · Risk listesi %{data.policy.top_percent??10}</p></div>
 <button on:click={()=>go('settings')}><Icon name="settings"/>Ayarları düzenle</button>
</div>
{#if data.models.test_start}<p class="fine">Doğrulama başlangıcı {date(data.models.validation_start)} · Son test başlangıcı {date(data.models.test_start)}. Her deneyin kendi test ayları vardır.</p>{/if}
{#if !data.models.migration}
<section>
<h2>Yeni deney</h2>
<p>En az 21 tam aylık kesit, kesintisiz gözlem ve sonuçları bilinen test ayları gerekir. Kısa serilerde yalnız segmentler hesaplanır.</p>
<label>Aktif kabul edilen en uzun süre (gün)<input type="number" min="32" max="59" bind:value={active}/></label>
<button class="primary" on:click={preview}>Önizle</button>
</section>
{/if}
{#if data.models.exploratory}<p class="warn">Aynı dönemleri yeniden kullanan bu deney keşif amaçlıdır. Yeni veriyle doğrulanmalıdır.</p>{/if}
{#key s.run}
{#each ['migration','inactivity'] as k}
{#if data.models[k]}
<ModelResults task={data.models[k]} binary={k==='inactivity'} exploratory={data.models.exploratory} top={data.policy.top_percent??10} focus={focusModel}/>
{/if}
{/each}
{/key}
{:else if view==='sources'}
<section><h2>Veri al ve doğrula</h2>
<p>Mevcut sürüm korunur. Güncelleme yalnız CMI içinde uygulanır. Tarihler yerel, bitiş hariç.</p>
<div class="form"><label>Kaynak<select bind:value={source}>{#each ['csv','xlsx',...s.connections] as option}<option value={option}>{option.toUpperCase()}</option>{/each}</select></label>
{#if ['csv','xlsx'].includes(source)}<label>Dosya · en fazla 12 MB<input type="file" accept={'.'+source} bind:files={files}/></label>{/if}
{#if source==='csv'}<label>CSV ayırıcı<select bind:value={delimiter}><option value=",">Virgül</option><option value=";">Noktalı virgül</option></select></label>{/if}
{#if ['csv','xlsx'].includes(source)}<label>Tarih dönüşümü<select bind:value={dmy}><option value={false}>ISO · YYYY-MM-DD</option><option value={true}>GG.AA.YYYY → ISO</option></select></label>
<label>Tekrarlanan olaylar<select bind:value={dedup}><option value={false}>Yüklemeyi reddet</option><option value={true}>Yalnız özdeş tekrarları ayır</option></select></label>{/if}
<label>Başlangıç<input type="date" bind:value={start}/></label><label>Bitiş<input type="date" bind:value={end}/></label>
<label>Varsa veri boşluğu başlangıcı<input type="date" bind:value={g1}/></label><label>Boşluk bitişi<input type="date" bind:value={g2}/></label></div>
<details><summary>Dosya şeması ve temizlik kuralları</summary><p>event_id, customer, invoice, at, kind, amount, currency, available</p><p>Tarih YYYY-MM-DD. purchase pozitif, refund negatif. pending, declined ve card_closed faaliyet sayılmaz. available boşsa olay zamanı kullanılır. Tek para birimi. Aynı anahtarda farklı değerler reddedilir. Geriye dönük kapsamı doğrulayın.</p></details>
<button class="primary" on:click={stage}>Kaliteyi incele</button>
</section>
<h2>Etkin verinin kalite kaydı<Help title="Veri kalitesi" meaning="Ayrılan kayıtlar analize girmez. Bir müşterinin aynı belgede birden çok satırı olabilir." formula="Satır sayısı = kabul edilen + ayrılan satırlar" example="Bir faturada üç kalem varsa üç satır ama yalnız bir satış belgesi sayılır."/></h2>
<p>{data.source==='uci'?'UCI verisinde kayıtların olay anında bilindiği varsayıldı. ':''}{data.policy.late} geç kayıt · {data.policy.gaps.length} bilinen boşluk. Eksik kimlikler ayrı tutuldu.</p>
<div class="table"><table><tbody>{#each Object.entries(data.quality.rows||data.quality) as [key,v]}<tr><td>{qualityLabels[key]||key}</td><td>{typeof v==='number'?(key.endsWith('_minor')?num(v/100)+' '+data.quality.currency:num(v)):typeof v==='boolean'?(v?'Evet':'Hayır'):v??'—'}</td></tr>{/each}</tbody></table></div>
<section><h2>MCP bağlantısı</h2><p>{s.external?'Yönetici tarafından seçilmiş yerel program':'Ayrı süreçte yerel CMI örneği'} · Yalnız toplu stok sayıları.</p>
<button on:click={()=>safe(async()=>{peer=(await api('/api/mcp',{})).stock.join(' / ')})}>Stok getir</button>
{#if peer}<p>H / A / C / D · {peer}</p>{/if}</section>
{:else if view==='updates'}
{@const info=s.updates}
<section>
 <div class="eyebrow">GitHub Releases · Özel depo</div>
 <h2>Customer Migration Intelligence · v{info.running}</h2>
 <p style="overflow-wrap:anywhere">{info.repo}</p>
 <p>Yalnızca siz istediğinizde GitHub CLI ile en son kararlı sürüm sorgulanır. Veri ve analitik sonuçlarınız gönderilmez.</p>
 {#if info.damaged}
 <p class="warn">Yerel sürüm kaydı okunamadı. Güvenli başlangıç sürümü kullanılıyor.</p>
 {:else if info.running!==info.target}
 <p class="warn" role="status">v{info.target} hazır. Sunucuyu kapatıp uygulamayı yeniden başlatın.</p>
 {:else}
 <button class="primary" disabled={busy} on:click={()=>updates('check')}>Güncellemeleri denetle</button>
 {/if}
 {#if release?.available}
 <article aria-live="polite">
  <h2>Yeni sürüm · v{release.version}</h2>
  <p>{num(release.size/1024)} KiB · 10 dakika geçerli</p>
  <p style="overflow-wrap:anywhere">SHA-256 · <code>{release.digest}</code></p>
  {#if info.writable}
  <button class="primary" disabled={busy} on:click={()=>updates('install')}>İndir ve doğrula</button>
  {:else}<p>Yerel kurulum için Python sanal ortamı gerekli.</p>{/if}
 </article>
 {:else if release}<p role="status">{release.version?'Uygulama güncel.':'Henüz kararlı sürüm yayımlanmadı.'}</p>{/if}
</section>
{#if info.previous}
 <div class="record"><b>Önceki sürüm · v{info.previous}</b>
 <button disabled={busy||!info.writable} on:click={()=>updates('rollback')}>{info.running===info.previous?'Güncellemeyi iptal et':'Önceki sürüme dön'}</button></div>
{/if}
<p class="fine">Kurulum özel depoyu, sürümü, SHA-256 özetini ve bağımlılıkları denetler. Değişiklik yalnız uygulamayı etkiler. Veri sürümleri işlem geçmişinden yönetilir.</p>
{:else}
<h2>Veri sürümleri</h2>
{#each s.runs as r}<div class="record"><b>{tag(r[1])}</b><span>{r[0]}</span><button disabled={r[0]===s.run} on:click={()=>openPlan({kind:'switch',target:r[0]})}>{r[0]===s.run?'Etkin':'Bu sürüme dön'}</button></div>{/each}
<h2>Kaydedilen görünümler</h2>
{#each s.views as v}<div class="record">{titles[v[2].view]} · {v[2].date} · {v[1]}<button disabled={s.run!==v[1]} on:click={()=>{go(v[2].view);idx=months.findIndex((o:any)=>o.t===v[2].date);pick=v[2].selected;percent=v[2].percent;chart=v[2].chart??true;details=v[2].details??true;explanation=v[2].explanation??true}}>Aç</button></div>
{:else}<p>Henüz kayıt yok.</p>{/each}
<h2>Son 60 işlem</h2>
{#each s.logs as l}<div class="record">{new Date(l[0]*1000).toLocaleString('tr')} <b>{l[1]}</b><span>{l[2]} · {l[3]}</span></div>{/each}
{/if}
</main>
{#if chat}
<aside aria-label="AI analiz sohbeti">
<div class="chat-title" role="group" aria-label="Seçili analiz ve dönem"><div><h2><Icon name="ai"/>Analist</h2><span class="fine">{titles[view]} · {contextLabel}</span></div>
<div class="chat-tools">
<button disabled={busy} on:click={()=>connections.open()} title="AI Ayarları" aria-label="Sohbet ayarlarını aç"><Icon name="gear"/></button>
<button on:click={toggle} aria-label="Kapat"><Icon name="close"/></button></div></div>
 <div class="engine">
 {#if available||s.local_model}
 <label>Yanıt kaynağı
 <select aria-label="Yanıt kaynağı" bind:value={engine} disabled={busy} on:change={()=>chatNotice=''}>
 <option value="rules">Yerel açıklama</option>
 {#if s.local_model}<option value="local">Yerel model · {s.local_model}</option>{/if}
 {#if available}
 <option value="codex" disabled={!canUse('codex',s)}>ChatGPT · Codex {canUse('codex',s)?'':'(kapalı)'}</option>
 <option value="openai" disabled={!canUse('openai',s)}>OpenAI API {canUse('openai',s)?'':'(kapalı)'}</option>
 {/if}
 </select></label>
 {/if}
 {#if engine==='local'}
 <span class="fine">Deneysel yerel model soruya uygun açıklamayı veya işlemi seçer. Kayıtlar ve hesaplanan değerler modele gönderilmez.</span>
 {:else if (engine==='codex'||engine==='openai')&&available&&s.live}
 <span class="fine">{engine==='openai'?s.ai.api_model+' · Ücretli olabilir':s.providers.codex+' · '+s.codex_effort} · Kalan {s.live} istek</span>
 {:else}<span class="fine">{!available?'Bu sayfada yerel komutlar açık. Yorum için bir analiz seçin.':!['demo','uci'].includes(s.run)?'Bu veri sürümünde dış model kapalı.':'Hazır açıklamalar açık. Dil modeli kullanılmıyor.'}</span>{/if}
 <button class="open-settings" aria-label="AI Ayarlarını aç" disabled={busy} on:click={()=>connections.open()}>AI Ayarları</button>
 {#if chatNotice}<span class="fine chat-notice" role="status">{chatNotice}</span>{/if}
 </div>
<div class="chat-scroll" bind:this={conversation}>
 {#if !visible.length&&!pending}
 <div class="hello"><b>{available?'Bu sonuç ne anlatıyor?':'Nasıl yardımcı olabilirim?'}</b>
 <p>{view==='cohort'?'Tablodan bir hücre seçin. Birlikte kimlerin ne zaman geri döndüğünü okuyalım.':view==='models'?'Bir test ayı veya risk aralığı seçin. Tahminle gözlemi karşılaştıralım.':'Bir soru yazın veya aşağıdaki önerilerden başlayın.'}</p></div>
 {/if}
 <div role="log" aria-live="polite" aria-label="Konuşma">
 {#each visible as t,i}
 <div class="bubble">{t.text}</div>
 <article class:failed={t.result.failed}><b class="who">{t.result.failed?'Yanıt alınamadı':t.result.comment?(t.result.router==='openai'?'OpenAI API':'Codex')+' · AI yorumu':t.result.router==='local'?'Yerel model · Analist':'Yerel açıklama'}</b>
 {#if t.result.comment}<p>{t.result.comment}</p><b class="who">Hesaplanan bulgu</b>{/if}
 {#if t.result.warning}<p class="chat-notice">{t.result.warning}</p>{/if}
 <div class="chat-message">{t.result.message}</div>
 {#if t.result.failed}<button disabled={busy} on:click={()=>{question=t.text;input?.focus()}}>Soruyu geri getir</button>{/if}
 {#if t.result.evidence}<div class="evidence">{t.result.evidence}</div>{/if}
 {#if i===visible.length-1&&!['denied','clarify','explain'].includes(t.result.action)}<button on:click={()=>{reply=t.result;follow(t.result.action)}}>{t.result.days?'Planı incele':'İşleme git'}</button>{/if}</article>
 {/each}
 {#if pending&&pending.thread===thread}
 <div class="bubble">{pending.text}</div>
 <div class="waiting" role="status">{pending.source} yanıtı bekleniyor…</div>
 {:else if busy}<div class="fine" role="status">İşleniyor…</div>{/if}
 </div>
</div>
<div class="chat-bottom">
 <div class="prompts" aria-label="Önerilen sorular">{#each examples as ex}<button class="example" disabled={busy} on:click={()=>ask(ex)}>{ex}</button>{/each}</div>
 <form on:submit|preventDefault={()=>ask()}><input bind:this={input} bind:value={question} maxlength="300" placeholder={busy?'Yanıt bekleniyor…':'Bu sonuç hakkında sor…'} aria-label="Analiste sor"/><button class="primary" disabled={busy||!question.trim()} aria-label="Gönder"><Icon name="send"/></button></form>
 <div class="chat-actions">
 <button on:click={()=>{turns=turns.filter(t=>t.thread!==thread);question=''}} disabled={!visible.length||busy}>Sohbeti temizle</button>
 <span class="fine">Yalnız bu sekmede</span></div>
 <details class="ai-options"><summary>Model ile grafik önerisi</summary>
 <p>Gemini ve OpenCode Go burada yalnız grafik önerir. Grafik önerisi için sabit bir soru gönderilir. Kalan izin · {s.live}. Maliyet bilinmiyor. Aynı sürüm, model ve konu için önce yerel yanıt kullanılır.</p>
<select aria-label="Model" disabled={busy} bind:value={provider} on:change={()=>resume=false}>{#each Object.entries(s.providers) as [p,name]}<option value={p} disabled={p==='claude'}>{name}{p==='claude'?' · denenmedi':p==='codex'?' · '+s.codex_effort:''}</option>{/each}</select>
<select aria-label="Konu" disabled={busy} bind:value={topic}><option value="migration">Akış</option><option value="cohorts">Kohort</option><option value="model evaluation">Deney</option></select>
{#if ['deepseek','ember'].includes(provider)}<label><input type="checkbox" disabled={busy||!canResume} bind:checked={resume}/> Mevcut Go konuşmasına devam et</label>{/if}
{#if !['demo','uci'].includes(data.source)}<p>Özel sürümlerde dış model çağrısı kapalı.</p>
{:else if !s.live&&!cached}<p>Canlı istek kapalı. Yerel komutlar kullanılabilir.</p>{/if}
<button disabled={(!s.live&&!cached)||busy||!['demo','uci'].includes(data.source)} on:click={suggest}>{cached?'Önbellekten aç':'Öneri al'}</button></details>
</div>
</aside>
{/if}
</div>
{:else}<p class="loading">CMI · Yerel çalışma alanı açılıyor…</p>{/if}
