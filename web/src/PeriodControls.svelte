<script lang="ts">
 import {locale,t} from './i18n'
 export let months:{t:string}[]
 export let mode:'month'|'range'|'all'
 export let index:number
 export let start:number
 export let end:number
 export let showMonth=true
 export let disabled=false
 export let changed:()=>void
 const byDate=(s:string)=>new Date(s+'T00:00:00').toLocaleDateString($locale,{year:'numeric',month:'short',day:'numeric'})
 const byMonth=(s:string)=>new Date(s+'T00:00:00').toLocaleDateString($locale,{year:'numeric',month:'short'})
</script>

<div class="time-controls" role="group" aria-label={$t('Time selection','Dönem seçimi')}>
 <label><span class="fine">{$t('Time view','Dönem görünümü')}</span>
  <select aria-label={$t('Time view','Dönem görünümü')} bind:value={mode} {disabled} on:change={changed}>
   <option value="month">{$t('By month','Ay ay')}</option>
   <option value="range">{$t('Date range','Tarih aralığı')}</option>
   <option value="all">{$t('All time','Tüm zaman')}</option>
  </select>
 </label>
 {#if mode==='month'&&showMonth}
  <label><span class="fine">{$t('Snapshot date','Kesit tarihi')}</span>
   <select aria-label={$t('Snapshot date','Kesit tarihi')} bind:value={index} {disabled} on:change={changed}>
    {#each months as m,i}<option value={i}>{byDate(m.t)}</option>{/each}
   </select>
  </label>
 {:else if mode==='range'}
  <label><span class="fine">{$t('Start month','Başlangıç ayı')}</span>
   <select aria-label={$t('Start month','Başlangıç ayı')} bind:value={start} {disabled} on:change={changed}>
    {#each months as m,i}<option value={i} disabled={i>end}>{byMonth(m.t)}</option>{/each}
   </select>
  </label>
  <label><span class="fine">{$t('End month (inclusive)','Bitiş ayı (dahil)')}</span>
   <select aria-label={$t('End month (inclusive)','Bitiş ayı (dahil)')} bind:value={end} {disabled} on:change={changed}>
    {#each months as m,i}<option value={i} disabled={i<start}>{byMonth(m.t)}</option>{/each}
   </select>
  </label>
 {/if}
</div>

<style>
.time-controls{display:flex;gap:7px;align-items:flex-end;flex-wrap:wrap}
label{gap:3px;margin:0}
label span{font-size:11px;line-height:1.2}
select{font-size:13px;height:38px;min-height:38px;padding:0 8px}
</style>
