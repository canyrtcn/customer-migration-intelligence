<script lang="ts">
import {onMount,tick} from 'svelte'
import Flow from './Flow.svelte'
import Icon from './Icon.svelte'
import './style.css'
const titles:Record<string,string>={flow:'Portföy akışı',matrix:'Geçiş matrisi',cohort:'Kohortlar',models:'Deneyler',sources:'Veri kaynakları',report:'Yönetici raporu',history:'İşlem geçmişi',updates:'Güncellemeler'}
const states=['Yüksek aktif','Aktif','Soğuyan','Hareketsiz'],ids='HACD'
const actions:Record<string,string>={import:'Veri sürümü oluştur',switch:'Sürüm değiştir',view:'Görünümü kaydet',analyze:'Analizi çalıştır'}
let s:any,idx=0,view='flow',pick='',percent=true,chat=false,question='',reply:any,plan:any,error='',job='',busy=false,notice='',filter='',sort=false
let active=45,source='csv',files:FileList,start='',end='',g1='',g2='',peer='',topic='migration',provider='deepseek',resume=false
let chart=true,details=true,explanation=true,dedup=false,dmy=false,delimiter=',',localModel=false
function covered(a:string,b:string){return !data.policy.gaps.some(([x,y]:string[])=>a<y&&b>x)}
let panel:HTMLDialogElement,input:HTMLInputElement,launcher:HTMLButtonElement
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
$: firsts=[...new Set<string>(data?.cohorts.map((r:any)=>r[0]))]
$: cohort=new Map<string,number>(data?.cohorts.map((r:any)=>[r[0]+r[1],r[2]]))
function monthKey(d:string,n:number){const a=new Date(d);a.setUTCMonth(a.getUTCMonth()+n);return a.toISOString().slice(0,10)}
function signed(x:number){return (x>0?'+':'')+num(x)}
function spark(arr:any[],i:number){
 const values=arr.map(x=>x.stock?.[i]??null),max=Math.max(...values,1)
 return values.map((v,k)=>v===null?'':((k&&values[k-1]!=null?'L':'M')+(k*110/Math.max(1,values.length-1))+','+(31-v*29/max))).join(' ')
}
async function api(path:string,body?:any,raw=false){
 const opt:RequestInit=body===undefined?{}:{method:'POST',headers:{'x-cmi':'1','Content-Type':raw?'application/octet-stream':'application/json'},body:raw?body:JSON.stringify(body)}
 const r=await fetch(path,opt)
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
 if(!keep||s?.run!==next.run){chart=true;details=true;explanation=true;idx=next.data.months.length-1;active=next.data.policy.active;resume=false;reply=null;pick='';filter=''}
 s=next
}
onMount(()=>{safe(async()=>{
 const key=location.hash.slice(1)
 if(key){history.replaceState(null,'',location.pathname);await api('/unlock',key,true)}
 await refresh()
})})
function go(next:string){view=next;filter='';if(!['flow','matrix'].includes(next))pick='';window.scrollTo(0,0)}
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
async function ask(){
 if(!question.trim())return
 if(localModel&&!confirm('Yalnızca yazdığınız komut yönetici tarafından seçilen yerel modele gidecek. Hassas bilgi göndermeyin. Devam edilsin mi?'))return
 await safe(async()=>{reply=await api('/api/ask',{run:s.run,text:question,date:m.t,local_model:localModel});question=''})
}
function follow(a:string){
 if(a==='save'){
   if(['sources','history','updates'].includes(view))go('report')
   save('assistant');return
 }
 if(a==='export'){download();return}
 if(a==='experiment'&&reply.days){
   active=reply.days
   openPlan({kind:'analyze',active,channel:'assistant'});return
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
 chat=!chat;await tick();if(chat)input?.focus();else launcher?.focus()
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
  }finally{await refresh(true)}
 })
}
function heat(i:number,j:number,n:number,den:number){
 return !den?'—':!data.policy.late&&['HD','AD','DC'].includes(ids[i]+ids[j])?'×':percent?pct(m.kpi.rates[i][j]):num(n)
}
function avg(rows:any[],key:string){const v=rows.map(r=>r[key]).filter(x=>x!=null);return v.length?sum(v)/v.length:null}
function riskRows(task:any,name:string){return task.detail.filter((r:any)=>r.model===name)}
</script>
<svelte:window on:keydown={(e)=>{if(e.key==='Escape'&&chat&&!panel.open)toggle()}}/>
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
 {:else}<p>Aktiflik eşiği {data.policy.active} → {plan.plan.active} gün. Tüm dönemler yeniden hesaplanacak.</p>{/if}
 {#if plan.plan.channel==='assistant'}<p>Analist önerisi · Kullanıcı onayı bekleniyor.</p>{/if}
 <p>Önceki sürüm korunur. Kaynak sistem değişmez.</p>
 <small>Plan · {plan.fingerprint}</small>
 {#if error}<p role="alert">{error}</p>{/if}
 <div class="bar"><button disabled={busy} on:click={dismiss}>Vazgeç</button><button class="primary" disabled={busy} on:click={accept}>Onayla ve uygula</button></div>
 {/if}
</dialog>
{#if error}<div class="alert" role="alert">{error} <button on:click={()=>error=''}>Kapat</button></div>{/if}
{#if m&&s}
<header>
 <button class="brand" on:click={()=>go('flow')} aria-label="CMI ana sayfa"><svg width="33" height="32" viewBox="0 0 34 32" aria-hidden="true"><path d="M0 5h10c9 0 7 22 16 22h8M0 16h34M0 27h10c9 0 7-22 16-22h8" fill="none" stroke="#002FA7" stroke-width="5"/></svg>CMI</button>
 <span class="subtitle">Customer Migration Intelligence</span>
 <div class="spacer"></div>
 <select aria-label="Veri sürümü" value={s.run} on:change={e=>{openPlan({kind:'switch',target:e.currentTarget.value});e.currentTarget.value=s.run}}>
 {#each s.runs as run}<option value={run[0]}>{tag(run[1])}{run[0].length>5?' · '+run[0].slice(0,6):''}</option>{/each}
 </select>
 <button class="primary" bind:this={launcher} aria-expanded={chat} on:click={toggle}><Icon name="ai"/>Analist</button>
</header>
<div class="layout" class:chat>
<nav>
 {#each Object.entries(titles) as [k,title]}
 <button class:chosen={view===k} aria-current={view===k?'page':undefined} on:click={()=>go(k)}><Icon name={k}/>{title}</button>
 {/each}
 <div class="sideinfo"><b>{data.quality.currency}</b> · {data.policy.active} / 90 gün<br/>Kapsam başlangıcı<br/>{data.policy.start}<br/>Bitiş (hariç)<br/>{data.policy.end}</div>
</nav>
<main>
{#if busy}<div class="progress" role="status">İşleniyor… {#if job}<button on:click={()=>api('/api/stop/'+job,{})}>İptal et</button>{/if}</div>{/if}
{#if notice}<div class="progress" role="status">{notice}</div>{/if}
<div class="top">
 <div><div class="eyebrow">{tag(data.source)} · {data.quality.currency}</div><h1>{titles[view]}</h1></div>
 <div class="bar">
 {#if !['sources','history','updates'].includes(view)}
 <select aria-label="Kesit tarihi" bind:value={idx} on:change={()=>{pick='';reply=null}}>
 {#each months as o,i}<option value={i}>{date(o.t)}</option>{/each}
 </select>
 <button aria-label="Görünümü kaydet" title="Kaydet" on:click={()=>save()}><Icon name="save"/></button>
 {/if}
 <button on:click={download} title="BI paketini indir"><Icon name="download"/>BI</button>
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
 <div><div class="cap"><b>{ids[i]}</b>{name}</div><strong>{num(m.stock[i])}</strong>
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
 <span>{selected!=null?num(selected)+' kişi seçildi':num(paired)+' eşleşen müşteri'} · {num(total)} kişi son stok</span></div>
 <div class="bar">
 {#if pick}<button on:click={()=>choose('')}>Tümü</button>{/if}
 <button class:chosen={view==='flow'} on:click={()=>go('flow')}>Akış</button><button class:chosen={view==='matrix'} on:click={()=>go('matrix')}>Matris</button>
 </div></div>
 {#if view==='report'&&explanation}
 <article>
 <p>{date(m.t)} tarihinde hareketsiz gruba {num(m.kpi.entering_d)} kişi geçti. Hareketsiz gruptan aktifliğe dönenlerin sayısı {num(ret)} oldu. D grubunun net stok değişimi {signed(m.kpi.delta[3])} kişi.</p>
 <p>Toplam {sum(m.flow.new)} ilk gözlem, {sum(m.flow.exit)} kesin çıkış, {sum(m.flow.lost)} izlem kaybı ve {sum(m.flow.back)} yeniden gözlem var. İlk gözlem edinimi kanıtlamaz. Hareketler davranışın nedenini belirlemez.</p>
 <p>Gözlenen net hacim · {num(sum(m.volume)/100)} {data.quality.currency} / 90 gün</p>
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
 <p class="fine">Satır başlangıç, sütun hedef. × yapısal sıfır · — destek yok. Yüzdeler tam satıra göredir.</p>
 {/if}
 <div class="factline"><span>İlk gözlem <b>{num(sum(m.flow.new))}</b></span><span>D grubuna giriş <b>{num(m.kpi.entering_d)}</b></span><span>Geri dönüş <b>{num(ret)} · {pct(m.kpi.return_rate)}</b></span></div>
 {#if view!=='report'||details}
 <div class="chartHead"><h2>Geçiş tablosu</h2><input placeholder="Segment ara" aria-label="Segment ara" bind:value={filter}/></div>
 <div class="table"><table><thead><tr><th>Başlangıç</th><th>Hedef</th><th><button on:click={()=>sort=!sort}>Kişi {sort?'↓':''}</button></th><th>Payda</th><th>Oran</th></tr></thead>
 <tbody>{#each rows as r}<tr><td><button on:click={()=>choose(r.code)}>{r.from}</button></td><td>{r.to}</td><td>{num(r.n)}</td><td>{num(r.den)}</td><td>{pct(r.rate)}</td></tr>{/each}</tbody></table></div>
 {/if}
 {:else}<p>Bu kesitte karşılaştırılabilir önceki ay bulunmuyor.</p>{/if}
 <p class="fine">H eşiği · {data.policy.f??'—'} belge ve {num(data.policy.m/100)} {data.quality.currency} · A/H son {data.policy.active} gün · C en çok 90 gün · D 90 günden uzun.</p>
{:else if view==='cohort'}
<h2>İlk gözlemden sonra yeniden alışveriş</h2>
<p>Ay 0 ilk gözlem ayı. Takip olmayan dönemler boş bırakılır.</p>
<div class="table"><table><thead><tr><th>İlk ay</th><th>Grup</th>{#each Array(12) as _,i}<th>+{i+1}</th>{/each}</tr></thead>
<tbody>{#each firsts.filter(f=>monthKey(f,1)<=m.t) as f}
{@const size=cohort.get(f+f)??0}
<tr><td>{f.slice(0,7)}</td><td>{size}</td>
{#each Array(12) as _,i}
{@const later=monthKey(f,i+1)}
{@const rate=(cohort.get(f+later)??0)/size}
<td style:background={monthKey(later,1)<=m.t&&covered(later,monthKey(later,1))?'rgba(0,47,167,'+rate*.45+')':'transparent'}>{monthKey(later,1)<=m.t&&covered(later,monthKey(later,1))?Math.round(100*rate)+'%':'—'}</td>
{/each}</tr>
{/each}</tbody></table></div>
{:else if view==='models'}
<section>
<h2>Yeni deney</h2>
<p>Deney aralığı 32–59 gün. Böylece 31 günlük bir ayda dahi aktif gruptan doğrudan hareketsiz gruba geçilemez.</p>
{#if data.models.test_start}<p>Doğrulama başlangıcı {data.models.validation_start} · Son test başlangıcı {data.models.test_start}</p>{/if}
<p>Mevcut sonuç korunur. İlk eşik dışında kalan deneyler keşif amaçlıdır. Son sınama dönemleri sabittir.</p>
<label>Aktif kabul edilen en uzun süre (gün)<input type="number" min="32" max="59" bind:value={active}/></label>
<button class="primary" on:click={()=>openPlan({kind:'analyze',active})}>Önizle</button>
</section>
{#if !data.models.migration}<p>Model sonucu yok. Yeterli tam ay ve olgun etiket gerekir.</p>{/if}
{#if data.models.exploratory}<p class="warn">Keşif · Bağımsız doğrulama sayılmaz.</p>{/if}
{#each ['migration','inactivity'] as k}
{#if data.models[k]}
{@const task=data.models[k]}
{@const binary=k==='inactivity'}
<h2>{binary?'60 gün işlem yapmama':'Gelecek ayın dağılımı'}</h2>
<p>{binary?'Aylık Brier':'Payların kare hataları toplamı'} · Küçük değer daha iyi.</p>
<div class="table"><table><thead><tr><th>Yöntem</th><th>Doğrulama</th><th>Son test</th><th>{binary?'AP':'MAE'}</th><th>{binary?'Lift %10':'TV'}</th></tr></thead>
<tbody>{#each Object.keys(task.test) as name}
{@const r=riskRows(task,name)}
<tr class:highlight={task.candidate===name}><td>{name}</td><td>{task.validation[name]?.toFixed(6)??'—'}</td><td>{task.test[name]?.toFixed(6)??'—'}</td><td>{avg(r,binary?'ap':'mae')?.toFixed(3)??'—'}</td><td>{avg(r,binary?'lift':'tv')?.toFixed(3)??'—'}</td></tr>
{/each}</tbody></table></div>
<p>{task.candidate??'Yetersiz destek'} · {task.reference} karşısında {task.wins} ay daha düşük hata. {task.passed&&!data.models.exploratory?'Ölçütler karşılandı.':'Doğrulanmış tahmin olarak kullanılmaz.'}</p>
<details><summary>{binary?'Aylık hata ve kalibrasyon':'Aylık tahmin ve gerçekleşme'}</summary>
{#each riskRows(task,task.candidate) as row}
<div class="experiment"><b>{row.t}</b> · {row.n} kişi · Hata {row.loss?.toFixed(6)??'—'}
{#if binary}
<p>Ortalama olasılık {pct(row.avg)} · Gözlenen {pct(row.rate)} · ROC-AUC {num(row.auc)}</p>
{#each row.bands as b,i}<div>{20*i}–{20*(i+1)}% · {b[0]} kişi {b[0]<30?'(düşük destek)':''} · {pct(b[1])} / {pct(b[2])}</div>{/each}
{:else if row.counts}
<p>H / A / C / D · Beklenen {row.counts.map(num).join(' / ')} · Aynı grupta gözlenen {row.actual.map(num).join(' / ')}</p>
{/if}</div>{/each}</details>
{/if}{/each}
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
<h2>Etkin verinin kalite kaydı</h2>
<p>{data.source==='uci'?'UCI verisinde kayıtların olay anında bilindiği varsayıldı. ':''}{data.policy.late} geç kayıt · {data.policy.gaps.length} bilinen boşluk. Eksik kimlikler ayrı tutuldu.</p>
<div class="table"><table><tbody>{#each Object.entries(data.quality.rows||data.quality) as [key,v]}<tr><td>{key}</td><td>{typeof v==='number'?num(v):v}</td></tr>{/each}</tbody></table></div>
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
<aside>
<div class="chartHead"><h2>Analist</h2><button on:click={toggle} aria-label="Kapat"><Icon name="close"/></button></div>
<p class="fine">Yerel komutlar · {date(m.t)}<br/>{localModel?'Komut yapılandırılmış yerel servise iletilir.':'Komutlar cihazda kurallarla eşleştirilir.'}</p>
{#if s.local_model}<label><input type="checkbox" bind:checked={localModel}/> Yerel model ile planla · {s.local_model} (deneysel)</label>{/if}
<form on:submit|preventDefault={ask}><input bind:this={input} bind:value={question} maxlength="300" placeholder="Bir işlem veya soru yazın" aria-label="Analiste sor"/><button class="primary" aria-label="Gönder"><Icon name="send"/></button></form>
{#each ['Hangi grup arttı?','Veriyi temizle','Yeni analiz başlat','Yöntem öner','Rapor hazırla'] as ex}<button class="example" on:click={()=>{question=ex;ask()}}>{ex}</button>{/each}
{#if reply}<article aria-live="polite">{reply.message}<p class="fine">{reply.evidence}</p>
{#if !['denied','clarify'].includes(reply.action)}<button on:click={()=>follow(reply.action)}>{reply.days?'Planı incele':'İşleme git'}</button>{/if}</article>{/if}
<details><summary>Model ile grafik önerisi</summary>
<p>Yalnız sabit grafik türü sorusu gönderilir. Metin ve veriler paylaşılmaz. Kalan yerel izin: {s.live} · Maliyet bilinmiyor. Aynı sürüm, model ve konu için önce yerel yanıt kullanılır.</p>
<select aria-label="Model" disabled={busy} bind:value={provider} on:change={()=>resume=false}>{#each Object.entries(s.providers) as [p,name]}<option value={p} disabled={p==='claude'}>{name}{p==='claude'?' · denenmedi':p==='codex'?' · '+s.codex_effort:''}</option>{/each}</select>
<select aria-label="Konu" disabled={busy} bind:value={topic}><option value="migration">Akış</option><option value="cohorts">Kohort</option><option value="model evaluation">Deney</option></select>
{#if ['deepseek','ember'].includes(provider)}<label><input type="checkbox" disabled={busy||!canResume} bind:checked={resume}/> Mevcut Go konuşmasına devam et</label>{/if}
{#if !['demo','uci'].includes(data.source)}<p>Özel sürümlerde dış model çağrısı kapalı.</p>
{:else if !s.live&&!cached}<p>Canlı istek kapalı. Yerel komutlar kullanılabilir.</p>{/if}
<button disabled={(!s.live&&!cached)||busy||!['demo','uci'].includes(data.source)} on:click={suggest}>{cached?'Önbellekten aç':'Öneri al'}</button></details>
</aside>
{/if}
</div>
{:else}<p class="loading">CMI · Yerel çalışma alanı açılıyor…</p>{/if}
