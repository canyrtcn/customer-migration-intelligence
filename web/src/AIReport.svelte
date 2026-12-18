<script lang="ts">
 import {lang,locale,t} from './i18n'
 import Icon from './Icon.svelte'
 import TimeSeries from './TimeSeries.svelte'
 import Flow from './Flow.svelte'

 export let state:any
 export let at:string
 export let mode:'month'|'range'|'all'='month'
 export let fromMonth:string|undefined=undefined
 export let overview=false
 export let showFlow=false
 export let openReport=()=>{}
 export let api:(path:string,body:any)=>Promise<any>
 export let settings:()=>void
 export let usage:(value:any)=>void

 let report:any=null,error='',working=''
 let scope=''
 let marked=''
 const sectionNames=['summary','findings','actions','limits']
 $: titles=[$t('Executive summary','Yönetici özeti'),$t('What the data shows','Bulgular'),
            $t('AI recommendations','AI önerileri'),$t('Limits and checks','Sınırlar ve kontroller')]
 $: query={run:state.run,date:at,language:$lang,revision:state.ai.revision,mode,start:mode==='range'?fromMonth:undefined}
 $: key=JSON.stringify(query)
 $: if(scope!==key)load(key,query)
 $: provider=state.ai.provider
 $: external=['go','openai','codex'].includes(provider)
 $: eligible=external?['demo','uci'].includes(state.run)&&state.live!==0:provider==='local'
 $: max=Math.max(1,...(report?.segments??[]).flatMap((s:any)=>[s.current??0,s.previous??0]))
 $: maxTransition=Math.max(1,...(report?.matrix??[]).flat())
 $: labels=report?.segments.map((s:any)=>s.group)??[]
 $: dates=report?.trend.map((row:any)=>row.date)??[]
 $: series=labels.map((name:string,i:number)=>({name,values:(report?.trend??[]).map((row:any)=>row.counts?.[i]??null)}))
 $: ranged=mode!=='month'
 $: metricLabels=[
    ['customers',ranged?$t('Customers at the last covered snapshot','Son kapsanan kesitteki müşteri'):$t('Customers in scope','Kesitteki müşteri')],
    ['entering_d',$t('Newly dormant','Hareketsizliğe geçen')],
    ['reactivated',$t('Reactivated','Yeniden aktifleşen')],
    ['return_rate',$t('Reactivation rate','Geri dönüş oranı')]
 ]
 const num=(n:number|null)=>n==null?'—':n.toLocaleString($locale,{maximumFractionDigits:6})
 const splitLabel=(text:string)=>{
   const idx=text.indexOf(':')
   return idx>0&&idx<54?[text.slice(0,idx),text.slice(idx+1).trim()]:['',text]
 }
 const percent=(n:number|null)=>n==null?'—':new Intl.NumberFormat($locale,{style:'percent',maximumFractionDigits:2}).format(n)
 const methods=(n:string)=>$t(({Oran:'Base rate','R bant':'Recency bands',Stok:'No change',Genel:'Overall distribution',Takvim:'Calendar'} as Record<string,string>)[n]||n,n)
 function providerLabel(value:string){
   return ({codex:'ChatGPT · Codex',go:'OpenCode Go',openai:'OpenAI API',local:$t('Local model','Yerel model')} as Record<string,string>)[value]??value
 }
 async function load(id:string,body:any){
   scope=id;working='view';error='';report=null;marked=''
   try{
     const value=await api('/api/report/view',body)
     if(id===scope)report=value
   }catch(e:any){if(id===scope)error=e.message}
   finally{if(id===scope)working=''}
 }
 async function generate(){
   if(working||!eligible||report?.metrics.customers==null)return
   const message=external?$t('Send this sample’s aggregate results to the selected model? This uses one request and provider charges may apply.','Hazır örneğin toplu sonuçları seçili modele gönderilsin mi? Bir istek kullanılır ve sağlayıcı ücret uygulayabilir.'):
     $t('Send aggregate results to the selected model on this computer?','Toplu sonuçlar bu bilgisayardaki seçili modele gönderilsin mi?')
   if(!confirm(message))return
   const id=scope
   working='generate';error=''
   try{
     const value=await api('/api/report/generate',{...query,consent:true})
     usage(value)
     if(id===scope)report=value
   }catch(e:any){
     if(id===scope){
       error=e.message
       try{usage(await api('/api/report/view',query))}catch{/* Preserve the report error. */}
     }
   }
   finally{if(id===scope)working=''}
 }
 async function download(){
   if(working||!report)return
   working='export';error=''
   const id=scope
   const name='CMI-report-'+(ranged?report.scope.start+'-':'')+query.date+'.xlsx'
   try{
     const bytes=await api('/api/report/export',query)
     const url=URL.createObjectURL(bytes)
     const a=document.createElement('a')
     a.href=url;a.download=name;a.click()
     setTimeout(()=>URL.revokeObjectURL(url),1200)
   }catch(e:any){if(id===scope)error=e.message}
   finally{if(id===scope)working=''}
 }
</script>

<div class="decision-report">
 <div class="report-toolbar">
  <div>
   <p>{overview?$t('Review how stocks and monthly movements changed during this period.','Bu dönemde grup büyüklüklerinin ve aylık hareketlerin nasıl değiştiğini inceleyin.'):
    $t('Review the observed changes and decide what to investigate, test or monitor next.','Gözlenen değişimi inceleyin ve neyi araştıracağınıza, sınayacağınıza veya izleyeceğinize karar verin.')}</p>
   {#if report}
    <div class="fine">{ranged?report.scope.start+' → ':report.previous_date?report.previous_date+' → ':''}{report.date} · {report.currency}
     {#if ranged} · {report.scope.covered}/{report.scope.months} {$t('observed months','kapsanan ay')}{/if}
    </div>
   {/if}
  </div>
  <div class="controls">
   {#if overview}
    <button class="primary" on:click={openReport}>{$t('Open AI report for this period','Bu dönem için AI raporunu aç')}</button>
   {:else}
    <button class="primary" disabled={!!working||!eligible||report?.metrics.customers==null} on:click={generate}>{$t('Request AI report','AI raporu iste')}</button>
   {/if}
   <button disabled={!report||!!working} on:click={download}><Icon name="download"/>{$t('Excel','Excel')}</button>
   <button disabled={!report||!!working} on:click={()=>window.print()}>{$t('Print / PDF','Yazdır / PDF')}</button>
  </div>
 </div>
 {#if working}<p class="report-status" role="status">{working==='generate'?$t('Preparing the AI report…','AI raporu hazırlanıyor…'):$t('Preparing the snapshot…','Kesit hazırlanıyor…')}</p>{/if}
 {#if error}<p class="report-status" role="alert">{error}</p>{/if}
 {#if !overview&&!eligible}
 <div class="report-status connection">
  <span>{provider==='rules'?$t('Connect a model to add a written interpretation. The calculated brief is available now.','Yazılı yorum için bir model bağlayın. Hesaplanan rapor kullanıma hazır.'):
    external&&!['demo','uci'].includes(state.run)?$t('Use a local model for AI review of imported data.','Yüklediğiniz verinin AI yorumu için yerel model seçin.'):
    $t('Check the provider settings and remaining requests.','Sağlayıcı ayarlarını ve kalan istekleri kontrol edin.')}</span>
  <button on:click={settings}>{$t('AI settings','AI Ayarları')}</button>
 </div>
 {/if}
 {#if report}
  {#if ranged}
   <p class="fine">{$t('Movements are summed across adjacent months within the range. The same person can appear in several monthly transitions.',
    'Hareketler aralık içindeki ardışık aylar üzerinden toplanır. Aynı kişi birden fazla aylık geçişte sayılabilir.')}
    {report.scope.comparisons}/{report.scope.possible_comparisons} {$t('comparable month pairs.','karşılaştırılabilir ay çifti.')}
    {#if report.scope.latest&&report.scope.latest!==report.scope.end}
     {$t('Last covered snapshot','Son kapsanan kesit')} {report.scope.latest}.
    {/if}
   </p>
  {/if}
  <div class="brief-metrics" aria-label={$t('Calculated indicators','Hesaplanan göstergeler')}>
   {#each metricLabels as [name,label]}
    <div><span>{label}</span><strong>{name==='return_rate'?percent(report.metrics[name]):num(report.metrics[name])}</strong>
     {#if name==='return_rate'&&report.metrics.return_denominator!=null}
      <small>{num(report.metrics.reactivated)} / {num(report.metrics.return_denominator)} {ranged?$t('matched dormant customer-months','eşleşen hareketsiz müşteri-ay'):$t('matched dormant customers','eşleşen hareketsiz müşteri')}</small>
     {:else if name==='customers'&&report.metrics.first_seen!=null}
      <small>{num(report.metrics.first_seen)} {ranged?$t('first observed in the comparable month pairs','kişinin ilk gözlemi karşılaştırılan aylarda'):$t('first observed this period','kişinin ilk gözlemi bu dönemde')}</small>
     {/if}
    </div>
   {/each}
  </div>

  {#if !overview&&report.narrative}
   <section class="review">
    <div class="section-title">
     <h2>{$t('AI commentary','AI yorumu')}</h2><span>{providerLabel(report.narrative.provider)} {report.narrative.model??''}</span>
    </div>
    {#if report.narrative.partial||report.narrative.missing?.length}
     <p class="fine" role="status">{report.narrative.partial?
      $t('The provider ended the reply early. Completed passages are shown below.','Sağlayıcı yanıtı erken bitirdi. Tamamlanan kısımlar aşağıda.'):
      $t('Available commentary sections are shown below. The calculated report covers the full selection.','Eldeki yorum bölümleri aşağıda. Hesaplanan rapor seçili dönemin tamamını kapsıyor.')}</p>
    {/if}
    {#each sectionNames as section,i}
     {#if report.narrative.sections[section]}
      <div class="review-block" class:structured={section==='findings'||section==='actions'}>
       <h3>{titles[i]}</h3>
       {#each report.narrative.sections[section].split('\n\n') as item}
        {@const [lead,rest]=section==='findings'||section==='actions'?splitLabel(item):['',item]}
        <p class="review-item">{#if lead}<strong>{lead}:</strong> {/if}{rest}</p>
       {/each}
      </div>
     {/if}
    {/each}
    <p class="fine">{$t('Check proposed actions with your team. The charts and tables below are calculated from the selected snapshot.','Önerileri ekibinizle değerlendirin. Aşağıdaki grafik ve tablolar seçili kesitin hesaplanan sonuçlarıdır.')}</p>
   </section>
  {/if}

  {#if ranged}
   <TimeSeries title={$t('Monthly segment counts','Aylık segment sayıları')} {dates} {series}/>
   {#if showFlow&&report.matrix}
    <section class="range-flow">
     <h2>{$t('Combined monthly flows','Aylık akışların toplamı')}</h2>
     <p class="fine">{$t('Link widths show accumulated transition observations in the selected months.','Bağ genişliği seçilen aylarda biriken geçiş gözlemlerini gösterir.')}</p>
     <Flow snapshot={report} selected={marked} choose={code=>marked=marked===code?'':code} aggregated/>
    </section>
   {/if}
  {/if}

  <div class="charts">
   <section>
    <h2>{$t('Segment distribution','Segment dağılımı')}</h2>
    <div class="fine keys"><span>{ranged?$t('Last covered month','Son kapsanan ay'):$t('Current','Bu ay')}</span>{#if report.previous_date}<span>{ranged?$t('First covered month','İlk kapsanan ay'):$t('Previous','Önceki ay')}</span>{/if}</div>
    {#each report.segments as row}
    <div class="bar-row"><b>{row.group}</b>
     <div class="bands" aria-label={row.group+' · '+num(row.current)+' / '+num(row.previous)}>
      {#if row.previous!=null}<span class="previous" style:width={(row.previous/max*100)+'%'}></span>{/if}
      <span class="current" style:width={((row.current??0)/max*100)+'%'}></span>
     </div><span>{num(row.current)}</span>
    </div>
    {/each}
   </section>
   <section>
    <h2>{$t('Transitions between segments','Segmentler arası geçiş')}</h2>
    {#if report.matrix}
     <p class="fine">{ranged?$t('Each cell sums matched one-month transitions from the row group to the column group.','Her hücre, satırdaki gruptan sütundaki gruba olan bir aylık eşleşen geçişleri toplar.'):
      $t('Rows show the prior group and columns show the current group. Cells count matched customers.','Satır önceki grubu, sütun mevcut grubu gösterir. Hücreler eşleşen müşteri sayısıdır.')}</p>
     <div class="table mini-matrix">
     <table aria-label={$t('Transition counts','Geçiş sayıları')}><thead><tr><th scope="col">{$t('From','Önceki')}</th>{#each labels as label,i}<th scope="col" title={label}>{'HACD'[i]}</th>{/each}</tr></thead>
      <tbody>{#each report.matrix as row,i}
       <tr><th scope="row">{labels[i]}</th>{#each row as n}<td style:background={'rgba(0,47,167,'+(0.035+0.3*n/maxTransition)+')'}>{num(n)}</td>{/each}</tr>
      {/each}</tbody>
     </table></div>
    {:else}<p>{$t('There are no comparable adjacent months in this selection.','Bu seçimde karşılaştırılabilir ardışık ay bulunmuyor.')}</p>{/if}
   </section>
  </div>

  {#if !overview}<section class="action-plan">
   <h2>{$t('Proposed operating plan','Önerilen aksiyon planı')}</h2>
   <p class="fine">{$t('Suggested checks based on the selected data. Assign ownership and approve actions in your team.','Seçili veriye dayalı başlangıç adımları. Sorumluları ve uygulanacak işleri ekibinizle belirleyin.')}</p>
   <div class="table"><table><thead><tr>
    <th>{$t('When','Zaman')}</th><th>{$t('Owner role','Sorumlu rol')}</th><th>{$t('Proposed action','Önerilen adım')}</th><th>{$t('What to measure','Ölçüm')}</th>
   </tr></thead><tbody>{#each report.actions as a}<tr><td>{a.priority}</td><td>{a.owner}</td><td>{a.step}</td><td>{a.check}</td></tr>{/each}</tbody></table></div>
  </section>
  <section>
   <h2>{$t('Confidence and coverage','Güven ve kapsam')}</h2>
   <p>{num(report.quality.late)} {$t('late events','geç olay')} · {num(report.quality.gaps)} {$t('coverage gaps','kapsam boşluğu')} · {num(report.quality.unknown)} {$t('unclassified','sınıflanamayan')}</p>
   {#if report.evaluation.length}
   <div class="table"><table><thead><tr><th>{$t('Experiment','Deney')}</th><th>{$t('Candidate / baseline','Aday / baz yöntem')}</th><th>{$t('Error · lower is better','Hata · düşük daha iyi')}</th><th>{$t('Decision at cutoff','Kesitteki karar')}</th></tr></thead>
    <tbody>{#each report.evaluation as row}<tr>
     <td>{row.task==='migration'?$t('Next month distribution','Gelecek ay dağılımı'):$t('Inactivity risk','Hareketsizlik riski')}</td>
     <td>{methods(row.candidate)} / {methods(row.reference??'—')}</td><td>{num(row.candidate_loss)} / {num(row.reference_loss)}</td>
     <td>{!row.ready?$t('Follow-up incomplete','Takip tamamlanmadı'):row.passed?$t('Test criteria met','Test ölçütleri karşılandı'):$t('Exploratory evidence','Keşif amaçlı bulgu')}</td>
    </tr>{/each}</tbody>
   </table></div>
   {:else}<p class="fine">{$t('There is no eligible experiment result for this dataset.','Bu veri için uygun deney sonucu bulunmuyor.')}</p>{/if}
  </section>{/if}
 {/if}
</div>

<style>
 .decision-report section{margin-top:0}
 .report-toolbar,.section-title,.controls,.keys{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
 .report-toolbar,.section-title{justify-content:space-between}
 .report-toolbar{border-bottom:1px solid var(--line);padding:0 0 13px}
 .report-toolbar p{margin:0 0 4px}
 .controls button{display:inline-flex;align-items:center;gap:6px}
 .brief-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-bottom:1px solid var(--line);margin:9px 0 24px}
 .brief-metrics div{padding:16px 14px;border-right:1px solid var(--line)}
 .brief-metrics div:first-child{padding-left:0}
 .brief-metrics div:last-child{border:0}
 .brief-metrics span,.brief-metrics small{display:block;color:var(--muted);font-size:13px}
 .brief-metrics strong{display:block;font-size:clamp(22px,3.4vw,42px);letter-spacing:-.05em;margin:6px 0}
 .report-status{background:var(--wash);padding:9px 12px;margin:10px 0}
 .connection{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
 .review{border-left:3px solid var(--blue);background:var(--wash);padding:18px 22px}
 .section-title span{color:var(--muted);font-size:13px}
 .review-block{margin:14px 0 0;padding-top:12px;border-top:1px solid #d7e2fb}
 .review-block:first-of-type{margin-top:8px;padding-top:8px;border-top:0}
 .review-block h3{font-size:15px;color:var(--blue);margin:0 0 8px;letter-spacing:-.1px}
 .review-item{white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 9px;line-height:1.62;color:var(--ink);max-width:86ch}
 .review-block.structured .review-item{background:white;border:1px solid #dce5fa;border-left:3px solid #6b8ee5;border-radius:4px;padding:9px 12px;margin:0 0 8px}
 .review-item strong{color:var(--ink);font-weight:650}
 .charts{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:20px;margin:20px 0}
 .charts section{border:1px solid var(--line);padding:15px 15px 17px;margin-bottom:0}
 .charts h2,.section-title h2{font-size:20px;margin:0 0 5px}
 .bar-row{display:grid;grid-template-columns:92px minmax(25px,1fr) 47px;gap:8px;align-items:center;border-top:1px solid var(--line);padding:9px 0;font-size:12px}
 .bar-row>span{text-align:right}
 .bands{display:grid;gap:2px}
 .bands span{display:block;height:6px;background:var(--blue);border-radius:2px}
 .bands .previous{background:#a4b8ea}
 .keys span:before{content:'';display:inline-block;width:9px;height:9px;background:var(--blue);margin-right:5px}
 .keys span+span:before{background:#a4b8ea}
 .mini-matrix th,.mini-matrix td{padding:7px 5px;text-align:right;font-size:12px}
 .mini-matrix th:first-child{text-align:left}
 .range-flow{border:1px solid var(--line);padding:15px}
 .range-flow h2{font-size:20px;margin:0}
 .action-plan table{min-width:520px;table-layout:fixed;white-space:normal}
 .action-plan th,.action-plan td{text-align:left;vertical-align:top;overflow-wrap:anywhere}
 .action-plan th:first-child{width:11%}
 .action-plan th:nth-child(2){width:17%}
 .action-plan th:nth-child(3){width:37%}
 @media(max-width:850px){.charts{grid-template-columns:1fr;gap:12px}}
 @media(max-width:620px){.brief-metrics{grid-template-columns:1fr 1fr}.brief-metrics div:nth-child(odd){padding-left:0}.brief-metrics div:nth-child(even){border:0}.review{padding:12px}}
 @media print{
  .report-toolbar .controls,.report-status{display:none}
  .decision-report{color:#111;print-color-adjust:exact}
  .decision-report .table{overflow:visible;max-height:none}
  .decision-report table,.decision-report .action-plan table{min-width:0;white-space:normal}
  .brief-metrics,.charts section,.review-block,tr{break-inside:avoid-page}
  .charts{gap:10px}
 }
</style>
