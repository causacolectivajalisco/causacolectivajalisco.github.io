"""CCJ V5: reporte editorial; nunca publica automáticamente."""
import argparse, json, re, time, unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlsplit, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from html.parser import HTMLParser


def oficial(url):
    p = urlsplit(url)
    h = p.hostname or ''
    return p.scheme == 'https' and not p.username and not p.password and (h == 'gob.mx' or h.endswith('.gob.mx')) and p.port in (None, 443)


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not oficial(newurl):
            raise ValueError('Redireccion fuera de fuente oficial HTTPS')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Texto(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.skip = 0; self.heading = ''; self.h1 = []; self.title = []
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'): self.skip += 1
        if tag in ('h1','title'): self.heading = tag
        if tag in ('p','div','li','br','tr','h1','h2','h3'): self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript'): self.skip = max(0,self.skip-1)
        if tag == self.heading: self.heading = ''
        if tag in ('p','div','li','tr','h1','h2','h3'): self.parts.append('\n')
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
            if self.heading == 'h1': self.h1.append(data)
            if self.heading == 'title': self.title.append(data)


def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if unicodedata.category(c) != 'Mn')


def validar(reg, offline=False):
    r = dict(reg); url = r['enlace_oficial']; r.update(publicable=False, estado='Pendiente de revision editorial', fecha_apertura=None, fecha_cierre=None, requisitos=None)
    r['evidencias'] = {}; r['fecha_revision'] = datetime.now(ZoneInfo('America/Mexico_City')).isoformat()
    p = urlsplit(url); path = unquote(p.path)
    m = re.search(r'/programas/apoyo/([^/]+)/\d+/(\d{4})/?$',path)
    if m:
        r['titulo'] = m.group(1).replace('-',' '); r['ejercicio_referido'] = int(m.group(2))
    if '/panel/buscar' in path:
        r['estado'] = 'Directorio general'; return r
    if offline:
        r['estado'] = 'Sin consulta individual (prueba local)'; return r
    try:
        if not oficial(url): raise ValueError('URL no oficial HTTPS')
        with build_opener(Redirect()).open(Request(url, headers={'User-Agent':'CCJ-Monitor/5.0'}), timeout=12) as f:
            if f.headers.get_content_type() != 'text/html': raise ValueError('Documento no HTML: requiere revision manual')
            raw = f.read(2_000_001)
            if len(raw)>2_000_000: raise ValueError('Pagina demasiado extensa')
            parser=Texto(); parser.feed(raw.decode(f.headers.get_content_charset() or 'utf-8',errors='replace'))
        heading=' '.join(' '.join(parser.h1).split())
        if heading and normal(heading) not in ('convocatorias','inicio','programas','mis programas jalisco','convocatoria'): r['titulo_candidato']=heading
        lines=[' '.join(x.split()) for x in ''.join(parser.parts).splitlines() if x.strip()]
        patterns={'apertura':r'apertura|inicio de (?:registro|inscripcion)|registro del', 'cierre':r'fecha limite|cierre|hasta el|ultimo dia', 'requisitos':r'requisitos|documentacion', 'beneficiarios':r'beneficiari|poblacion objetivo|dirigido a', 'vigencia':r'convocatoria (?:abierta|cerrada)|registro (?:abierto|cerrado)|inscripciones (?:abiertas|cerradas)'}
        for key,pat in patterns.items():
            hits=[]
            for i,line in enumerate(lines):
                if re.search(pat,normal(line)):
                    hits.append(' '.join(lines[max(0,i-1):i+4])[:700])
            r['evidencias'][key]=list(dict.fromkeys(hits))[:5]
        r['estado']='Evidencia recopilada; requiere revision editorial'
        if r.get('ejercicio_referido',9999)<datetime.now(ZoneInfo('America/Mexico_City')).year: r['estado']='Posible historica; verificar ejercicio'
    except Exception as e:
        r['estado']='Fuente pendiente de consulta'; r['error']=str(e)
    return r


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--entrada',default='.ccj-monitor/convocatorias_detectadas.json'); ap.add_argument('--salida',default='.ccj-monitor/convocatorias_validadas.json'); ap.add_argument('--offline',action='store_true'); a=ap.parse_args()
    data=json.loads(Path(a.entrada).read_text(encoding='utf-8')); seen=set(); rows=[]
    for reg in data['resultados']:
        url=reg['enlace_oficial'].split('#')[0]
        if url in seen: continue
        seen.add(url); rows.append(validar(reg,a.offline))
        if not a.offline: time.sleep(.5)
    out={'version':'5.0','fecha':datetime.now(ZoneInfo('America/Mexico_City')).isoformat(),'registros':len(rows),'publicables':0,'resultados':rows}
    p=Path(a.salida); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(f'Registros: {len(rows)}; publicables: 0; reporte: {p}')

if __name__=='__main__': main()
