"""CCJ V6.3.1: integración conservadora; publicación explícita."""
import argparse, json, re, unicodedata, os
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime
from zoneinfo import ZoneInfo

# Selección editorial de fichas del catálogo estatal; no acredita inscripción.
CATALOGO = {872: ('apoyos', []), 717: ('apoyos', ['estudiantes']),
757: ('apoyos', []), 1031: ('apoyos', []), 698: ('apoyos', []),
719: ('apoyos', []), 167: ('becas', ['estudiantes']), 77: ('becas', ['estudiantes']),
1047: ('becas', ['estudiantes']), 761: ('apoyos', ['emprendedoras']),
864: ('apoyos', [])}
def normal(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)).split())
def main():
    p=argparse.ArgumentParser(); p.add_argument('--directorio',default='convocatorias.json'); p.add_argument('--entrada',default='.ccj-monitor/convocatorias_depuradas.json'); p.add_argument("--publicar", action="store_true"); a=p.parse_args()
    base=json.loads(Path(a.directorio).read_text(encoding='utf-8')); reporte=json.loads(Path(a.entrada).read_text(encoding='utf-8'))
    rows=base['programas']; originales=len(rows); ids={str(x['id']) for x in rows}; nombres={normal(x['nombre']) for x in rows}; urls={x['fuente'].rstrip('/') for x in rows}; nuevos=[]
    if datetime.fromisoformat(reporte['fecha']).date() != datetime.now(ZoneInfo('America/Mexico_City')).date(): raise ValueError('Reporte no corresponde al día actual')
    if reporte.get('offline') is not False: raise ValueError('Reporte sin consulta en línea')
    for r in reporte['resultados']:
        u=r['enlace_oficial']; t=r['titulo']; s=urlsplit(u)
        m=re.fullmatch(r'/programas/apoyo/[^/]+/(\d+)/(20\d{2})/?',s.path)
        if s.scheme!='https' or s.netloc!='misprogramas.jalisco.gob.mx' or s.query or s.fragment or not m: continue
        n,year=map(int,m.groups()); ident=f'ccj-estatal-{n}'
        if n not in CATALOGO or year!=datetime.fromisoformat(reporte['fecha']).year or r.get('clasificacion_v51')!='Pendiente de verificacion': continue
        if not any(d.get('url','').rstrip('/')==u.rstrip('/') for d in r.get('documentos_v51',[])): continue
        if ident in ids or normal(t) in nombres or u.rstrip('/') in urls: continue
        tipo,publicos=CATALOGO[n]
        item=dict(id=ident,nombre=t,fuente=u,estado='Directorio / inscripción no confirmada',inicio=None,cierre=None,verificado=None,nota=f'Ficha del catálogo estatal {year}; inscripción y vigencia pendientes de confirmar.',tipo=tipo,municipio='Jalisco',publicos=publicos,descripcion='Consulta los requisitos y condiciones directamente en la ficha oficial.')
        rows.append(item); nuevos.append(item); ids.add(ident); nombres.add(normal(t)); urls.add(u.rstrip('/'))
    dest=Path('.ccj-monitor'); dest.mkdir(exist_ok=True)
    (dest/'convocatorias_simuladas.json').write_text(json.dumps(base,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if a.publicar and nuevos:
        target=Path(a.directorio); temp=target.with_suffix('.tmp')
        temp.write_text(json.dumps(base,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); os.replace(temp,target)
    resumen=dict(version='6.3.1',modo='publicacion_local' if a.publicar else 'simulacion',fecha=datetime.now(ZoneInfo('America/Mexico_City')).isoformat(),originales=originales,nuevos=len(nuevos),total=len(rows),nuevas_inscripciones_confirmadas=0,programas_nuevos=[x['nombre'] for x in nuevos])
    (dest/'reporte_publicacion.json').write_text(json.dumps(resumen,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(resumen,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
