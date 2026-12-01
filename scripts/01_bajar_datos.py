"""HUAYTAPALLANA (Huancayo): baja los insumos para simular el aluvión por rotura de laguna hacia el río Shullcas.

Pregunta de un suscriptor del canal ARNAI LAB que arma un sistema de alerta temprana con ESP32 (30-nov-2026).
Recorte chico: nevado Huaytapallana → valle del Shullcas → ciudad de Huancayo.

- FABDEM 30 m (relieve sin edificios ni árboles), UTM 18S.
- MERIT Hydro 3″: área drenada (upa) para saber qué lagunas drenan al Shullcas y trazar el río.
- Sentinel-2 (época seca 2024-2026, mediana): NDWI para el contorno de las lagunas, color verdadero para mapas.
- ESA WorldCover 2021 (10 m → 30 m, clase 50 = construido): define la "zona urbana" para el tiempo de llegada.
- WorldPop 2020 (100 m): personas en la zona que alcanza la ola. Se baja a 30 m como densidad × 900 m² (personas por píxel de 30 m).
Si un archivo ya existe, no se vuelve a bajar.

Lee: GEE_PROJECT del .env. Escribe: datos/huaytapallana/*.tif (~15 MB en total, no va a git).
Entorno por defecto: pixi run python scripts/01_bajar_datos.py
"""
import os
import urllib.request
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=FutureWarning)

import ee  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv()
ee.Initialize(project=os.environ["GEE_PROJECT"])

# Huancayo (~-12.07, -75.21) hasta las lagunas del nevado (~-11.92, -75.05)
DOMINIO = ee.Geometry.Rectangle([-75.32, -12.13, -74.95, -11.84])
SALIDA = Path("datos/huaytapallana")
SALIDA.mkdir(parents=True, exist_ok=True)


def bajar(imagen: ee.Image, nombre: str, escala: float) -> None:
    ruta = SALIDA / f"{nombre}.tif"
    if ruta.exists():
        print(f"{ruta} ya existe")
        return
    url = imagen.getDownloadURL({"region": DOMINIO, "scale": escala, "crs": "EPSG:32718", "format": "GEO_TIFF"})
    urllib.request.urlretrieve(url, ruta)
    print(f"{ruta} ({ruta.stat().st_size / 1e6:.1f} MB)")


bajar(ee.ImageCollection("projects/sat-io/open-datasets/FABDEM").filterBounds(DOMINIO).mosaic().toFloat(), "fabdem", 30)
bajar(ee.Image("MERIT/Hydro/v1_0_1").select("upa").unmask(0).toFloat(), "merit_upa", 90)

# Época seca (may-sep): menos nubes y lagunas en su nivel normal
s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(DOMINIO)
      .filter(ee.Filter.calendarRange(5, 9, "month")).filterDate("2024-01-01", "2026-11-30")
      .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20)))
if not (SALIDA / "s2_rgb.tif").exists():
    print("Escenas Sentinel-2:", s2.size().getInfo())
mediana = s2.median()
bajar(mediana.normalizedDifference(["B3", "B8"]).rename("ndwi").toFloat(), "s2_ndwi", 20)
bajar(mediana.select(["B4", "B3", "B2"]).divide(3000).multiply(255).clamp(0, 255).toByte(), "s2_rgb", 20)

bajar(ee.ImageCollection("ESA/WorldCover/v200").first().eq(50).reduceResolution(ee.Reducer.mean(), maxPixels=64)
      .rename("construido").toFloat(), "worldcover_construido", 30)
# WorldPop: personas por píxel de 100 m → a 30 m, densidad (personas/m²) × 900 m². OJO: pixelArea() se evalúa en la
# escala de SALIDA si no se fija su proyección; sin el reproject el total salía ~11 veces mayor (5.3 millones, 30-nov).
pop = ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "PER")).filter(ee.Filter.eq("year", 2020)).first()
area_nativa = ee.Image.pixelArea().reproject(pop.projection())
bajar(pop.divide(area_nativa).multiply(900).unmask(0).toFloat(), "worldpop2020_30m_v2", 30)
