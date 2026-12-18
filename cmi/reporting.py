"""Build an auditable decision brief from an immutable dataset snapshot."""

from datetime import date, timedelta
import io
import json
import re

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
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


def time_scope(months,at,mode,start):
    end=next((m for m in months if m['t']==at),None)
    check(end is not None,'Kesit tarihi bulunamadı.')
    if mode=='month':
        check(start is None,'Tek ay görünümünde başlangıç ayı verilmez.')
        matches=[end] if end.get('matrix') is not None and end.get('kpi') else []
        previous=next((m for m in months if m['t']==end.get('origin')),None) if matches else None
        return [end],end,previous,matches
    if mode=='all':
        check(start is None and at==months[-1]['t'],'Tüm dönem için son kesiti seçin.')
        start=months[0]['t']
    check(start in {m['t'] for m in months} and start<=at,'Geçerli bir başlangıç ve bitiş ayı seçin.')
    selected=[m for m in months if start<=m['t']<=at]
    covered=[m for m in selected if m.get('stock') is not None]
    lower={m['t'] for m in covered}
    matches=[m for m in covered if m.get('origin') in lower and m.get('matrix') is not None and m.get('kpi')]
    latest=covered[-1] if covered else end
    previous=covered[0] if len(covered)>1 else None
    return selected,latest,previous,matches


def snapshot(data,run,at,language,*,mode='month',start=None):
    selected,m,prior,matches=time_scope(data['months'],at,mode,start)
    en=language=='en'
    groups=GROUPS[language]
    current=m.get('stock')
    before=prior.get('stock') if prior else None
    segments=[dict(group=name,current=current[i] if current is not None else None,
                   previous=before[i] if before is not None else None,
                   change=current[i]-before[i] if current is not None and before is not None else None)
              for i,name in enumerate(groups)]
    matrix=([[sum(row['matrix'][i][j] for row in matches) for j in range(4)] for i in range(4)]
            if matches else None)
    flow=({key:[sum(row['flow'][key][i] for row in matches) for i in range(4)]
           for key in ('new','back','exit','lost')} if matches else None)
    denominator=sum(row['kpi']['denominators'][3] for row in matches) if matches else None
    returns=sum(row['kpi']['returning'] for row in matches) if matches else None
    metrics=dict(customers=sum(current) if current is not None else None,
                 entering_d=sum(row['kpi']['entering_d'] for row in matches) if matches else None,
                 first_seen=sum(flow['new']) if flow else None,
                 reactivated=returns,return_rate=returns/denominator if denominator else None,
                 return_denominator=denominator)
    scope=dict(mode=mode,start=selected[0]['t'],end=at,latest=m['t'] if current is not None else None,
               months=len(selected),covered=sum(row.get('stock') is not None for row in selected),
               comparisons=len(matches),possible_comparisons=1 if mode=='month' else len(selected)-1)
    trend=[dict(date=row['t'],counts=row.get('stock')) for row in selected]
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
    if quality['late'] or quality['gaps'] or quality['unknown'] or scope['comparisons']<scope['possible_comparisons']:
        action('First' if en else 'Önce','Data quality' if en else 'Veri kalitesi',
               'Reconcile missing periods and late events before targeting customers.' if en else
               'Müşterilere yönelik işlemden önce eksik dönemleri ve geç olayları mutabakatla kontrol edin.',
               'Compare event coverage and final publication dates.' if en else 'Olay kapsamını ve kesinleşme tarihlerini karşılaştırın.')
    if metrics['entering_d']:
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

    return dict(run=run,date=at,previous_date=prior['t'] if before is not None else None,language=language,
                scope=scope,trend=trend,
                currency=data['quality'].get('currency'),segments=segments,matrix=matrix,flow=flow,metrics=metrics,
                quality=quality,evaluation=evaluation,actions=actions,
                active_days=policy['active'],dormant_days=90)


def _pct_text(rate, turkish):
    if rate is None:
        return None
    one = f'{rate * 100:.1f}%'
    two = f'{rate * 100:.2f}%'
    if turkish:
        return dict(pct='%' + one[:-1].replace('.', ','), pct_exact='%' + two[:-1].replace('.', ','))
    return dict(pct=one, pct_exact=two)


def brief_prompt(report):
    turkish = report['language'] == 'tr'
    language = 'Turkish' if turkish else 'English'
    groups = GROUPS[report['language']]
    payload = {k: v for k, v in report.items() if k not in ('run', 'language', 'actions', 'trend', 'flow')}
    payload['inactivity_forecast_days'] = 60

    # Pre-compute deterministic executive analytics so the model interprets real signals without doing arithmetic.
    metrics = report['metrics']
    if metrics['return_rate'] is not None:
        fmt = _pct_text(metrics['return_rate'], turkish)
        payload['return_rate_percent'] = fmt['pct_exact']
        payload['return_rate_short'] = fmt['pct']

    total = metrics['customers']
    segs = report['segments']
    if total:
        shares = []
        for s in segs:
            sh = _pct_text(s['current'] / total, turkish) if s['current'] is not None else None
            shares.append(dict(group=s['group'], current=s['current'], previous=s['previous'],
                               change=s['change'], share=sh['pct'] if sh else None))
        active_now = (segs[0]['current'] or 0) + (segs[1]['current'] or 0)
        at_risk_now = (segs[2]['current'] or 0) + (segs[3]['current'] or 0)
        active_prev = ((segs[0]['previous'] or 0) + (segs[1]['previous'] or 0)
                       if segs[0]['previous'] is not None and segs[1]['previous'] is not None else None)
        payload['portfolio_balance'] = dict(
            total_customers=total,
            active_combined=active_now,
            active_share=_pct_text(active_now / total, turkish)['pct'],
            active_change=active_now - active_prev if active_prev is not None else None,
            cooling_and_dormant=at_risk_now,
            cooling_and_dormant_share=_pct_text(at_risk_now / total, turkish)['pct'],
            segments=shares,
        )

    mat = report['matrix']
    if mat:
        row_sums = [sum(r) for r in mat]
        paired = sum(row_sums)
        stayed = sum(mat[i][i] for i in range(4))
        upgraded = sum(mat[i][j] for i in range(4) for j in range(i))
        downgraded = sum(mat[i][j] for i in range(4) for j in range(i + 1, 4))
        cooling_inflow = mat[0][2] + mat[1][2]
        cooling_recovered = mat[2][0] + mat[2][1]
        active_matched = row_sums[0] + row_sums[1]
        flows = [
            dict(from_group=groups[i], to_group=groups[j], customers=mat[i][j],
                 rate=_pct_text(mat[i][j] / row_sums[i], turkish)['pct'] if row_sums[i] else None)
            for i in range(4) for j in range(4) if i != j and mat[i][j] > 0
        ]
        flows.sort(key=lambda item: item['customers'], reverse=True)
        payload['movement_analysis'] = dict(
            paired_total=paired,
            stayed_same=stayed,
            stayed_share=_pct_text(stayed / paired, turkish)['pct'] if paired else None,
            upgraded_total=upgraded,
            upgraded_share=_pct_text(upgraded / paired, turkish)['pct'] if paired else None,
            downgraded_total=downgraded,
            downgraded_share=_pct_text(downgraded / paired, turkish)['pct'] if paired else None,
            net_direction=upgraded - downgraded,
            cooling_inflow_from_active=cooling_inflow,
            cooling_inflow_share_of_active=_pct_text(cooling_inflow / active_matched, turkish)['pct'] if active_matched else None,
            highly_active_to_cooling=mat[0][2],
            highly_active_to_cooling_rate=_pct_text(mat[0][2] / row_sums[0], turkish)['pct'] if row_sums[0] else None,
            active_to_cooling=mat[1][2],
            active_to_cooling_rate=_pct_text(mat[1][2] / row_sums[1], turkish)['pct'] if row_sums[1] else None,
            cooling_matched=row_sums[2],
            cooling_to_dormant=mat[2][3],
            cooling_to_dormant_rate=_pct_text(mat[2][3] / row_sums[2], turkish)['pct'] if row_sums[2] else None,
            cooling_recovered=cooling_recovered,
            cooling_recovery_rate=_pct_text(cooling_recovered / row_sums[2], turkish)['pct'] if row_sums[2] else None,
            highly_active_retained=mat[0][0],
            highly_active_retention_rate=_pct_text(mat[0][0] / row_sums[0], turkish)['pct'] if row_sums[0] else None,
            active_upgraded_to_highly_active=mat[1][0],
            active_upgrade_rate=_pct_text(mat[1][0] / row_sums[1], turkish)['pct'] if row_sums[1] else None,
            dormant_matched=row_sums[3],
            dormant_stayed=mat[3][3],
            dormant_stayed_rate=_pct_text(mat[3][3] / row_sums[3], turkish)['pct'] if row_sums[3] else None,
            reactivated_to_active=mat[3][1],
            reactivated_to_highly_active=mat[3][0],
            dormancy_net_flow=(metrics['entering_d'] or 0) - (metrics['reactivated'] or 0),
            largest_movements=flows[:5],
        )

    if report['evaluation']:
        payload['evaluation_summary'] = [
            dict(
                task=ev['task'],
                candidate=ev['candidate'],
                reference=ev['reference'],
                ready=ev['ready'],
                passed=ev['passed'],
                wins=ev['wins'],
                months=ev['months'],
                candidate_loss=round(ev['candidate_loss'], 4) if ev['candidate_loss'] is not None else None,
                reference_loss=round(ev['reference_loss'], 4) if ev['reference_loss'] is not None else None,
            )
            for ev in report['evaluation']
        ]

    task = json.dumps(payload, ensure_ascii=False)
    style = (
        'Write in fluent, plain, idiomatic Turkish for a business manager using formal plural address (siz dili: inceleyin, odaklanın, ölçün). '
        'Avoid English borrowings like "brief", "snapshot", "holdout\'lu", "upgrade", "downgrade"; '
        'use natural Turkish expressions such as "rapor", "kesit", "kontrol gruplu", "iyileşme", "gerileme", "soğuma riski", "geri kazanım". '
        'Never open with meta-phrases like "Bu rapor ... özetler" or "Bu brief ...". '
        if turkish else
        'Write in clear, natural, plain executive English for a business manager. '
        'Never open with meta-phrases like "This brief summarizes...". '
    )
    instructions = (
        'You are a senior customer retention analyst preparing a clear, high-value decision report in ' + language + '. '
        + style +
        'Keep internal reasoning brief and write all four visible sections directly. '
        'Do not merely recite raw table numbers; explain what the movements mean for portfolio health, '
        'what risk is building under the surface, and what concrete decision the team should make next. '
        'Use ONLY figures present in the supplied JSON evidence. Never invent numbers, timeframes (such as "2 weeks"), revenue or causal claims. '
        'Distinguish observed customer movements from modeled forecasts. '
        'For a multi-month range, note that movement totals sum adjacent monthly transitions so a customer may appear more than once, '
        'while segment changes compare the first and last covered snapshots. '
        'Format using ONLY these exact headings on their own lines, with clean short paragraphs (one clear idea per line, no markdown bullets, asterisks, or backticks): '
        '[summary] — 2 to 3 clear sentences giving the headline business takeaway: contrast the net change with gross flows '
        '(e.g., downward vs upward movement and the early-warning cooling inflow). '
        '[findings] — 3 to 4 separate short paragraphs, each opening with a clear plain label followed by a colon '
        '(covering portfolio balance, early-warning churn/cooling pipeline, reactivation and upward mobility, and forecast model readiness when available). '
        '[actions] — 3 separate concrete, prioritized actions, each opening with a clear plain descriptive label followed by a colon '
        '(do not number labels like "Priority 1" or "Öncelik 2"); '
        'state the target segment and size, the concrete intervention, the suggested owner team, and how to test incrementally with a control group. '
        '[limits] — 2 to 3 clear sentences covering why observed movements do not prove causation, data quality (late events, coverage gaps, unclassified records) and sample size, '
        'and whether the 60-day inactivity and next-month distribution forecast models met test criteria or remain exploratory. '
        'No code, tools, markup, links or personal information.'
    )
    return instructions, task


def read_brief(text, evidence, *, secret='', partial=False):
    check(isinstance(text,str),'Model raporu geçerli metin içermiyor.')
    if partial:
        # Drop a sentence interrupted by the provider limit, while retaining earlier complete sentences.
        ends=list(re.finditer(r'[.!?](?=\s|$)',text[:24000]))
        text=text[:ends[-1].end()] if ends else ''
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
    check(usable,'Model sınır nedeniyle tamamlanmış rapor bölümü sunamadı.' if partial else
          'Model raporu doğrulanabilir yorum içermiyor.')
    return usable


def excel(report, commentary=None, provider=None, partial=False):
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
    scope=report['scope']
    ranged=scope['mode']!='month'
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
    if ranged:
        rows.extend([(('Scope start' if en else 'Dönem başlangıcı'),scope['start']),
                     (('Scope end (inclusive)' if en else 'Dönem sonu (dahil)'),scope['end']),
                     (('Latest covered snapshot' if en else 'Son kapsanan kesit'),scope['latest']),
                     (('Months with data' if en else 'Kapsanan aylar'),scope['covered']),
                     (('Comparable transitions' if en else 'Karşılaştırılabilir ay geçişleri'),scope['comparisons']),
                     (('Counting unit' if en else 'Sayım birimi'),
                      'Monthly transitions; a customer can appear repeatedly.' if en else
                      'Aylık geçiş. Aynı müşteri birden fazla geçişte sayılabilir.')])
    if partial:
        rows.append(('AI commentary' if en else 'AI yorumu','Only available sections' if en else 'Yalnız eldeki bölümler'))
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
    if ranged:
        trend=book.create_sheet('Trend' if en else 'Eğilim')
        table(trend,('Snapshot' if en else 'Kesit',*GROUPS[report['language']]),
              [(row['date'],*(row['counts'] if row['counts'] is not None else [None]*4))
               for row in report['trend']],(16,19,18,18,18))
        if scope['covered']:
            timeline=LineChart()
            timeline.title='Monthly segment counts' if en else 'Aylık segment sayıları'
            timeline.display_blanks='gap'
            timeline.add_data(Reference(trend,min_col=2,max_col=5,min_row=1,max_row=trend.max_row),titles_from_data=True)
            timeline.set_categories(Reference(trend,min_col=1,min_row=2,max_row=trend.max_row))
            trend.add_chart(timeline,'G2')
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
