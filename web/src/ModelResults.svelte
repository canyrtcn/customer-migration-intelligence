<script lang="ts">
 import Help from './Help.svelte'
 import Icon from './Icon.svelte'
 export let task:any
 export let binary:boolean
 export let exploratory:boolean
 export let top:number
 export let focus:(binary:boolean,period:string,band:number|null,open:boolean)=>void
 let selected=''
 let band:number|null=null
 const fmt=(n:number|null,d=2)=>n==null?'—':n.toLocaleString('tr-TR',{maximumFractionDigits:d,minimumFractionDigits:d})
 const pct=(n:number|null)=>n==null?'—':'%'+fmt(n*100)
 const label=(s:string)=>new Date(s+'T00:00:00').toLocaleDateString('tr-TR',{month:'long',year:'numeric'})
 const help:Record<string,string>={
 Stok:'Her müşterinin aynı grupta kalacağını varsayar.',
 Genel:'Başlangıç grubuna bakmadan geçmişteki genel dağılımı uygular.',
 Markov:'Mevcut gruptan bir ay sonra hangi gruba geçildiğinin geçmiş oranlarını kullanır.',
 Takvim:'Mevcut grubun yanında ayın uzunluğunu ve yeni alışveriş olmazsa geçecek süreyi kullanır.',
 Oran:'Herkese geçmişteki ortak hareketsizlik oranını verir.',
 R:'Son satın almadan bu yana geçen günü kullanır.',
 'R bant':'Son alışverişin üzerinden geçen zamanı 15 günlük dilimlere ayırır.',
 'RFM+':'Son alışverişin zamanı, işlem sıklığı, net tutar ve gözlenen geçmiş bilgilerini birlikte kullanır.'
 }
 const models=binary?['Oran','R','R bant','RFM+']:['Stok','Genel','Markov','Takvim']
 const labels=['Yüksek aktif','Aktif','Soğuyan','Hareketsiz']
 const required=binary?3:4
 const periods=binary?5:6
 $: rows=task.detail.filter((r:any)=>r.model===task.candidate)
 $: row=rows.find((r:any)=>r.t===selected)??rows[0]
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
  return Math.abs(gap)<.005?'Tahmin gözlenen oranla örtüştü.':'Model '+fmt(Math.abs(gap))+' yüzde puan '+(gap>0?'yüksek':'düşük')+' tahmin etti.'
 }
</script>

<div class="task">
<div class="chartHead">
 <div><div class="eyebrow">{binary?'Hareketsizlik riski':'Segment tahmini'}</div>
 <h2>{binary?'60 gün alışveriş yapmama':'Gelecek ayın dağılımı'}</h2></div>
 <button on:click={()=>focus(binary,row?.t||'',band,true)}><Icon name="ai"/>AI ile analiz et</button>
</div>
<p>{binary?'Son 90 günde alışverişi ve en az 30 gün gözlenen geçmişi olanların sonraki 60 günde alışveriş yapmama olasılığını inceler.':'Bugün gördüğümüz müşterilerin bir ay sonra gruplara nasıl dağılacağını tahmin eder. Yeni gelenler karşılaştırmaya alınmaz.'}</p>
<div class="decision" class:passed>
 <div><b>{enough?task.wins+' / '+periods:'—'}</b><span>Daha düşük hatalı ay</span></div>
 <div><strong>{!enough?'Karşılaştırma için yeterli veri yok':passed?'Test ölçütleri karşılandı':exploratory?'Keşif amaçlı sonuç':'Tahmin için yeterli kanıt yok'}</strong>
 <Help title="Başarı kararı" meaning="Doğrulama ayları yöntem seçmek içindir. Test aylarına seçimden sonra bakılır. Birkaç iyi ay veya küçük bir ortalama farkı tek başına yeterli olmaz." formula={'Daha iyi ay sayısı ≥ '+required+' / '+periods+' ve iki dönemde de ortalama hata tüm referanslardan düşük olmalı.'} example="Deney için ayar değiştirildiyse aynı dönem üzerinde yeniden hesaplanan sonuçlar keşif amaçlıdır."/>
 {#if enough}
 <p>{task.candidate}, {task.reference} yönteminden {periods} ayın {task.wins} tanesinde daha az hata yaptı.
 {#if task.wins<required}En az {required} ay gerekiyordu.{:else if !task.passed}Her referansı hem doğrulamada hem testte geçemedi.{:else if exploratory}Yeni bir dönemle doğrulama gerekir.{:else}Bu sonuç yalnızca incelenen dönem için geçerli.{/if}</p>
 {:else}<p>Yeterli sayıda ay veya karşılaştırılabilir müşteri bulunmuyor.</p>{/if}</div>
</div>
<div class="table">
 <table aria-label={binary?'Hareketsizlik yöntemleri':'Dağılım yöntemleri'}>
 <thead><tr><th>Yöntem</th><th>Doğrulama<Help title="Doğrulama hatası" meaning="Aday ve karşılaştırma yöntemleri bu aylarda seçilir. Her aya eşit ağırlık verilir." formula="Aylık hatalar toplamı ÷ doğrulama ayı sayısı"/></th>
 <th>Son test<Help title={binary?'Brier skoru':'Payların kare hataları toplamı'} meaning={binary?'Her kişi için olasılık ile gerçek sonuç arasındaki farkın karesini alırız. Alışveriş yapmama 1, alışveriş 0 kabul edilir. Sıfır kusursuz tahmindir. Skor bir yüzde değildir.':'Her gruba düşen tahmini ve gerçek kişi paylarını karşılaştırırız. Dört grubun karesel farkları toplanır. Küçük değer daha iyidir.'} formula={binary?'Brier = Σ (olasılık − sonuç)² ÷ kişi sayısı':'Hata = Σ [(beklenen kişi − gözlenen kişi) ÷ toplam kişi]²'} example={binary?'Olasılık %80 iken kişi alışveriş yapmazsa hata (0,80 − 1)² = 0,04 olur. Test sütunu aylık skorların ortalamasıdır.':'Örneğin tahmini pay %30, gerçek pay %20 ise o grubun katkısı (0,30 − 0,20)² = 0,01 olur.'}/></th>
 {#if binary}
 <th>AP<Help title="Ortalama kesinlik (AP)" meaning="Yüksek risklilerden başlayarak listeyi genişlettiğimizde gerçek hareketsiz müşterileri ne kadar iyi yakaladığımızı özetler. Büyük değer daha iyidir." formula="AP = Σ (yakalama oranındaki artış × o eşikteki kesinlik)" example="Kesinlik listedeki gerçek hareketsizlerin payıdır. Yakalama oranı tüm hareketsizlerin ne kadarını bulduğumuzu gösterir."/></th>
 <th>Lift %{top}<Help title="Risk yoğunluğu (Lift)" meaning={'Riski en yüksek %'+top+' içindeki hareketsizlik oranını tüm gruptaki oranla karşılaştırır.'} formula="Lift = listedeki oran ÷ genel oran" example="2 kat, seçilen kişilerde hareketsizlik oranının tüm grubun iki katı olduğu anlamına gelir. Kampanya etkisini ölçmez."/></th>
 {:else}
 <th>MAE<Help title="Ortalama mutlak hata" meaning="Bir grupta beklenen ve görülen kişi sayısı arasında ortalama kaç kişilik fark olduğunu gösterir. Düşük değer daha iyidir." formula="MAE = Σ |beklenen kişi − gözlenen kişi| ÷ 4"/></th>
 <th>TV<Help title="Toplam değişim uzaklığı" meaning="Tahminin gerçek dağılımla eşleşmesi için gruplar arasında aktarılması gereken en küçük paydır." formula="TV = Σ |tahmini pay − gerçek pay| ÷ 2" example="0,05 değeri toplam kitlenin %5’i kadar payın farklı gruplara dağıldığını gösterir."/></th>
 {/if}
 </tr></thead>
 <tbody>{#each models as method}
 <tr class:highlight={method===task.candidate}><td>{method}<Help title={method} meaning={help[method]} formula={binary?(method==='Oran'?'Eğitimde alışveriş yapmayanlar ÷ tüm uygun müşteri-ayları':'Lojistik olasılık = 1 ÷ (1 + exp(−ağırlıklı özellik toplamı))'):(method==='Stok'?'Beklenen kişi = bugünkü kişi sayısı':'Beklenen kişi = müşterilerin ilgili gruba geçme olasılıkları toplamı')}/></td>
 <td>{fmt(task.validation[method],6)}</td><td>{fmt(task.test[method],6)}</td>
 <td>{fmt(avg(method,binary?'ap':'mae'),3)}</td><td>{fmt(avg(method,binary?'lift':'tv'),3)}</td></tr>{/each}</tbody>
 </table>
</div>
<p class="fine">Mavi satır seçilen adayı gösterir. İlk iki sayı {binary?'Brier skoru':'grup paylarının kare hataları toplamı'} için aylık ortalamadır. Daha küçük değer daha iyi.</p>
{#if row}
<details class="month-detail" open={binary} on:toggle={e=>{if(e.currentTarget.open)focus(binary,row.t,band,false)}}>
 <summary>{binary?'Aylık hata ve kalibrasyon':'Aylık tahmin ve gerçekleşme'}</summary>
 <div class="month-controls">
  <label>Test ayı<select value={row.t} aria-label={binary?'Hareketsizlik test ayı':'Dağılım test ayı'} on:change={e=>changePeriod(e.currentTarget.value)}>
   {#each rows as r}<option value={r.t}>{label(r.t)}</option>{/each}
  </select></label>
  <div><b>{task.candidate} · {row.n} kişi</b><div class="fine">{binary?'Brier':'Hata'} {fmt(row.loss,6)} <Help title={binary?'Aylık Brier':'Aylık hata'} meaning={binary?'Tüm kişilerin ayrı ayrı tahmin hatasını kullanır. Ortalama tahminle gerçekleşme arasındaki farktan hesaplanamaz.':'Dört gruptaki tahminlerin gerçek paylardan uzaklığını ölçer.'} formula={binary?'Σ (olasılık − sonuç)² ÷ '+row.n:'Σ (tahmini pay − gözlenen pay)²'}/></div></div>
  <button on:click={()=>focus(binary,row.t,band,true)}><Icon name="ai"/>{band===null?'Bu ayı yorumla':'Aralığı yorumla'}</button>
 </div>

 {#if binary}
 <div class="metrics">
  <div>Tahmin <Help title="Ortalama olasılık" meaning="Modelin kişi başına verdiği risk puanlarının ortalaması." formula={'Tahmin = tüm olasılıkların toplamı ÷ '+row.n}/><b>{pct(row.avg)}</b></div>
  <div>Gerçekleşen <Help title="Gözlenen oran" meaning="Takip eden 60 günde hiç alışveriş yapmayanların payı." formula={Math.round(row.rate*row.n)+' ÷ '+row.n+' × 100 ≈ '+pct(row.rate)}/><b>{pct(row.rate)}</b></div>
  <div>ROC-AUC <Help title="Sıralama gücü (ROC-AUC)" meaning="Rastgele bir hareketsiz müşteriyle alışveriş yapan birini karşılaştırır. Model hareketsiz olana daha yüksek risk vermişse doğru sıralamıştır." formula="(Doğru sıralanan çift + 0,5 × eşit çift) ÷ farklı sonuçlu çift sayısı" example="0,50 rastgele sıralama düzeyidir. 1 kusursuz sıralamadır. Bu ölçü tek başına olasılıkların doğru ayarlandığını göstermez."/><b>{fmt(row.auc)}</b></div>
 </div>
 <p>{row.n} kişiden {Math.round(row.n*row.rate)} kişi 60 gün boyunca alışveriş yapmadı. {compare(row.avg,row.rate)} {#if row.auc!=null}Model her 100 farklı sonuçlu çiftin yaklaşık {Math.round(row.auc*100)} tanesini doğru sıraladı. Eşit puanlar yarım sayıldı.{/if}</p>
 <div class="cal-head"><b>Olasılık aralıkları <Help title="Kalibrasyon" meaning="Aynı aralıktaki kişilerin ortalama tahminini gerçek hareketsizlik oranıyla karşılaştırırız. Aralık alt sınırı içerir, üst sınırı bir sonraki gruba aittir. Son aralık %100’ü de içerir." formula="Fark (yüzde puan) = 100 × (ortalama olasılık − gözlenen oran)" example="30 kişiden küçük gruplarda oran daha oynaktır. Bu eşik yalnız bir uyarıdır, istatistiksel anlamlılık testi değildir."/></b>
 <span><i></i>Tahmin <i class="actual"></i>Gerçekleşen</span></div>
 <div class="table"><table class="bands" aria-label="Risk aralıkları"><thead><tr><th>Risk aralığı</th><th>Kişi</th><th>Tahmin</th><th>Gerçekleşen</th><th>Karşılaştırma</th></tr></thead>
 <tbody>{#each row.bands as b,i}
 <tr class:highlight={band===i}>
  <td><button disabled={!b[0]} aria-pressed={i===band} on:click={()=>chooseBand(i)}>%{i*20}–{(i+1)*20}</button></td>
  <td>{b[0]}{#if b[0]&&b[0]<30}<small>Az kişi</small>{/if}</td>
  <td>{pct(b[1])}</td><td>{pct(b[2])}</td>
  <td>{#if b[0]}<div class="pair" aria-hidden="true"><div style:width={100*b[1]+'%'}></div><div class="actual" style:width={100*b[2]+'%'}></div></div>{:else}<span class="fine">Kimse yok</span>{/if}</td>
 </tr>{/each}</tbody></table></div>
 {#if marked&&marked[0]}
 <div class="band-note"><b>{marked[0]} kişiden {Math.round(marked[2]*marked[0])} kişi alışveriş yapmadı.</b> {compare(marked[1],marked[2])}
 {#if marked[0]<30}Bir kişinin sonucu değişirse oran {fmt(100/marked[0])} yüzde puan oynar. Bu gruptan genelleme yapmayın.{/if}
 <Help title="Seçili aralık" meaning="Yalnız bu risk aralığındaki kişiler paydaya girer." formula={Math.round(marked[2]*marked[0])+' ÷ '+marked[0]+' × 100 = '+pct(marked[2])}/></div>
 {:else}<p class="fine">Ayrıntı için mavi bir aralığı seçin. 30 kişinin altında tek bir sonuç bile oranı belirgin biçimde etkileyebilir.</p>{/if}
 {:else if row.counts}
 <p>Hedef ay {label(row.end)}. Kesirli sayılar, olasılıklar toplandığı için oluşur.</p>
 <div class="table"><table><thead><tr><th>Grup</th><th>Beklenen</th><th>Gözlenen</th><th>Tahmin farkı</th></tr></thead>
 <tbody>{#each labels as l,i}<tr><td>{l}</td><td>{fmt(row.counts[i])}</td><td>{row.actual[i]}</td><td>{fmt(row.counts[i]-row.actual[i])}</td></tr>{/each}</tbody></table></div>
 {:else}<p>Bu ay tahmin için yeterli veri yok.</p>{/if}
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
