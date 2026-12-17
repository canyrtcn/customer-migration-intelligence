<script lang="ts">
 import {t} from './i18n'
 import Icon from './Icon.svelte'
 export let title:string
 export let meaning:string
 export let formula:string
 export let example=''
 let dialog:HTMLDialogElement
 let trigger:HTMLButtonElement
</script>
<button class="hint" bind:this={trigger} aria-label={title+$t(" calculation guide"," nasıl hesaplanır?")} title={title+$t(" · Explanation and formula"," · Açıklama ve formül")} on:click={()=>dialog.showModal()}>?</button>
<dialog class="math" aria-label={title} bind:this={dialog} on:close={()=>trigger.focus()}>
 <div class="bar"><span class="eyebrow">{$t("How it works","Hesaplama rehberi")}</span>
 <button aria-label={$t("Close explanation","Açıklamayı kapat")} on:click={()=>dialog.close()}><Icon name="close"/></button></div>
 <h2>{title}</h2>
 <p>{meaning}</p>
 <div class="label">{$t('Calculation','Hesaplama')}</div>
 <div class="equation">{formula}</div>
 {#if example}<p>{example}</p>{/if}
</dialog>

<style>
.hint{display:inline-grid;place-items:center;vertical-align:middle;width:19px;height:19px;min-height:19px;min-width:19px;border:1px solid #aab7d1;color:#264986;border-radius:50%;font-weight:650;font-size:12px;line-height:1;padding:0;margin-left:5px;background:#fff}
.hint:hover,.hint:focus-visible{background:var(--blue);color:white}
.math{white-space:normal;text-align:left;font-weight:400;width:min(480px,92vw);font-size:15px;line-height:1.65}
.math .bar{justify-content:space-between}
.math .bar button{min-height:32px;padding:3px 6px;border:none}
.math h2{margin:12px 0;letter-spacing:-.5px}
.equation{color:var(--blue);text-align:left;background:var(--wash);padding:16px 18px;line-height:1.65;font-size:16px;font-weight:550;overflow-wrap:anywhere}
.math p{margin:14px 0 4px;color:#333f5a}.label{font-weight:600;margin:18px 0 6px;font-size:13px}
.math h2,.math p{white-space:normal;line-height:1.55}
.math{max-height:88dvh;overflow:auto}
.math .equation{font-variant-numeric:tabular-nums}
@media print{.hint{display:none}}
</style>
