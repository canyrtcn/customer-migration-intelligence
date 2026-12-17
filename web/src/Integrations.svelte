<script lang="ts">
 import {t} from './i18n'

 type Kind = 'rest'|'sqlite'|'mcp'
 type RestFormat = 'array'|'paginated'
 type RestAuth = 'bearer'|'api_key'

 export let info:{sources:Record<'sqlite'|'rest',string>,rest?:{format:RestFormat,auth:RestAuth}|null,mcp:string,operator_mcp:boolean}
 export let api:(path:string,body:any)=>Promise<any>
 export let saved:(result:any)=>void
 export let openSource:(kind:'sqlite'|'rest')=>void
 export let download:()=>void
 export let counts:()=>Promise<number[]>

 let kind:Kind='rest'
 let address='',token='',mode=info.mcp,tool='snapshot',fingerprint=''
 let restFormat:RestFormat=info.rest?.format??'array'
 let rowsPath=''
 let auth:RestAuth=info.rest?.auth??'bearer'
 let working='',message='',problem='',stock:number[]|null=null

 $: ready=kind==='rest'
   ? !!address.trim()&&(auth!=='api_key'||!!token.trim())
   : (kind!=='mcp'||mode==='http')
     ? !!address.trim()&&(kind!=='mcp'||!!tool.trim())
     : true
 $: verified=kind!=='mcp'||mode!=='http'||!!fingerprint
 $: active=kind==='mcp'?info.mcp:info.sources[kind]
 $: restSummary=info.rest
   ? (info.rest.format==='array'?$t('JSON array','JSON liste'):$t('Paginated','Sayfalı'))
     +' · '+(info.rest.auth==='api_key'?'X-API-Key':'Bearer')
   : ''

 function clear(){message='';problem='';fingerprint='';stock=null}

 function select(value:Kind){
   kind=value
   address='';token='';tool='snapshot';mode=info.mcp
   if(value==='rest'){
     restFormat=info.rest?.format??'array'
     auth=info.rest?.auth??'bearer'
     rowsPath=''
   }
   clear()
 }

 async function perform(operation:'check'|'save'|'disconnect'){
   if(working)return
   const data:any={kind}
   if(operation!=='disconnect'){
     if(kind!=='mcp'||mode==='http')data.address=address.trim()
     if(kind==='rest'){
       data.rest_format=restFormat
       data.auth=auth
       if(restFormat==='array'&&rowsPath.trim())data.rows_path=rowsPath.trim()
     }
     if((kind==='rest'||kind==='mcp'&&mode==='http')&&token.trim())data.token=token.trim()
     if(kind==='mcp')Object.assign(data,{mode,tool:tool.trim(),fingerprint:fingerprint||undefined})
   }
   message='';problem='';stock=null;working=operation
   try{
     const result=await api('/api/integrations/'+operation,data)
     if(operation!=='check'){
       saved(result)
       address='';token='';fingerprint='';rowsPath=''
       if(operation==='disconnect'){
         mode=result.info.mcp
         if(kind==='rest'){restFormat='array';auth='bearer'}
       }
       message=operation==='disconnect'
         ?$t('Connection cleared for this session.','Bağlantı bu oturum için kaldırıldı.')
         :$t('Connection saved for this session.','Bağlantı bu oturum için kaydedildi.')
     }else if(result.detail.fingerprint){
       fingerprint=result.detail.fingerprint
       message=$t('Read-only tool schema verified. Save to authorize this schema for calls.','Salt okunur araç şeması doğrulandı. Çağrılara izin vermek için bu şemayı kaydedin.')
     }else if(result.detail.stock){
       stock=result.detail.stock
       message=$t('Snapshot received.','Kesit alındı.')
     }else{
       message=kind==='sqlite'
         ?$t('Database opened read-only. cmi_events schema verified.','Veritabanı salt okunur açıldı. cmi_events şeması doğrulandı.')
         :restFormat==='array'
           ?$t(`Endpoint verified (${result.detail.rows} events read).`,`Uç nokta doğrulandı (${result.detail.rows} olay okundu).`)
           :$t('First page received and event schema verified.','İlk sayfa alındı ve olay şeması doğrulandı.')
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
   <button disabled={!!working} aria-pressed={kind==='rest'} on:click={()=>select('rest')}>REST / FastAPI</button>
   <button disabled={!!working} aria-pressed={kind==='sqlite'} on:click={()=>select('sqlite')}>SQLite</button>
   <button disabled={!!working} aria-pressed={kind==='mcp'} on:click={()=>select('mcp')}>MCP</button>
  </div>
  <div class="fields">
   <div class="title">
    <h3>{kind==='sqlite'?$t('SQLite database','SQLite veritabanı'):kind==='rest'?'REST / FastAPI':$t('MCP snapshot','MCP kesiti')}</h3>
    <span class:connected={active!=='off'}>
     {active==='off'?$t('Disconnected','Bağlı değil'):
      active==='demo'?$t('Bundled demo','Hazır demo'):active==='uci'?'UCI Online Retail II':
      active==='session'?$t('Session connection','Oturum bağlantısı'):active==='http'?'Streamable HTTP':$t('Operator setup','Yönetici bağlantısı')}
     {#if kind==='rest'&&active!=='off'&&restSummary} · {restSummary}{/if}
    </span>
   </div>
   {#if kind==='rest'}
    <p>{$t('Connect a FastAPI service or read-only REST endpoint over HTTPS or loopback HTTP (127.0.0.1 / ::1). CMI reads events with GET only.','HTTPS veya yerel loopback HTTP (127.0.0.1 / ::1) üzerinden bir FastAPI servisi veya salt okunur REST uç noktası bağlayın. CMI olayları yalnız GET ile okur.')}</p>
    <div class="pair">
     <label>{$t('Response format','Yanıt biçimi')}
      <select aria-label={$t('Response format','Yanıt biçimi')} bind:value={restFormat} disabled={!!working} on:change={clear}>
       <option value="array">{$t('FastAPI / JSON array','FastAPI / JSON liste')}</option>
       <option value="paginated">{$t('Paginated CMI stream','Sayfalı CMI akışı')}</option>
      </select>
     </label>
     <label>{$t('Authentication','Kimlik doğrulama')}
      <select aria-label={$t('Authentication','Kimlik doğrulama')} bind:value={auth} disabled={!!working} on:change={clear}>
       <option value="bearer">{$t('Bearer token (optional)','Bearer belirteci (isteğe bağlı)')}</option>
       <option value="api_key">{$t('API key header (X-API-Key)','API anahtarı başlığı (X-API-Key)')}</option>
      </select>
     </label>
    </div>
    <label>{$t('Events endpoint','Olay uç noktası')}
     <input type="url" placeholder="http://127.0.0.1:8000/events" bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/>
    </label>
    {#if restFormat==='array'}
     <label>{$t('JSON list path (optional)','JSON liste yolu (isteğe bağlı)')}
      <input placeholder={$t('Leave blank for [...] or enter e.g. items / data.events','[...] için boş bırakın veya ör. items / data.events yazın')} bind:value={rowsPath} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="120" on:input={clear}/>
     </label>
    {/if}
   {:else if kind==='sqlite'}
    <p>{$t('Open a local database containing a cmi_events table or view with the event columns used by CMI.','CMI olay sütunlarını içeren bir cmi_events tablosu veya görünümü bulunan yerel veritabanını açın.')}</p>
    <label>{$t('Database file path','Veritabanı dosya yolu')}<input bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/></label>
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
     <label>{$t('MCP endpoint','MCP uç noktası')}<input type="url" placeholder="http://127.0.0.1:8000/mcp" bind:value={address} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="2048" on:input={clear}/></label>
     <label>{$t('Read-only tool name','Salt okunur araç adı')}<input bind:value={tool} disabled={!!working} spellcheck="false" maxlength="64" on:input={clear}/></label>
     <p class="fine">{$t('The tool accepts no required arguments and returns four integer counts in structuredContent.stock. Check its schema before saving.','Araç zorunlu argüman almaz ve structuredContent.stock içinde dört tamsayı döndürür. Kaydetmeden önce şemayı kontrol edin.')}</p>
    {/if}
   {/if}
   {#if kind==='rest'||kind==='mcp'&&mode==='http'}
    <label>{kind==='rest'&&auth==='api_key'?$t('API key (X-API-Key)','API anahtarı (X-API-Key)'):$t('Bearer token (optional)','Bearer belirteci (isteğe bağlı)')}
     <input type="password" bind:value={token} disabled={!!working} autocomplete="off" spellcheck="false" maxlength="1024" on:input={clear}/>
    </label>
   {/if}
   {#if kind!=='mcp'}
    <details>
     <summary>{kind==='rest'?$t('Event schema & FastAPI example','Olay şeması ve FastAPI örneği'):$t('Event schema','Olay şeması')}</summary>
     <code class="schema">event_id, customer, invoice, at, kind, amount, currency, available</code>
     {#if kind==='rest'}
      {#if restFormat==='array'}
       <p class="fine">{$t('Return a JSON list of event objects, or wrap it under the optional JSON list path (such as items or data.events). The available field is optional and defaults to at.','Olay nesnelerinden oluşan bir JSON listesi döndürün veya isteğe bağlı JSON liste yolu altında (ör. items ya da data.events) sarın. available alanı isteğe bağlıdır; boşsa at kullanılır.')}</p>
       <pre class="snippet"><code>@app.get("/events")
def events():
    return [&#123;
        "event_id": "e1", "customer": "u1", "invoice": "i1",
        "at": "2024-01-02", "kind": "purchase", "amount": 120.5, "currency": "TRY"
    &#125;]</code></pre>
      {:else}
       <p class="fine">{$t('Return a JSON object with events and next. Use next = null for the final page and a stable snapshot value when paginating (up to 50 pages, 12 MB, 100,000 events).','events ve next alanları olan bir JSON nesnesi döndürün. Son sayfada next = null, sayfalama sırasında sabit bir snapshot kullanın (en çok 50 sayfa, 12 MB, 100.000 olay).')}</p>
      {/if}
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
   <h3>Power BI / CSV</h3>
   <p>{$t('Export eight aggregate tables for the active data version. The ZIP includes a manifest with row counts and SHA-256 digests.','Etkin veri sürümünden sekiz toplu tabloyu dışa aktarın. ZIP, satır sayıları ve SHA-256 özetlerini de içerir.')}</p>
   <button on:click={download}>{$t('Download BI package','BI paketini indir')}</button>
  </section>
  <section>
   <h3>{$t('CMI as an MCP server','MCP sunucusu olarak CMI')}</h3>
   <p>{$t('Run one command from the CMI Python environment. The stdio server exposes read-only snapshot, migration and evaluation tools for a bundled dataset.','Komutlardan birini CMI Python ortamında çalıştırın. Stdio sunucusu seçilen hazır örnek için salt okunur snapshot, migration ve evaluation araçlarını sunar.')}</p>
   <code class="command">python -m cmi.mcp demo</code>
   <code class="command">python -m cmi.mcp uci</code>
  </section>
 </div>
</div>
<p class="fine">{$t('Endpoints, paths and tokens stay in server memory for this session and are never written to browser storage. Review and approve imports under Data sources.','Uç noktalar, yollar ve belirteçler bu oturum boyunca sunucu belleğinde kalır ve tarayıcı deposuna yazılmaz. İçe aktarmaları Veri kaynakları ekranında inceleyip onaylayın.')}</p>

<style>
.connection-grid{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(245px,1fr);gap:22px;align-items:start}
.connection-grid section{margin:0}
.sources-connect,.extras section{border:1px solid var(--line);background:white;padding:0}
.tabs{display:flex;flex-wrap:wrap;background:var(--soft);border-bottom:1px solid var(--line);padding:0 14px;gap:4px}
.tabs button{background:transparent;border:0;border-bottom:2px solid transparent;border-radius:0;padding:11px 12px}
.tabs button[aria-pressed=true]{border-bottom-color:var(--blue);color:var(--blue);font-weight:650;background:white}
.fields,.extras section{padding:17px 18px}
.title,.controls{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.title{justify-content:space-between}
.title h3,.extras h3{font-size:19px;margin:0}
.title span{font-size:12px;color:var(--muted)}
.title .connected{color:var(--blue);font-weight:600}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:10px}
label{display:flex;flex-direction:column;margin:10px 0}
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
.schema{display:block;overflow-wrap:anywhere;background:var(--soft);padding:7px 9px}
.snippet{margin:8px 0 0;padding:10px 12px;background:var(--soft);border:1px solid var(--line);overflow:auto;font-size:12px;line-height:1.45;color:var(--ink)}
.command{display:block;margin-top:8px;background:var(--soft);padding:8px;overflow-wrap:anywhere}
.digest{overflow-wrap:anywhere}
@media(max-width:820px){.connection-grid,.pair{grid-template-columns:1fr;gap:14px}}
</style>
