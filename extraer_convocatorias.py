import json
import re
import urllib.request
import urllib.parse
import unicodedata
from html.parser import HTMLParser
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

FUENTES = {
    "Buscador estatal": "https://misprogramas.jalisco.gob.mx/programas/panel/buscar?clasificacion=Programa+Social",
    "Direccion de Becas": "https://apprende.jalisco.gob.mx/direccion-becas/",
    "Portal de estudiantes": "https://apprende.jalisco.gob.mx/estudiantes/",
    "Asistencia Social": "https://ssas.jalisco.gob.mx/",
    "DIF Jalisco": "https://difjalisco.gob.mx/",
    "Igualdad Sustantiva": "https://igualdad.jalisco.gob.mx/",
    "Desarrollo Economico": "https://sedeco.jalisco.gob.mx/",
    "Periodico Oficial": "https://periodicooficial.jalisco.gob.mx/",
    "Guadalajara": "https://guadalajara.gob.mx/",
    "Zapopan": "https://www.zapopan.gob.mx/",
    "Tlaquepaque": "https://www.tlaquepaque.gob.mx/",
    "Tlajomulco": "https://tlajomulco.gob.mx/",
    "Tonala": "https://tonala.gob.mx/"
}

PALABRAS = [
    "convocatoria", "beca", "apoyo",
    "curso", "capacitacion", "registro",
    "inscripcion", "emprendimiento",
    "jefas de familia", "adultos mayores",
    "personas mayores", "estudiantes",
    "programa social", "prorroga"
]

def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto)
    return "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    ).lower()

class Extractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.enlaces = []
        self.href = None
        self.texto = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.texto = []

    def handle_data(self, data):
        if self.href:
            self.texto.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            titulo = " ".join(
                " ".join(self.texto).split()
            )
            self.enlaces.append((titulo, self.href))
            self.href = None
            self.texto = []

def clasificar(texto):
    texto = normalizar(texto)

    if any(p in texto for p in [
        "beca", "estudiante", "educacion"
    ]):
        return "Estudiantes"

    if any(p in texto for p in [
        "madres", "jefas", "mujeres"
    ]):
        return "Mujeres y madres"

    if any(p in texto for p in [
        "emprend", "negocio", "empresa"
    ]):
        return "Emprendimiento"

    if any(p in texto for p in [
        "adultos mayores", "personas mayores"
    ]):
        return "Personas adultas mayores"

    return "Publico general"

fecha = datetime.now(
    ZoneInfo("America/Mexico_City")
).isoformat()

resultados = []
errores = []
vistos = set()
consultadas = 0

for fuente, url in FUENTES.items():
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "CCJ-Monitor/4.0"}
        )

        with urllib.request.urlopen(
            req, timeout=20
        ) as respuesta:
            base = respuesta.geturl()
            contenido = respuesta.read(3000000).decode(
                respuesta.headers.get_content_charset()
                or "utf-8",
                errors="replace"
            )

        parser = Extractor()
        parser.feed(contenido)
        consultadas += 1

        for titulo, href in parser.enlaces:
            enlace = urllib.parse.urljoin(base, href)
            enlace = urllib.parse.urldefrag(enlace)[0]
            partes = urllib.parse.urlparse(enlace)

            if partes.scheme != "https":
                continue

            if partes.hostname != urllib.parse.urlparse(
                base
            ).hostname:
                continue

            if enlace in vistos:
                continue

            if len(titulo) < 5:
                continue

            texto = normalizar(titulo + " " + enlace)

            coincidencias = [
                p for p in PALABRAS if p in texto
            ]

            if not coincidencias:
                continue

            vistos.add(enlace)

            resultados.append({
                "titulo": titulo,
                "fuente": fuente,
                "enlace_oficial": enlace,
                "categoria_preliminar": clasificar(texto),
                "fecha_deteccion": fecha,
                "fecha_apertura": None,
                "fecha_cierre": None,
                "requisitos": None,
                "estado": "Pendiente de verificacion",
                "palabras_detectadas": coincidencias,
                "publicable": False
            })

        print(f"{fuente}: consulta correcta")

    except Exception as error:
        errores.append({
            "fuente": fuente,
            "error": str(error)
        })
        print(f"::warning::{fuente}: {error}")

carpeta = Path(".ccj-monitor")
carpeta.mkdir(exist_ok=True)

reporte = {
    "version": "4.0",
    "fecha": fecha,
    "fuentes_programadas": len(FUENTES),
    "fuentes_consultadas": consultadas,
    "posibles_convocatorias": len(resultados),
    "resultados": resultados,
    "fuentes_pendientes": errores
}

archivo = carpeta / "convocatorias_detectadas.json"

archivo.write_text(
    json.dumps(
        reporte,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

print("===== CAUSA COLECTIVA JALISCO V4.0 =====")
print(f"Fuentes consultadas: {consultadas}")
print(f"Posibles oportunidades: {len(resultados)}")
print(f"Fuentes pendientes: {len(errores)}")
print(f"Reporte generado: {archivo}")

if consultadas == 0:
    raise SystemExit(1)
