"""HUAYTAPALLANA: lugares, vías, puentes, ríos, colegios y centros de salud de OpenStreetMap (Huancayo y valle del Shullcas).

Sirven para rotular los mapas (sin calles ni lugares "se ve muy raw") y para contar qué queda en el camino de la ola.
Polígonos (colegios, hospitales) se reducen a su punto central; vías y ríos van como líneas.

Lee: nada. Escribe: geo/huayta-osm-{lugares,vias,rios,educacion,salud}.geojson (livianos, sí van a git)
Entorno por defecto: pixi run python scripts/02_bajar_osm.py
"""
import json
import time
from pathlib import Path

import requests

RECUADRO = (-12.13, -75.32, -11.84, -74.95)  # sur, oeste, norte, este (scripts/01)
SERVIDORES = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
              "https://overpass.private.coffee/api/interpreter"]
CONSULTAS = {  # nombre: (filtro, ¿líneas?)
    "lugares": ('(node["place"~"^(city|town|village|suburb|hamlet|neighbourhood|locality|quarter)$"]({b}););', False),
    "vias": ('(way["highway"~"^(trunk|primary|secondary|tertiary)$"]({b}););', True),
    "rios": ('(way["waterway"="river"]({b}););', True),
    "educacion": ('(nwr["amenity"~"^(school|kindergarten|college|university)$"]({b}););', False),
    "salud": ('(nwr["amenity"~"^(hospital|clinic|doctors)$"]({b});nwr["healthcare"~"^(centre|hospital|clinic)$"]({b}););', False),
}
caja = ",".join(map(str, RECUADRO))

for nombre, (filtro, lineas) in CONSULTAS.items():
    if Path(f"geo/huayta-osm-{nombre}.geojson").exists():
        print(f"{nombre:10} ya existe", flush=True)
        continue
    consulta = f"[out:json][timeout:150];{filtro.format(b=caja)}{'out geom;' if lineas else 'out center tags;'}"
    for url in SERVIDORES * 2:
        try:
            respuesta = requests.post(url, data={"data": consulta}, timeout=100,
                                      headers={"User-Agent": "aluvion-huaytapallana (demo sin fines de lucro)"})
            respuesta.raise_for_status()
            elementos = respuesta.json()["elements"]
            break
        except (requests.RequestException, ValueError) as error:
            print(f"  {nombre}: {url.split('/')[2]} falló ({type(error).__name__}), reintentando…", flush=True)
            time.sleep(10)
    else:
        raise SystemExit(f"No se pudo bajar {nombre} de ningún servidor de Overpass")

    features = []
    for e in elementos:
        t = e.get("tags", {})
        props = {"osm_id": f"{e['type']}/{e['id']}", "nombre": t.get("name", ""),
                 "tipo": t.get("place") or t.get("highway") or t.get("waterway") or t.get("amenity") or t.get("healthcare"),
                 "puente": t.get("bridge") == "yes"}
        if lineas:
            coords = [[p["lon"], p["lat"]] for p in e.get("geometry", [])]
            if len(coords) < 2:
                continue
            geom = {"type": "LineString", "coordinates": coords}
        else:
            p = e.get("center") or {"lat": e.get("lat"), "lon": e.get("lon")}
            if p["lat"] is None:
                continue
            geom = {"type": "Point", "coordinates": [p["lon"], p["lat"]]}
        features.append({"type": "Feature", "properties": props, "geometry": geom})

    archivo = Path(f"geo/huayta-osm-{nombre}.geojson")
    archivo.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    print(f"{nombre:10} {len(features):>5} → {archivo}", flush=True)
    time.sleep(5)

# ---------- El río Shullcas (lo usa scripts/03 en el abanico de Huancayo) ----------
# La consulta de ríos por Overpass suele fallar por saturación; el Shullcas se baja directo de la API de OSM
# (ways 178385199 y 329624838). El archivo ya viene en geo/, esto es solo para regenerarlo.
SHULLCAS_WAYS = [178385199, 329624838]
archivo = Path("geo/huayta-osm-shullcas.geojson")
if archivo.exists():
    print("shullcas   ya existe", flush=True)
else:
    features = []
    for way in SHULLCAS_WAYS:
        r = requests.get(f"https://api.openstreetmap.org/api/0.6/way/{way}/full.json", timeout=60,
                         headers={"User-Agent": "aluvion-huaytapallana (demo sin fines de lucro)"})
        r.raise_for_status()
        elementos = r.json()["elements"]
        nodos = {e["id"]: (e["lon"], e["lat"]) for e in elementos if e["type"] == "node"}
        w = next(e for e in elementos if e["type"] == "way")
        features.append({"type": "Feature", "properties": {"osm_id": f"way/{way}", "nombre": w.get("tags", {}).get("name", "")},
                         "geometry": {"type": "LineString", "coordinates": [nodos[n] for n in w["nodes"]]}})
    archivo.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    print(f"shullcas   {len(features):>5} → {archivo}", flush=True)
