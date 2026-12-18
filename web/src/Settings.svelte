<script lang="ts">
 import {t,lang,percent} from './i18n'
 import Help from './Help.svelte'
 import Integrations from './Integrations.svelte'

 export let state:any
 export let policy:any
 export let active:number
 export let percentile:number
 export let top:number
 export let preview:()=>void
 export let restore:()=>void
 export let canRestore:boolean
 export let busy:boolean
 export let api:(path:string,body:any)=>Promise<any>
 export let saved:(result:any)=>void
 export let openSource:(kind:'sqlite'|'rest')=>void
 export let download:()=>void
 export let counts:()=>Promise<number[]>
 export let openAI:()=>void
 export let openUpdates:()=>void
 export let changeLanguage:(next:string)=>Promise<void>

 $: valid=Number.isInteger(active)&&active>=32&&active<=59&&Number.isInteger(percentile)&&percentile>=60&&percentile<=90&&[5,10,15,20].includes(top)
 $: changed=active!==policy.active||percentile!==(policy.percentile??75)||top!==(policy.top_percent??10)
 $: defaults=active===45&&percentile===75&&top===10
 $: ai=state.ai
 $: about=state.about??{
   version:state.updates?.running??'1.7.0',
   license:'Apache-2.0',
   author:'canyrtcn',
   author_url:'https://github.com/canyrtcn',
   repo_url:'https://github.com/canyrtcn/customer-migration-intelligence',
   license_url:'https://github.com/canyrtcn/customer-migration-intelligence/blob/main/LICENSE',
 }
 $: aiProvider=ai.provider==='codex'?'ChatGPT · Codex':ai.provider==='go'?'OpenCode Go':ai.provider==='openai'?'OpenAI API':ai.provider==='local'?$t('Local model','Yerel model'):$t('Built-in explanations','Yerel açıklama')
 $: aiModel=ai.provider==='codex'?(ai.codex?.model||$t('Automatic','Otomatik')):ai.provider==='local'?(state.local_model||'—'):ai.api_model||'—'
 $: storageLabel=ai.storage==='dpapi'?$t('Windows DPAPI (protected)','Windows DPAPI (korumalı)'):ai.storage==='keyring'?$t('System keychain','Sistem anahtar kasası'):$t('Session memory only','Yalnız oturum belleği')
 $: savedKeys=Object.keys(ai.saved_models??{})

 function reset(){active=45;percentile=75;top=10}
 function jump(id:string){document.getElementById(id)?.scrollIntoView({behavior:'smooth',block:'start'})}
</script>

<div class="settings-nav" role="navigation" aria-label={$t('Settings sections','Ayar bölümleri')}>
 <button on:click={()=>jump('settings-integrations')}>{$t('External integrations','Dış entegrasyonlar')}</button>
 <button on:click={()=>jump('settings-ai')}>{$t('AI & language','AI ve dil')}</button>
 <button on:click={()=>jump('settings-parameters')}>{$t('Analysis parameters','Analiz parametreleri')}</button>
 <button on:click={()=>jump('settings-license')}>{$t('License & About','Lisans ve Hakkında')}</button>
</div>

<div class="settings-block" id="settings-integrations">
 <div class="block-head">
  <div>
   <div class="eyebrow">{$t('External data sources & APIs','Dış veri kaynakları ve API bağlantıları')}</div>
   <h2>{$t('Integrations','Entegrasyonlar')}</h2>
  </div>
  <span class="pill">{state.connections.length?state.connections.map((c:string)=>c.toUpperCase()).join(' · '):$t('No live source connected','Bağlı dış kaynak yok')}</span>
 </div>
 <p>{$t('Configure FastAPI or REST endpoints, read-only SQLite databases, MCP servers, and BI exports from one place. Connections stay in memory for this session.','FastAPI veya REST uç noktalarını, salt okunur SQLite veritabanlarını, MCP sunucularını ve BI dışa aktarımlarını tek yerden yönetin. Bağlantılar yalnız bu oturum belleğinde tutulur.')}</p>
 <Integrations info={state.integrations} {api} {saved} {openSource} {download} {counts}/>
</div>

<div class="settings-block" id="settings-ai">
 <div class="block-head">
  <div>
   <div class="eyebrow">{$t('Providers, keys & locale','Sağlayıcılar, anahtarlar ve dil')}</div>
   <h2>{$t('AI & workspace preferences','AI ve çalışma alanı tercihleri')}</h2>
  </div>
  <div class="bar">
   <button class="primary" disabled={busy} on:click={openAI}>{$t('Open AI settings','AI Ayarlarını aç')}</button>
   <button disabled={busy} on:click={openUpdates}>{$t('Updates','Güncellemeler')}</button>
  </div>
 </div>
 <div class="summary-grid">
  <div class="card">
   <span class="label">{$t('Active AI provider','Etkin AI sağlayıcısı')}</span>
   <strong>{aiProvider}</strong>
   <span class="meta">{$t('Model ·','Model ·')} {aiModel}</span>
  </div>
  <div class="card">
   <span class="label">{$t('Credential protection','Anahtar koruması')}</span>
   <strong>{storageLabel}</strong>
   <span class="meta">{savedKeys.length?$t('Saved profiles: ','Kayıtlı profiller: ')+savedKeys.join(', '):$t('No persisted API keys','Kayıtlı API anahtarı yok')}</span>
  </div>
  <div class="card">
   <span class="label">{$t('Session request allowance','Oturum istek sınırı')}</span>
   <strong>{state.live==null?$t('Provider quota','Sağlayıcı kotası'):state.live}</strong>
   <span class="meta">{ai.used} {$t('used this session','istek kullanıldı')}{ai.ceiling!=null?' · '+$t('cap','üst sınır')+' '+ai.ceiling:''}</span>
  </div>
  <div class="card">
   <label class="lang-box">
    <span class="label">{$t('Interface language','Arayüz dili')}</span>
    <select aria-label={$t('Workspace language','Çalışma alanı dili')} value={$lang} disabled={busy} on:change={e=>changeLanguage(e.currentTarget.value)}>
     <option value="en">{$t('English (EN)','İngilizce (EN)')}</option>
     <option value="tr">{$t('Turkish (TR)','Türkçe (TR)')}</option>
    </select>
   </label>
  </div>
 </div>
</div>

<div class="settings-block" id="settings-parameters">
 <div class="block-head">
  <div>
   <div class="eyebrow">{$t('Segmentation & holdout policy','Segmentasyon ve test kuralları')}</div>
   <h2>{$t('Analysis parameters','Analiz parametreleri')}</h2>
  </div>
 </div>
 <p>{$t("Adjust the settings and preview their impact. Confirming creates a separate version and preserves your source data.","Değerleri değiştirip etkisini önizleyin. Onayınızdan sonra ayrı bir sürüm oluşturulur. Kaynak kayıtlarınız korunur.")}</p>
 <div class="preferences">
  <div class="setting">
   <div><h3>{$t("Active window","Aktiflik süresi")} <Help title={$t("Active window","Aktiflik süresi")} meaning={$t("Count calendar days since the last qualifying purchase. A refund does not restart the clock.","Son uygun satın alımdan bu yana geçen takvim günü sayısıdır. İade bu süreyi sıfırlamaz.")} formula={$t("Days since purchase = snapshot date − last purchase date","R = kesit tarihi − son alışveriş tarihi")} example={$t("A May 12 purchase is 20 days old on June 1.","Kesit 1 Haziran, son alışveriş 12 Mayıs ise R 20 gündür.")}/></h3>
   <p>{$t("A longer window keeps customers active for longer. With at most 59 days the group cannot jump straight to dormancy even after a 31-day month.","Daha uzun süre seçerseniz daha eski müşteriler de aktif kabul edilir. En fazla 59 gün seçilebilir. Böylece 31 gün sonra bile aktif gruptan doğrudan hareketsizliğe geçilemez.")}</p></div>
   <label>{$t("Days · 32–59","Gün · 32–59")}<input type="number" min="32" max="59" bind:value={active}/><small>{$t("Current","Etkin")} {policy.active} {$t("· Default 45","· Varsayılan 45")}</small></label>
  </div>
  <div class="setting">
   <div><h3>{$t("Highly active threshold","Yüksek aktif grup eşiği")} <Help title={$t("Percentile threshold","Yüzdelik eşik")} meaning={$t("For active customers at the first complete snapshot, sort invoice counts and net amounts separately. Customers must reach both thresholds.","İlk tam kesitte aktif kişilerin belge sayıları ve net tutarları ayrı sıralanır. Her iki eşik de karşılanmalıdır.")} formula={$t("Rank = round up (customers × percentile ÷ 100)","Sıra = yukarı yuvarla(kişi sayısı × yüzdelik ÷ 100)")} example={$t("At the 75th percentile with 100 people, use the 75th value in each sorted list. At least two invoices are required. Ties and the two conditions can change the size of the group.","100 kişide 75 seçerseniz sıralı iki listede 75. değerler alınır. En az iki satış belgesi gerekir. Eşit değerler ve iki koşul nedeniyle grubun büyüklüğü tam %25 olmayabilir.")}/></h3>
   <p>{$t("A higher percentile raises the bar for frequency and spend. Thresholds learned on the first complete period apply to later months.","Yüzdelik yükseldikçe sık ve yüksek tutarlı alışveriş şartı sıkılaşır. Eşikler ilk tam dönemden öğrenilip sonraki aylara uygulanır.")}</p></div>
   <label>{$t("Percentile · 60–90","Yüzdelik · 60–90")}<input type="number" min="60" max="90" bind:value={percentile}/><small>{$t("Current","Etkin")} {policy.percentile??75} {$t("· Default 75","· Varsayılan 75")}</small></label>
  </div>
  <div class="setting">
   <div><h3>{$t("Risk list size","Risk listesinin payı")} <Help title={$t("Risk list","Risk listesi")} meaning={$t("Rank customers by predicted inactivity risk, highest first. Split ties proportionally at the boundary.","Kişiler tahmini hareketsizlik olasılığına göre büyükten küçüğe sıralanır. Sınırda eşit puanlılar orantılı sayılır.")} formula={$t("List size = round up (eligible customers × share ÷ 100)","K = yukarı yuvarla(uygun kişi sayısı × pay ÷ 100)")} example={$t("For 531 customers and 10%, evaluate the top 54.","531 kişi ve %10 için ilk 54 kişi değerlendirilir.")}/></h3>
   <p>{$t("This changes how many high-risk customers are evaluated and can affect lift. Individual probabilities and Brier scores stay the same.","En yüksek riskli kaç kişinin değerlendirileceğini belirler. Bu ayar Lift değerini etkiler. Kişinin risk tahmini ve Brier hatası değişmez.")}</p></div>
   <label>{$t("Share of customers","Listenin payı")}<select bind:value={top}>{#each [5,10,15,20] as v}<option value={v}>{$percent(v)}</option>{/each}</select><small>{$t("Current ","Etkin ")}{$percent(policy.top_percent??10)} {$t("· Default 10%","· Varsayılan %10")}</small></label>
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
</div>

<div class="settings-block" id="settings-license">
 <div class="block-head">
  <div>
   <div class="eyebrow">{$t('Open-source license & attribution','Açık kaynak lisansı ve kaynak bilgisi')}</div>
   <h2>{$t('About & License','Hakkında ve Lisans')}</h2>
  </div>
  <span class="pill">v{about.version} · {about.license}</span>
 </div>
 <div class="license-card">
  <p><strong>Customer Migration Intelligence · v{about.version}</strong> — Copyright 2026 <a href={about.author_url} target="_blank" rel="noopener noreferrer">@{about.author}</a>. {$t('Licensed under the Apache License, Version 2.0 (Apache-2.0).','Apache Lisansı Sürüm 2.0 (Apache-2.0) kapsamında lisanslanmıştır.')}</p>
  <p class="fine">{$t('Provided "AS IS" without warranties or conditions of any kind. Independently verify source transaction data, thresholds, forecasts and AI commentary before making commercial or retention decisions.','Herhangi bir garanti verilmeksizin "OLDUĞU GİBİ" sunulur. Ticari veya tutundurma kararlarından önce kaynak verileri, eşikleri, tahminleri ve AI yorumlarını bağımsız olarak doğrulayın.')}</p>
  <div class="license-links">
   <a class="ext-link" href={about.author_url} target="_blank" rel="noopener noreferrer">GitHub · @{about.author}</a>
   <a class="ext-link" href={about.repo_url} target="_blank" rel="noopener noreferrer">{$t('GitHub repository','GitHub deposu')}</a>
   <a class="ext-link" href={about.license_url} target="_blank" rel="noopener noreferrer">{$t('Apache-2.0 License','Apache-2.0 Lisansı')}</a>
  </div>
  <p class="fine">{$t('Bundled third-party notices (Svelte, Apache ECharts, and Online Retail II CC BY 4.0 data attribution) are included in cmi/THIRD_PARTY.txt.','Paket içi üçüncü taraf bildirimleri (Svelte, Apache ECharts ve Online Retail II CC BY 4.0 veri atfı) cmi/THIRD_PARTY.txt dosyasında yer alır.')}</p>
 </div>
</div>

<style>
.settings-nav{display:flex;flex-wrap:wrap;gap:8px;padding:12px 0 18px;border-bottom:1px solid var(--line);margin-bottom:24px}
.settings-nav button{background:var(--soft);border-color:var(--line);font-size:13px;min-height:34px;padding:6px 12px}
.settings-block{margin:0 0 38px;padding-bottom:30px;border-bottom:1px solid var(--line);scroll-margin-top:86px}
.settings-block:last-child{border-bottom:0;margin-bottom:0;padding-bottom:0}
.block-head{display:flex;align-items:flex-end;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:10px}
.block-head h2{margin:0}
.pill{font-size:12px;font-weight:600;color:var(--blue);background:var(--wash);padding:5px 10px;border-radius:4px;overflow-wrap:anywhere}
.summary-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin-top:16px}
.card{border:1px solid var(--line);background:var(--soft);padding:15px 16px;min-width:0}
.card strong{display:block;font-size:17px;margin:4px 0;color:var(--ink);overflow-wrap:anywhere}
.card .label{display:block;font-size:12px;color:var(--muted);font-weight:600}
.card .meta{display:block;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.lang-box{display:flex;flex-direction:column;gap:8px;margin:0;width:100%}
.lang-box select{width:100%}
.preferences{border-top:2px solid var(--ink);margin:20px 0 18px}
.setting{display:grid;grid-template-columns:minmax(0,1fr) minmax(180px,24%);gap:36px;border-bottom:1px solid var(--line);padding:22px 0;align-items:center}
.setting h3{margin:0;font-size:19px}.setting p{font-size:14px;max-width:70ch;margin-bottom:0}
.setting label{font-weight:600;margin:0}.setting small{font-weight:400}
.ranges{display:flex;flex-wrap:wrap;gap:10px 30px;font-size:14px;color:var(--blue);padding:14px;background:var(--wash)}
.license-card{border:1px solid var(--line);background:var(--soft);padding:18px 20px;margin-top:12px;overflow-wrap:anywhere}
.license-card p:first-child{margin-top:0;color:var(--ink)}
.license-links{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
.ext-link{display:inline-flex;align-items:center;padding:7px 12px;border:1px solid #ced4df;border-radius:5px;background:white;color:var(--blue);font-size:13px;font-weight:600;text-decoration:none}
.ext-link:hover{background:var(--wash);border-color:#92aade}
.license-card p a{color:var(--blue);font-weight:600;text-decoration:none}
.license-card p a:hover{text-decoration:underline}
@media(max-width:660px){.setting{grid-template-columns:1fr;gap:14px}.setting label{max-width:230px}}
</style>
