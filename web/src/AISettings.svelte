<script lang="ts">
 import Icon from './Icon.svelte'
 import {t,lang,locale,serverText} from './i18n'

 type Model = {id:string,name?:string,efforts?:string[]}
 export let state:any
 export let api:(path:string,body:any)=>Promise<any>
 export let saved:(delta:any)=>void
 export let openIntegrations:(()=>void)|undefined=undefined

 let dialog:HTMLDialogElement
 let provider='codex',secret='',model='',effort='',chart='',chartModel=''
 let limit:number|undefined,port=11434,remember=false
 let working='',message='',problem='',custom=false,search=''
 let modelLists:Record<string,Model[]>={}
 let loadedAt:Record<string,Date>={}
 const levels=['minimal','low','medium','high','xhigh','max','ultra','persistent']

 $: options=[
   ['codex','ChatGPT · Codex',$t('Signed-in client','Mevcut oturum')],
   ['go','OpenCode Go',$t('API key','API anahtarı')],
   ['openai','OpenAI API',$t('API key','API anahtarı')],
   ['local',$t('Local model','Yerel model'),$t('This computer','Bu bilgisayar')],
   ['rules',$t('Built-in explanations','Yerel açıklama'),$t('Offline','Çevrimdışı')]
 ]
 $: info=state.ai
 $: usesKey=provider==='go'||provider==='openai'
 $: remote=usesKey||provider==='codex'
 $: stored=Boolean(info.saved_models?.[provider])
 $: reuse=usesKey&&((provider===info.provider&&!!info.api_model)||stored)&&!secret.trim()
 $: blocked=remote&&info.ceiling!=null&&info.used>=info.ceiling
 $: catalog=modelLists[provider]??[]
 $: efforts=catalog.find(m=>m.id===model)?.efforts??levels
 $: filtered=catalog.filter(m=>m.id===model||((m.name??'')+' '+m.id).toLowerCase().includes(search.trim().toLowerCase()))
 $: modelLabel=options.find(o=>o[0]===provider)?.[1]
 $: canList=provider!=='rules'&&(provider!=='openai'||reuse||secret.trim())&&
    (provider!=='local'||Number.isInteger(port)&&port>=1024&&port<=65535)
 $: hasModel=provider==='codex'||provider==='rules'||!!model.trim()
 $: credentialsOK=!usesKey||reuse||!!secret.trim()
 $: checkable=hasModel&&credentialsOK&&(provider!=='local'||!!canList)
 $: valid=checkable&&(!remote||(!blocked&&(limit==null||Number.isSafeInteger(limit)&&limit>info.used&&(info.ceiling==null||limit<=info.ceiling))))

 function clear(){message='';problem=''}

 function select(next:string){
   clear()
   secret='';provider=next;search=''
   model=next==='codex'?info.codex.model??'':next==='local'?state.local_model??'':next===info.provider?info.api_model??'':info.saved_models?.[next]??''
   custom=!!model&&!modelLists[next]?.some(item=>item.id===model)
   effort=next==='codex'?info.codex.effort??'':''
   chart=next===info.provider&&info.chart==='gemini'?'gemini':next
   chartModel=chart==='gemini'?info.chart_model??'':''
   port=Number(info.port)||11434
   limit=info.limit||undefined
   remember=!!info.storage
   if(next==='go'&&!modelLists.go)loadModels('go')
 }
 export function open(){
   select(info.provider==='rules'?'codex':info.provider)
   dialog.showModal()
 }

 function clearCatalog(name:string){
    modelLists={...modelLists,[name]:[]}
    loadedAt={...loadedAt}
    delete loadedAt[name]
    search='';clear()
 }

 function credentialFields(){
   if(reuse)return {reuse_revision:info.revision}
   return {key:secret.trim()}
 }

 async function loadModels(name=provider){
   if(working)return
   clear();working='catalog'
   try{
      const body=name==='openai'?credentialFields():name==='local'?{port}:{}
      const models:Model[]=await api('/api/models/'+name,body)
      modelLists={...modelLists,[name]:models}
      loadedAt={...loadedAt,[name]:new Date()}
      if(name===provider){
        custom=!!model&&!models.some(m=>m.id===model)
        if(name==='codex'&&models.some(m=>m.id===model&&!m.efforts?.includes(effort)))effort=''
      }
   }catch(e:any){problem=e.message}
   finally{working=''}
 }

 function chooseModel(value:string){
   clear()
   custom=value==='*'
   if(!custom)model=value
   else if(catalog.some(m=>m.id===model))model=''
   effort=''
 }

 async function forget(){
    if(working)return
    clear();working='save'
    try{
      const result=await api('/api/ai/forget',{provider})
      clearCatalog('openai')
      secret='';dialog.close();saved(result)
    }catch(e:any){problem=e.message}
    finally{working=''}
 }
 async function apply(test:boolean){
    if(working||!(test?checkable:valid))return
    clear();working=test?'check':'save'
    const data:any={provider}
    if(provider!=='rules')data.model=model.trim()
    if(remote){
      data.chart=chart
      if(chart==='gemini')data.chart_model=chartModel.trim()
      if(!test)data.limit=limit??null
    }
    if(provider==='codex')data.effort=effort
    if(usesKey)Object.assign(data,credentialFields(),test?{}:{remember})
    if(provider==='local')data.port=port
    try{
      const result=await api(test?'/api/ai/check':'/api/ai/configure',data)
      if(test){message=serverText(result.message,$lang);return}
      secret='';dialog.close();saved(result)
    }catch(e:any){problem=e.message}
    finally{working=''}
 }
</script>

<dialog class="connections" bind:this={dialog} aria-labelledby="ai-title" on:cancel={e=>{if(working)e.preventDefault()}} on:close={()=>{secret='';clear();clearCatalog('openai');clearCatalog('local')}}>
 <div class="heading">
  <h2 id="ai-title">{$t('AI settings','AI Ayarları')}</h2>
  <button class="close" disabled={!!working} aria-label={$t('Close settings','Ayarları kapat')} on:click={()=>dialog.close()}><Icon name="close"/></button>
 </div>
 <div class="columns">
  <div class="choices" role="group" aria-label={$t('Chat connection','Sohbet bağlantısı')}>
   {#each options as option}
    <button aria-pressed={provider===option[0]} aria-label={option[1]} disabled={!!working} on:click={()=>select(option[0])}>
     {option[1]}<span>{option[2]}</span>
    </button>
   {/each}
   {#if openIntegrations}
    <button class="settings-jump" disabled={!!working} on:click={()=>{dialog.close();openIntegrations?.()}}>
     {$t('Data & app settings →','Veri ve uygulama ayarları →')}
     <span>{$t('REST / FastAPI · SQLite · MCP','REST / FastAPI · SQLite · MCP')}</span>
    </button>
   {/if}
  </div>
  <div class="editor">
   <h3>{modelLabel}</h3>
   {#if provider==='codex'}
    <p>{$t('Use the models available to the signed-in Codex client. Automatic follows the client defaults.','Oturum açmış Codex istemcisindeki modelleri kullanın. Otomatik seçim istemcinin varsayılanını izler.')}</p>
   {:else if usesKey}
    <p>{provider==='go'?$t('Choose a model from the live Go catalog. Generation access depends on your subscription, region and workspace permissions.','Güncel Go kataloğundan bir model seçin. Üretim erişimi aboneliğinize, bölgenize ve çalışma alanı izinlerine bağlıdır.'):$t('Use the models available to this API key. Chat requires Responses with structured output.','Bu API anahtarının erişebildiği modelleri kullanın. Sohbet için yapılandırılmış Responses desteği gerekir.')}</p>
    <label>{$t('API key','API anahtarı')}<input type="password" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder={reuse?(stored?$t('Use the saved key','Kayıtlı anahtarı kullan'):$t('Use current in-memory key','Mevcut anahtar bu oturumda kullanılacak')):modelLabel} maxlength="480" bind:value={secret} disabled={!!working} on:input={()=>{if(provider==='openai')clearCatalog('openai');else clear()}}/></label>
    {#if info.storage}
     <label class="remember"><input type="checkbox" bind:checked={remember} disabled={!!working}/>{$t('Remember this key on this computer','Bu anahtarı bu bilgisayarda güvenle sakla')}</label>
     <p class="note">{info.storage==='dpapi'?$t('Protected by your Windows account.','Windows kullanıcı hesabınızla korunur.'):$t('Stored in your system keychain.','Sistem anahtar kasasında saklanır.')}</p>
    {:else}<p class="note">{$t('Secure storage is unavailable on this device. This key stays in memory.','Bu cihazda güvenli kasa kullanılamıyor. Anahtar bu oturumun belleğinde kalır.')}</p>{/if}
    {#if info.storage_error}<p class="note">{$t('CMI could not read the secure store. You can enter a new key.','CMI güvenli kasayı okuyamadı. Yeni anahtar girebilirsiniz.')}</p>{/if}
   {:else if provider==='local'}
    <p>{$t('Connect to an OpenAI-compatible server on this computer. The selected model needs tool calling.','Bu bilgisayarda OpenAI uyumlu bir sunucuya bağlanın. Seçilen model araç çağrılarını desteklemeli.')}</p>
    <label>Port<input type="number" min="1024" max="65535" bind:value={port} disabled={!!working} on:input={()=>clearCatalog('local')}/></label>
   {:else}
    <p>{$t('Use calculated results and built-in explanations. This disconnects the chat model. You can remove a saved key from its provider tab.','Hesaplanan sonuçları ve hazır açıklamaları kullanın. Sohbet modeli bağlantısı kapatılır. Kayıtlı anahtarı sağlayıcının sekmesinden silebilirsiniz.')}</p>
   {/if}
   {#if provider!=='rules'}
    <section class="model-picker" aria-label={$t('Chat model','Sohbet modeli')}>
     <div class="catalog-heading">
      <strong>{$t('Chat model','Sohbet modeli')}</strong>
      <button class="compact" disabled={!!working||!canList} on:click={()=>loadModels()}>
       {catalog.length?$t('Refresh models','Modelleri yenile'):$t('List models','Modelleri listele')}
      </button>
     </div>
     {#if loadedAt[provider]}
      <div class="note">{catalog.length} {$t('models','model')} · {$t('Fetched','Alındı')} {loadedAt[provider].toLocaleTimeString($locale,{hour:'2-digit',minute:'2-digit'})}
       {#if provider==='go'} · {$t('Go catalog','Go kataloğu')}{/if}
      </div>
     {:else if provider==='openai'&&!canList}
      <p class="note">{$t('Enter a key to load your model catalog.','Model listenizi almak için anahtarı girin.')}</p>
     {/if}
     {#if catalog.length>12}
      <label>{$t('Filter models','Modelleri filtrele')}<input disabled={!!working} type="search" bind:value={search} placeholder={$t('Search by name or ID','Ad veya kimlikle ara')}/></label>
     {/if}
     <div class="row">
      {#if catalog.length}
       <label>{$t('Available models','Mevcut modeller')}
        <select aria-label={$t('Available models','Mevcut modeller')} value={custom?'*':model} disabled={!!working} on:change={e=>chooseModel(e.currentTarget.value)}>
         <option value="" disabled={provider!=='codex'}>{provider==='codex'?$t('Automatic','Otomatik'):$t('Select a model','Model seçin')}</option>
         {#each filtered as item (item.id)}
          <option value={item.id}>{item.name&&item.name!==item.id?item.name+' · '+item.id:item.id}</option>
         {/each}
         <option value="*">{$t('Enter another model ID','Başka model kimliği gir')}</option>
        </select>
       </label>
      {/if}
      {#if provider==='codex'}
       <label class="effort">{$t('Reasoning','Düşünme düzeyi')}<select disabled={!!working} bind:value={effort} on:change={clear}>
         <option value="">{$t('Automatic','Otomatik')}</option>{#each efforts as level}<option value={level}>{level}</option>{/each}
       </select></label>
      {/if}
     </div>
     {#if !catalog.length||custom}
      <label>{provider==='codex'?$t('Model','Model'):provider==='local'?$t('Local model ID','Yerel model kimliği'):$t('Model ID','Model kimliği')}
       <input bind:value={model} placeholder={provider==='codex'?$t('Automatic or enter ID','Otomatik veya kimlik girin'):$t('Enter a model ID','Model kimliğini girin')} maxlength="96" autocomplete="off" spellcheck="false" disabled={!!working} on:input={()=>{clear();effort=''}}/>
      </label>
     {/if}
    </section>
   {/if}
   {#if remote}
    <details class="advanced" open={chart==='gemini'}>
     <summary>{$t('Chart suggestions and request limit','Grafik önerileri ve istek sınırı')}</summary>
     <label>{$t('Chart suggestions','Grafik önerileri')}
      <select aria-label={$t('Chart suggestions','Grafik önerileri')} disabled={!!working} bind:value={chart}>
       <option value={provider}>{$t('Use chat model','Sohbet modelini kullan')}{model&&' · '+model}</option>
       <option value="gemini">Google Antigravity · CLI</option>
      </select>
     </label>
     {#if chart==='gemini'}
      <button class="compact" disabled={!!working} on:click={()=>loadModels('gemini')}>{modelLists.gemini?.length?$t('Refresh Antigravity models','Antigravity modellerini yenile'):$t('List Antigravity models','Antigravity modellerini listele')}</button>
      <label>{$t('Antigravity model','Antigravity modeli')}
       <select aria-label={$t('Antigravity model','Antigravity modeli')} disabled={!!working} bind:value={chartModel}>
        <option value="">{$t('Automatic','Otomatik')}</option>
        {#if chartModel&&!modelLists.gemini?.some(item=>item.id===chartModel)}<option value={chartModel}>{chartModel}</option>{/if}
        {#each modelLists.gemini??[] as item (item.id)}
         <option value={item.id}>{item.name??item.id}</option>
        {/each}
       </select>
      </label>
     {/if}
     <div class="budget">
      <label for="ai-limit">{$t('Optional session limit','Oturum istek sınırı (isteğe bağlı)')}<span>{info.used} {$t('used','kullanıldı')}{info.ceiling==null?'':' / '+info.ceiling}</span></label>
      <input id="ai-limit" type="number" placeholder={info.ceiling??'∞'} min={info.used+1} max={info.ceiling??undefined} bind:value={limit} disabled={!!working||blocked}/>
     </div>
     <p class="note">{$t('Each generation requires approval. Check your provider plan and paid overage settings.','Her üretim için onay alınır. Sağlayıcı planınızı ve ek ücret ayarlarını kontrol edin.')}</p>
    </details>
    {#if blocked}<div class="status">{$t('External requests disabled or operator limit reached.','Dış bağlantılar kapalı veya yönetici sınırı doldu.')}</div>{/if}
    {#if !['demo','uci'].includes(state.run)}<div class="status">{$t('External analysis requires the bundled demo or UCI dataset.','Dış yorum için hazır demo veya UCI örneğini seçin.')}</div>{/if}
   {/if}
   {#if usesKey&&(stored||provider===info.provider&&info.api_model)}
    <button class="forget" disabled={!!working} on:click={forget}>{$t('Forget saved key','Anahtarı sil')}</button>
   {/if}
   {#if working}<div class="status" role="status">{working==='catalog'?$t('Loading model catalog…','Model listesi alınıyor…'):$t('Checking settings…','Ayarlar kontrol ediliyor…')}</div>
   {:else if problem}<div class="status problem" role="alert">{problem}</div>
   {:else if message}<div class="status" role="status">{message}</div>{/if}
  </div>
 </div>
 <div class="foot">
  <span>{$t('CMI asks for approval before sending each model request.','CMI her model isteğinden önce onay alır.')}</span>
  <div class="actions">
  {#if provider!=='rules'}<button disabled={!!working||!checkable} on:click={()=>apply(true)}>{$t('Check connection','Bağlantıyı kontrol et')}</button>{/if}
  <button class="primary" disabled={!valid||!!working} on:click={()=>apply(false)}>{provider==='rules'?$t('Disconnect','Bağlantıları kapat'):$t('Use in chat','Sohbette kullan')}</button>
  </div>
 </div>
</dialog>

<style>
.connections{width:min(780px,96vw);padding:0;border:1px solid var(--line);border-radius:7px;max-height:94dvh}
.connections[open]{display:flex;flex-direction:column;overflow:hidden}
.heading,.foot,.catalog-heading,.budget,.actions{display:flex;align-items:center;justify-content:space-between;gap:12px}
.heading,.foot{background:white;flex-shrink:0}
.heading{padding:17px 22px;border-bottom:1px solid var(--line)}
.heading h2{margin:0;font-size:24px;letter-spacing:-.9px}
.close{border:0;padding:5px;min-height:30px}
.columns{display:grid;grid-template-columns:190px minmax(0,1fr);overflow:auto;overscroll-behavior:contain}
.choices{background:var(--soft);padding:12px;border-right:1px solid var(--line)}
.choices button{display:block;color:var(--ink);text-align:left;width:100%;margin-bottom:4px;border:0;border-left:3px solid transparent;border-radius:0;background:transparent;padding:12px 9px}
.choices span,.budget span,.foot span{display:block;font-size:12px;font-weight:400;color:var(--muted);margin-top:3px}
.choices button[aria-pressed=true],.choices button:hover{background:white;color:var(--blue);border-left-color:var(--blue)}
.choices .settings-jump{margin-top:10px;padding-top:12px;border-top:1px solid var(--line);color:var(--blue);font-size:13px}
.editor{padding:18px 24px;min-width:0}
h3{margin:0;font-size:19px;letter-spacing:-.4px}
.editor p{font-size:14px;margin:7px 0 12px}
.editor .note{font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.model-picker{padding:10px 0 0;border:0;border-top:1px solid var(--line);margin:13px 0 0}
.catalog-heading strong{font-size:14px}
.row{display:flex;gap:10px;flex-wrap:wrap}
.row label{flex:1 1 210px;min-width:0}
.row .effort{flex:0 1 135px}
.compact{font-size:12px;min-height:32px;padding:4px 8px}
label{display:flex;font-weight:550;margin:9px 0}
input,select{width:100%;font-weight:400}
.remember{flex-direction:row;align-items:center;gap:7px}.remember input{width:auto;min-height:18px}
.advanced{margin:9px 0 0;border-top:1px solid var(--line);padding:9px 0}
.advanced summary{font-size:13px;cursor:pointer;font-weight:600}
.budget{margin-top:6px}
.budget label{margin:0;display:block}
.budget input{width:75px;color:var(--blue)}
.status{margin-top:9px;background:var(--wash);border-left:3px solid var(--blue);padding:10px;color:var(--blue);font-size:14px;overflow-wrap:anywhere}
.status.problem{color:var(--ink);background:var(--soft);border-color:var(--ink)}
.forget{color:var(--blue);padding:5px 0;border:0;font-size:13px}
.foot{padding:13px 22px;border-top:1px solid var(--line)}
.foot span{max-width:205px}
.actions{gap:8px;flex-wrap:wrap}
@media(max-width:670px){
 .heading,.foot,.editor{padding:11px 14px}.columns{display:block}
 .choices{display:grid;grid-template-columns:1fr 1fr;padding:6px;gap:4px;border-right:0}
 .choices button{margin:0;padding:7px 6px;font-size:13px}
 .choices .settings-jump{grid-column:1 / -1;margin-top:4px;padding-top:8px}
 .choices span{display:none}
 .foot{flex-wrap:wrap;gap:6px}.foot span{max-width:none}.actions{width:100%}
 .actions button{padding:5px;font-size:13px;flex:1}
 .editor input,.editor select{font-size:16px}
}
</style>
