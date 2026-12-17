<script lang="ts">
 import {t,locale,percent} from './i18n'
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
<p>{$t("Adjust the settings and preview their impact. Confirming creates a separate version and preserves your source data.","Değerleri değiştirip etkisini önizleyin. Onayınızdan sonra ayrı bir sürüm oluşturulur. Kaynak kayıtlarınız korunur.")}</p>
<div class="preferences">
 <div class="setting">
  <div><h2>{$t("Active window","Aktiflik süresi")} <Help title={$t("Active window","Aktiflik süresi")} meaning={$t("Count calendar days since the last qualifying purchase. A refund does not restart the clock.","Son uygun satın alımdan bu yana geçen takvim günü sayısıdır. İade bu süreyi sıfırlamaz.")} formula={$t("Days since purchase = snapshot date − last purchase date","R = kesit tarihi − son alışveriş tarihi")} example={$t("A May 12 purchase is 20 days old on June 1.","Kesit 1 Haziran, son alışveriş 12 Mayıs ise R 20 gündür.")}/></h2>
  <p>{$t("A longer window keeps customers active for longer. With at most 59 days the group cannot jump straight to dormancy even after a 31-day month.","Daha uzun süre seçerseniz daha eski müşteriler de aktif kabul edilir. En fazla 59 gün seçilebilir. Böylece 31 gün sonra bile aktif gruptan doğrudan hareketsizliğe geçilemez.")}</p></div>
  <label>{$t("Days · 32–59","Gün · 32–59")}<input type="number" min="32" max="59" bind:value={active}/><small>{$t("Current","Etkin")} {policy.active} {$t("· Default 45","· Varsayılan 45")}</small></label>
 </div>
 <div class="setting">
  <div><h2>{$t("Highly active threshold","Yüksek aktif grup eşiği")} <Help title={$t("Percentile threshold","Yüzdelik eşik")} meaning={$t("For active customers at the first complete snapshot, sort invoice counts and net amounts separately. Customers must reach both thresholds.","İlk tam kesitte aktif kişilerin belge sayıları ve net tutarları ayrı sıralanır. Her iki eşik de karşılanmalıdır.")} formula={$t("Rank = round up (customers × percentile ÷ 100)","Sıra = yukarı yuvarla(kişi sayısı × yüzdelik ÷ 100)")} example={$t("At the 75th percentile with 100 people, use the 75th value in each sorted list. At least two invoices are required. Ties and the two conditions can change the size of the group.","100 kişide 75 seçerseniz sıralı iki listede 75. değerler alınır. En az iki satış belgesi gerekir. Eşit değerler ve iki koşul nedeniyle grubun büyüklüğü tam %25 olmayabilir.")}/></h2>
  <p>{$t("A higher percentile raises the bar for frequency and spend. Thresholds learned on the first complete period apply to later months.","Yüzdelik yükseldikçe sık ve yüksek tutarlı alışveriş şartı sıkılaşır. Eşikler ilk tam dönemden öğrenilip sonraki aylara uygulanır.")}</p></div>
  <label>{$t("Percentile · 60–90","Yüzdelik · 60–90")}<input type="number" min="60" max="90" bind:value={percentile}/><small>{$t("Current","Etkin")} {policy.percentile??75} {$t("· Default 75","· Varsayılan 75")}</small></label>
 </div>
 <div class="setting">
  <div><h2>{$t("Risk list size","Risk listesinin payı")} <Help title={$t("Risk list","Risk listesi")} meaning={$t("Rank customers by predicted inactivity risk, highest first. Split ties proportionally at the boundary.","Kişiler tahmini hareketsizlik olasılığına göre büyükten küçüğe sıralanır. Sınırda eşit puanlılar orantılı sayılır.")} formula={$t("List size = round up (eligible customers × share ÷ 100)","K = yukarı yuvarla(uygun kişi sayısı × pay ÷ 100)")} example={$t("For 531 customers and 10%, evaluate the top 54.","531 kişi ve %10 için ilk 54 kişi değerlendirilir.")}/></h2>
  <p>{$t("This changes how many high-risk customers are evaluated and can affect lift. Individual probabilities and Brier scores stay the same.","En yüksek riskli kaç kişinin değerlendirileceğini belirler. Bu ayar Lift değerini etkiler. Kişinin risk tahmini ve Brier hatası değişmez.")}</p></div>
  <label>{$t("Share of customers","Listenin payı")}<select bind:value={top}>{#each [5,10,15,20] as v}<option value={v}>{$percent(v)}</option>{/each}</select><small>{$t("Current","Etkin ")}{$percent(policy.top_percent??10)} {$t("· Default 10%","· Varsayılan %10")}</small></label>
 </div>
</div>
{#if !valid}<p class="warn" role="alert">{$t("Enter whole numbers within the permitted ranges.","Gün ve yüzdelik için belirtilen aralıklarda tam sayı girin.")}</p>
{:else}<div class="ranges"><b>H / A · 1–{active} {$t("days","gün")}</b><b>C · {active+1}{$t("–90 days","–90 gün")}</b><b>{$t("D · 91 days or more","D · 91 gün ve üzeri")}</b></div>{/if}
<p class="fine">{$t("The 90-day transaction window, 60-day outcome window and test periods stay fixed.","Son 90 günün işlem penceresi, gelecek 60 günün değerlendirmesi ve test dönemleri sabittir.")} {changed?$t("Changes are pending.","Önizleme henüz uygulanmadı."):$t("Your selections match the current settings.","Seçimler etkin ayarlarla aynı.")}</p>
<div class="bar">
 <button class="primary" disabled={busy||!valid} on:click={()=>defaults&&canRestore?restore():preview()}>{defaults&&canRestore?$t("Preview restoring the original version","İlk sürüme dönüşü önizle"):$t("Preview changes","Değişiklikleri önizle")}</button>
 <button disabled={busy||defaults} on:click={reset}>{$t("Restore defaults","Varsayılana dön")}</button>
</div>
{#if defaults&&canRestore}<p>{$t("Defaults restore the original bundled analysis. Previous experiments remain available in the activity log.","Varsayılan ayarlar, hazır örneğin orijinal analizine dönülerek uygulanacak. Önceki deneylere işlem geçmişinden ulaşabilirsiniz.")}</p>{/if}

<style>
.preferences{border-top:2px solid var(--ink);margin:24px 0 18px}
.setting{display:grid;grid-template-columns:minmax(0,1fr) minmax(180px,24%);gap:36px;border-bottom:1px solid var(--line);padding:24px 0;align-items:center}
.setting h2{margin:0;font-size:19px}.setting p{font-size:14px;max-width:70ch;margin-bottom:0}
.setting label{font-weight:600;margin:0}.setting small{font-weight:400}
.ranges{display:flex;flex-wrap:wrap;gap:10px 30px;font-size:14px;color:var(--blue);padding:14px;background:var(--wash)}
@media(max-width:660px){.setting{grid-template-columns:1fr;gap:14px}.setting label{max-width:230px}}
</style>
