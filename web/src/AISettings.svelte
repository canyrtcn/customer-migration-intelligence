<script lang="ts">
 import {tick} from 'svelte'
 import Icon from './Icon.svelte'
 import {t,lang,serverText} from './i18n'
 export let state:any
 export let api:(path:string, body:any)=>Promise<any>
 export let saved:(delta:any)=>void
 let dialog:HTMLDialogElement
 let provider='codex',secret='',model='',effort='',chart='codex',message='',problem=''
 let limit:number|undefined,port=11434,working=false
 let custom=false
 let catalog:{id:string,efforts:string[]}[]=[]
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
 $: reuse=usesKey&&provider===info.provider&&!!info.api_model&&!secret.trim()&&model.trim()===info.api_model
 $: blocked=remote&&info.ceiling!=null&&info.used>=info.ceiling
 $: efforts=catalog.find(m=>m.id===model)?.efforts??levels
 $: valid=(!remote||(!blocked&&(limit==null||Number.isSafeInteger(limit)&&limit>info.used&&(info.ceiling==null||limit<=info.ceiling))))
    &&(!usesKey||reuse||(secret.trim().length>0&&model.trim().length>0))
    &&(provider!=='local'||(model.trim().length>0&&Number.isInteger(port)&&port>=1024&&port<=65535))
 function clear(){message='';problem=''}
 function select(p:string){
    clear();secret='';provider=p;custom=false
    model=p==='codex'?info.codex.model??'':p==='local'?state.local_model??'':p===info.provider?info.api_model??'':''
    custom=!!model&&!catalog.some(m=>m.id===model)
    effort=p==='codex'?info.codex.effort??'':''
    chart=p===info.provider?info.chart:p==='go'?'go':'codex'
    port=Number(info.port)||11434
    limit=info.limit||undefined
 }
 export function open(){
    select(info.provider==='rules'?'codex':info.provider)
    dialog.showModal()
 }
 async function loadModels(){
    clear();working=true
    try{
      catalog=await api('/api/models/codex',{})
      custom=!!model&&!catalog.some(m=>m.id===model)
      if(!catalog.find(m=>m.id===model)?.efforts.includes(effort))effort=''
    }catch(e:any){problem=e.message}
    finally{working=false}
 }
 async function apply(test:boolean){
    if(working||(!valid&&!(test&&provider==='codex')))return
    clear();working=true
    const data:any={provider}
    if(remote){data.model=model.trim();data.chart=chart;if(!test)data.limit=limit??null}
    if(provider==='codex')data.effort=effort
    if(usesKey){
      if(reuse)data.reuse_revision=info.revision
      else data.key=secret.trim()
    }
    if(provider==='local'){data.port=port;data.model=model.trim()}
    try{
      const result=await api(test?'/api/ai/check':'/api/ai/configure',data)
      if(test){message=serverText(result.message,$lang);return}
      secret='';dialog.close();saved(result)
    }catch(e:any){problem=e.message}
    finally{working=false}
 }
</script>

<dialog class="connections" bind:this={dialog} aria-labelledby="ai-title" on:cancel={e=>{if(working)e.preventDefault()}} on:close={()=>{secret='';clear()}}>
 <div class="heading">
  <h2 id="ai-title">{$t('AI settings','AI Ayarları')}</h2>
  <button class="close" disabled={working} aria-label={$t('Close settings','Ayarları kapat')} on:click={()=>dialog.close()}><Icon name="close"/></button>
 </div>
 <div class="columns">
  <div class="choices" role="group" aria-label={$t('Chat connection','Sohbet bağlantısı')}>
   {#each options as option}
    <button aria-pressed={provider===option[0]} aria-label={option[1]} disabled={working} on:click={()=>select(option[0])}>
     {option[1]}<span>{option[2]}</span>
    </button>
   {/each}
  </div>
  <div class="editor">
   {#if provider==='codex'}
    <h3>{$t('Use your ChatGPT session','ChatGPT oturumunu kullan')}</h3>
    <p>{$t('Use the signed-in Codex client. Leave both fields blank for its defaults. Each answer can use subscription quota.','Codex oturumunuzu kullanır. İki alanı da boş bırakırsanız istemci kendi varsayılanlarını seçer. Yanıtlar abonelik kotasını kullanabilir.')}</p>
    <div class="row">
     {#if catalog.length}
      <label>{$t('Model','Model')}
       <select aria-label={$t('Available models','Mevcut modeller')} value={custom?'*':model} disabled={working} on:change={e=>{custom=e.currentTarget.value==='*';model=custom?'':e.currentTarget.value;effort='';clear()}}>
        <option value="">{$t('Automatic','Otomatik')}</option>
        {#each catalog as m}<option value={m.id}>{m.id}</option>{/each}
        <option value="*">{$t('Enter another ID','Başka kimlik gir')}</option>
       </select>
      </label>
     {/if}
     {#if !catalog.length||custom}
      <label>{$t('Model','Model')}
       <input bind:value={model} placeholder={$t('Automatic or enter ID','Otomatik veya kimlik girin')} maxlength="96" autocomplete="off" spellcheck="false" disabled={working} on:input={()=>{clear();effort=''}}/>
      </label>
     {/if}
     <label>{$t('Reasoning','Düşünme düzeyi')}<select disabled={working} bind:value={effort} on:change={clear}>
       <option value="">{$t('Automatic','Otomatik')}</option>{#each efforts as e}<option value={e}>{e}</option>{/each}
     </select></label>
    </div>
    <button class="forget" disabled={working} on:click={loadModels}> {$t('List my models','Modellerimi listele')}</button>
   {:else if usesKey}
    <h3>{provider==='go'?'OpenCode Go':'OpenAI API'}</h3>
    <p>{provider==='go'?$t('Build annotated dashboard cards and chart suggestions. Check your Go subscription and turn off paid overage in Console.','Açıklamalı analiz kartları ve grafik önerileri üretir. Go aboneliğinizi kontrol edin ve Console üzerinden ek bakiye kullanımını kapatın.'):$t('Billed separately from ChatGPT. Use a model that supports structured responses.','ChatGPT aboneliğinden ayrı ücretlendirilebilir. Yapılandırılmış yanıt destekleyen bir model seçin.')}</p>
    <label>{$t('API key','API anahtarı')}<input type="password" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder={reuse?$t('Use current in-memory key','Mevcut anahtar bu oturumda kullanılacak'):provider==='go'?$t('OpenCode Go API key','OpenCode Go API anahtarı'):'sk-…'} maxlength="480" bind:value={secret} disabled={working} on:input={clear}/></label>
    <label>{$t('Model ID','Model kimliği')}<input bind:value={model} list={provider==='go'?'go-models':undefined} placeholder={$t('Enter a model ID','Model kimliğini girin')} maxlength="96" autocomplete="off" spellcheck="false" disabled={working} on:input={clear}/></label>
    {#if provider==='go'}
     <datalist id="go-models"><option value="muse-ember-1.1">Muse Ember 1.1</option><option value="deepseek-v4.1-flash">DeepSeek V4.1 Flash</option></datalist>
     <div class="presets">{#each ['muse-ember-1.1','deepseek-v4.1-flash'] as id,i}<button disabled={working} aria-pressed={model===id} on:click={()=>{model=id;clear()}}>{i?'DeepSeek V4.1 Flash':'Muse Ember 1.1'}</button>{/each}</div>
    {/if}
    <p class="note">{$t('Key held in server memory and sent only to','Anahtar sunucu belleğinde kalır. Tek hedef')} {provider==='go'?'opencode.ai':'api.openai.com'}.</p>
   {:else if provider==='local'}
    <h3>{$t('Local model server','Yerel model sunucusu')}</h3>
    <p>{$t('An OpenAI-compatible server with tool calling selects an explanation or action. Tables stay in CMI.','Araç çağrısı destekleyen OpenAI uyumlu sunucu açıklamayı veya işlemi seçer. Tablolar gönderilmez.')}</p>
    <label>Port<input type="number" min="1024" max="65535" bind:value={port} disabled={working} on:input={clear}/></label>
    <label>{$t('Local model ID','Yerel model kimliği')}<input bind:value={model} autocomplete="off" maxlength="96" disabled={working} on:input={clear}/></label>
   {:else}
    <h3>{$t('Work offline','Bağlantısız çalış')}</h3>
    <p>{$t('Use calculated results and built-in explanations. This clears the session key and model settings. Codex remains signed in.','Hesaplanan sonuçlar ve hazır açıklamalar kullanılır. Oturumdaki anahtar ve model ayarları silinir. Codex hesabınız açık kalır.')}</p>
   {/if}
   {#if remote}
    <label>{$t('Chart suggestions','Grafik önerileri')}
     <select disabled={working} bind:value={chart}>
      {#if provider==='go'}<option value="go">OpenCode Go API · {model}</option>{/if}
      {#each Object.entries(state.providers) as [id,name]}<option value={id} disabled={id==='claude'}>{id==='codex'?'Codex · '+(provider==='codex'&&model||$t('Automatic','Otomatik')):name+' · CLI'}{id==='claude'?$t(' (untested)',' (denenmedi)'):''}</option>{/each}
     </select>
    </label>
    {#if blocked}
     <div class="status">{$t('External requests disabled or operator limit reached.','Dış bağlantılar kapalı veya yönetici sınırı doldu.')}</div>
    {:else}
     <div class="budget">
      <label for="ai-limit">{$t('Optional session limit','Oturum istek sınırı (isteğe bağlı)')}<span>{info.used} {$t('used','kullanıldı')}{info.ceiling==null?'':' / '+info.ceiling}</span></label>
      <input id="ai-limit" type="number" placeholder={info.ceiling??'∞'} min={info.used+1} max={info.ceiling??undefined} bind:value={limit} disabled={working}/>
     </div>
     <p class="note">{$t('Leave blank to use the operator limit. Provider quotas still apply. Each message requires approval. Connection checks do not generate replies.','Boşsa yalnız yönetici ve sağlayıcı sınırları geçerlidir. Her mesaj için onay alınır. Bağlantı kontrolü yanıt üretmez.')}</p>
    {/if}
    {#if !['demo','uci'].includes(state.run)}<div class="status">{$t('External analysis requires the bundled demo or UCI dataset.','Dış yorum için hazır demo veya UCI örneğini seçin.')}</div>{/if}
   {/if}
   {#if info.api_model&&provider!=='rules'}
    <button class="forget" disabled={working} on:click={async()=>{select('rules');await tick();apply(false)}}>{$t('Forget saved key','Kayıtlı anahtarı bellekten sil')}</button>
   {/if}
   {#if working}<div class="status" role="status">{$t('Checking settings…','Ayarlar kontrol ediliyor…')}</div>
   {:else if problem}<div class="status problem" role="alert">{problem}</div>
   {:else if message}<div class="status" role="status">{message}</div>{/if}
  </div>
 </div>
 <div class="foot">
  <span>{$t('Applies until CMI stops.','Bu ayarlar uygulama kapanana kadar geçerli.')}</span>
  <div class="actions">
  {#if provider!=='rules'}<button disabled={working||(!valid&&provider!=='codex')} on:click={()=>apply(true)}>{$t('Check connection','Bağlantıyı kontrol et')}</button>{/if}
  <button class="primary" disabled={!valid||working} on:click={()=>apply(false)}>{provider==='rules'?$t('Disconnect','Bağlantıları kapat'):$t('Use in chat','Sohbette kullan')}</button>
  </div>
 </div>
</dialog>

<style>
.row,.presets{display:flex;gap:10px;flex-wrap:wrap}
.row label{flex:1 1 130px;min-width:0;margin:0}
select{width:100%;font-weight:400}
.presets button{font-size:12px;padding:5px 9px;min-height:30px}
.presets button[aria-pressed=true]{background:var(--wash);border-color:var(--blue);color:var(--blue)}
.connections{width:min(780px,96vw);padding:0;border:1px solid var(--line);border-radius:7px;max-height:94dvh;overscroll-behavior:contain}
.heading,.foot,.budget,.actions{display:flex;align-items:center;justify-content:space-between;gap:12px}
.connections[open]{display:flex;flex-direction:column;overflow:hidden}
.columns{overflow-y:auto;overscroll-behavior:contain}
.heading,.foot{background:white;flex-shrink:0}
.heading{padding:18px 22px;border-bottom:1px solid var(--line)}
.heading h2{margin:0;font-size:24px;letter-spacing:-.9px}
.close{border:0;padding:5px;min-height:30px}
.columns{display:grid;grid-template-columns:200px minmax(0,1fr)}
.choices{background:var(--soft);padding:12px;border-right:1px solid var(--line)}
.choices button{display:block;color:var(--ink);text-align:left;width:100%;margin-bottom:4px;border:0;border-left:3px solid transparent;border-radius:0;background:transparent;padding:13px 10px}
.choices span,.budget span,.foot span{display:block;font-size:12px;font-weight:400;color:var(--muted);margin-top:3px}
.choices button[aria-pressed=true],.choices button:hover{background:white;color:var(--blue);border-left-color:var(--blue)}
.editor{padding:18px 24px;min-width:0}
h3{margin:0;font-size:19px;letter-spacing:-.5px}
.editor p{font-size:14px;margin:6px 0 10px}
.editor .note{font-size:13px;margin-bottom:4px;overflow-wrap:anywhere}
.budget{font-size:14px;border-top:1px solid var(--line);padding:14px 0}


.budget{padding:8px 0;margin-top:9px}
label{display:flex;font-weight:550;margin:9px 0}
input{width:100%;font-weight:400}
.budget label{margin:0;display:block}
.budget input{width:74px;font-weight:600;color:var(--blue);font-size:18px}
.status{margin-top:15px;background:var(--wash);border-left:3px solid var(--blue);padding:12px;color:var(--blue);font-size:14px;overflow-wrap:anywhere}
.status.problem{color:var(--ink);background:var(--soft);border-color:var(--ink)}
.forget{color:var(--blue);padding:8px 0;border:0;font-size:13px}
.foot{padding:16px 22px;border-top:1px solid var(--line)}
.foot span{max-width:205px}
.actions{gap:8px;flex-wrap:wrap}
@media(max-width:670px){
 .heading,.foot,.editor{padding:13px 16px}.columns{display:block}
 .choices{display:grid;grid-template-columns:1fr 1fr;padding:6px;gap:4px;border-right:0}
 .choices button{margin:0;padding:8px 5px;font-size:13px}
 .choices span{display:none}
 .foot{flex-wrap:wrap;gap:8px}.foot span{max-width:none}.actions{width:100%}
 .actions button{padding:6px;font-size:13px;flex:1}
 .editor p{margin:8px 0}.editor input{font-size:16px}
}
</style>
