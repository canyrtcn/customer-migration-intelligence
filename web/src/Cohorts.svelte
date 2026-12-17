<script lang="ts">
 import {t,locale,percent} from './i18n'
 import Help from './Help.svelte'
 import Icon from './Icon.svelte'
 export let data:any
 export let cutoff:string
 export let start:string|undefined=undefined
 export let first:string
 export let offset:number
 export let ask:()=>void
 let columns=12
 let units='rate'
 const number=(n:number)=>n.toLocaleString($locale)
 const pct=(n:number)=>$percent((100*n).toLocaleString($locale,{maximumFractionDigits:2}))
 const month=(s:string,n:number)=>{const d=new Date(s);d.setUTCMonth(d.getUTCMonth()+n);return d.toISOString().slice(0,10)}
 const label=(s:string)=>new Date(s+'T00:00:00').toLocaleDateString($locale,{month:'short',year:'numeric'})
 $: cells=new Map<string,number>(data.cohorts.map(([a,b,n]:[string,string,number])=>[a+b,n]))
 $: groups=[...new Set<string>(data.cohorts.map((r:any)=>r[0]))].filter(f=>(!start||f>=start)&&month(f,1)<=cutoff)
 function makeRows(g:string[],map:Map<string,number>,end:string,gaps:string[][]){
   return g.map(f=>{
     const size=map.get(f+f)??0
     const values=Array.from({length:12},(_,i)=>{
       const at=month(f,i+1),after=month(at,1)
       const valid=size>0&&after<=end&&!gaps.some(([x,y])=>f<y&&after>x)
       const n=map.get(f+at)??0
       return {valid,n,rate:valid?n/size:0,at}
     })
     return {f,size,values}
   })
 }
 $: rows=makeRows(groups,cells,cutoff,data.policy.gaps)
 $: current=rows.find(r=>r.f===first)
 $: selected=current?.values[offset-1]
 $: if(rows.length&&!selected?.valid){
   const last=rows.filter(r=>r.values[0].valid).at(-1)
   choose(last?.f??'',1)
 }
 function choose(f:string,n:number){first=f;offset=n}
</script>
<h2>{$t("Who came back after their first purchase?","İlk alışverişten sonra kimler geri geldi?")}
 <Help title={$t("Cohorts and repeat purchases","Kohort ve geri dönüş")} meaning={$t("A cohort groups people by the month of their first observed purchase. Count each person at most once per follow-up month.","Bir kohort, ilk alışverişini aynı ayda gördüğümüz kişilerden oluşur. Başlangıç grubundaki her kişi ayda bir kez sayılır.")} formula={$t("Repeat rate = original members who bought that month ÷ starting group size × 100","Dönüş oranı = o ay alışveriş yapan grup üyesi ÷ başlangıçtaki kişi sayısı × 100")} example={current&&selected?.valid?number(selected.n)+' ÷ '+number(current.size)+' × 100 = '+pct(selected.rate)+$t(". Next month uses the same denominator.",". Sonraki ayın paydası da aynı kalır."):''}/>
</h2>
<p>{$t("Each row follows people who started in the same month. +1 is the following month and +2 is the second month. Someone can skip a month and return later.","Her satır aynı ayda başlayan bir gruptur. +1 ilk alışverişten sonraki ayı, +2 ikinci ayı gösterir. Bir ayı atlayan kişi sonraki ay yine sayılabilir.")}</p>
{#if start}<p class="fine">{$t('Rows start within the selected months. Follow-up ends at the selected cutoff.','Satırlar seçilen aylarda başlayan kohortları gösterir. Takip seçilen son kesitte biter.')}</p>{/if}
{#if current&&selected?.valid}
<div class="readout">
 <div><span class="eyebrow">{label(first)} · +{offset} {$t("months","ay")}</span>
 <strong>{pct(selected.rate)}</strong></div>
 <div class="explain"><b>{$t(`Of ${number(current.size)} customers, ${number(selected.n)} bought again in ${label(selected.at)}.`,`${number(current.size)} kişiden ${number(selected.n)} kişi ${label(selected.at)} döneminde yeniden alışveriş yaptı.`)}</b>
 <div class="fine">{#if current.size<30}{$t("Small group. One person changes the rate by","Grup küçük. Tek kişi oranı")} {(100/current.size).toLocaleString($locale,{maximumFractionDigits:2})} {$t("percentage points.","yüzde puan değiştirir.")}{:else}{$t("Customers who skipped this month can return later. The remaining","Bu ay alışveriş yapmayan")} {number(current.size-selected.n)} {$t("people are still part of the cohort.","kişi daha sonra geri dönebilir.")}{/if}</div></div>
 <button on:click={ask}><Icon name="ai"/>{$t("Interpret cell","Hücreyi yorumla")}</button>
</div>
{/if}
{#if rows.length}
<div class="chartHead">
 <div class="bar"><button class:chosen={units==='rate'} on:click={()=>units='rate'}>{$t("Rate","Oran")}</button><button class:chosen={units==='count'} on:click={()=>units='count'}>{$t("Customer count","Kişi sayısı")}</button></div>
 <div class="bar"><span>{$t("Low","Az")}</span><i aria-hidden="true"></i><span>{$t("High","Çok")}</span>
 <select aria-label={$t("Follow-up window","Takip süresi")} bind:value={columns} on:change={e=>{if(e.currentTarget.selectedIndex===0&&offset>6)offset=1}}><option value={6}>{$t("6 months","6 ay")}</option><option value={12}>{$t("12 months","12 ay")}</option></select></div>
</div>
<div class="table cohorts"><table aria-label={$t("Monthly cohort return rates","Kohortların aylık dönüşü")}><thead><tr><th scope="col">{$t("First month","İlk ay")}</th><th scope="col">{$t("Group","Grup")}</th>{#each Array(columns) as _,i}<th class:axis={i+1===offset} scope="col">+{i+1}</th>{/each}</tr></thead>
<tbody>{#each rows as r}
<tr><th scope="row" class:axis={r.f===first}>{label(r.f)}</th><td>{number(r.size)}</td>
{#each r.values.slice(0,columns) as cell,i}
<td>{#if cell.valid}
 <button class:selected={first===r.f&&offset===i+1} aria-pressed={first===r.f&&offset===i+1} aria-label={label(r.f)+$t(" cohort, +"," grubu, +")+(i+1)+$t(" months, "," ay, ")+number(cell.n)+$t(" customers, "," kişi, ")+pct(cell.rate)}
 title={label(cell.at)+' · '+cell.n+' / '+r.size+' · '+pct(cell.rate)}
 style:background={'rgba(0,47,167,'+(.025+cell.rate*.95)+')'} style:color={cell.rate>.56?'white':'#10182b'} on:click={()=>choose(r.f,i+1)}>{units==='count'?number(cell.n):pct(cell.rate)}</button>
{:else}<span class="empty" title={$t("Incomplete follow-up or coverage gap","Takip tamamlanmadı veya veri boşluğu var")}>—</span>{/if}</td>
{/each}</tr>{/each}</tbody></table></div>
<p class="fine">{$t("Select a cell to see counts and the calculation. Color represents the return rate. A dash means follow-up is incomplete. 0% means the full month was observed and no purchases occurred.","Bir hücre seçerek kişi sayısını ve hesaplamayı inceleyin. Renk geri dönüş oranını gösterir. Çizgi, takibin eksik olduğu anlamına gelir. %0 ise o ay alışveriş görülmediğini belirtir.")}</p>
{:else}<p class="warn">{$t("No complete cohort at the selected date. Check data coverage and late records.","Seçilen tarihe kadar tam bir kohort izlenemedi. Kapsamı ve varsa geç kayıtları kontrol edin.")}</p>{/if}
<style>
.readout{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:16px 18px;border-left:3px solid var(--blue);background:var(--wash);margin:18px 0}
.readout strong{display:block;font-size:26px;letter-spacing:-1px;line-height:1.2}
.readout .eyebrow{font-size:12px;white-space:nowrap}
.readout .explain{flex:1;font-size:14px}
.readout .fine{margin-top:4px}
.readout button{color:var(--blue);font-size:13px}
@media(max-width:760px){.readout{flex-wrap:wrap;gap:10px}.readout .explain{flex-basis:100%;order:3}.readout button{padding:6px 9px}.readout strong{font-size:22px}}
.cohorts{max-height:570px;isolation:isolate}
table{border-collapse:separate;border-spacing:2px;font-size:13px}
td,th{text-align:center;border:0;padding:0}
th,td:first-of-type{padding:9px 6px}
thead th{position:sticky;top:0;z-index:2}
th:first-child{position:sticky;left:0;z-index:1}thead th:first-child{z-index:3}
th.axis{color:var(--blue);background:#dfe8ff}
td button,.empty{border-radius:2px;display:flex;align-items:center;justify-content:center;width:100%;min-height:36px;padding:6px 4px;font-size:13px;font-weight:500}
td button:hover,td button:focus-visible,td button.selected{outline:2px solid #081a4f;outline-offset:-2px;box-shadow:inset 0 0 0 3px white}
td button.selected{font-weight:bold}
.empty{background:#f7f8fa;color:#657088}
i{width:68px;height:10px;background:linear-gradient(90deg,#eef3ff,#002fa7)}
.chartHead{margin:16px 0 10px}
@media print{.cohorts{max-height:none;overflow:visible}td button{display:block!important;font-size:10px;padding:2px}}
</style>
