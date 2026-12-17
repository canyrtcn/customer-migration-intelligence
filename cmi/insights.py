"""Compute explanations from a pinned snapshot. Never trust numbers from the client."""
import re
from .analytics import D, month, STATES
from .assistant import normalize, intent
from .ingest import check

LABELS = ['yüksek aktif', 'aktif', 'soğuyan', 'hareketsiz']
MONTHS = 'Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık'.split()


def fmt(n, digits=2):
    return f'{n:.{digits}f}'.replace('.', ',')


def pct(p):
    return '%' + fmt(100*p) if p is not None else 'hesaplanamadı'


def name(d):
    return f'{MONTHS[d.month-1]} {d.year}'


def cohort(data, date, ctx):
    cutoff = D.fromisoformat(date)
    lookup = {(a,b):n for a,b,n in data['cohorts']}
    starts = sorted(a for a,b in lookup if a==b and month(D.fromisoformat(a))<=cutoff)
    reading = ('Her satır ilk alışverişini aynı ayda gördüğümüz kişileri gösterir. Grup, başlangıçtaki kişi sayısıdır. '
               '+1 bir sonraki ayı, +2 ondan sonraki ayı gösterir. Her sütunda payda aynı kalır. '
               'Bir kişi ara verip geri dönebilir. Çizgi eksik takibi, %0 ise takipte alışveriş görülmediğini anlatır.')
    if not starts:
        return dict(read='Bu kesitte tam gözlemlenmiş bir başlangıç ayı yok.',axes=reading)
    key=ctx.first or starts[0]
    check(key in starts,'Kohort bu kesitte yok')
    first=D.fromisoformat(key)
    follow=month(first,ctx.offset)
    size=lookup[key,key]
    tag=f'{name(first)} · +{ctx.offset}'
    if month(follow)>cutoff or any(str(first)<end and str(month(follow))>start for start,end in data['policy']['gaps']):
        return dict(read=f'{tag} için takip eksik. Burada sıfır oranı çıkarılamaz.',axes=reading)
    n=lookup.get((key,str(follow)),0)
    value=f'{name(first)} grubundaki {size} kişiden {n} kişi {name(follow)} ayında yeniden alışveriş yaptı ({pct(n/size)}).'
    reading+=f'\n\nSeçili hücre · {name(first)} satırı, +{ctx.offset} sütunu. {value}'
    facts=dict(read=value,axes=reading,math=f'{tag} için o ay alışveriş yapan farklı kişi sayısını başlangıç grubuna böleriz. {n} ÷ {size} × 100 = {pct(n/size)}. Aynı ayda ikinci alışveriş kişiyi iki kez saydırmaz.',
               infer=value+' Bu oran yalnız o ayı anlatır. Geri kalan kişiler daha sonra geri dönebilir.',
               next='Aynı +ay sütunundaki grupları karşılaştırın. Sezon, kampanya ve grup büyüklüğü farklarını ayrıca inceleyin.')
    prior=month(follow,-1)
    if ctx.offset>1:
        prev=lookup.get((key,str(prior)),0)
        difference=(n-prev)/size*100
        facts['infer']=(value+f' Bir önceki takip ayında {prev} kişi vardı. Oran farkı {fmt(difference)} yüzde puan. İki ayda alışveriş yapan kişiler farklı olabilir.')
    if size<30:
        facts['infer']+=f' Grup küçük. Tek kişi oranı {fmt(100/size)} yüzde puan değiştirir.'
    return facts


def movements(data, m, ctx):
    p=data['policy']
    facts=dict(axes=('Matriste satır önceki ayın, sütun bu ayın grubudur. Kalın bağlantı daha çok kişiyi gösterir. '
                     '× bu ayda mümkün olmayan geçiş, çizgi ise oran hesaplamak için kimse bulunmadığı anlamına gelir.\n\n'
                     'Geçiş tablosunda her satır bir yol. Kişi bu yolu izleyenlerin sayısı, payda aynı başlangıçtan çıkanların toplamı. Oran bu ikisinin bölümüdür.'),
        next='Hareketsizliğe geçenleri ve geri dönenleri ayrı izleyin. Aynı ayı farklı başlangıç gruplarında karşılaştırın.',
        segments=f"Son alışverişten bu yana en çok {p['active']} gün geçtiyse kişi aktiftir. Sıklık ve net tutar eşiklerini birlikte aşan veya karşılayanlar H, diğerleri A olur. {p['active']+1}–90 gün C, 90 günün üzeri D grubudur.")
    if not m.get('matrix'):
        facts['read']='Bu kesitte önceki ayla karşılaştırma yapılamıyor. Art arda iki tam kesit seçin.'
        return facts
    k=m['kpi']
    mat=m['matrix']
    net=k['delta'][3]
    change=f'{abs(net)} kişi '+('arttı' if net>0 else 'azaldı') if net else 'değişmedi'
    ret=f"{k['returning']} kişi aktifliğe döndü" if k['denominators'][3] else 'geri dönüş oranı için başlangıç grubu yok'
    facts['read']=f"{k['paired']} kişi iki ayda da izlendi. {k['entering_d']} kişi hareketsiz gruba geçti, {ret}. Hareketsiz sayı {change}."
    facts['math']=(f"D’den H ve A’ya geçenleri toplarız. ({mat[3][0]} + {mat[3][1]}) ÷ {k['denominators'][3]} = {pct(k['return_rate'])}."
                   if k['denominators'][3] else 'Önceki ayda izlenebilir D müşterisi yok. Sıfıra bölme yapılamaz.')
    facts['returns']=facts['math']+' Payda önceki ay hareketsiz olup bu ay da izlenebilen kişilerdir.'
    facts['infer']=facts['read']+' Hareketsizlik, müşterinin ilişkiyi sonlandırdığını kanıtlamaz.'
    if ctx.view=='report':
        facts['read']+=f" İlk kez görülen {sum(m['flow']['new'])} kişi ayrı tutuldu."
    if ctx.selected:
        i,j=map(STATES.index,ctx.selected)
        n=mat[i][j]
        den=k['denominators'][i]
        if den:
            facts['read']=f"Önceki ay {LABELS[i]} grubunda izlenen {den} kişiden {n} kişi bu ay {LABELS[j]} grubunda ({pct(n/den)})."
            facts['infer']=facts['read']+(' Aynı grupta kaldılar. Bu, tutarların değişmediğini göstermez.' if i==j and n else ' Bu geçişin nedenini anlamak için önceki alışveriş zamanlarına bakın.')
            facts['math']=f'Bu satırda {n} ÷ {den} × 100 = {pct(n/den)}. Filtre paydadan başka hedefleri çıkarmaz.'
            if not p['late'] and ctx.selected in ('HD','AD','DC'):
                facts['read']=facts['infer']='Bu geçiş mevcut gün sınırlarıyla tek ayda oluşamaz. × işareti bu kuralı gösterir.'
        else:
            facts['read']=facts['infer']=facts['math']='Seçili başlangıç grubunda eşleşen kişi yok. Oran hesaplanamaz.'
        facts['axes']+=f"\n\nSeçiminiz · {STATES[i]} ({LABELS[i]}) satırı ve {STATES[j]} ({LABELS[j]}) sütunu. "+facts['read']
    return facts


def models(data,ctx):
    binary=ctx.task=='inactivity'
    task=data['models'].get(ctx.task)
    if not task or not task.get('candidate'):
        return dict(read='Bu görevde güvenilir bir karşılaştırma için yeterli gözlem yok. En az 21 kesit, tam kapsam ve yeterli örnek gerekir.')
    a,b=task['candidate'],task['reference']
    rows=[r for r in task['detail'] if r['model']==a]
    check(not ctx.period or any(r['t']==ctx.period for r in rows),'Ay bu deneyde yok')
    r=next((r for r in rows if r['t']==ctx.period),rows[0] if rows else None)
    wins=3 if binary else 4
    check_passed=task['passed'] and not data['models'].get('exploratory')
    references=['Oran','R','R bant'] if binary else ['Stok','Genel']
    enough=b and all(task[part][method] is not None for part in ('validation','test') for method in references+[a])
    comp=(f'{a} modeli, {b} karşısında {len(rows)} test ayının {task["wins"]} tanesinde daha düşük hata verdi. '
          f'En az {wins} ay ve tüm referanslardan daha düşük doğrulama ve test ortalaması gerekir.'
          if enough else 'Eksik karşılaştırma nedeniyle sonuç doğrulanamaz.')
    comp+=(' Ölçütler bu veri için karşılandı.' if check_passed else ' Yalnız keşif için kullanın.')
    facts=dict(infer=comp,decision=comp,next='Aynı yöntemi, model seçiminde kullanılmamış daha yeni bir dönemde sınayın.',
       axes='Üst tabloda her satır bir yöntem. Doğrulama seçim için, son test ayrılmış aylar içindir. '+
       ('Altta satırlar benzer riskteki kişileri gruplar. Tahmin modelin ortalaması, gerçekleşen ise izleyen 60 gün boyunca alışveriş yapmayanların payıdır.' if binary else 'Aşağıda her satır bir müşteri grubudur. Beklenen kişi sayısı olasılıklar toplamı, gözlenen ise aynı başlangıç grubunda sayılan kişi sayısıdır.'))
    facts['axes']+=('\n\nAP, yüksek riskli kişileri bulma başarısını özetler. Lift, seçilen risk listesinde alışveriş yapmayanların oranının genel orana göre kaç kat olduğunu gösterir.' if binary else
                    '\n\nMAE grup başına ortalama kişi farkı, TV doğru dağılıma ulaşmak için yer değiştirmesi gereken paydır. İkisinde de düşük değer daha iyidir.')
    if not r or r['loss'] is None:
        facts['read']=comp
        return facts
    if not binary:
        check(ctx.band is None,'Bu görevde risk aralığı yok')
        i=max(range(4),key=lambda j:abs(r['actual'][j]-r['counts'][j]))
        facts['read']=f"{r['n']} kişide en büyük sayı farkı {LABELS[i]} grubunda. Bir sonraki ay için {fmt(r['counts'][i])} kişi beklendi, {int(r['actual'][i])} kişi gözlendi. Yeni gelenler bu karşılaştırmaya girmez."
        facts['math']=f"Her grubun tahmin ve gerçek kişi sayısı farkını {r['n']} kişiye böleriz. Dört farkın kareleri toplamı {fmt(r['loss'],6)}. Sıfır payların tam eşleşmesi demektir."
        return facts
    n,guess,actual=r['n'],r['avg'],r['rate']
    if ctx.band is not None:
        n,guess,actual=r['bands'][ctx.band]
    if n:
        diff=100*(guess-actual)
        expression=fmt(abs(diff))+' yüzde puan '+('yüksek' if diff>0 else 'düşük') if abs(diff)>=.005 else 'gözlemle aynı düzeyde'
        facts['read']=f'{n} kişiden {round(n*actual)} kişi 60 gün alışveriş yapmadı. Tahmin {pct(guess)}, gerçekleşen {pct(actual)}. Tahmin {expression}.'
        if n<30:
            facts['read']+=f' Tek kişi oranı {fmt(100/n)} yüzde puan değiştirebilir. Bu küçük gruptan genelleme yapmayın.'
        facts['math']=f'{round(n*actual)} ÷ {n} × 100 = {pct(actual)}. Tahmin farkı {pct(guess)} − {pct(actual)} ≈ {fmt(diff)} yüzde puan.'
    else:
        facts['read']=facts['math']='Bu aralığa düşen kişi yok. Tahmin ve gözlenen oran bu nedenle boş.'
    facts['brier']=f"Aylık Brier {fmt(r['loss'],6)}. Kişi başına olasılık ile 0 veya 1 sonucunun farkı kareye alınır, {r['n']} kişide ortalaması hesaplanır. Düşük değer iyidir. Yüzde hata olarak okunmaz."
    facts['auc']=('Bu ay iki sonuç sınıfı birlikte gözlenmediği için ROC-AUC hesaplanamaz.' if r['auc'] is None else
            f"ROC-AUC {fmt(r['auc'])}. Alışveriş yapmayan biriyle yapan biri karşılaştırıldığında model, yaklaşık 100 çiftin {round(100*r['auc'])} tanesinde yapmayana daha yüksek risk verir. Eşit puan yarım sayılır.")
    if r.get('lift') is not None:
        facts['lift']=f"En yüksek riskli {r['k']} kişide hareketsizlik oranı {pct(r['precision'])}, tüm grupta {pct(r['rate'])}. İlk oranı ikinciye bölünce Lift {fmt(r['lift'])} kat olur. Eşit puanlar sınırda orantılı sayılır."
    else:
        facts['lift']='İki sonuç sınıfı birlikte gözlenmediği için bu ay Lift raporlanmıyor.'
    if ctx.band is not None:
        facts['axes']+=f"\n\nSeçili satır · %{20*ctx.band}–{20*(ctx.band+1)}. "+facts['read']
        facts['infer']=facts['read']+' Diğer risk aralıklarında farkın aynı yönde olup olmadığını inceleyin.'
    return facts


def intent_key(text):
    t=normalize(text)
    for key,pattern in [
        ('axes',r'rows?|columns?|axes|satir|sutun|kolon|tabloyu|eksen|nasil oku'),
        ('auc',r'roc|auc'),('brier',r'brier'),('lift',r'lift|risk listesi'),
        ('decision',r'trust|decision|basarili|neden.*(gec|dogrula|kabul)|hangisi daha iyi|guvenebilir|kabul edildi'),
        ('math',r'calculat|denominator|math|formul|hesaplan|matematik|payda|nasil bul|yuzde puan'),
        ('returns',r'return rate|reactivat|geri donus'),('segments',r'what are the groups|segments|gruplar ne|segmentler|h ve a'),
        ('next',r'next|neye bak|sonraki adim|ne yap|inceleyeyim|ne oner'),
        ('infer',r'infer|interpret|takeaway|conclu|insight|cikarim|neden boyle|ne sonuc|yorumla|sonuc cikar|nasil yorum|onemli|ne anlama|peki neden'),
        ('read',r'explain|summari|compare|how many|what happened|group grew|analy[sz]e|analiz et|analiz yap|analiz ettir|bunu incele|bu ne\b|ozetle|acikla|anlat|ne demek|ne gor|ne ifade|bu hucre|bu ay|bu oran|kac kisi|kalibrasyon|ne oldu|karsilastir')
    ]:
        if re.search(pattern,t):return key


def describe(data, text, date, run, ctx, force=False, *, language='tr'):
    if intent(text)=='denied':return None
    key=intent_key(text)
    if not key and not force:return None
    m=next((r for r in data['months'] if r['t']==date),None)
    check(m,'Tarih')
    dates=[date]
    if ctx.view=='models' and ctx.period:dates=[ctx.period]
    if ctx.view=='cohort' and ctx.first:
        first=D.fromisoformat(ctx.first)
        dates=[ctx.first,str(month(first,ctx.offset))]
    from . import english
    en=language=='en'
    months=english.MONTHS if en else MONTHS
    labels=[normalize(months[D.fromisoformat(d).month-1]) for d in dates]
    t=normalize(text)
    # "aralık" also means a range, especially in a calibration question.
    if ctx.view=='models':t=re.sub(r'\baralik\b(?!\s+\d{4})','',t)
    if (any(not any(d.startswith(token) for d in dates) for token in re.findall(r'\b\d{4}-\d\d(?:-\d\d)?\b',t))
        or any(re.search(r'\b'+normalize(word)+r'\b',t) and not any(normalize(word) in label for label in labels) for word in months if not (en and word=='May' and 'may ' in t and not re.search(r'\bmay \d{4}',t)))):
        return dict(action='clarify',message='Select the requested month or cell before asking about it.' if en else 'Sorduğunuz ay seçili değil. İlgili ayı veya hücreyi seçip tekrar sorun.',evidence=' · '.join(dates))
    evidence=f'{run} / {date}'
    if en:
        facts=english.facts_for(data,m,ctx)
        if ctx.view=='cohort' and ctx.first:evidence+=f' / {ctx.first[:7]} +{ctx.offset}'
        if ctx.view=='models':
            evidence=f"{run} / {ctx.task} / {ctx.period or 'test'}"
            if ctx.band is not None:evidence+=f' / {20*ctx.band}–{20*(ctx.band+1)}%'
        if ctx.selected:evidence+=' / '+ctx.selected
    elif ctx.view=='cohort':
        facts=cohort(data,date,ctx)
        if ctx.first:evidence+=f' / {ctx.first[:7]} +{ctx.offset}'
    elif ctx.view=='models':
        facts=models(data,ctx)
        evidence=f"{run} / {'Hareketsizlik' if ctx.task=='inactivity' else 'Dağılım'} / {ctx.period or 'test'}"
        if ctx.band is not None:evidence+=f' / %{20*ctx.band}–{20*(ctx.band+1)}'
    elif ctx.view=='sources':
        q=data['quality'].get('rows',data['quality'])
        facts=dict(read=f"Eksik kimlik nedeniyle {q.get('missing_id',0)} satır ayrıldı. {data['policy']['late']} geç kayıt ve {len(data['policy']['gaps'])} veri boşluğu var.",
                   axes='Sol sütun kontrolü, sağ sütun sonucunu gösterir. Satır sayısı ile müşteri sayısı farklıdır. Aynı müşterinin birçok işlemi olabilir.',
                   infer='Eksik kimliklerin belirli bir dönemde yoğunlaşıp yoğunlaşmadığına bakın. Eksik kayıtlar segment paylarını etkileyebilir.',
                   math='Satışların tutarı ile negatif iadeler toplanır. Kimliği olmayanlar ve tamamlanmamış işlemler ayrı tutulur.')
    else:
        facts=movements(data,m,ctx)
        if ctx.selected:evidence+=' / '+ctx.selected
    if not key:key='read'
    if key not in facts and key in ('auc','brier','lift') and not force:
        return dict(action='clarify',message='Choose a 60-day inactivity test month in Experiments for this metric.' if en else 'Bu ölçü için Deneyler bölümündeki 60 gün alışveriş yapmama analizinden bir test ayı seçin.',evidence=evidence)
    if key not in facts:key='read'
    return dict(action='explain',message=facts[key],evidence=evidence,facts=facts,focus=key)
