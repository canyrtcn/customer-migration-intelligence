<script lang="ts">
 import {t} from './i18n'
 export let info:any
 export let columns:Record<string,number>
 export let currency:'TRY'|'USD'|'EUR'|'GBP'|null
 export let decimals:'dot'|'comma'
 export let busy:boolean
 export let selectSheet:(sheet:number)=>void
 $: required=[
   ['customer',$t('Customer ID','Müşteri kimliği')],
   ['invoice',$t('Invoice or order ID','Fatura veya sipariş no')],
   ['at',$t('Transaction date','İşlem tarihi')],
   ['amount',$t('Transaction amount','İşlem tutarı')]
 ]
 $: optional=[
   ['event_id',$t('Event ID','Olay kimliği'),$t('CMI assigns an ID to each row','CMI satırlara kimlik verir')],
   ['kind',$t('Transaction type','İşlem türü'),$t('Positive sale, negative refund','Pozitif satış, negatif iade')],
   ['currency',$t('Currency column','Para birimi sütunu'),$t('Use a single currency','Tek para birimi seç')],
   ['available',$t('Recorded date','Kayıt tarihi'),$t('Use transaction date','İşlem tarihini kullan')]
 ]
 function set(name:string,value:string){
   const next={...columns}
   if(value==='')delete next[name]
   else next[name]=Number(value)
   columns=next
 }
</script>

<div class="matching">
 <div class="match-head">
  <div><h3>{$t('Match your columns','Sütunları eşleştirin')}</h3>
   <p class="fine">{$t('Review the suggested matches. CMI reads the mapped columns and keeps your original file intact.','Önerilen eşleşmeleri kontrol edin. CMI seçili sütunları okur ve orijinal dosyanızı korur.')}</p>
  </div>
  {#if info.sheets.length>1}
  <label>{$t('Worksheet','Çalışma sayfası')}<select aria-label={$t('Worksheet','Çalışma sayfası')} value={info.sheet} disabled={busy} on:change={e=>selectSheet(Number(e.currentTarget.value))}>
   {#each info.sheets as name,i}<option value={i}>{name}</option>{/each}
  </select></label>
  {/if}
 </div>
 <div class="mapping-grid">
  {#each required as [key,label]}
   <label>{label}
    <select aria-label={label} disabled={busy} value={columns[key]??''} on:change={e=>set(key,e.currentTarget.value)}>
     <option value="">{$t('Select a column','Sütun seçin')}</option>
     {#each info.headers as header,i}<option value={i}>{i+1} · {header}</option>{/each}
    </select>
   </label>
  {/each}
  {#if columns.currency==null}
   <label>{$t('Currency for all rows','Tüm satırların para birimi')}
    <select aria-label={$t('Currency for all rows','Tüm satırların para birimi')} value={currency??''} disabled={busy} on:change={e=>currency=(e.currentTarget.value||null) as typeof currency}>
     <option value="">{$t('Select currency','Para birimi seçin')}</option>
     {#each ['TRY','USD','EUR','GBP'] as code}<option value={code}>{code}</option>{/each}
    </select>
   </label>
  {/if}
  <label>{$t('Amount format','Tutar biçimi')}
   <select aria-label={$t('Amount format','Tutar biçimi')} bind:value={decimals} disabled={busy}>
    <option value="dot">1234.56</option><option value="comma">1.234,56</option>
   </select>
  </label>
 </div>
 <details>
  <summary>{$t('Optional columns and defaults','İsteğe bağlı sütunlar ve varsayılanlar')}</summary>
  <div class="mapping-grid">
  {#each optional as [key,label,absence]}
   <label>{label}
    <select aria-label={label} value={columns[key]??''} disabled={busy} on:change={e=>set(key,e.currentTarget.value)}>
     <option value="">{absence}</option>
     {#each info.headers as header,i}<option value={i}>{i+1} · {header}</option>{/each}
    </select>
   </label>
  {/each}
  </div>
  <p class="fine">{$t('Map the transaction type if your file contains declines or pending payments. Exact-duplicate handling needs a source event ID.','Dosyada reddedilmiş veya bekleyen işlemler varsa işlem türünü eşleştirin. Birebir tekrarları ayırmak için kaynak olay kimliği gerekir.')}</p>
 </details>
</div>

<style>
.matching{padding:13px 15px;margin:14px 0;border:1px solid var(--line);background:var(--soft)}
.match-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}
h3{margin:0}
p{margin:5px 0 9px}
.mapping-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,175px),1fr));gap:9px}
select{width:100%}
details{margin-top:12px}
</style>
