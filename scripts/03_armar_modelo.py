"""HUAYTAPALLANA: arma un modelo SFINCS de la ola por rotura de una laguna glaciar que baja por el río Shullcas a Huancayo.

Para un sistema de alerta temprana (ESP32): lo que interesa es CUÁNTOS MINUTOS tarda la ola en llegar a cada
punto del valle y a la ciudad. Referencia oficial para comparar: INDECI-CEPIG (set-2016) con modelamiento del IGP en
FLO-2D, rotura de Chuspicocha: caudal máximo 1,107 m³/s, llegada a la zona urbana en ~1 hora, > 6 m en la parte media.

Limitaciones (decirlas siempre):
- SFINCS simula AGUA LIMPIA. Un aluvión real arrastra lodo y rocas (más volumen, más lento en el abanico, más fuerza).
  El efecto de los escombros se aproxima subiendo la rugosidad de Manning (--manning), una de las preguntas de la colaboración.
- Relieve FABDEM 30 m: el cauce del Shullcas (~10-20 m) no se ve completo; las quebradas angostas se suavizan.
- El hidrograma de rotura es triangular con el volumen de la laguna y un pico de fórmula empírica o del estudio oficial.

Pasos: (1) traza con pyflwdir el camino del agua desde el centro de la laguna hasta el borde del dominio, (2) ubica la
entrada del caudal en el primer punto del camino fuera del espejo de agua (NDWI de Sentinel-2), (3) celdas activas en
un corredor de 2 km a cada lado del camino y hasta 6 km en el abanico bajo 3,300 m (Huancayo), (4) borde de salida
libre en las celdas del borde más bajas (hacia el Mantaro), (5) hidrograma triangular: sube en 1/3 de la base, base = 2·V/Qp.

Uso:   pixi run python scripts/03_armar_modelo.py modelos/huayta-chuspi-n040 --laguna chuspicocha --pico 1107 --volumen 502857 --manning 0.04
En el abanico (Huancayo, < 3,450 m) el camino sigue el trazo del Shullcas de OSM con un cauce grabado de 2 m (el D8 se desvía en lo plano).

Lee:   datos/huaytapallana/{fabdem,s2_ndwi}.tif, geo/huayta-osm-shullcas.geojson
Escribe: <carpeta>/ (modelo SFINCS, no va a git), <carpeta>/camino.geojson, <carpeta>/entrada.json
"""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyflwdir
import rasterio
from hydromt_sfincs import SfincsModel
from rasterio.warp import Resampling, reproject
from scipy import ndimage
from shapely.geometry import LineString, Point

# hydromt_sfincs 1.2.2 usa métodos de Index que pandas 2.x eliminó
for _metodo, _prueba in {"is_integer": pd.api.types.is_integer_dtype, "is_numeric": pd.api.types.is_numeric_dtype,
                         "is_floating": pd.api.types.is_float_dtype, "is_boolean": pd.api.types.is_bool_dtype,
                         "is_object": pd.api.types.is_object_dtype}.items():
    if not hasattr(pd.Index, _metodo):
        setattr(pd.Index, _metodo, lambda self, _p=_prueba: _p(self))

LAGUNAS = {  # centro del espejo de agua en OpenStreetMap (lon, lat)
    "chuspicocha": (-75.0690, -11.9023),
    "lazohuntay": (-75.0603, -11.9232),
}
parser = argparse.ArgumentParser()
parser.add_argument("carpeta")
parser.add_argument("--laguna", choices=list(LAGUNAS), required=True)
parser.add_argument("--pico", type=float, required=True, help="caudal máximo de la rotura [m³/s]")
parser.add_argument("--volumen", type=float, required=True, help="volumen que sale de la laguna [m³]")
parser.add_argument("--manning", type=float, default=0.04, help="rugosidad n de Manning (agua limpia ~0.04; con escombros 0.07-0.10)")
parser.add_argument("--horas", type=float, default=4.0, help="duración de la simulación")
args = parser.parse_args()
RAIZ = Path(args.carpeta)
RAIZ.mkdir(parents=True, exist_ok=True)
CRS = 32718

# ---------- 1. Relieve, agua y camino del agua ----------
with rasterio.open("datos/huaytapallana/fabdem.tif") as r:
    cota = r.read(1).astype(np.float32)
    transform, perfil = r.transform, r.profile
    b = r.bounds
ndwi = np.full(cota.shape, np.nan, dtype=np.float32)
with rasterio.open("datos/huaytapallana/s2_ndwi.tif") as r:
    reproject(rasterio.band(r, 1), ndwi, dst_transform=transform, dst_crs=CRS, resampling=Resampling.average)
agua = np.nan_to_num(ndwi) > 0.1

flw = pyflwdir.from_dem(cota, nodata=-9999, transform=transform, latlon=False, outlets="edge")
lago = gpd.GeoSeries([Point(LAGUNAS[args.laguna])], crs=4326).to_crs(CRS).iloc[0]
f0, c0 = rasterio.transform.rowcol(transform, lago.x, lago.y)
# Camino aguas abajo con idxs_ds (flw.path falla en numba con esta versión: "Cannot determine Numba type of Affine")
abajo = flw.idxs_ds
idx = [int(f0 * cota.shape[1] + c0)]
while abajo[idx[-1]] != idx[-1] and len(idx) < 100000:
    idx.append(int(abajo[idx[-1]]))
idx = np.asarray(idx)
filas, cols = np.unravel_index(idx, cota.shape)
xs, ys = rasterio.transform.xy(transform, filas, cols)
xs, ys = np.asarray(xs), np.asarray(ys)
dist = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])

# Espejo de la laguna = componente de agua que contiene el centro; entrada = primer punto del camino fuera de él (+60 m)
comp, _ = ndimage.label(agua)
f0, c0 = rasterio.transform.rowcol(transform, lago.x, lago.y)
espejo = comp == comp[f0, c0] if comp[f0, c0] > 0 else np.zeros_like(agua)
fuera = np.flatnonzero(~espejo[filas, cols])
k_salida = int(fuera[0]) if fuera.size else 0
k_entrada = int(np.searchsorted(dist, dist[k_salida] + 60))
entrada_xy = (float(xs[k_entrada]), float(ys[k_entrada]))
area_espejo = float(espejo.sum() * 900)
print(f"Laguna {args.laguna}: espejo {area_espejo / 1e4:.1f} ha a {cota[f0, c0]:.0f} m; "
      f"entrada a {dist[k_entrada]:.0f} m del centro, cota {cota[filas[k_entrada], cols[k_entrada]]:.0f} m; "
      f"camino de {dist[-1] / 1000:.1f} km hasta el borde (cota final {cota[filas[-1], cols[-1]]:.0f} m)")

# En el abanico plano el camino D8 se desvía (en Huancayo bajaba al sur en vez de ir al Mantaro, prueba del 30-nov):
# desde el primer punto a < 60 m del Shullcas de OSM se sigue el trazo real del río, con un cauce de HONDO m.
HONDO = 2.0
rio = gpd.read_file("geo/huayta-osm-shullcas.geojson").to_crs(CRS)
tramos = []
for g in rio.geometry:  # cada tramo orientado aguas abajo (inicio más alto que el final)
    a, z = [cota[rasterio.transform.rowcol(transform, *p)] for p in (g.coords[0], g.coords[-1])]
    tramos.append((max(a, z), list(g.coords) if a >= z else list(g.coords)[::-1]))
rio_linea = LineString([p for _, cs in sorted(tramos, key=lambda t: -t[0]) for p in cs])
# Solo en el abanico (< 3,450 m): en la quebrada el trazo de OSM no calza con el FABDEM (cortaba 29 m en una ladera) y el D8 sí.
cerca_rio = np.flatnonzero([rio_linea.distance(Point(x, y)) < 60 and cota[f, c] < 3450
                            for x, y, f, c in zip(xs, ys, filas, cols)])
cerca_rio = cerca_rio[cerca_rio > k_entrada]
k_union = int(cerca_rio[0]) if cerca_rio.size else len(xs) - 1
n_d8 = k_union + 1
if cerca_rio.size:
    from shapely.ops import substring
    resto = substring(rio_linea, rio_linea.project(Point(xs[k_union], ys[k_union])), rio_linea.length)
    tramo = LineString([(xs[k_union], ys[k_union])] + list(resto.coords))
    puntos = [tramo.interpolate(d) for d in np.arange(0, tramo.length, 10.0)]
    fr, cr = rasterio.transform.rowcol(transform, [p.x for p in puntos], [p.y for p in puntos])
    celdas = [(f, c) for f, c in zip(fr, cr) if 0 <= f < cota.shape[0] and 0 <= c < cota.shape[1]]
    celdas = [fc for i, fc in enumerate(celdas) if i == 0 or fc != celdas[i - 1]][1:]
    filas = np.concatenate([filas[:n_d8], [f for f, _ in celdas]])
    cols = np.concatenate([cols[:n_d8], [c for _, c in celdas]])
    xs, ys = (np.asarray(v) for v in rasterio.transform.xy(transform, filas, cols))
    dist = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
    print(f"Camino: D8 hasta el km {dist[k_union] / 1000:.1f} (cota {cota[filas[k_union], cols[k_union]]:.0f} m), "
          f"luego el Shullcas de OSM hasta el km {dist[-1] / 1000:.1f} (cauce de {HONDO} m)")

gpd.GeoDataFrame({"dist_m": [float(dist[-1])]}, geometry=[LineString(np.c_[xs, ys])], crs=CRS).to_file(RAIZ / "camino.geojson")

# Cauce forzado: a lo largo del camino la cota solo puede bajar (mínimo acumulado desde la laguna). Representa la brecha
# abierta en el dique de morrena y quita los "diques" falsos del FABDEM de 30 m en la quebrada angosta (puentes,
# píxeles que mezclan el fondo con las laderas). Sin esto el agua se queda atrapada junto al dique (prueba del 30-nov).
z_camino = cota[filas, cols].copy()
z_camino[n_d8:] -= HONDO  # tramo del Shullcas de OSM: cauce grabado
z_forzado = np.minimum.accumulate(z_camino)
cota[filas, cols] = z_forzado
# El camino D8 avanza en diagonal, pero SFINCS solo pasa agua por las caras de las celdas: en cada paso diagonal se baja
# también la celda que une ambos por una cara (si no, el cauce queda "cerrado por las esquinas"; prueba del 30-nov).
for i in range(len(filas) - 1):
    if filas[i] != filas[i + 1] and cols[i] != cols[i + 1]:
        f, c = filas[i], cols[i + 1]
        cota[f, c] = min(cota[f, c], z_forzado[i])
print(f"Cauce forzado: {(z_camino - z_forzado > 0.5).sum()} celdas bajadas, máx {np.max(z_camino - z_forzado):.1f} m "
      f"(dique en el km {dist[np.argmax(z_camino - z_forzado)] / 1000:.2f})")
relieve_forzado = Path(f"datos/huaytapallana/fabdem_cauce_{args.laguna}.tif")
with rasterio.open(relieve_forzado, "w", **{**perfil, "compress": "deflate"}) as w:
    w.write(cota, 1)

# ---------- 2. Celdas activas: corredor del valle + abanico de Huancayo ----------
en_camino = np.zeros(cota.shape, dtype=bool)
en_camino[filas[k_entrada:], cols[k_entrada:]] = True
d_camino = ndimage.distance_transform_edt(~en_camino) * 30.0
activa = ((d_camino <= 2000) | ((cota < 3300) & (d_camino <= 6000))) & ~espejo
activa &= np.isfinite(cota)
# solo la parte conectada con la entrada
comp_act, _ = ndimage.label(activa)
activa = comp_act == comp_act[filas[k_entrada], cols[k_entrada]]
print(f"Celdas activas: {activa.sum():,} ({activa.sum() * 900 / 1e6:.0f} km²)")

datos = Path("datos").resolve().as_posix()
catalogo = RAIZ / "catalogo.yml"
mascara_tif = RAIZ / "activa.tif"
with rasterio.open(mascara_tif, "w", **{**perfil, "dtype": "uint8", "nodata": 0, "compress": "deflate"}) as w:
    w.write(activa.astype(np.uint8), 1)
catalogo.write_text(f"""root: {datos}
fabdem_huayta:
  path: huaytapallana/fabdem_cauce_{args.laguna}.tif
  data_type: RasterDataset
  driver: raster
  crs: {CRS}
  meta: {{source_url: "Earth Engine projects/sat-io/open-datasets/FABDEM"}}
""", encoding="utf-8")

# ---------- 3. Modelo ----------
DX = 30
INICIO = pd.Timestamp("2026-01-01 00:00")
FIN = INICIO + pd.Timedelta(hours=args.horas)
mmax, nmax = cota.shape[1], cota.shape[0]
sf = SfincsModel(root=str(RAIZ), mode="w+", data_libs=[str(catalogo)])
sf.setup_grid(x0=b.left, y0=b.bottom, dx=DX, dy=DX, nmax=nmax, mmax=mmax, rotation=0, epsg=CRS)
sf.setup_dep(datasets_dep=[{"elevtn": "fabdem_huayta"}])
poligono = gpd.GeoDataFrame(geometry=[g for g, v in rasterio.features.shapes(activa.astype(np.uint8), mask=activa, transform=transform)
                                      for g in [__import__("shapely.geometry", fromlist=["shape"]).shape(g)]], crs=CRS)
sf.setup_mask_active(include_mask=poligono, reset_mask=True)
# Salida libre: celdas del borde del área activa más bajas (valle del Mantaro, al oeste)
sf.setup_mask_bounds(btype="outflow", zmax=float(np.nanmin(cota[activa]) + 15), reset_bounds=True)
fmt = "%Y%m%d %H%M%S"
sf.setup_config(tref=INICIO.strftime(fmt), tstart=INICIO.strftime(fmt), tstop=FIN.strftime(fmt),
                dtout=60, dtmaxout=86400, dthisout=30, alpha=0.5, advection=0,
                manning=args.manning, manning_land=args.manning, manning_sea=args.manning, rgh_lev_land=-9999)

# Hidrograma triangular con el volumen de la laguna: base = 2V/Qp; sube en 1/3 de la base; empieza al minuto 5
base = 2 * args.volumen / args.pico
t = pd.date_range(INICIO, FIN, freq="30s")
s = (t - INICIO).total_seconds().values
q = np.interp(s, [0, 300, 300 + base / 3, 300 + base, s[-1]], [0, 0, args.pico, 0, 0])
print(f"Hidrograma: pico {args.pico:,.0f} m³/s, base {base / 60:.1f} min, volumen {np.trapezoid(q, s):,.0f} m³")
entrada = gpd.GeoDataFrame({"index": [1]}, geometry=[Point(entrada_xy)], index=[1], crs=CRS)
sf.setup_discharge_forcing(timeseries=pd.DataFrame({1: q}, index=t), locations=entrada)

# Puntos de control cada 2 km a lo largo del camino (para tiempos de llegada en el gráfico)
marcas = np.arange(0, dist[-1] - dist[k_entrada], 2000)
kk = [int(np.searchsorted(dist, dist[k_entrada] + m)) for m in marcas]
obs = gpd.GeoDataFrame({"name": [f"km{m / 1000:.0f}" for m in marcas]}, geometry=[Point(xs[k], ys[k]) for k in kk], crs=CRS)
sf.setup_observation_points(locations=obs, merge=False)
sf.write()

json.dump({"laguna": args.laguna, "pico_m3s": args.pico, "volumen_m3": args.volumen, "manning": args.manning,
           "base_hidrograma_min": round(base / 60, 1), "inicio_rotura_s": 300,
           "entrada_xy_utm18s": entrada_xy, "espejo_ha": round(area_espejo / 1e4, 1),
           "cota_entrada_m": float(cota[filas[k_entrada], cols[k_entrada]]), "camino_km": round(float(dist[-1] - dist[k_entrada]) / 1000, 2),
           "celdas_activas": int(activa.sum())},
          open(RAIZ / "entrada.json", "w", encoding="utf-8"), indent=1)
print(f"SFINCS → {RAIZ}: {int((sf.mask > 0).sum()):,} celdas activas, n = {args.manning}")
