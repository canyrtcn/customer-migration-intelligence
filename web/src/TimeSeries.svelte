<script lang="ts">
 import {locale,t} from './i18n'

 type Series = {name:string,values:(number|null)[]}
 export let title:string
 export let dates:string[]
 export let series:Series[]
 export let decimals=0
 let highlight:number|null=null

 const colors=['#002fa7','#3167df','#5c79b5','#45556f']
 const viewW=770,viewH=218,x0=72,y0=15,chartW=665,chartH=150
 const number=(n:number)=>n.toLocaleString($locale,{maximumFractionDigits:decimals})
 const label=(d:string)=>new Date(d+'T00:00:00').toLocaleDateString($locale,{year:'2-digit',month:'short'})
 $: values=series.flatMap(line=>line.values).filter((v):v is number=>v!==null&&Number.isFinite(v))
 $: peak=Math.max(0,...values)
 $: scale=peak>0?10**Math.floor(Math.log10(peak)):1
 $: ceiling=Math.max(scale,Math.ceil(peak/scale)*scale)
 $: ticks=[...new Set(Array.from({length:5},(_,i)=>Math.round(i*Math.max(0,dates.length-1)/4)))]
 const xPos=(i:number,size:number)=>x0+(size<=1?chartW/2:i*chartW/(size-1))
 const yPos=(value:number,max:number)=>y0+chartH*(1-value/max)

 function linePath(points:(number|null)[],max:number,size:number){
   let pen=false
   return points.map((value,i)=>{
     if(value===null){pen=false;return ''}
     const mark=(pen?'L':'M')+xPos(i,size)+','+yPos(value,max)
     pen=true
     return mark
   }).join(' ')
 }
</script>

<section class="timeseries">
 <h2>{title}</h2>
 {#if values.length}
  <div class="series-keys" role="group" aria-label={$t('Chart series','Grafik serileri')}>
   {#each series as line,i}
    <button title={$t('Highlight series','Seriyi vurgula')} aria-pressed={highlight===i} on:click={()=>highlight=highlight===i?null:i}>
     <span style:background={colors[i%colors.length]}></span>{line.name}
    </button>
   {/each}
  </div>
  <div class="plot"><svg viewBox={'0 0 '+viewW+' '+viewH} role="img" aria-label={title}>
   {#each [0,.25,.5,.75,1] as fraction}
    {@const y=yPos(fraction*ceiling,ceiling)}
    <line x1={x0} x2={x0+chartW} y1={y} y2={y} stroke="#d8deea"/>
    <text x={x0-8} y={y+4} text-anchor="end">{number(fraction*ceiling)}</text>
   {/each}
   {#each ticks as pos}<text x={xPos(pos,dates.length)} y={y0+chartH+24} text-anchor="middle">{label(dates[pos])}</text>{/each}
   {#each series as line,i}
    <g opacity={highlight===null||highlight===i?1:.15}>
     <path d={linePath(line.values,ceiling,dates.length)} fill="none" stroke={colors[i%colors.length]} stroke-width="2.3"/>
     {#each line.values as value,j}
      {#if value!==null}
       <circle cx={xPos(j,dates.length)} cy={yPos(value,ceiling)} r={dates.length>28?1.7:3}
        fill={colors[i%colors.length]}><title>{label(dates[j])} · {line.name} · {number(value)}</title></circle>
      {/if}
     {/each}
    </g>
   {/each}
  </svg></div>
  <details class="timeline-data">
   <summary>{$t('View monthly values','Aylık değerleri göster')}</summary>
   <div class="table"><table><thead><tr><th scope="col">{$t('Month','Ay')}</th>{#each series as line}<th scope="col">{line.name}</th>{/each}</tr></thead>
    <tbody>{#each dates as date,i}<tr><th scope="row">{label(date)}</th>{#each series as line}
      <td>{line.values[i]==null?'—':number(line.values[i]!)}</td>{/each}</tr>{/each}</tbody>
   </table></div>
  </details>
 {:else}
  <p>{$t('There are no observed values in this period.','Bu dönemde gözlenen değer yok.')}</p>
 {/if}
</section>

<style>
.timeseries{border:1px solid var(--line);background:white;padding:15px 16px;margin:16px 0}
.timeseries h2{font-size:19px;margin:0 0 6px}
.series-keys{display:flex;flex-wrap:wrap;gap:5px}
.series-keys button{display:flex;align-items:center;gap:6px;padding:4px 6px;min-height:27px;border:1px solid transparent;font-size:12px}
.series-keys button[aria-pressed=true]{border-color:var(--blue)}
.series-keys span{width:10px;height:3px;border-radius:2px}
.plot{overflow-x:auto}
svg{display:block;width:100%;height:auto;min-width:390px;max-height:320px}
svg text{font:12px "Helvetica Neue",Arial,sans-serif;fill:var(--muted)}
.timeline-data{font-size:13px;color:var(--muted)}
.timeline-data summary{cursor:pointer}
</style>
