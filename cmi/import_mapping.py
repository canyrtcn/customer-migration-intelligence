"""Local column matching for CSV and XLSX. Selected columns still use the canonical validator."""

from contextlib import contextmanager
import csv
from datetime import datetime
import hashlib
import io
import json
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .assistant import private
from .ingest import FIELDS, PublicError, canonical, check, workbook

REQUIRED = ('customer','invoice','at','amount')
ALIASES = {
    'event_id': ('eventid','transactionid','recordid','hareketkodu','islemid','olaykimligi'),
    'customer': ('customer','customerid','clientid','musteri','musteriid','musterikodu','musterino'),
    'invoice': ('invoice','invoiceid','invoiceno','order','orderid','orderno','fatura','faturano','siparisno','belgeno'),
    'at': ('at','date','datetime','transactiondate','invoicedate','eventdate','tarih','islemtarihi','faturatarihi'),
    'kind': ('kind','type','eventtype','transactiontype','islemturu','tur','olayturu'),
    'amount': ('amount','total','netamount','transactionamount','tutar','nettutar','toplam'),
    'currency': ('currency','currencycode','parabirimi','doviz'),
    'available': ('available','knownat','availableat','recordedat','kayittarihi','bilinmetarihi'),
}
KINDS = {'satis':'purchase','alisveris':'purchase','purchase':'purchase','sale':'purchase',
         'iade':'refund','refund':'refund','beklemede':'pending','pending':'pending',
         'reddedildi':'declined','declined':'declined','cardclosed':'card_closed'}


class Mapping(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    columns:dict[str,int]=Field(max_length=8)
    sheet:int=Field(default=0,ge=0,le=31)
    digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    currency:Literal['TRY','GBP','EUR','USD']|None=None
    decimals:Literal['dot','comma']='dot'


def key(value):
    folded=unicodedata.normalize('NFKD',str(value).casefold().replace('ı','i'))
    return ''.join(c for c in folded if c.isascii() and c.isalnum())


def label(value,i):
    name=' '.join(str(value or '').split())
    return name if 0<len(name)<=72 and not private(name) else f'#{i+1}'


@contextmanager
def table(path,delimiter,sheet):
    check(path.stat().st_size<=12_000_000,'12 MB sınırı')
    check(delimiter in (',',';'),'Ayırıcı')
    if path.suffix=='.csv':
        check(sheet==0,'Çalışma sayfasını kontrol edin.')
        with path.open(encoding='utf-8-sig',newline='') as handle:
            yield csv.reader(handle,strict=True,delimiter=delimiter),[]
        return
    w=workbook(io.BytesIO(path.read_bytes()))
    try:
        check(0<=sheet<min(32,len(w.sheetnames)),'Çalışma sayfasını kontrol edin.')
        index=w.worksheets[sheet]
        check(not index.max_column or index.max_column<=64,'En fazla 64 sütun seçin.')
        check(not index.max_row or index.max_row<=100001,'100.000 satır sınırı')
        def values():
            for row in index:
                check(len(row)<=64,'En fazla 64 sütun seçin.')
                check(all(cell.data_type!='f' for cell in row),'Formül')
                yield [cell.value for cell in row]
        yield values(),[label(name,i) for i,name in enumerate(w.sheetnames[:32])]
    finally:
        w.close()


def header(rows):
    raw=next(rows,[])
    check(0<len(raw)<=64,'Tabloda başlık satırı gerekli.')
    sig=hashlib.sha256(json.dumps(raw,ensure_ascii=False,default=str).encode('utf8')).hexdigest()
    return raw,sig


def inspect(path, delimiter, sheet, detect=True):
    if detect and path.suffix=='.csv':
        with path.open(encoding='utf-8-sig',newline='') as f:
            first=f.readline(4096)
        try:
            delimiter=csv.Sniffer().sniff(first,delimiters=',;').delimiter
        except csv.Error:
            pass
    with table(path,delimiter,sheet) as (rows,sheets):
        raw,digest=header(rows)
        keys=[key(item) for item in raw]
        matches={}
        for field in FIELDS:
            candidates=[i for i,value in enumerate(keys) if value in ALIASES[field]]
            if len(candidates)==1:
                matches[field]=candidates[0]
        return dict(headers=[label(value,i) for i,value in enumerate(raw)],columns=matches,
                    sheets=sheets,sheet=sheet,digest=digest,delimiter=delimiter)


def mapped_rows(path,mapping,delimiter,dmy,dedup):
    cols=mapping.columns
    check(set(cols)<=set(FIELDS) and set(REQUIRED)<=set(cols),'Zorunlu sütunları eşleştirin.')
    check(len(set(cols.values()))==len(cols),'Her alan için ayrı bir sütun seçin.')
    check('currency' in cols or mapping.currency,'Para birimini seçin.')
    check(not dedup or 'event_id' in cols,'Tekrar ayırmak için olay kimliğini eşleştirin.')
    with table(path,delimiter,mapping.sheet) as (rows,_):
        raw,digest=header(rows)
        check(mapping.digest==digest,'Dosya başlıkları değişti. Sütunları yeniden inceleyin.')
        check(all(0<=i<len(raw) for i in cols.values()),'Sütun eşleştirmesini kontrol edin.')
        def convert():
            for rownum,row in enumerate(rows,1):
                check(rownum<=100000,'100.000 satır sınırı')
                if not any(v is not None and str(v).strip() for v in row):
                    continue
                check(len(row)==len(raw),'Sütun sayısı başlıkla eşleşmiyor.')
                rowdata={name:row[i] for name,i in cols.items()}
                amount=rowdata['amount']
                if isinstance(amount,str) and mapping.decimals=='comma':
                    amount=amount.strip()
                    check(re.fullmatch(r'[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,6})?',amount),
                          'Virgüllü tutar biçimini kontrol edin.')
                    amount=amount.replace('.','').replace(',','.')
                rowdata['amount']=amount
                for name in ('at','available'):
                    value=rowdata.get(name)
                    if dmy and isinstance(value,str) and value.strip():
                        try:
                            rowdata[name]=datetime.strptime(value.strip(),'%d.%m.%Y').isoformat()
                        except ValueError:
                            raise PublicError('GG.AA.YYYY gerekli') from None
                if 'kind' in cols:
                    rowdata['kind']=KINDS.get(key(rowdata['kind']),rowdata['kind'])
                else:
                    from .ingest import money
                    rowdata['kind']='refund' if money(amount)<0 else 'purchase'
                if 'currency' not in cols:
                    rowdata['currency']=mapping.currency
                if 'event_id' not in cols:
                    signature=json.dumps([rownum,rowdata],sort_keys=True,default=str,ensure_ascii=False)
                    rowdata['event_id']=hashlib.sha256(signature.encode('utf8')).hexdigest()[:32]
                yield [rowdata.get(field,'') for field in FIELDS]
        return canonical(convert(),dedup=dedup)
