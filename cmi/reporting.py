"""Build an auditable decision brief from an immutable dataset snapshot."""

from datetime import date, timedelta
import io
import json
import re

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill

from .assistant import clean_comment
from .ingest import PublicError, check

GROUPS = {
    'en': ('Highly active','Active','Cooling','Dormant'),
    'tr': ('Yüksek aktif','Aktif','Soğuyan','Hareketsiz'),
}
SECTIONS = ('summary','findings','actions','limits')
TITLE = {
    'en': ('Executive summary','What the data shows','Recommendations','Limits and checks'),
    'tr': ('Yönetici özeti','Bulgular','AI önerileri','Sınırlar ve kontroller'),
}


def snapshot(data, run, at, language):
    m=next((item for item in data['months'] if item['t']==at),None)
    check(m is not None,'Kesit tarihi bulunamadı.')
    prior=next((item for item in data['months'] if item['t']==m.get('origin')),None)
    en=language=='en'
    kpi=m.get('kpi') or {}
    present=bool(m.get('stock'))
    before=prior.get('stock') if prior and kpi else None
    groups=GROUPS[language]
    segments=[dict(group=name,current=m['stock'][i] if present else None,
                   previous=before[i] if before else None,
                   change=kpi['delta'][i] if kpi else None)
              for i,name in enumerate(groups)]
    matrix=m.get('matrix') if kpi else None
    returns=kpi.get('returning')
    denominator=kpi['denominators'][3] if kpi else None
    metrics=dict(customers=sum(m['stock']) if present else None,entering_d=kpi.get('entering_d'),
                 first_seen=sum(m['flow']['new']) if kpi and m.get('flow') else None,reactivated=returns,
                 return_rate=returns/denominator if denominator else None,return_denominator=denominator)
    models=data.get('models',{})
    evaluation=[]
    cutoff=date.fromisoformat(at)
    for key in ('migration','inactivity'):
        task=models.get(key)
        if not task or not task.get('candidate'):
            continue
        candidate=task['candidate']
        rows=[r for r in task.get('detail',[]) if r.get('model')==candidate]
        if not rows:
            continue
        mature=all(date.fromisoformat(r['end'])<=cutoff if key=='migration'
                   else date.fromisoformat(r['t'])+timedelta(days=60)<=cutoff for r in rows)
        evaluation.append(dict(task=key,candidate=candidate,reference=task.get('reference'),
                               ready=mature,passed=bool(task.get('passed') and not models.get('exploratory')) if mature else None,
                               wins=task.get('wins') if mature else None,months=len(rows),
                               candidate_loss=task.get('test',{}).get(candidate) if mature else None,
                               reference_loss=task.get('test',{}).get(task.get('reference')) if mature else None))

    policy=data['policy']
    quality=dict(late=policy['late'],gaps=len(policy['gaps']),unknown=m.get('unknown',0))
    actions=[]
    def action(priority,owner,step,checklist):
        actions.append(dict(priority=priority,owner=owner,step=step,check=checklist))
    if quality['late'] or quality['gaps'] or quality['unknown'] or not matrix:
        action('First' if en else 'Önce','Data quality' if en else 'Veri kalitesi',
               'Reconcile missing periods and late events before targeting customers.' if en else
               'Müşterilere yönelik işlemden önce eksik dönemleri ve geç olayları mutabakatla kontrol edin.',
               'Compare event coverage and final publication dates.' if en else 'Olay kapsamını ve kesinleşme tarihlerini karşılaştırın.')
    if kpi.get('entering_d',0):
        action('Next' if en else 'Sonra','Customer analytics' if en else 'Müşteri analitiği',
               'Review the paths into dormancy. Test a small outreach pilot with eligible customers.' if en else
               'Hareketsizliğe giden geçişleri inceleyin. Uygun müşterilerle küçük bir iletişim pilotu tasarlayın.',
               'Use a holdout group and measure incremental return, cost and opt-outs.' if en else
               'Kontrol grubu ayırın. Ek geri dönüşü, maliyeti ve iletişimden çıkışları ölçün.')
    if returns:
        action('Next' if en else 'Sonra','Retention' if en else 'Müşteri tutundurma',
               'Compare reactivated customers with those who stayed dormant.' if en else
               'Yeniden etkinleşenlerle hareketsiz kalanları karşılaştırın.',
               'Use comparable eligibility and follow-up windows. Treat differences as descriptive.' if en else
               'Uygunluk ve takip pencerelerini eşitleyin. Farkları betimleyici bulgu olarak okuyun.')
    action('Monitor' if en else 'İzle','Analytics' if en else 'Analitik',
           'Review the same outcomes at the next monthly cutoff and verify model performance on new periods.' if en else
           'Sonraki aylık kesitte aynı sonuçları izleyin. Model başarısını yeni dönemlerde doğrulayın.',
           'Check data freshness, the starting group size and forecast error against baselines.' if en else
           'Veri güncelliğini, başlangıç grubunu ve baz yöntemlere göre tahmin hatasını kontrol edin.')

    return dict(run=run,date=at,previous_date=prior['t'] if before else None,language=language,
                currency=data['quality'].get('currency'),segments=segments,matrix=matrix,metrics=metrics,
                quality=quality,evaluation=evaluation,actions=actions,
                active_days=policy['active'],dormant_days=90)


def brief_prompt(report):
    language='Turkish' if report['language']=='tr' else 'English'
    payload={k:v for k,v in report.items() if k not in ('run','language','actions')}
    # Capture the actual signed counts and percentage strings to ground quotations.
    if report['metrics']['return_rate'] is not None:
        pct=f"{report['metrics']['return_rate']:.2%}"
        payload['return_rate_percent']=pct.replace('.',',') if language=='Turkish' else pct
    task=json.dumps(payload,ensure_ascii=False)
    instructions=(
        'Draft an operational customer analytics brief in '+language+'. Write for a manager who will act on it. '
        'Use the supplied aggregate evidence only. Explain the biggest change, how the start and end groups relate, '
        'and what the denominator means. Distinguish observed movements from modeled forecasts. '
        'Give concrete investigations, an owner role for each proposal, a success measure and a holdout comparison '
        'when suggesting an intervention. Assess missing coverage, small samples and experiment maturity when applicable. '
        'Do not claim a cause, uplift, revenue or achieved outcome. Quote figures only when present in the evidence. '
        'Use short paragraphs. Separate sections using these exact headings on their own lines: '
        '[summary], [findings], [actions], [limits]. Write a useful paragraph under every heading. '
        'No code, tools, markup, links or personal information.'
    )
    return instructions,task


def read_brief(text, evidence, *, secret=''):
    check(isinstance(text,str),'Model raporu geçerli metin içermiyor.')
    sections={}
    name='summary'
    for line in text[:24000].splitlines():
        heading=re.fullmatch(r'\s*(?:#{1,4}\s*)?\[(summary|findings|actions|limits)\]\s*',line,re.I)
        if heading:
            name=heading[1].lower()
            continue
        sections.setdefault(name,[]).append(line)
    usable={}
    for name,lines in sections.items():
        try:
            usable[name]=clean_comment('\n'.join(lines),evidence,secret=secret,limit=2800)
        except PublicError:
            continue
    check(usable,'Model raporu doğrulanabilir yorum içermiyor.')
    return usable


def excel(report, commentary=None, provider=None):
    """Workbook contains the same snapshot and vetted narrative shown on screen."""
    en=report['language']=='en'
    blue='002FA7'
    wash='EDF2FF'
    title='AI decision brief' if en else 'AI karar raporu'
    book=Workbook()
    cover=book.active
    cover.title='Report' if en else 'Rapor'
    def text_cell(cell):
        if isinstance(cell.value,str):
            cell.data_type='s'
    def table(sheet, header, rows, widths):
        sheet.append(header)
        for cell in sheet[1]:
            cell.fill=PatternFill('solid',fgColor=blue)
            cell.font=Font(name='Calibri',bold=True,color='FFFFFF')
        for i,row in enumerate(rows,2):
            sheet.append(row)
            sheet.row_dimensions[i].height=34 if max((len(str(c)) for c in row if isinstance(c,str)),default=0)>80 else 22
            for cell in sheet[i]:
                text_cell(cell)
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                if i%2==0:
                    cell.fill=PatternFill('solid',fgColor=wash)
        sheet.freeze_panes='B2'
        sheet.auto_filter.ref=sheet.dimensions
        for i,width in enumerate(widths,1):
            sheet.column_dimensions[chr(64+i)].width=width
        sheet.sheet_view.showGridLines=False
        sheet.print_options.horizontalCentered=True

    m=report['metrics']
    rows=[
        (('Snapshot' if en else 'Kesit'),report['date']),
        (('Prior snapshot' if en else 'Önceki kesit'),report['previous_date']),
        (('Dataset' if en else 'Veri sürümü'),report['run']),
        (('Customers' if en else 'Müşteri'),m['customers']),
        (('Newly dormant' if en else 'Hareketsizliğe geçen'),m['entering_d']),
        (('Reactivated' if en else 'Yeniden aktifleşen'),m['reactivated']),
        (('Reactivation rate' if en else 'Geri dönüş oranı'),m['return_rate']),
        (('Prior linked dormant' if en else 'Eşleşen önceki hareketsiz'),m['return_denominator']),
        (('Late events' if en else 'Geç olay'),report['quality']['late']),
        (('Coverage gaps' if en else 'Kapsam boşluğu'),report['quality']['gaps']),
    ]
    table(cover,(title,'Calculated evidence' if en else 'Hesaplanan bulgu'),rows,(34,46))
    cover['B8'].number_format='0.00%'
    seg=book.create_sheet('Segments' if en else 'Segmentler')
    table(seg,('Segment','Current','Previous','Change') if en else ('Segment','Bu ay','Önceki ay','Değişim'),
          [[s[k] for k in ('group','current','previous','change')] for s in report['segments']],(24,14,14,14))
    if m['customers'] is not None:
        chart=BarChart()
        chart.title='Customer distribution' if en else 'Müşteri dağılımı'
        chart.add_data(Reference(seg,min_col=2,max_col=3,min_row=1,max_row=5),titles_from_data=True)
        chart.set_categories(Reference(seg,min_col=1,min_row=2,max_row=5))
        chart.series[0].graphicalProperties.solidFill=blue
        chart.series[1].graphicalProperties.solidFill='A4B8EA'
        seg.add_chart(chart,'F2')
    if report['matrix']:
        flow=book.create_sheet('Transitions' if en else 'Geçişler')
        groups=GROUPS[report['language']]
        table(flow,('Start / End' if en else 'Başlangıç / Hedef',*groups),
              [(name,*r) for name,r in zip(groups,report['matrix'])],(22,20,17,17,17))
    actions=book.create_sheet('Actions' if en else 'Aksiyonlar')
    table(actions,('When','Owner role','Proposed action','Measure') if en else ('Zaman','Sorumlu rol','Önerilen adım','Ölçüm'),
          [[a[k] for k in ('priority','owner','step','check')] for a in report['actions']],(15,23,60,54))
    if report['evaluation']:
        evaluation=book.create_sheet('Experiments' if en else 'Deneyler')
        table(evaluation,('Task','Candidate','Baseline','Mature','Passed','Wins','Months','Error','Baseline error') if en else
              ('Görev','Aday','Baz yöntem','Olgun','Ölçüt karşılandı','Üstün ay','Ay','Hata','Baz hatası'),
              [[r[k] for k in ('task','candidate','reference','ready','passed','wins','months','candidate_loss','reference_loss')]
               for r in report['evaluation']],(19,16,16,12,19,10,10,14,14))
    if commentary:
        review=book.create_sheet('AI commentary' if en else 'AI yorumu')
        table(review,('Section','Interpretation · '+str(provider)) if en else ('Bölüm','Yorum · '+str(provider)),
              [(title,paragraph) for name,title in zip(SECTIONS,TITLE[report['language']])
               for paragraph in commentary.get(name,'').split('\n\n') if paragraph],(28,98))
        for row in review.iter_rows(min_row=2):
            review.row_dimensions[row[0].row].height=min(390,20*(1+len(row[1].value)//92))
    bio=io.BytesIO()
    book.save(bio)
    return bio.getvalue()
