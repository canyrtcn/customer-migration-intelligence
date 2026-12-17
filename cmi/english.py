"""English copy for the same pinned analysis and validated actions as the Turkish UI."""
from .analytics import D, month, STATES
from .ingest import check

GROUPS=('highly active','active','cooling','dormant')
MONTHS='January February March April May June July August September October November December'.split()
METHODS={'Oran':'Base rate','R bant':'Recency bands','Stok':'No change','Genel':'Overall','Takvim':'Calendar'}


def pct(rate):
    return 'unavailable' if rate is None else f'{rate:.2%}'


def movement(m,p,selected=''):
    facts=dict(axes='Read each row as the starting group and each column as the destination. Thicker links mean more people. Each transition rate uses the full matched row. A dash means no denominator. A cross marks a move that cannot occur in one month.',
               next='Compare entries into dormancy with returns from dormancy. Check the same starting groups in earlier months.',
               segments=f"Within {p['active']} days of a purchase, people meeting both invoice and net spend thresholds are highly active. Others are active. Days {p['active']+1} to 90 are cooling. Dormancy starts on day 91.")
    if not m.get('matrix'):
        return dict(facts,read='Select two consecutive complete snapshots to compare groups.')
    k,mat=m['kpi'],m['matrix']
    facts['read']=(f"{k['paired']} customers appear in both snapshots. {k['entering_d']} became dormant, "
                   f"{k['returning']} returned to activity. The dormant group changed by {k['delta'][3]:+d}. "
                   f"First observations are counted separately ({sum(m['flow']['new'])}).")
    facts['math']=(f"({mat[3][0]} + {mat[3][1]}) ÷ {sum(mat[3])} × 100 = {pct(k['return_rate'])}."
                   if sum(mat[3]) else 'There are no matched dormant customers to use as the denominator.')
    facts['returns']='Of those previously dormant, the share returning to either active group is calculated as follows. '+facts['math']
    if selected:
        i,j=map(STATES.index,selected)
        n,den=mat[i][j],sum(mat[i])
        facts['read']=f'Of {den} previously {GROUPS[i]} customers, {n} are now {GROUPS[j]}.'
        facts['math']=f'{n} ÷ {den} × 100 = {pct(n/den)}. Filtering destinations leaves the denominator unchanged.' if den else 'No matched customers in this group. The rate is undefined.'
        if not p['late'] and selected in ('HD','AD','DC'):
            facts['read']='This transition cannot occur in a single month under the current day thresholds.'
        facts['axes']+=f' Selected row {GROUPS[i]}, column {GROUPS[j]}. '+facts['read']
    facts['infer']=facts['read']+' The counts alone cannot establish why behavior changed or whether a customer has left.'
    return facts


def cohort(data,date,ctx):
    lookup={(a,b):n for a,b,n in data['cohorts']}
    cutoff=D.fromisoformat(date)
    starts=sorted(a for a,b in lookup if a==b and month(D.fromisoformat(a))<=cutoff)
    axes='A row groups people by first observed purchase month. Column +1 is the following month. The starting group stays fixed. A dash means incomplete follow-up, while zero means no purchases in a fully observed month.'
    if not starts:return dict(read='No complete starting month yet.',axes=axes)
    key=ctx.first or starts[0]
    check(key in starts,'Kohort bu kesitte yok')
    first=D.fromisoformat(key)
    follow=month(first,ctx.offset)
    if month(follow)>cutoff or any(key<end and str(month(follow))>start for start,end in data['policy']['gaps']):
        return dict(read='Follow-up is incomplete. A zero rate cannot be inferred.',axes=axes)
    n,size=lookup.get((key,str(follow)),0),lookup[key,key]
    value=f'Of {size} customers first seen in {key[:7]}, {n} bought again in {str(follow)[:7]} ({pct(n/size)}).'
    infer=value+' Customers who skipped this month can return later.'
    if ctx.offset>1:
        prev=lookup.get((key,str(month(follow,-1))),0)
        infer+=f' Compared with the previous month ({prev} customers), the change is {(n-prev)*100/size:+.2f} percentage points.'
    if size<30:infer+=f' A single person changes this rate by {100/size:.2f} percentage points.'
    return dict(read=value,axes=axes+f' Row {key[:7]}, column +{ctx.offset}. '+value,infer=infer,
                math=f'{n} ÷ {size} × 100 = {pct(n/size)}. Count each returning customer once and divide by the original group size.',
                next='Compare groups in the same follow-up column. Check seasonality and group sizes before interpreting differences.')


def models(data,ctx):
    task=data['models'].get(ctx.task)
    if not task or not task.get('candidate'):return dict(read='Too few complete months or eligible customers for a reliable comparison.')
    a,b=task['candidate'],task['reference']
    binary=ctx.task=='inactivity'
    rows=[r for r in task['detail'] if r['model']==a]
    check(not ctx.period or any(r['t']==ctx.period for r in rows),'Ay bu deneyde yok')
    check(binary or ctx.band is None,'Bu görevde risk aralığı yok')
    passed=task['passed'] and not data['models'].get('exploratory')
    comp=(f"{METHODS.get(a,a)} beat {METHODS.get(b,b)} in {task['wins']} of {len(rows)} test months. " if b else 'Incomplete comparison. ')
    comp+=f'At least {3 if binary else 4} wins and lower average error than every baseline in both periods are required. '
    comp+='Criteria met for this dataset.' if passed else 'Use for exploration only.'
    facts=dict(infer=comp,decision=comp,read=comp,next='Check a later period excluded from model selection.',
               axes='Each row is a method. Validation helps select a model. The final test uses held-out months. Lower error is better. '+
               ('Each risk band compares the mean forecast with the share who made no purchase in the next 60 days.' if binary else 'Each segment compares the sum of predicted probabilities with the observed customer count.'))
    r=next((r for r in rows if r['t']==ctx.period),rows[0] if rows else None)
    if not r or r['loss'] is None:return facts
    if not binary:
        i=max(range(4),key=lambda j:abs(r['actual'][j]-r['counts'][j]))
        facts['read']=f"The largest gap was in the {GROUPS[i]} group. Expected {r['counts'][i]:.2f} customers, observed {r['actual'][i]:.0f}. New arrivals are excluded."
        facts['math']=f"Divide each count error by {r['n']}, square it and sum across groups. The result is {r['loss']:.6f}. Zero means an exact match."
        return facts
    n,guess,actual=r['bands'][ctx.band] if ctx.band is not None else (r['n'],r['avg'],r['rate'])
    if n:
        facts['read']=f'{round(n*actual)} of {n} people made no purchase in 60 days. Predicted {pct(guess)}, observed {pct(actual)}.'
        facts['math']=f'{round(n*actual)} ÷ {n} × 100 = {pct(actual)}. Forecast minus observed is {(guess-actual)*100:+.2f} percentage points.'
        if n<30:facts['read']+=f' A single person changes the rate by {100/n:.2f} percentage points.'
    else:facts['read']=facts['math']='No customers in this band. Rates are undefined.'
    if ctx.band is not None:
        facts['axes']+=f' Selected band {ctx.band*20}–{ctx.band*20+20}%. '+facts['read']
        facts['infer']=facts['read']+' Compare the direction of the gap across risk bands.'
    facts['brier']=f"Monthly Brier score {r['loss']:.6f}. Average the squared gap between each probability and its binary outcome. Smaller is better. This score is not a percentage."
    facts['auc']=f"ROC-AUC {r['auc']:.2f}. About {round(r['auc']*100)} in 100 pairs with different outcomes were ranked correctly. Ties count half." if r['auc'] is not None else 'ROC-AUC requires both outcomes.'
    facts['lift']=f"For the highest-risk {r['k']} customers, {pct(r['precision'])} divided by {pct(r['rate'])} overall gives a lift of {r['lift']:.2f}." if r.get('lift') is not None else 'Lift is unavailable for this month.'
    return facts


def facts_for(data,m,ctx):
    if ctx.view=='cohort':return cohort(data,m['t'],ctx)
    if ctx.view=='models':return models(data,ctx)
    if ctx.view=='sources':
        q=data['quality'].get('rows',data['quality'])
        return dict(read=f"{q.get('missing_id',0)} rows lack a customer ID. {data['policy']['late']} late records and {len(data['policy']['gaps'])} coverage gaps.",
                    axes='The left column names the check. The right column shows the result. A customer can have many rows.',
                    infer='Check whether missing identifiers cluster in a particular period. Gaps can distort segment shares.',
                    math='Add positive purchases and negative refunds. Exclude missing identifiers and incomplete transactions.')
    return movement(m,data['policy'],ctx.selected)


def command(a,data,date):
    key=a['action']
    if key in ('flow','matrix','stock','report'):
        return movement(next(m for m in data['months'] if m['t']==date),data['policy'],a.get('selected'))['read']
    return {
        'denied':'That action is outside the allowed aggregate operations.',
        'explain':'I can explain a result, compare rows or suggest an action. Try “Explain this analysis”.',
        'history':'Choose an earlier version from the activity log to restore it.',
        'export':'Review and download the eight aggregate tables and their manifest.',
        'save':'Review the version and filters before saving this view.',
        'restore':'Select a previous version, then confirm the change.',
        'sources':'Select a source and review the quality checks. Missing identifiers and refunds are handled separately.',
        'methods':'Check coverage and cohort differences first. Compare calendar forecasts for monthly movement and logistic models for inactivity. Measuring a campaign effect requires a control group.',
        'models':'Review monthly holdout errors and the decision criteria in Experiments.',
        'cohort':'Each row groups customers by first purchase month. Blank cells may mean incomplete follow-up.',
        'experiment':'Review the settings before calculating a separate version.'+(f" Proposed threshold of {a['days']} days." if a.get('days') else ''),
        'quality':'Check excluded rows, refunds and coverage under Data sources.'
    }.get(key,'Select a cell and ask “Explain this analysis”, or check AI settings for a connected model.')
