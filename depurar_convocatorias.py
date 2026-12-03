"""CCJ V5.1: depuracion editorial, sin publicacion automatica."""
import argparse, json, re, subprocess, tempfile, shutil
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote, urldefrag
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo
from validar_convocatorias import oficial, Redirect, Texto, normal

TZ = ZoneInfo('America/Mexico_City')
MESES = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
FECHA = r'(\d{1,2})\s+de\s+(' + '|'.join(MESES) + r')\s+de\s+(20\d{2})'
RANGO = re.compile(r'(?:registro|inscripciones?|recepcion de solicitudes)[^.;\n]{0,100}?\b(?:del|desde el)\s+'+FECHA+r'\s+(?:al|hasta el)\s+'+FECHA)

class Pagina(Texto):
    def __init__(self):
        super().__init__(); self.pdfs=[]
    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag=='a':
            href=dict(attrs).get('href') or ''
            if unquote(urlsplit(href).path).lower().endswith('.pdf'): self.pdfs.append(href)

def leer(url):
    if not oficial(url): raise ValueError('URL no oficial')
    with build_opener(Redirect()).open(Request(url,headers={'User-Agent':'CCJ-Monitor/5.1'}),timeout=15) as f:
        final=f.geturl(); raw=f.read(8_000_001); tipo=f.headers.get_content_type(); charset=f.headers.get_content_charset() or 'utf-8'
    if len(raw)>8_000_000: raise ValueError('Limite de 8 MB')
    if raw.startswith(b'%PDF-'):
        if not shutil.which('pdftotext'): raise ValueError('Falta pdftotext')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'doc.pdf'; p.write_bytes(raw)
            result=subprocess.run(['pdftotext','-f','1','-l','30','-layout',str(p),'-'],capture_output=True,timeout=25,check=True)
            text=result.stdout.decode('utf-8',errors='replace')
        if not text.strip(): raise ValueError('PDF sin texto extraible; revision manual')
        return final,text,[]
    if tipo!='text/html': raise ValueError('Formato no compatible')
    p=Pagina(); p.feed(raw.decode(charset,errors='replace'))
    links=list(dict.fromkeys(urldefrag(urljoin(final,h))[0] for h in p.pdfs))
    links=[h for h in links if oficial(h) and re.search(r'convocatoria|registro|inscrip|beca|apoyo|requisito',normal(unquote(h)))]
    return final,' '.join(''.join(p.parts).split()),links[:3]

def analizar(r, hoy, offline):
    r=dict(r); r['publicable']=False; r['fecha_apertura']=None; r['fecha_cierre']=None; r['clasificacion_v51']='Pendiente de verificacion'; r['documentos_v51']=[]; r['periodos_candidatos']=[]; r['errores_v51']=[]
    url=r['enlace_oficial']; titulo=normal(r['titulo']); path=normal(unquote(urlsplit(url).path))
    if r.get('estado')=='Directorio general' or titulo in ('ir al contenido','skip to content','convocatorias','estudiantes','ver todas las convocatorias') or '/categoria/' in path or '/gobierno/' in path:
        r['clasificacion_v51']='Directorio o navegacion'; return r
    if titulo.startswith('resultados de la convocatoria') or 'evaluacion de programas' in titulo:
        r['clasificacion_v51']='Resultados o evaluacion'; return r
    years=set(map(int,re.findall(r'\b20\d{2}\b',titulo+' '+path)))
    if years and max(years)<hoy.year: r['clasificacion_v51']='Posible historica'
    elif '/noticias/' in path: r['clasificacion_v51']='Noticia; revisar pertinencia'
    if offline: return r
    try:
        final,text,links=leer(url)
        docs=[(final,text)]
        for link in links:
            try:
                u,t,_=leer(link); docs.append((u,t))
            except Exception as e: r['errores_v51'].append({'url':link,'error':str(e)})
        for u,t in docs:
            n=normal(' '.join(t.split())); evid={}
            for k,pat in {'requisitos':r'\brequisitos\b|documentacion requerida','beneficiarios':r'poblacion objetivo|dirigido a|personas beneficiarias','vigencia':r'inscripciones abiertas|registro abierto|convocatoria cerrada|registro permanente'}.items():
                evid[k]=[n[max(0,m.start()-40):m.end()+350] for m in list(re.finditer(pat,n))[:4]]
            r['documentos_v51'].append({'url':u,'evidencias':evid})
            for m in RANGO.finditer(n):
                try:
                    a,b,c,d,e,f=m.groups(); inicio=date(int(c),MESES.index(b)+1,int(a)); fin=date(int(f),MESES.index(e)+1,int(d))
                    if inicio<=fin: r['periodos_candidatos'].append({'inicio':inicio.isoformat(),'fin':fin.isoformat(),'url':u,'evidencia':m.group()})
                except ValueError: pass
        pares={(p['inicio'],p['fin']) for p in r['periodos_candidatos']}
        if len(pares)==1 and r['clasificacion_v51']=='Pendiente de verificacion':
            a,b=map(date.fromisoformat,next(iter(pares)))
            r['clasificacion_v51']='Posible proxima' if hoy<a else 'Posible cerrada' if hoy>b else 'Posible abierta'
        elif len(pares)>1: r['clasificacion_v51']='Fechas multiples; revision editorial'
    except Exception as e: r['errores_v51'].append({'url':url,'error':str(e)})
    return r

def main():
    p=argparse.ArgumentParser(); p.add_argument('--entrada',default='.ccj-monitor/convocatorias_validadas.json'); p.add_argument('--salida',default='.ccj-monitor/convocatorias_depuradas.json'); p.add_argument('--offline',action='store_true'); a=p.parse_args()
    data=json.loads(Path(a.entrada).read_text(encoding='utf-8')); now=datetime.now(TZ); rows=[]; seen=set()
    for r in data['resultados']:
        u=urldefrag(r['enlace_oficial'])[0]
        if u in seen: continue
        seen.add(u); rows.append(analizar(r,now.date(),a.offline))
    out={'version':'5.1','fecha':now.isoformat(),'offline':a.offline,'registros':len(rows),'publicables':0,'clasificaciones':dict(Counter(r['clasificacion_v51'] for r in rows)),'resultados':rows}
    dest=Path(a.salida); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(out['clasificaciones'])
if __name__=='__main__': main()
