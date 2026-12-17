<script lang="ts">
 import {t,locale,percent} from './i18n'
 import Help from './Help.svelte'
 import Icon from './Icon.svelte'
 import TimeSeries from './TimeSeries.svelte'
 export let task:any
 export let binary:boolean
 export let exploratory:boolean
 export let top:number
 export let from:string|undefined=undefined
 export let through:string|undefined=undefined
 export let showTrend=false
 export let focus:(binary:boolean,period:string,band:number|null,open:boolean)=>void
 let selected=''
 let band:number|null=null
 const fmt=(n:number|null,d=2)=>n==null?'—':n.toLocaleString($locale,{maximumFractionDigits:d,minimumFractionDigits:d})
 const pct=(n:number|null)=>n==null?'—':$percent(fmt(n*100))
 const label=(s:string)=>new Date(s+'T00:00:00').toLocaleDateString($locale,{month:'long',year:'numeric'})
 const help:Record<string,string>={
 Stok:$t("Assume everyone stays in the same group.","Her müşterinin aynı grupta kalacağını varsayar."),
 Genel:$t("Apply historical overall shares to everyone, regardless of starting group.","Başlangıç grubuna bakmadan geçmişteki genel dağılımı uygular."),
 Markov:$t("Markov learns a next-month probability for each pair of segments from completed historical transitions. It uses the customer’s current group. A row answers where a group is likely to go and totals 100%.","Markov, tamamlanmış geçmiş ay geçişlerinden her başlangıç ve hedef grubu için bir olasılık öğrenir. Müşterinin şu anki grubunu kullanır. Her satır, başlangıç grubundakilerin bir ay sonra nasıl dağılacağını gösterir ve toplamı %100’dür."),
 Takvim:$t("Combine current group with the length of the next month and days since purchase if no new purchase occurs.","Mevcut grubun yanında ayın uzunluğunu ve yeni alışveriş olmazsa geçecek süreyi kullanır."),
 Oran:$t("Give everyone the historical inactivity rate.","Herkese geçmişteki ortak hareketsizlik oranını verir."),
 R:$t("Use days since the last purchase.","Son satın almadan bu yana geçen günü kullanır."),
 'R bant':$t("Group recency into 15-day intervals.","Son alışverişin üzerinden geçen zamanı 15 günlük dilimlere ayırır."),
 'RFM+':$t("Combine recency, purchase frequency, net spend and observed history.","Son alışverişin zamanı, işlem sıklığı, net tutar ve gözlenen geçmiş bilgilerini birlikte kullanır.")
 }
 const models=binary?['Oran','R','R bant','RFM+']:['Stok','Genel','Markov','Takvim']
 const labels=[$t("Highly active","Yüksek aktif"),$t("Active","Aktif"),$t("Cooling","Soğuyan"),$t("Dormant","Hareketsiz")]
 function methodName(id:string){
   const names:Record<string,string>={Oran:'Base rate','R bant':'Recency bands',Stok:'No change',Genel:'Overall',Takvim:'Calendar'}
   return $locale==='en-US'?(names[id]||id):id
 }
 const required=binary?3:4
 const periods=binary?5:6
 $: monthly=task.detail.filter((r:any)=> (!from||r.t>=from)&&(!through||r.t<=through))
 $: months=[...new Set<string>(monthly.map((r:any)=>r.t))].sort()
 $: trend=models.map(name=>({name:methodName(name),values:months.map(at=>
      monthly.find((r:any)=>r.model===name&&r.t===at)?.loss??null)}))
 $: rows=monthly.filter((r:any)=>r.model===task.candidate)
 $: row=rows.find((r:any)=>r.t===selected)??rows[0]
 $: if(selected&&row?.t!==selected)band=null
 $: passed=task.passed&&!exploratory
 $: enough=task.candidate&&task.reference&&task.test[task.candidate]!=null&&models.slice(0,binary?3:2).every(m=>task.test[m]!=null&&task.validation[m]!=null)
 $: marked=band!=null&&row?.bands?row.bands[band]:null
 function avg(name:string,key:string){
  const values=task.detail.filter((r:any)=>r.model===name&&r[key]!=null).map((r:any)=>r[key])
  return values.length?values.reduce((a:number,b:number)=>a+b,0)/values.length:null
 }
 function changePeriod(t:string){selected=t;band=null;focus(binary,t,null,false)}
 function chooseBand(i:number){band=band===i?null:i;focus(binary,row.t,band,false)}
 function compare(estimate:number,observed:number){
  const gap=100*(estimate-observed)
  return Math.abs(gap)<.005?$t("The estimate matched the observed rate.","Tahmin gözlenen oranla örtüştü."):$t("The forecast was ","Model ")+fmt(Math.abs(gap))+$t(" percentage points "," yüzde puan ")+(gap>0?$t("too high","yüksek"):$t("too low","düşük"))+$t("."," tahmin etti.")
 }
</script>

<div class="task">
<div class="chartHead">
 <div><div class="eyebrow">{binary?$t("Inactivity risk","Hareketsizlik riski"):$t("Segment forecast","Segment tahmini")}</div>
 <h2>{binary?$t("No purchase for 60 days","60 gün alışveriş yapmama"):$t("Next month’s distribution","Gelecek ayın dağılımı")}</h2></div>
 <button disabled={!row} on:click={()=>focus(binary,row?.t||'',band,true)}><Icon name="ai"/>{$t("Analyze with AI","AI ile analiz et")}</button>
</div>
<p>{binary?$t("Estimates the chance of making no purchase in the next 60 days for customers with a purchase in the last 90 days and at least 30 days of history.","Son 90 günde alışverişi ve en az 30 gün gözlenen geçmişi olanların sonraki 60 günde alışveriş yapmama olasılığını inceler."):$t("Predicts how current customers will be distributed next month. New arrivals are excluded.","Bugün gördüğümüz müşterilerin bir ay sonra gruplara nasıl dağılacağını tahmin eder. Yeni gelenler karşılaştırmaya alınmaz.")}</p>
<div class="decision" class:passed>
 <div><b>{enough?task.wins+' / '+periods:'—'}</b><span>{$t("Months with lower error","Daha düşük hatalı ay")}</span></div>
 <div><strong>{!enough?$t("Insufficient data for comparison","Karşılaştırma için yeterli veri yok"):passed?$t("Test criteria met","Test ölçütleri karşılandı"):exploratory?$t("Exploratory result","Keşif amaçlı sonuç"):$t("Insufficient evidence for forecasting","Tahmin için yeterli kanıt yok")}</strong>
 <Help title={$t("How we judge the model","Başarı kararı")} meaning={$t("Use validation months to select a method, then examine held-out test months. A few good months alone cannot establish reliability.","Doğrulama ayları yöntem seçmek içindir. Test aylarına seçimden sonra bakılır. Birkaç iyi ay veya küçük bir ortalama farkı tek başına yeterli olmaz.")} formula={$t("Months with lower error ≥ ","Daha iyi ay sayısı ≥ ")+required+' / '+periods+$t(" and lower average error than every baseline in both periods."," ve iki dönemde de ortalama hata tüm referanslardan düşük olmalı.")} example={$t("Changing the settings and reusing the same periods makes results exploratory.","Deney için ayar değiştirildiyse aynı dönem üzerinde yeniden hesaplanan sonuçlar keşif amaçlıdır.")}/>
 {#if enough}
 <p>{$t(`${methodName(task.candidate)} had lower error than ${methodName(task.reference)} in ${task.wins} of ${periods} test months.`,`${methodName(task.candidate)}, ${methodName(task.reference)} yönteminden ${periods} ayın ${task.wins} tanesinde daha az hata yaptı.`)}
 {#if task.wins<required}{$t("At least","En az")} {required} {$t("months were required.","ay gerekiyordu.")}{:else if !task.passed}{$t("It did not beat every baseline in both validation and testing.","Her referansı hem doğrulamada hem testte geçemedi.")}{:else if exploratory}{$t("Validate on a fresh period.","Yeni bir dönemle doğrulama gerekir.")}{:else}{$t("This result applies only to the period studied.","Bu sonuç yalnızca incelenen dönem için geçerli.")}{/if}</p>
 {:else}<p>{$t("Too few months or comparable customers.","Yeterli sayıda ay veya karşılaştırılabilir müşteri bulunmuyor.")}</p>{/if}</div>
</div>
<div class="table">
 <table aria-label={binary?$t("Inactivity methods","Hareketsizlik yöntemleri"):$t("Distribution methods","Dağılım yöntemleri")}>
 <thead><tr><th>{$t("Method","Yöntem")}</th><th>{$t("Validation","Doğrulama")}<Help title={$t("Validation error","Doğrulama hatası")} meaning={$t("Choose the candidate and reference using these months. Each month carries equal weight.","Aday ve karşılaştırma yöntemleri bu aylarda seçilir. Her aya eşit ağırlık verilir.")} formula={$t("Sum of monthly errors ÷ number of validation months","Aylık hatalar toplamı ÷ doğrulama ayı sayısı")}/></th>
 <th>{$t("Final test","Son test")}<Help title={binary?$t("Brier score","Brier skoru"):$t("Sum of squared share errors","Payların kare hataları toplamı")} meaning={binary?$t("Square the gap between each probability and the outcome. No purchase counts as 1 and a purchase as 0. Zero is perfect. The score is not a percentage.","Her kişi için olasılık ile gerçek sonuç arasındaki farkın karesini alırız. Alışveriş yapmama 1, alışveriş 0 kabul edilir. Sıfır kusursuz tahmindir. Skor bir yüzde değildir."):$t("Compare predicted and observed customer shares. Square the four differences and add them. Lower is better.","Her gruba düşen tahmini ve gerçek kişi paylarını karşılaştırırız. Dört grubun karesel farkları toplanır. Küçük değer daha iyidir.")} formula={binary?$t("Brier = sum of (probability − outcome)² ÷ customers","Brier = Σ (olasılık − sonuç)² ÷ kişi sayısı"):$t("Error = sum of [(expected − observed customers) ÷ total customers]²","Hata = Σ [(beklenen kişi − gözlenen kişi) ÷ toplam kişi]²")} example={binary?$t("For an 80% risk and no purchase the error is (0.80 − 1)² = 0.04. The test column averages monthly scores.","Olasılık %80 iken kişi alışveriş yapmazsa hata (0,80 − 1)² = 0,04 olur. Test sütunu aylık skorların ortalamasıdır."):$t("A predicted 30% share and a 20% observed share contribute (0.30 − 0.20)² = 0.01.","Örneğin tahmini pay %30, gerçek pay %20 ise o grubun katkısı (0,30 − 0,20)² = 0,01 olur.")}/></th>
 {#if binary}
 <th>AP<Help title={$t("Average precision (AP)","Ortalama kesinlik (AP)")} meaning={$t("Measures how effectively a list ordered from highest risk finds customers who make no purchase. Higher is better.","Yüksek risklilerden başlayarak listeyi genişlettiğimizde gerçek hareketsiz müşterileri ne kadar iyi yakaladığımızı özetler. Büyük değer daha iyidir.")} formula={$t("AP = sum of (increase in recall × precision at that threshold)","AP = Σ (yakalama oranındaki artış × o eşikteki kesinlik)")} example={$t("Precision is the share of listed customers with no purchase. Recall is the fraction of all non-buyers identified.","Kesinlik listedeki gerçek hareketsizlerin payıdır. Yakalama oranı tüm hareketsizlerin ne kadarını bulduğumuzu gösterir.")}/></th>
 <th>Lift {$percent(top)}<Help title={$t("Risk concentration (lift)","Risk yoğunluğu (Lift)")} meaning={$t("Compare the top ","Riski en yüksek %")+top+$t("% by risk against the entire eligible group."," içindeki hareketsizlik oranını tüm gruptaki oranla karşılaştırır.")} formula={$t("Lift = inactivity rate on list ÷ overall inactivity rate","Lift = listedeki oran ÷ genel oran")} example={$t("A lift of 2 means inactivity is twice as common among selected customers. This does not measure campaign impact.","2 kat, seçilen kişilerde hareketsizlik oranının tüm grubun iki katı olduğu anlamına gelir. Kampanya etkisini ölçmez.")}/></th>
 {:else}
 <th>MAE<Help title={$t("Mean absolute error","Ortalama mutlak hata")} meaning={$t("Average size of the gap in customers per segment. Smaller is better.","Bir grupta beklenen ve görülen kişi sayısı arasında ortalama kaç kişilik fark olduğunu gösterir. Düşük değer daha iyidir.")} formula={$t("MAE = sum of absolute count differences ÷ 4","MAE = Σ |beklenen kişi − gözlenen kişi| ÷ 4")}/></th>
 <th>TV<Help title={$t("Total variation distance","Toplam değişim uzaklığı")} meaning={$t("Smallest share of customers that would need to move between groups for the forecast to match the observed distribution.","Tahminin gerçek dağılımla eşleşmesi için gruplar arasında aktarılması gereken en küçük paydır.")} formula={$t("TV = sum of absolute share differences ÷ 2","TV = Σ |tahmini pay − gerçek pay| ÷ 2")} example={$t("A value of 0.05 means 5% of the total would need to change groups.","0,05 değeri toplam kitlenin %5’i kadar payın farklı gruplara dağıldığını gösterir.")}/></th>
 {/if}
 </tr></thead>
 <tbody>{#each models as method}
 <tr class:highlight={method===task.candidate}><td>{methodName(method)}<Help title={methodName(method)} meaning={help[method]} formula={binary?(method==='Oran'?$t("Training customer-months with no purchase ÷ all eligible customer-months","Eğitimde alışveriş yapmayanlar ÷ tüm uygun müşteri-ayları"):$t("The model combines its inputs into a score. Probability = 1 ÷ (1 + exp(−score)). A score of zero means a 50% chance of no purchase.","Model, her özelliği öğrendiği ağırlıkla çarpıp sabit terimle toplar. Olasılık = 1 ÷ (1 + exp(−puan)). Puan sıfırsa alışveriş yapmama olasılığı %50 olur.")):(method==='Markov'?$t("P(start → target) = historical start-to-target count ÷ all historical transitions from that starting group. Expected target count = sum over starting groups of current size × P(start → target).","P(başlangıç → hedef) = geçmişte bu iki grup arasındaki geçiş sayısı ÷ aynı başlangıç grubundan bütün geçişlerin sayısı. Hedefte beklenen kişi = her başlangıç grubunun mevcut kişi sayısı × hedefe geçme olasılığı. Bu katkıları toplarız."):
  method==='Stok'?$t("Expected customers = current customers","Beklenen kişi = bugünkü kişi sayısı"):$t("Expected customers = sum of individual probabilities of joining this group","Beklenen kişi = müşterilerin ilgili gruba geçme olasılıkları toplamı"))}
  example={method==='Markov'?$t('Example. If 20 of 100 historical Active customers ended up Cooling, the estimated probability is 20%. With 250 Active customers now, they contribute 50 expected Cooling customers. Add contributions from the other starting groups for the full forecast. Small historical samples can leave a probability unavailable.','Örnek. Geçmişte Aktif olan 100 kişiden 20’si Soğuyan grubuna geçtiyse olasılık %20. Bugün 250 Aktif müşteri varsa bu gruptan 50 kişinin Soğuyan’a geçmesi beklenir. Toplam tahmin için öteki başlangıç gruplarının katkılarını da ekleriz. Geçmiş örnek yetersizse olasılık hesaplanmaz.'):
    method==='Takvim'?$t('Two customers in the same segment can have different forecast probabilities. The calendar method estimates how long since each customer last purchased at the next cutoff if they do not buy again.','Aynı gruptaki iki kişi için tahmin farklı olabilir. Takvim yöntemi yeni alışveriş olmazsa bir sonraki kesitte son alışverişten bu yana kaç gün geçeceğini de hesaba katar.'):''}/></td>
 <td>{fmt(task.validation[method],6)}</td><td>{fmt(task.test[method],6)}</td>
 <td>{fmt(avg(method,binary?'ap':'mae'),3)}</td><td>{fmt(avg(method,binary?'lift':'tv'),3)}</td></tr>{/each}</tbody>
 </table>
</div>
<p class="fine">{$t("The blue row identifies the candidate. The first two numbers show the average monthly","Mavi satır seçilen adayı gösterir. İlk iki sayı")} {binary?$t("Brier score","Brier skoru"):$t("sum of squared share errors","grup paylarının kare hataları toplamı")}{$t(". Lower is better."," için aylık ortalamadır. Daha küçük değer daha iyi.")}</p>
{#if showTrend}
 <p class="fine">{$t('The method scores above describe the original validation and test split. The chart filters the test months shown.','Yukarıdaki yöntem puanları orijinal doğrulama ve test bölümlerine aittir. Grafik yalnız seçili test aylarını gösterir.')}</p>
 <TimeSeries title={binary?$t('Brier score by test month','Test aylarına göre Brier skoru'):$t('Distribution error by test month','Test aylarına göre dağılım hatası')}
  dates={months} series={trend} decimals={4}/>
{/if}
{#if row}
<details class="month-detail" open={binary} on:toggle={e=>{if(e.currentTarget.open)focus(binary,row.t,band,false)}}>
 <summary>{binary?$t("Monthly error and calibration","Aylık hata ve kalibrasyon"):$t("Monthly forecasts and outcomes","Aylık tahmin ve gerçekleşme")}</summary>
 <div class="month-controls">
  <label>{$t("Test month","Test ayı")}<select value={row.t} aria-label={binary?$t("Inactivity test month","Hareketsizlik test ayı"):$t("Distribution test month","Dağılım test ayı")} on:change={e=>changePeriod(e.currentTarget.value)}>
   {#each rows as r}<option value={r.t}>{label(r.t)}</option>{/each}
  </select></label>
  <div><b>{methodName(task.candidate)} · {row.n} {$t("customers","kişi")}</b><div class="fine">{binary?'Brier':$t("Error","Hata")} {fmt(row.loss,6)} <Help title={binary?$t("Monthly Brier score","Aylık Brier"):$t("Monthly error","Aylık hata")} meaning={binary?$t("Square each person’s forecast error first. Comparing just the overall average forecast and observed rate misses individual errors.","Tüm kişilerin ayrı ayrı tahmin hatasını kullanır. Ortalama tahminle gerçekleşme arasındaki farktan hesaplanamaz."):$t("Measures the gap between predicted and observed shares across all four groups.","Dört gruptaki tahminlerin gerçek paylardan uzaklığını ölçer.")} formula={binary?$t("Sum of (probability − outcome)² ÷ ","Σ (olasılık − sonuç)² ÷ ")+row.n:$t("Sum of (predicted share − observed share)²","Σ (tahmini pay − gözlenen pay)²")}/></div></div>
  <button on:click={()=>focus(binary,row.t,band,true)}><Icon name="ai"/>{band===null?$t("Interpret month","Bu ayı yorumla"):$t("Interpret band","Aralığı yorumla")}</button>
 </div>

 {#if binary}
 <div class="metrics">
  <div>{$t("Predicted","Tahmin")} <Help title={$t("Average probability","Ortalama olasılık")} meaning={$t("Average the individual risk scores for everyone evaluated that month.","Modelin kişi başına verdiği risk puanlarının ortalaması.")} formula={$t("Prediction = sum of individual probabilities ÷ ","Tahmin = tüm olasılıkların toplamı ÷ ")+row.n}/><b>{pct(row.avg)}</b></div>
  <div>{$t("Observed","Gerçekleşen")} <Help title={$t("Observed rate","Gözlenen oran")} meaning={$t("Share of people who made no purchase in the next 60 days.","Takip eden 60 günde hiç alışveriş yapmayanların payı.")} formula={Math.round(row.rate*row.n)+' ÷ '+row.n+' × 100 ≈ '+pct(row.rate)}/><b>{pct(row.rate)}</b></div>
  <div>ROC-AUC <Help title={$t("Ranking ability (ROC-AUC)","Sıralama gücü (ROC-AUC)")} meaning={$t("Compare a randomly chosen non-buyer with a buyer. Ranking is correct if the non-buyer received a higher risk score.","Rastgele bir hareketsiz müşteriyle alışveriş yapan birini karşılaştırır. Model hareketsiz olana daha yüksek risk vermişse doğru sıralamıştır.")} formula={$t("(Correctly ranked pairs + 0.5 × tied pairs) ÷ pairs with different outcomes","(Doğru sıralanan çift + 0,5 × eşit çift) ÷ farklı sonuçlu çift sayısı")} example={$t("0.50 is random ranking and 1 is perfect. A strong ranking does not guarantee calibrated probabilities.","0,50 rastgele sıralama düzeyidir. 1 kusursuz sıralamadır. Bu ölçü tek başına olasılıkların doğru ayarlandığını göstermez.")}/><b>{fmt(row.auc)}</b></div>
 </div>
 <p>{$t("Of ","")}{row.n} {$t("people evaluated,","kişiden")} {Math.round(row.n*row.rate)} {$t("made no purchase over 60 days.","kişi 60 gün boyunca alışveriş yapmadı.")} {compare(row.avg,row.rate)} {#if row.auc!=null}{$t("Out of 100 pairs with different outcomes, roughly","Model her 100 farklı sonuçlu çiftin yaklaşık")} {Math.round(row.auc*100)} {$t("were ranked correctly. Ties count half.","tanesini doğru sıraladı. Eşit puanlar yarım sayıldı.")}{/if}</p>
 <div class="cal-head"><b>{$t("Probability bands","Olasılık aralıkları")} <Help title={$t("Calibration","Kalibrasyon")} meaning={$t("Compare the mean forecast with the actual inactivity rate in each band. Include the lower bound. Only the last band includes its upper bound of 100%.","Aynı aralıktaki kişilerin ortalama tahminini gerçek hareketsizlik oranıyla karşılaştırırız. Aralık alt sınırı içerir, üst sınırı bir sonraki gruba aittir. Son aralık %100’ü de içerir.")} formula={$t("Gap in percentage points = 100 × (mean probability − observed rate)","Fark (yüzde puan) = 100 × (ortalama olasılık − gözlenen oran)")} example={$t("Rates are less stable in groups below 30. This warning is not a test of statistical significance.","30 kişiden küçük gruplarda oran daha oynaktır. Bu eşik yalnız bir uyarıdır, istatistiksel anlamlılık testi değildir.")}/></b>
 <span><i></i>{$t("Predicted","Tahmin")} <i class="actual"></i>{$t("Observed","Gerçekleşen")}</span></div>
 <div class="table"><table class="bands" aria-label={$t("Risk bands","Risk aralıkları")}><thead><tr><th>{$t("Risk band","Risk aralığı")}</th><th>{$t("Customers","Kişi")}</th><th>{$t("Predicted","Tahmin")}</th><th>{$t("Observed","Gerçekleşen")}</th><th>{$t("Comparison","Karşılaştırma")}</th></tr></thead>
 <tbody>{#each row.bands as b,i}
 <tr class:highlight={band===i}>
  <td><button disabled={!b[0]} aria-pressed={i===band} on:click={()=>chooseBand(i)}>{$percent(i*20+'–'+(i+1)*20)}</button></td>
  <td>{b[0]}{#if b[0]&&b[0]<30}<small>{$t("Small group","Az kişi")}</small>{/if}</td>
  <td>{pct(b[1])}</td><td>{pct(b[2])}</td>
  <td>{#if b[0]}<div class="pair" aria-hidden="true"><div style:width={100*b[1]+'%'}></div><div class="actual" style:width={100*b[2]+'%'}></div></div>{:else}<span class="fine">{$t("Empty","Kimse yok")}</span>{/if}</td>
 </tr>{/each}</tbody></table></div>
 {#if marked&&marked[0]}
 <div class="band-note"><b>{$t("Of ","")}{marked[0]} {$t("people evaluated,","kişiden")} {Math.round(marked[2]*marked[0])} {$t("made no purchase.","kişi alışveriş yapmadı.")}</b> {compare(marked[1],marked[2])}
 {#if marked[0]<30}{$t("Changing one outcome moves the rate by","Bir kişinin sonucu değişirse oran")} {fmt(100/marked[0])} {$t("percentage points. Avoid generalizing from this group.","yüzde puan oynar. Bu gruptan genelleme yapmayın.")}{/if}
 <Help title={$t("Selected band","Seçili aralık")} meaning={$t("Only customers in this risk band count in the denominator.","Yalnız bu risk aralığındaki kişiler paydaya girer.")} formula={Math.round(marked[2]*marked[0])+' ÷ '+marked[0]+' × 100 = '+pct(marked[2])}/></div>
 {:else}<p class="fine">{$t("Select a blue band for details. Below 30 customers, a single outcome can noticeably shift the rate.","Ayrıntı için mavi bir aralığı seçin. 30 kişinin altında tek bir sonuç bile oranı belirgin biçimde etkileyebilir.")}</p>{/if}
 {:else if row.counts}
 <p>{$t("Target month","Hedef ay")} {label(row.end)}{$t(". Summing probabilities produces fractional expected counts.",". Kesirli sayılar, olasılıklar toplandığı için oluşur.")}</p>
 <div class="table"><table><thead><tr><th>{$t("Group","Grup")}</th><th>{$t("Expected","Beklenen")}</th><th>{$t("Observed","Gözlenen")}</th><th>{$t("Forecast gap","Tahmin farkı")}</th></tr></thead>
 <tbody>{#each labels as l,i}<tr><td>{l}</td><td>{fmt(row.counts[i])}</td><td>{row.actual[i]}</td><td>{fmt(row.counts[i]-row.actual[i])}</td></tr>{/each}</tbody></table></div>
 {:else}<p>{$t("Insufficient data for this month.","Bu ay tahmin için yeterli veri yok.")}</p>{/if}
</details>
{/if}
</div>
<style>
.task{margin-top:32px;border-top:2px solid var(--ink);padding-bottom:6px}
.chartHead{margin:20px 0 10px}.chartHead button,.month-controls button{color:var(--blue);font-size:13px}
h2{font-size:23px}.decision,.month-controls,.cal-head{display:flex;align-items:center;gap:18px;justify-content:space-between}
.decision{justify-content:flex-start;background:#fff7e8;padding:17px 20px;margin:20px 0;border-left:3px solid #995300}.decision.passed{background:#eaf8f3;border-color:#08705b}
.decision b{display:block;font-size:24px;letter-spacing:-1px}.decision div:first-child{min-width:145px;border-right:1px solid #cfcfcf}.decision span{font-size:12px}.decision p{margin:3px 0 0;font-size:14px}
.month-detail{border:1px solid var(--line);border-radius:6px;padding:0 20px 4px}
summary{margin:0;padding:16px 0;font-size:16px}summary:hover{color:var(--blue)}
.month-controls{flex-wrap:wrap;border-top:1px solid var(--line);padding:14px 0;gap:12px}label{margin:0;align-items:center;flex-direction:row;flex-wrap:wrap}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);padding:16px 0;background:var(--wash)}
.metrics>div{padding:0 20px}.metrics>div+div{border-left:1px solid #c4d2eb}.metrics b{display:block;font-size:24px;font-weight:600;letter-spacing:-.8px}
.cal-head{margin:20px 0 10px;flex-wrap:wrap;gap:7px}.cal-head span{font-size:13px}
.cal-head i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 5px 0 10px}
.pair{display:grid;width:100%;min-width:100px;gap:4px}
.cal-head i,.pair div{background:var(--blue)}.pair div{height:6px;border-radius:1px}.pair .actual,.cal-head .actual{background:#087968}
.bands td:last-child{text-align:left;width:25%}.bands th:last-child{text-align:left}.bands small{display:block;font-size:11px;color:#885304}
.band-note{padding:14px;background:var(--wash);margin:10px 0}
@media(max-width:680px){.decision{display:block;padding:13px}.decision div:first-child{border:0;display:flex;align-items:center;gap:12px}.metrics>div{padding:3px 7px;font-size:12px}.metrics b{font-size:18px}.metrics{grid-template-columns:repeat(2,1fr);gap:10px 0}.metrics>div:last-child{border:none}.month-detail{padding:0 10px}.task h2{font-size:20px}.bands td,.bands th{padding:7px 6px;font-size:13px}}
</style>
