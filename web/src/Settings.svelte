<script lang="ts">
 import Help from './Help.svelte'
 export let policy:any
 export let active:number
 export let percentile:number
 export let top:number
 export let preview:()=>void
 export let restore:()=>void
 export let canRestore:boolean
 export let busy:boolean
 $: valid=Number.isInteger(active)&&active>=32&&active<=59&&Number.isInteger(percentile)&&percentile>=60&&percentile<=90&&[5,10,15,20].includes(top)
 $: changed=active!==policy.active||percentile!==(policy.percentile??75)||top!==(policy.top_percent??10)
 $: defaults=active===45&&percentile===75&&top===10
 function reset(){active=45;percentile=75;top=10}
</script>
<p>Değerleri değiştirip etkisini önizleyin. Onayınızdan sonra ayrı bir sürüm oluşturulur. Kaynak kayıtlarınız korunur.</p>
<div class="preferences">
 <div class="setting">
  <div><h2>Aktiflik süresi <Help title="Aktiflik süresi" meaning="Son uygun satın alımdan bu yana geçen takvim günü sayısıdır. İade bu süreyi sıfırlamaz." formula="R = kesit tarihi − son alışveriş tarihi" example="Kesit 1 Haziran, son alışveriş 12 Mayıs ise R 20 gündür."/></h2>
  <p>Daha uzun süre seçerseniz daha eski müşteriler de aktif kabul edilir. En fazla 59 gün seçilebilir. Böylece 31 gün sonra bile aktif gruptan doğrudan hareketsizliğe geçilemez.</p></div>
  <label>Gün · 32–59<input type="number" min="32" max="59" bind:value={active}/><small>Etkin {policy.active} · Varsayılan 45</small></label>
 </div>
 <div class="setting">
  <div><h2>Yüksek aktif grup eşiği <Help title="Yüzdelik eşik" meaning="İlk tam kesitte aktif kişilerin belge sayıları ve net tutarları ayrı sıralanır. Her iki eşik de karşılanmalıdır." formula="Sıra = yukarı yuvarla(kişi sayısı × yüzdelik ÷ 100)" example="100 kişide 75 seçerseniz sıralı iki listede 75. değerler alınır. En az iki satış belgesi gerekir. Eşit değerler ve iki koşul nedeniyle grubun büyüklüğü tam %25 olmayabilir."/></h2>
  <p>Yüzdelik yükseldikçe sık ve yüksek tutarlı alışveriş şartı sıkılaşır. Eşikler ilk tam dönemden öğrenilip sonraki aylara uygulanır.</p></div>
  <label>Yüzdelik · 60–90<input type="number" min="60" max="90" bind:value={percentile}/><small>Etkin {policy.percentile??75} · Varsayılan 75</small></label>
 </div>
 <div class="setting">
  <div><h2>Risk listesinin payı <Help title="Risk listesi" meaning="Kişiler tahmini hareketsizlik olasılığına göre büyükten küçüğe sıralanır. Sınırda eşit puanlılar orantılı sayılır." formula="K = yukarı yuvarla(uygun kişi sayısı × pay ÷ 100)" example="531 kişi ve %10 için ilk 54 kişi değerlendirilir."/></h2>
  <p>En yüksek riskli kaç kişinin değerlendirileceğini belirler. Bu ayar Lift değerini etkiler. Kişinin risk tahmini ve Brier hatası değişmez.</p></div>
  <label>Listenin payı<select bind:value={top}>{#each [5,10,15,20] as v}<option value={v}>%{v}</option>{/each}</select><small>Etkin %{policy.top_percent??10} · Varsayılan %10</small></label>
 </div>
</div>
{#if !valid}<p class="warn" role="alert">Gün ve yüzdelik için belirtilen aralıklarda tam sayı girin.</p>
{:else}<div class="ranges"><b>H / A · 1–{active} gün</b><b>C · {active+1}–90 gün</b><b>D · 91 gün ve üzeri</b></div>{/if}
<p class="fine">Son 90 günün işlem penceresi, gelecek 60 günün değerlendirmesi ve test dönemleri sabittir. {changed?'Önizleme henüz uygulanmadı.':'Seçimler etkin ayarlarla aynı.'}</p>
<div class="bar">
 <button class="primary" disabled={busy||!valid} on:click={()=>defaults&&canRestore?restore():preview()}>{defaults&&canRestore?'İlk sürüme dönüşü önizle':'Değişiklikleri önizle'}</button>
 <button disabled={busy||defaults} on:click={reset}>Varsayılana dön</button>
</div>
{#if defaults&&canRestore}<p>Varsayılan ayarlar, hazır örneğin orijinal analizine dönülerek uygulanacak. Önceki deneylere işlem geçmişinden ulaşabilirsiniz.</p>{/if}

<style>
.preferences{border-top:2px solid var(--ink);margin:24px 0 18px}
.setting{display:grid;grid-template-columns:minmax(0,1fr) minmax(180px,24%);gap:36px;border-bottom:1px solid var(--line);padding:24px 0;align-items:center}
.setting h2{margin:0;font-size:19px}.setting p{font-size:14px;max-width:70ch;margin-bottom:0}
.setting label{font-weight:600;margin:0}.setting small{font-weight:400}
.ranges{display:flex;flex-wrap:wrap;gap:10px 30px;font-size:14px;color:var(--blue);padding:14px;background:var(--wash)}
@media(max-width:660px){.setting{grid-template-columns:1fr;gap:14px}.setting label{max-width:230px}}
</style>
