import {derived,writable} from 'svelte/store'

export const lang=writable(document.documentElement.lang==='tr'?'tr':'en')
export const locale=derived(lang,l=>l==='tr'?'tr-TR':'en-US')
export const t=derived(lang,l=>(english:string,turkish:string)=>l==='tr'?turkish:english)
export const percent=derived(lang,l=>(n:string|number)=>l==='tr'?'%'+n:n+'%')

const messages:Record<string,string>={
 'API anahtarı reddedildi.':'API key rejected. Check the provider and key.',
 'Bu model için erişim izni yok.':'Your account cannot access this model.',
 'Model bulunamadı. Model kimliğini kontrol edin.':'Model not found. Check its ID.',
 'İstek sınırı veya API bakiyesi yetersiz.':'Check your rate limit and API balance.',
 'Model bu yanıt biçimini kabul etmedi.':'This model rejected the response format. Choose a model with structured output.',
 'Model listesi alınamadı. Kimliği elle girebilirsiniz.':'Model list unavailable. Enter a model ID manually.',
 'Model kimliğini kontrol edin.':'Check the model ID.',
 'OpenAI model kimliğini ve API anahtarı biçimini kontrol edin.':'Check the OpenAI model ID and key format.',
 'OpenCode Go API anahtarını kontrol edin.':'Check the OpenCode Go key format.',
 'Go kotası denetlenemedi veya sınıra yaklaşıldı.':'Go usage could not be verified or a usage window is nearly full. No generation was sent.',
 'Model Go listesinde yok.':'Model not found in the Go catalog.',
 'Go anahtarı ve model listesi kontrol edildi. Üretim isteği yapılmadı.':'Go key and catalog checked. No generation requested.',
 'Model yanıtı doğrulanamadı. Soruyu yeniden ifade edin.':'The generated answer failed verification. Try rephrasing your question.',
 'API yanıtı analiz biçimiyle uyumlu değil.':'The provider returned an invalid analysis format.',
 'ChatGPT oturumu açık. Model yanıtı ve hesap kotası sınanmadı.':'ChatGPT sign-in confirmed. Generation and quota have not been tested.',
 'Anahtar ve model erişimi doğrulandı. Üretim isteği yapılmadı.':'Key and model access verified. No generation requested.',
 'Model yerel listede bulundu. Araç çağrıları sınanmadı.':'Local model found. Tool calling has not been tested.',
 'Model, yerel sunucunun model listesinde yok.':'Model missing from the local server catalog.',
 'Yerel modele ulaşılamadı. Sunucuyu ve portu kontrol edin.':'Local model unreachable. Check the server and port.',
 'ChatGPT oturumu bulunamadı. Terminalde codex login çalıştırın.':'No ChatGPT session found. Run codex login in a terminal.',
 'Codex yanıt vermedi. Oturum, model erişimi ve kotayı kontrol edin.':'Codex failed. Check sign-in, model access, reasoning level and quota.',
 'Codex zaman aşımına uğradı. İstek tekrarlanmadı.':'Codex timed out. No automatic retry.',
 'İstemci yok':'Client missing. Install the selected client and check PATH.',
 'AI ayarları değişti. Sayfayı yenileyin.':'AI settings changed. Refresh this page.',
 'Bu oturumda dış istek izni kalmadı.':'Session limit reached. Review AI settings.',
 'Dosya yolu, anahtar veya özel bilgi yazmayın.':'Remove file paths, credentials and private information.',
 'Bu istek izin dışı. Kişisel veri veya komut göndermeyin.':'Request blocked. Remove private data and commands.',
 'Bağlantı zaman aşımına uğradı. Otomatik tekrar yapılmadı.':'Connection timed out. No automatic retry.',
 'Model sunucusuna ulaşılamadı veya geçersiz yanıt alındı.':'Model server unreachable or response invalid.',
 'API yanıtı tamamlanmadı. Otomatik tekrar yapılmadı.':'Incomplete API response. No automatic retry.',
 'Bu soru için seçili analizde uygun bir bulgu bulunamadı.':'No relevant evidence in the selected analysis.',
 'Sürüm değişti':'The data version changed. Refresh the page.',
 'Eski sürüm':'This version is stale. Refresh the page.'
}
export function serverText(msg:string,language:string){
 if(language==='tr')return msg
 return messages[msg]??'Request unsuccessful. Check the selected operation, inputs and permissions.'
}
