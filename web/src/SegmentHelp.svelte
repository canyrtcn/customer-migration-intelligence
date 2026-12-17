<script lang="ts">
 import Help from './Help.svelte'
 import {t,locale} from './i18n'
 export let index:number
 export let name:string
 export let policy:any
 export let currency:string
 const amount=(n:number)=>n.toLocaleString($locale,{maximumFractionDigits:2})
 $: days=policy.active
 $: threshold=policy.f
 $: spend=amount((policy.m??0)/100)+' '+currency
 $: meaning=[
   $t('Customers who bought recently, bought often enough and met the net spending threshold. All three conditions must hold.','Yakın zamanda alışveriş yapan, yeterli sayıda alışveriş belgesi bulunan ve net harcama eşiğini karşılayan müşteriler. Üç koşul birlikte sağlanmalı.'),
   $t('Customers who bought recently and missed either the invoice threshold or the net spending threshold. A single expensive purchase can still belong here.','Yakın zamanda alışveriş yapan ama belge sayısı veya net harcama koşulunu karşılamayan müşteriler. Tek bir yüksek tutarlı alışveriş de bu gruba girebilir.'),
   $t('Customers whose shopping gap is longer than the active window but still within ninety days. Review this group for early signs of weakening repeat activity.','Aktiflik süresini aşmış ama son doksan gün içinde alışveriş yapmış müşteriler. Tekrar alışverişte zayıflama olup olmadığını erken incelemek için bu gruba bakabilirsiniz.'),
   $t('Previous buyers with a long gap since their last purchase. Some will buy again. Use a separate closure signal if you need to measure confirmed churn.','Geçmişte alışveriş yapmış ama son alışverişinin üzerinden uzun süre geçmiş müşteriler. Bir kısmı geri dönebilir. Kesin kaybı ölçmek için ayrı bir ilişki kapanışı bilgisi gerekir.')
 ]
 $: formula=[
   threshold?$t(`Days since purchase ≤ ${days}, invoices in the last 90 days ≥ ${threshold}, and net spend ≥ ${spend}.`,`Son alışverişten bu yana geçen gün ≤ ${days}, son 90 gündeki satış belgesi sayısı ≥ ${threshold} ve net harcama ≥ ${spend}.`):
    $t('The payment and invoice thresholds are unavailable for this dataset.','Veri için harcama ve belge eşikleri hesaplanamadı.'),
   $t(`Days since purchase ≤ ${days}. At least one highly active threshold is missed.`,`Son alışverişten bu yana geçen gün ≤ ${days}. Yüksek aktif grubunun belge veya harcama koşulu sağlanmaz.`),
   $t(`Days since purchase range from ${days+1} to 90 inclusive.`,`Son alışverişten bu yana ${days+1}–90 gün geçmiş olmalı. 90. gün bu gruba dahildir.`),
   $t('Days since purchase > 90. Refunds do not reset the last purchase date.','Son alışverişten bu yana geçen gün > 90. İade, son alışveriş tarihini başa almaz.')
 ]
 $: example=[
   threshold?$t(`Example. A purchase ${days} days ago, ${threshold} distinct invoices and ${spend} after refunds meets the thresholds. Invoice lines sharing an invoice count once.`,`Örnek. Son alışverişi ${days} gün önce olan, son 90 günde ${threshold} farklı satış belgesi ve iadelerden sonra ${spend} harcaması olan müşteri bu gruba girer. Faturanın kalemleri ayrı alışveriş sayılmaz.`):'',
   threshold?$t(`Example. A purchase yesterday with fewer than ${threshold} distinct invoices remains Active, even when net spend is high.`,`Örnek. Dün alışveriş yapan birinin belge sayısı ${threshold} eşiğinin altındaysa harcaması yüksek olsa bile Aktif grubunda kalır.`):'',
   $t(`Example. Someone who last bought ${days+1} days ago enters Cooling. A qualifying purchase can move them back to an active group.`,`Örnek. Son alışverişi ${days+1} gün önce olan bir müşteri Soğuyan gruba geçer. Yeni bir uygun alışveriş onu yeniden aktif gruplardan birine taşıyabilir.`),
   $t('Example. After ninety-one days without a new purchase the customer is Dormant. A later qualifying purchase can reactivate them.','Örnek. Yeni alışveriş olmadan 91 gün geçtiğinde müşteri Hareketsiz sayılır. Daha sonraki bir satış onu yeniden aktif yapabilir.')
 ]
</script>

<Help title={name} meaning={meaning[index]} formula={formula[index]} example={example[index]}/>
