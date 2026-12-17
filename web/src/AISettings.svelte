<script lang="ts">
 import {tick} from 'svelte'
 import Icon from './Icon.svelte'
 export let state:any
 export let api:(path:string, body:any)=>Promise<any>
 export let saved:(delta:any)=>void
 let dialog:HTMLDialogElement
 let provider='codex',secret='',model='',message='',problem=''
 let limit=1,port=11434,working=false
 const options=[
   ['codex','ChatGPT · Codex','Mevcut oturum'],
   ['openai','OpenAI API','API anahtarı'],
   ['local','Yerel model','Bu bilgisayar'],
   ['rules','Yerel açıklama','Çevrimdışı']
 ]
 $: info=state.ai
 $: remote=provider==='openai'||provider==='codex'
 $: reuse=provider==='openai'&&!!info.api_model&&!secret.trim()&&model.trim()===info.api_model
 $: blocked=remote&&(!info.ceiling||info.used>=info.ceiling)
 $: valid=(!remote||(!blocked&&Number.isInteger(limit)&&limit>info.used&&limit<=info.ceiling))
    &&(provider!=='openai'||reuse||(secret.trim().length>0&&model.trim().length>0))
    &&(provider!=='local'||(model.trim().length>0&&Number.isInteger(port)&&port>=1024&&port<=65535))
 function clear(){message='';problem=''}
 function select(p:string){
    clear();secret='';provider=p
    model=p==='openai'?info.api_model??'':p==='local'?state.local_model??'':''
    port=Number(info.port)||11434
    limit=Math.min(info.ceiling,Math.max(info.used+1,info.limit))
 }
 export function open(){
    select(info.provider==='rules'?'codex':info.provider)
    dialog.showModal()
 }
 async function apply(test:boolean){
    if(working||(!valid&&!(test&&provider==='codex')))return
    clear();working=true
    const data:any={provider}
    if(remote&&!test)data.limit=limit
    if(provider==='openai'){
      if(reuse)data.reuse_revision=info.revision
      else data.key=secret.trim()
      data.model=model.trim()
    }
    if(provider==='local'){data.port=port;data.model=model.trim()}
    try{
      const result=await api(test?'/api/ai/check':'/api/ai/configure',data)
      if(test){message=result.message;return}
      secret='';dialog.close();saved(result)
    }catch(e:any){problem=e.message}
    finally{working=false}
 }
</script>

<dialog class="connections" bind:this={dialog} aria-labelledby="ai-title" on:cancel={e=>{if(working)e.preventDefault()}} on:close={()=>{secret='';clear()}}>
 <div class="heading">
  <h2 id="ai-title">AI Ayarları</h2>
  <button class="close" disabled={working} aria-label="Ayarları kapat" on:click={()=>dialog.close()}><Icon name="close"/></button>
 </div>
 <div class="columns">
  <div class="choices" role="group" aria-label="Sohbet bağlantısı">
   {#each options as option}
    <button aria-pressed={provider===option[0]} aria-label={option[1]} disabled={working} on:click={()=>select(option[0])}>
     {option[1]}<span>{option[2]}</span>
    </button>
   {/each}
  </div>
  <div class="editor">
   {#if provider==='codex'}
    <h3>ChatGPT oturumunu kullan</h3>
    <p>Codex istemcinizdeki ChatGPT oturumuna bağlanır. API anahtarı gerekmez. Her mesaj abonelik kotanızdan düşebilir.</p>
    <div class="detail">Model <b>{state.providers.codex} · {state.codex_effort}</b></div>
   {:else if provider==='openai'}
    <h3>OpenAI API bağlantısı</h3>
    <p>ChatGPT aboneliğinden ayrı ücretlendirilebilir. Modelin yapılandırılmış yanıtları desteklemesi gerekir.</p>
    <label>API anahtarı<input type="password" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder={reuse?'Mevcut anahtar bu oturumda kullanılacak':'sk-…'} maxlength="480" bind:value={secret} disabled={working} on:input={clear}/></label>
    <label>Model kimliği<input bind:value={model} placeholder="Hesabınızdaki model kimliği" maxlength="96" autocomplete="off" spellcheck="false" disabled={working} on:input={clear}/></label>
    <p class="note">Anahtar yalnızca uygulama belleğinde kalır ve sadece api.openai.com adresine gönderilir. Kontrol, model erişimini sorgular.</p>
   {:else if provider==='local'}
    <h3>Yerel model sunucusu</h3>
    <p>Çalışan, OpenAI uyumlu bir sunucu gerekir. Model sorunuza uygun açıklamayı veya işlemi seçer. Tablolar gönderilmez.</p>
    <label>Port<input type="number" min="1024" max="65535" bind:value={port} disabled={working} on:input={clear}/></label>
    <label>Yerel model kimliği<input bind:value={model} placeholder="Sunucudaki model adı" autocomplete="off" maxlength="96" disabled={working} on:input={clear}/></label>
    <p class="note">127.0.0.1:{port||'…'} · Kontrol /v1/models listesini okur. Sohbet için /v1/chat/completions ve araç çağrıları gerekir.</p>
   {:else}
    <h3>Bağlantısız çalış</h3>
    <p>Hesaplanan sonuçlar, formüller ve önerilen sorular cihazda çalışır. Dil modeli kullanılmaz.</p>
    <p>Bu seçimi uyguladığınızda oturumdaki API anahtarı ve model ayarları silinir. Codex hesabınız açık kalır.</p>
   {/if}
   {#if remote}
    {#if blocked}
     <div class="status">{info.ceiling?'Oturumun dış istek sınırı doldu.':'CMI_LIVE_REQUESTS=0 ile dış bağlantılar kapatılmış. Bu ayarı değiştirmek için başlatma yapılandırmasını kontrol edin.'}</div>
    {:else}
     <div class="budget">
      <label for="ai-limit">Oturum istek sınırı<span>{info.used} kullanıldı · En fazla {info.ceiling}</span></label>
      <input id="ai-limit" type="number" min={info.used+1} max={info.ceiling} bind:value={limit} disabled={working}/>
     </div>
     <p class="note">Sohbet ve grafik önerileri aynı sınırı paylaşır. Her mesaj için onayınız istenir. Bağlantı kontrolü model çalıştırmaz.</p>
    {/if}
    {#if ['demo','uci'].includes(state.run)}<p class="note">Dış yorum yalnız hazır demo ve UCI örneğinde kullanılabilir.</p>{:else}<div class="status">Bu veri sürümü dış yoruma kapalı. Hazır demo veya UCI örneğine geçin.</div>{/if}
   {/if}
   {#if info.api_model&&provider!=='rules'}
    <button class="forget" disabled={working} on:click={async()=>{select('rules');await tick();apply(false)}}>Kayıtlı anahtarı bellekten sil</button>
   {/if}
   {#if working}<div class="status" role="status">Bağlantı ayarları kontrol ediliyor…</div>
   {:else if problem}<div class="status problem" role="alert">{problem}</div>
   {:else if message}<div class="status" role="status">{message}</div>{/if}
  </div>
 </div>
 <div class="foot">
  <span>Bu ayarlar uygulama kapanana kadar geçerli.</span>
  <div class="actions">
  {#if provider!=='rules'}<button disabled={working||(!valid&&provider!=='codex')} on:click={()=>apply(true)}>Bağlantıyı kontrol et</button>{/if}
  <button class="primary" disabled={!valid||working} on:click={()=>apply(false)}>{provider==='rules'?'Bağlantıları kapat':'Sohbette kullan'}</button>
  </div>
 </div>
</dialog>

<style>
.connections{width:min(740px,96vw);padding:0;border:1px solid var(--line);border-radius:7px;max-height:94dvh;overscroll-behavior:contain}
.heading,.foot,.detail,.budget,.actions{display:flex;align-items:center;justify-content:space-between;gap:12px}
.heading{padding:18px 22px;border-bottom:1px solid var(--line)}
.heading h2{margin:0;font-size:24px;letter-spacing:-.9px}
.close{border:0;padding:5px;min-height:30px}
.columns{display:grid;grid-template-columns:200px minmax(0,1fr)}
.choices{background:var(--soft);padding:12px;border-right:1px solid var(--line)}
.choices button{display:block;color:var(--ink);text-align:left;width:100%;margin-bottom:4px;border:0;border-left:3px solid transparent;border-radius:0;background:transparent;padding:13px 10px}
.choices span,.budget span,.foot span{display:block;font-size:12px;font-weight:400;color:var(--muted);margin-top:3px}
.choices button[aria-pressed=true],.choices button:hover{background:white;color:var(--blue);border-left-color:var(--blue)}
.editor{padding:23px 26px;min-width:0}
h3{margin:0;font-size:19px;letter-spacing:-.5px}
.editor p{font-size:14px;margin:10px 0 16px}
.editor .note{font-size:13px;margin-bottom:4px;overflow-wrap:anywhere}
.detail,.budget{font-size:14px;border-top:1px solid var(--line);padding:14px 0}
.detail{color:var(--muted);flex-wrap:wrap}
.detail b{color:var(--ink)}
.budget{padding-bottom:0;margin-top:15px}
label{display:flex;font-weight:550;margin:12px 0}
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
 .detail{gap:6px}.editor p{margin:8px 0}.editor input{font-size:16px}
}
</style>
