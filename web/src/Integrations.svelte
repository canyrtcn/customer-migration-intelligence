<script lang="ts">
 import {t} from './i18n'

 type Kind = 'sqlite'|'rest'|'mcp'
 export let info:{sources:Record<'sqlite'|'rest',string>,mcp:string,operator_mcp:boolean}
 export let api:(path:string,body:any)=>Promise<any>
 export let saved:(result:any)=>void
 export let openSource:(kind:'sqlite'|'rest')=>void
 export let download:()=>void
 export let counts:()=>Promise<number[]>

 let kind:Kind='sqlite'
 let address='',token='',mode=info.mcp,tool='snapshot',fingerprint=''
 let working='',message='',problem='',stock:number[]|null=null

 $: ready=(kind!=='mcp'||mode==='http')?!!address.trim()&&(kind!=='mcp'||!!tool.trim()):true
 $: verified=kind!=='mcp'||mode!=='http'||!!fingerprint
 $: active=kind==='mcp'?info.mcp:info.sources[kind]

 function clear(){message='';problem='';fingerprint='';stock=null}

 function select(value:Kind){
   kind=value
   address='';token='';tool='snapshot';mode=info.mcp
   clear()
 }

 async function perform(operation:'check'|'save'|'disconnect'){
   if(working)return
   const data:any={kind}
   if(operation!=='disconnect'){
     if(kind!=='mcp'||mode==='http')data.address=address.trim()
     if((kind==='rest'||kind==='mcp'&&mode==='http')&&token.trim())data.token=token.trim()
     if(kind==='mcp')Object.assign(data,{mode,tool:tool.trim(),fingerprint:fingerprint||undefined})
   }
   message='';problem='';stock=null;working=operation
   try{
     const result=await api('/api/integrations/'+operation,data)
     if(operation!=='check'){
       saved(result)
       address='';token='';fingerprint=''
       if(operation==='disconnect')mode=result.info.mcp
       message=operation==='disconnect'?$t('Connection cleared for this session.','Bağlantı bu oturum için kaldırıldı.'):$t('Connection saved for this session.','Bağlantı bu oturum için kaydedildi.')
     }else if(result.detail.fingerprint){
       fingerprint=result.detail.fingerprint
       message=$t('Read-only tool schema verified. Save to authorize this schema for calls.','Salt okunur araç şeması doğrulandı. Çağrılara izin vermek için bu şemayı kaydedin.')
     }else if(result.detail.stock){
       stock=result.detail.stock
       message=$t('Snapshot received.','Kesit alındı.')
     }else{
       message=kind==='sqlite'?$t('Database opened read-only. cmi_events schema verified.','Veritabanı salt okunur açıldı. cmi_events şeması doğrulandı.'):
         $t('First page received and event schema verified.','İlk sayfa alındı ve olay şeması doğrulandı.')
     }
   }catch(e:any){if(operation==='check')fingerprint='';problem=e.message}
   finally{working=''}
 }

 async function readCounts(){
   if(working)return
   working='counts';problem='';message='';stock=null
   try{stock=await counts();message=$t('Snapshot received.','Kesit alındı.')}
   catch(e:any){problem=e.message}
   finally{working=''}
 }
</script>

<div class="connection-grid">
 <section class="sources-connect" aria-label={$t('Connection settings','Bağlantı ayarları')}>
  <div class="tabs" role="group" aria-label={$t('Connector type','Bağlayıcı türü')}>
   <button disabled={!!working} aria-pressed={kind==='sqlite'} on:click={()=>select('sqlite')}>SQLite</button>
   <button disabled={!!working} aria-pressed={kind==='rest'} on:click={()=>select('rest')}>REST API</button>
   <button disabled={!!working} aria-pressed={kind==='mcp'} on:click={()=>select('mcp')}>MCP</button>
  </div>
  <div class="fields">
   <div class="title">
    <h2>{kind==='sqlite'?$t('SQLite database','SQLite veritabanı'):kind==='rest'?'REST API':$t('MCP snapshot','MCP kesiti')}</h2>
    <span class:connected={active!=='off'}>{active==='off'?$t('Disconnected','Bağlı değil'):
     active==='demo'?$t('Bundled demo','Hazır demo'):active==='uci'?'UCI Online Retail II':
     active==='session'?$t('Session connection','Oturum bağlantısı'):active==='http'?'Streamable HTTP':$t('Operator setup','Yönetici bağlantısı')}</span>
   </div>
   {#if kind==='sqlite'}
    <p>{$t('Open a local database containing a cmi_events table or view with the event columns used by CMI.','CMI olay sütunlarını içeren bir cmi_events tablosu veya görünümü bulunan yerel veritabanını açın.')}</p>
    <label>{$t('Database file path','Veritabanı dosya yolu')}<input bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/></label>
   {:else if kind==='rest'}
    <p>{$t('CMI reads pages of events with GET. Use HTTPS or a loopback HTTP URL.','CMI olay sayfalarını GET ile okur. HTTPS veya loopback HTTP adresi kullanın.')}</p>
    <label>{$t('Events endpoint','Olay uç noktası')}<input type="url" bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/></label>
   {:else}
    <p>{$t('Read four aggregate segment counts from an approved MCP tool.','Onaylı bir MCP aracından dört toplu segment sayısını okuyun.')}</p>
    <label>{$t('MCP server','MCP sunucusu')}
     <select aria-label={$t('MCP server','MCP sunucusu')} bind:value={mode} disabled={!!working} on:change={clear}>
      <option value="demo">{$t('Synthetic cards · bundled','Sentetik kart · hazır örnek')}</option>
      <option value="uci">UCI Online Retail II</option>
      {#if info.operator_mcp}<option value="operator">{$t('Operator-managed local server','Yönetici tarafından ayarlanan yerel sunucu')}</option>{/if}
      <option value="http">Streamable HTTP</option>
     </select>
    </label>
    {#if mode==='http'}
     <label>{$t('MCP endpoint','MCP uç noktası')}<input type="url" bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/></label>
     <label>{$t('Read-only tool name','Salt okunur araç adı')}<input bind:value={tool} disabled={!!working} spellcheck="false" maxlength="64" on:input={clear}/></label>
     <p class="fine">{$t('The tool accepts no required arguments and returns four integer counts in structuredContent.stock. Check its schema before saving.','Araç zorunlu argüman almaz ve structuredContent.stock içinde dört tamsayı döndürür. Kaydetmeden önce şemayı kontrol edin.')}</p>
    {/if}
   {/if}
   {#if kind==='rest'||kind==='mcp'&&mode==='http'}
    <label>{$t('Bearer token (optional)','Bearer belirteci (isteğe bağlı)')}
     <input type="password" bind:value={token} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="1024" on:input={clear}/>
    </label>
   {/if}
   {#if kind!=='mcp'}
    <details>
     <summary>{$t('Event schema','Olay şeması')}</summary>
     <code>event_id, customer, invoice, at, kind, amount, currency, available</code>
     {#if kind==='rest'}
      <p class="fine">{$t('Return a JSON object with events and next. Use next = null for the final page and a stable snapshot value when paginating.','events ve next alanları olan bir JSON nesnesi döndürün. Son sayfada next = null, sayfalama sırasında sabit bir snapshot kullanın.')}</p>
     {/if}
    </details>
   {/if}
   <div class="controls">
    <button disabled={!!working||!ready} on:click={()=>perform('check')}>{$t('Check connection','Bağlantıyı kontrol et')}</button>
    <button class="primary" disabled={!!working||!ready||!verified} on:click={()=>perform('save')}>{$t('Save for this session','Bu oturum için kaydet')}</button>
    {#if kind==='mcp'||active!=='off'}
     <button class="plain" disabled={!!working} on:click={()=>perform('disconnect')}>{kind==='mcp'?$t('Reset to demo','Demoya dön'):$t('Disconnect','Bağlantıyı kaldır')}</button>
    {/if}
   </div>
   {#if working}<p role="status" class="result">{$t('Working…','İşleniyor…')}</p>
   {:else if problem}<p role="alert" class="result problem">{problem}</p>
   {:else if message}<p role="status" class="result">{message}</p>{/if}
   {#if fingerprint}<p class="fine"><code class="digest">SHA-256 {fingerprint}</code></p>{/if}
   {#if stock}
    <dl class="counts">
     {#each [$t('Highly active','Yüksek aktif'),$t('Active','Aktif'),$t('Cooling','Soğuyan'),$t('Dormant','Hareketsiz')] as name,i}
      <div><dt>{name}</dt><dd>{stock[i]}</dd></div>
     {/each}
    </dl>
   {/if}
   {#if kind==='mcp'}
    <button disabled={!!working} on:click={readCounts}>{$t('Fetch counts from active MCP','Etkin MCP sunucusundan sayıları getir')}</button>
   {:else if active!=='off'}
    <button disabled={!!working} on:click={()=>{if(kind!=='mcp')openSource(kind)}}>{$t('Go to import','İçe aktarmaya geç')}</button>
   {/if}
  </div>
 </section>
 <div class="extras">
  <section>
   <h2>Power BI / CSV</h2>
   <p>{$t('Export eight aggregate tables for the active data version. The ZIP includes a manifest with row counts and SHA-256 digests.','Etkin veri sürümünden sekiz toplu tabloyu dışa aktarın. ZIP, satır sayıları ve SHA-256 özetlerini de içerir.')}</p>
   <button on:click={download}>{$t('Download BI package','BI paketini indir')}</button>
  </section>
  <section>
   <h2>{$t('CMI as an MCP server','MCP sunucusu olarak CMI')}</h2>
   <p>{$t('Run one command from the CMI Python environment. The stdio server exposes read-only snapshot, migration and evaluation tools for a bundled dataset.','Komutlardan birini CMI Python ortamında çalıştırın. Stdio sunucusu seçilen hazır örnek için salt okunur snapshot, migration ve evaluation araçlarını sunar.')}</p>
   <code class="command">python -m cmi.mcp demo</code>
   <code class="command">python -m cmi.mcp uci</code>
  </section>
 </div>
</div>
<p class="fine">{$t('Paths and tokens stay in the running application. Imports are reviewed and approved under Data sources.','Yollar ve belirteçler çalışan uygulamada kalır. İçe aktarmaları Veri kaynakları ekranında inceleyip onaylayın.')}</p>

<style>
.connection-grid{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(245px,1fr);gap:22px;align-items:start}
.connection-grid section{margin:0}
.sources-connect,.extras section{border:1px solid var(--line);background:white;padding:0}
.tabs{display:flex;background:var(--soft);border-bottom:1px solid var(--line);padding:0 14px;gap:4px}
.tabs button{background:transparent;border:0;border-bottom:2px solid transparent;border-radius:0;padding:11px 12px}
.tabs button[aria-pressed=true]{border-bottom-color:var(--blue);color:var(--blue);font-weight:650;background:white}
.fields,.extras section{padding:17px 18px}
.title,.controls{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.title{justify-content:space-between}
.title h2,.extras h2{font-size:19px;margin:0}
.title span{font-size:12px;color:var(--muted)}
.title .connected{color:var(--blue)}
label{margin:10px 0}
input,select{width:100%;max-width:100%}
.controls{margin:14px 0}
.plain{border:0;color:var(--blue)}
.result{background:var(--wash);border-left:3px solid var(--blue);padding:9px 11px}
.result.problem{background:var(--soft);border-color:var(--ink)}
.counts{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.counts div{border-top:1px solid var(--line);padding:7px 0}
.counts dt{font-size:12px;color:var(--muted)}
.counts dd{margin:3px 0;font-size:19px;font-weight:650}
.extras{display:grid;gap:14px}
.command{display:block;margin-top:8px;background:var(--soft);padding:8px;overflow-wrap:anywhere}
.digest{overflow-wrap:anywhere}
@media(max-width:820px){.connection-grid{grid-template-columns:1fr;gap:14px}}
</style>
