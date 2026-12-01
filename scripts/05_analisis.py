"""HUAYTAPALLANA: tiempos de llegada de la ola, profundidad, personas alcanzadas y minutos de aviso según dónde va el sensor.

Lee los modelos SFINCS de scripts/03 (uno por escenario) y produce lo que necesita un sistema de alerta temprana:
1. Mapa de "minutos desde la rotura hasta que el agua pasa de 30 cm" en cada celda.
2. Llegada a lugares con nombre (OSM) y a la primera manzana construida (ESA WorldCover, ≥ 30 % construido).
3. Personas (WorldPop 2020) en celdas con > 30 cm y > 1 m.
4. Minutos de aviso para Huancayo si el sensor está en el km X del valle = llegada a la zona urbana − llegada al km X.
5. Comparación con la referencia oficial: INDECI-CEPIG (set-2016, modelo del IGP en FLO-2D, rotura de Chuspicocha,
   1,107 m³/s): "tiempo de llegada a la zona urbana de 1 hora", "altura de inundación superior a 6 m en la parte media".

Llegada = primer minuto (salida cada 60 s) con > 30 cm de agua, contado desde que empieza la rotura (minuto 5 del modelo).

Entorno por defecto: pixi run python scripts/05_analisis.py
Lee: modelos/huayta-*/ (sfincs_map.nc, sfincs_his.nc, entrada.json, camino.geojson), datos/huaytapallana/*.tif,
     geo/huayta-osm-{lugares,vias}.geojson
Escribe: modelos/huayta-*/{llegada_min,hmax}.tif, resultados/ (csv, json, figuras)
"""
import json
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
import xarray as xr  # noqa: E402
from matplotlib.colors import BoundaryNorm, LightSource, ListedColormap  # noqa: E402
from shapely.geometry import Point  # noqa: E402

SALIDA = Path("resultados")
SALIDA.mkdir(parents=True, exist_ok=True)
UMBRAL = 0.3  # m
INICIO_ROTURA = 300  # s (scripts/03)
AVISO = ("Demostración técnica, no aviso oficial · SFINCS con agua limpia (un aluvión real lleva lodo y rocas) · "
         "Relieve FABDEM 30 m · Calles y lugares: © OpenStreetMap")
ESCENARIOS = {  # carpeta: (etiqueta corta, etiqueta larga)
    "huayta-chuspi-q1107-n040": ("Chuspicocha, agua limpia", "Chuspicocha · 0.50 Mm³ · 1,107 m³/s (INDECI) · n = 0.04"),
    "huayta-chuspi-q1107-n080": ("Chuspicocha, con escombros", "Chuspicocha · 0.50 Mm³ · 1,107 m³/s · n = 0.08 (escombros)"),
    "huayta-lazo-v963-n040": ("Lazo Huntay, lleno", "Lazo Huntay · 0.96 Mm³ (INAIGEM, por confirmar) · 937 m³/s · n = 0.04"),
    "huayta-lazo-v1500-n040": ("Lazo Huntay, avalancha", "Lazo Huntay · 1.5 Mm³ (escenario propio: avalancha) · 1,471 m³/s · n = 0.04"),
    "huayta-lazo-v1500-n080": ("Lazo Huntay, avalancha + escombros", "Lazo Huntay · 1.5 Mm³ · 1,471 m³/s · n = 0.08"),
}
LUGARES_CLAVE = ["Hacienda Acopalca", "Vilcacoto", "Cullpa Alta", "Uñas", "San Carlos", "Huancayo", "El Tambo"]

with rasterio.open("datos/huaytapallana/fabdem.tif") as r:
    cota, transform, perfil = r.read(1), r.transform, r.profile
    b = r.bounds
EXTENT = (b.left, b.right, b.bottom, b.top)
construido = rasterio.open("datos/huaytapallana/worldcover_construido.tif").read(1)
personas = np.nan_to_num(rasterio.open("datos/huaytapallana/worldpop2020_30m_v2.tif").read(1).clip(0))
assert construido.shape == cota.shape == personas.shape, "las capas deben estar en la misma rejilla de 30 m (scripts/01)"
# Zona urbana de Huancayo = la mancha construida continua más grande (≥ 30 % construido, huecos de 2 celdas cerrados).
# Con "cualquier píxel construido" la ola "llegaba a la ciudad" en 21 min por casas sueltas del valle alto (30-nov).
from scipy import ndimage  # noqa: E402
_manchas, _n = ndimage.label(ndimage.binary_closing(construido >= 0.3, iterations=2))
urbano = _manchas == (np.argmax(ndimage.sum(np.ones_like(_manchas), _manchas, range(1, _n + 1))) + 1)
print(f"Zona urbana de Huancayo: {urbano.sum() * 900 / 1e6:.1f} km², cota {cota[urbano].min():.0f}-{cota[urbano].max():.0f} m")

lugares = gpd.read_file("geo/huayta-osm-lugares.geojson").to_crs(32718)
vias = gpd.read_file("geo/huayta-osm-vias.geojson").to_crs(32718) if Path("geo/huayta-osm-vias.geojson").exists() else None
filas_l, cols_l = rasterio.transform.rowcol(transform, lugares.geometry.x.values, lugares.geometry.y.values)
yy, xx = np.mgrid[0:cota.shape[0], 0:cota.shape[1]]


def guardar(ruta: Path, datos: np.ndarray) -> None:
    with rasterio.open(ruta, "w", **{**perfil, "dtype": "float32", "nodata": np.nan, "compress": "deflate"}) as w:
        w.write(datos.astype(np.float32), 1)


def analizar(carpeta: Path) -> dict:
    m = xr.open_dataset(carpeta / "sfincs_map.nc")
    zb = m["zb"].values
    t = (m["time"].values - m["time"].values[0]) / np.timedelta64(1, "s")
    llegada = np.full(zb.shape, np.nan, dtype=np.float32)
    for k in range(len(t)):
        mojada = (m["zs"].isel(time=k).values - zb) > UMBRAL
        nueva = mojada & np.isnan(llegada)
        llegada[nueva] = (t[k] - INICIO_ROTURA) / 60
    hmax = m["hmax"].values.squeeze() if "hmax" in m else np.nanmax(m["h"].values, axis=0)
    # sfincs_map.nc va de sur a norte; la rejilla del modelo es la misma del FABDEM (scripts/03)
    llegada, hmax = np.flipud(llegada), np.flipud(np.where(np.isfinite(hmax), hmax, 0))
    hmax[~np.isfinite(llegada)] = 0
    guardar(carpeta / "llegada_min.tif", llegada)
    guardar(carpeta / "hmax.tif", hmax)

    entrada = json.load(open(carpeta / "entrada.json", encoding="utf-8"))
    alcanzado_urb = urbano & np.isfinite(llegada)
    t_urbano = float(np.nanmin(llegada[alcanzado_urb])) if alcanzado_urb.any() else np.nan
    res = {"carpeta": carpeta.name, **entrada,
           "llegada_zona_urbana_min": round(t_urbano, 1),
           "area_alcanzada_km2": round(float(np.isfinite(llegada).sum() * 900 / 1e6), 2),
           "personas_30cm": int(round(personas[hmax > 0.3].sum(), -1)),
           "personas_1m": int(round(personas[hmax > 1.0].sum(), -1)),
           "area_urbana_alcanzada_ha": round(float(alcanzado_urb.sum() * 0.09), 1)}
    # Lugares: celda alcanzada más temprana a menos de 400 m del punto de OSM
    for nombre in LUGARES_CLAVE:
        sel = np.flatnonzero(lugares.nombre.values == nombre)
        if not sel.size:
            continue
        f, c = filas_l[sel[0]], cols_l[sel[0]]
        cerca = ((yy - f) ** 2 + (xx - c) ** 2) <= (400 / 30) ** 2
        v = llegada[cerca]
        res[f"llega_{nombre}"] = round(float(np.nanmin(v)), 1) if np.isfinite(v).any() else None
        res[f"hmax_{nombre}"] = round(float(hmax[cerca].max()), 1)
    # Llegada a lo largo del camino (puntos cada 2 km del sfincs_his.nc)
    his = xr.open_dataset(carpeta / "sfincs_his.nc")
    th = (his["time"].values - his["time"].values[0]) / np.timedelta64(1, "s")
    prof = []
    for i, n in enumerate(his["station_name"].values):
        d = his["point_zs"].values[:, i] - his["point_zb"].values[i]
        w = np.flatnonzero(d > UMBRAL)
        nombre = n.decode().strip() if isinstance(n, bytes) else str(n).strip()
        prof.append({"km": float(nombre[2:]), "cota_m": float(his["point_zb"].values[i]),
                     "llegada_min": (th[w[0]] - INICIO_ROTURA) / 60 if w.size else np.nan,
                     "hmax_m": float(np.nanmax(d)) if np.isfinite(d).any() else 0.0})
    res["perfil"] = prof
    return res, llegada, hmax


resultados, capas = [], {}
for carpeta, (corta, larga) in ESCENARIOS.items():
    ruta = Path("modelos") / carpeta
    if not (ruta / "sfincs_map.nc").exists():
        print(f"(falta {carpeta}, se salta)")
        continue
    res, llegada, hmax = analizar(ruta)
    res["escenario"], res["etiqueta"] = corta, larga
    resultados.append(res)
    capas[carpeta] = (llegada, hmax)
    print(f"{corta:38} zona urbana {res['llegada_zona_urbana_min']:>6} min · {res['personas_30cm']:>6,} pers. > 30 cm · "
          f"{res['personas_1m']:>6,} > 1 m · " + " · ".join(f"{n} {res.get('llega_' + n)}" for n in LUGARES_CLAVE))

tabla = pd.DataFrame([{k: v for k, v in r.items() if k != "perfil"} for r in resultados])
tabla.to_csv(SALIDA / "escenarios.csv", index=False)

# ---------- Minutos de aviso según dónde va el sensor ----------
filas_aviso = []
for r in resultados:
    for p in r["perfil"]:
        if np.isfinite(p["llegada_min"]) and p["llegada_min"] <= r["llegada_zona_urbana_min"]:
            filas_aviso.append({"escenario": r["escenario"], "km_desde_laguna": p["km"], "cota_m": round(p["cota_m"]),
                                "llegada_al_sensor_min": round(p["llegada_min"], 1),
                                "aviso_para_huancayo_min": round(r["llegada_zona_urbana_min"] - p["llegada_min"], 1)})
aviso = pd.DataFrame(filas_aviso)
aviso.to_csv(SALIDA / "minutos-de-aviso-segun-sensor.csv", index=False)

json.dump({"umbral_m": UMBRAL, "referencia_oficial": {
    "fuente": "INDECI-CEPIG, 'Probable desembalse de la laguna Chuspicocha, en el Nevado de Huaytapallana y su probable "
              "impacto en la ciudad de Huancayo', set-2016 (modelamiento del IGP con FLO-2D)",
    "caudal_max_m3s": 1107, "llegada_zona_urbana_h": 1, "llegada_mantaro_h": 2, "altura_parte_media_m": "> 6",
    "personas_afectadas": "1,934 (hasta 7,504 en las márgenes del Shullcas)"},
    "escenarios": resultados}, open(SALIDA / "resumen.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)

# ---------- Figuras ----------
sombra = LightSource(azdeg=315, altdeg=40).hillshade(np.where(np.isfinite(cota), cota, 3200), vert_exag=1.5, dx=30, dy=30)
halo = [pe.withStroke(linewidth=2.4, foreground="white")]
CORTES = [0, 10, 20, 30, 45, 60, 90, 120, 240]
COLORES = ListedColormap(["#67000d", "#cb181d", "#ef3b2c", "#fc9272", "#fdd0a2", "#9ecae1", "#4292c6", "#08519c"])
norma = BoundaryNorm(CORTES, COLORES.N)
shullcas = gpd.read_file("geo/huayta-osm-shullcas.geojson").to_crs(32718)
lagos = gpd.GeoSeries([Point(-75.0690, -11.9023), Point(-75.0603, -11.9232)], crs=4326).to_crs(32718)


def rotular(eje, caja, max_lugares=12, max_vias=6):
    if vias is not None:
        en = vias.cx[caja[0]:caja[1], caja[2]:caja[3]]
        principales = en[en.tipo.isin(["trunk", "primary", "secondary"])]
        en.plot(ax=eje, color="#555", lw=0.5, alpha=0.7, zorder=3)
        principales.plot(ax=eje, color="#333", lw=0.9, zorder=3)
        # nombre de las vías principales más largas, una vez cada una
        con_nombre = principales[principales.nombre != ""].copy()
        con_nombre["largo"] = con_nombre.length
        for nombre, g in con_nombre.sort_values("largo", ascending=False).groupby("nombre", sort=False):
            if max_vias <= 0:
                break
            p = g.geometry.iloc[0].interpolate(0.5, normalized=True)
            if caja[0] < p.x < caja[1] and caja[2] < p.y < caja[3]:
                eje.text(p.x, p.y, nombre, fontsize=6, color="#333", style="italic", ha="center", path_effects=halo, zorder=6)
                max_vias -= 1
    en = lugares.cx[caja[0]:caja[1], caja[2]:caja[3]]
    orden = {"city": 0, "town": 1, "suburb": 2, "village": 3, "hamlet": 4, "neighbourhood": 5, "quarter": 5, "locality": 6}
    en = en.assign(o=en.tipo.map(orden).fillna(9)).sort_values("o")
    puestos = []
    sep = (caja[1] - caja[0]) / 14
    for fila in en.itertuples():
        if len(puestos) >= max_lugares or not fila.nombre:
            continue
        if any(np.hypot(fila.geometry.x - x, fila.geometry.y - y) < sep for x, y in puestos):
            continue
        puestos.append((fila.geometry.x, fila.geometry.y))
        eje.plot(fila.geometry.x, fila.geometry.y, "o", ms=3, color="#222", mec="white", mew=0.6, zorder=6)
        eje.text(fila.geometry.x, fila.geometry.y + (caja[3] - caja[2]) * 0.012, fila.nombre, fontsize=7 if fila.o < 3 else 6.5,
                 weight="bold" if fila.o < 2 else "normal", ha="center", path_effects=halo, zorder=7)


def mapa_llegada(carpeta, caja, nombre_png, titulo):
    llegada, _ = capas[carpeta]
    r = next(x for x in resultados if x["carpeta"] == carpeta)
    fig, eje = plt.subplots(figsize=(12, 9), dpi=150)
    eje.imshow(sombra, cmap="gray", vmin=0.1, vmax=1, extent=EXTENT)
    im = eje.imshow(llegada, cmap=COLORES, norm=norma, extent=EXTENT, interpolation="nearest", alpha=0.9, zorder=2)
    eje.contour(np.flipud(urbano.astype(float)), levels=[0.5], colors="#7a5c00", linewidths=0.4, extent=EXTENT, origin="lower", zorder=2)
    shullcas.plot(ax=eje, color="#0b4ea2", lw=0.6, alpha=0.7, zorder=3)
    rotular(eje, caja)
    for p, n in zip(lagos, ["Chuspicocha", "Lazo Huntay"]):
        if caja[0] < p.x < caja[1] and caja[2] < p.y < caja[3]:  # si no, el texto sale fuera del marco
            eje.scatter([p.x], [p.y], marker="v", s=60, color="#0b4ea2", edgecolor="white", zorder=8)
            eje.text(p.x + 400, p.y, n, fontsize=8, color="#0b4ea2", weight="bold", path_effects=halo, zorder=8)
    eje.set_xlim(caja[0], caja[1])
    eje.set_ylim(caja[2], caja[3])
    eje.set_axis_off()
    barra = fig.colorbar(im, ax=eje, shrink=0.6, pad=0.01, ticks=CORTES)
    barra.set_label("Minutos desde la rotura hasta que el agua pasa de 30 cm")
    eje.set_title(f"{titulo}\n{r['etiqueta']} · llega a la zona urbana en {r['llegada_zona_urbana_min']:.0f} min", fontsize=11)
    fig.text(0.01, 0.01, AVISO, fontsize=7, color="#a01010")
    fig.savefig(SALIDA / nombre_png, bbox_inches="tight")
    plt.close(fig)


GENERAL = (b.left + 6000, b.right - 1500, b.bottom + 1000, b.top - 2500)
HUANCAYO = (469500, 486000, 8659500, 8672500)
principal = "huayta-chuspi-q1107-n040"
if principal in capas:
    mapa_llegada(principal, GENERAL, "mapa-llegada-chuspicocha.png", "Si se rompe la laguna Chuspicocha: ¿en cuántos minutos llega el agua?")
    mapa_llegada(principal, HUANCAYO, "mapa-llegada-chuspicocha-huancayo.png", "Huancayo: minutos de llegada por calle")
peor = "huayta-lazo-v1500-n040"
if peor in capas:
    mapa_llegada(peor, GENERAL, "mapa-llegada-lazohuntay-1500.png", "Si una avalancha vacía la laguna Lazo Huntay: ¿en cuántos minutos llega el agua?")
    mapa_llegada(peor, HUANCAYO, "mapa-llegada-lazohuntay-1500-huancayo.png", "Huancayo: minutos de llegada por calle")

# Profundidad máxima en Huancayo (escenario principal)
if principal in capas:
    _, hmax = capas[principal]
    fig, eje = plt.subplots(figsize=(12, 9), dpi=150)
    eje.imshow(sombra, cmap="gray", vmin=0.1, vmax=1, extent=EXTENT)
    cp = ListedColormap(["#bfe3ff", "#7cc0f5", "#3b8fe0", "#1f5cb8", "#78145a"])
    cortes_h = [0.3, 0.6, 1.2, 1.8, 3.0, 50]
    im = eje.imshow(np.where(hmax > 0.3, hmax, np.nan), cmap=cp, norm=BoundaryNorm(cortes_h, cp.N), extent=EXTENT,
                    interpolation="nearest", zorder=2)
    rotular(eje, HUANCAYO)
    eje.set_xlim(HUANCAYO[0], HUANCAYO[1])
    eje.set_ylim(HUANCAYO[2], HUANCAYO[3])
    eje.set_axis_off()
    barra = fig.colorbar(im, ax=eje, shrink=0.6, pad=0.01, ticks=cortes_h[:-1])
    barra.set_label("Profundidad máxima del agua (m)")
    eje.set_title("Huancayo: profundidad máxima si se rompe Chuspicocha (1,107 m³/s, agua limpia)", fontsize=11)
    fig.text(0.01, 0.01, AVISO, fontsize=7, color="#a01010")
    fig.savefig(SALIDA / "mapa-profundidad-chuspicocha-huancayo.png", bbox_inches="tight")
    plt.close(fig)

# Perfil: llegada vs distancia, todos los escenarios + referencia INDECI
fig, eje = plt.subplots(figsize=(10, 5.5), dpi=150)
for r, color in zip(resultados, ["#1f5cb8", "#7fa6e0", "#c0392b", "#8e1b10", "#e59866"]):
    p = pd.DataFrame(r["perfil"]).dropna()
    eje.plot(p.km, p.llegada_min, "-o", ms=3, color=color, label=f"{r['escenario']} → zona urbana {r['llegada_zona_urbana_min']:.0f} min")
eje.axhline(60, color="0.3", ls="--", lw=1)
eje.text(0.5, 62, "INDECI-IGP 2016 (FLO-2D, Chuspicocha): ~1 hora a la zona urbana", fontsize=8, color="0.3")
eje.set_xlabel("Kilómetros río abajo desde la laguna (por el Shullcas)")
eje.set_ylabel("Minutos desde la rotura")
eje.set_title("¿Cuánto tarda el agua en bajar del Huaytapallana a Huancayo?")
eje.grid(alpha=0.3)
eje.legend(fontsize=7.5, loc="upper left")
fig.text(0.01, 0.005, AVISO, fontsize=6.5, color="#a01010")
fig.savefig(SALIDA / "perfil-llegada.png", bbox_inches="tight")
plt.close(fig)

# Minutos de aviso según la posición del sensor
fig, eje = plt.subplots(figsize=(10, 5.5), dpi=150)
# Solo agua limpia (n = 0.04): es el caso MÁS RÁPIDO y con él se diseña el aviso. Las corridas "con escombros" solo
# frenan el agua (más Manning) sin sumar el volumen que recoge un aluvión real: darían minutos de aviso falsamente holgados.
rapidos = aviso[~aviso.escenario.str.contains("escombros")]
for (esc, g), color in zip(rapidos.groupby("escenario", sort=False), ["#1f5cb8", "#c0392b", "#8e1b10"]):
    eje.plot(g.km_desde_laguna, g.aviso_para_huancayo_min, "-o", ms=3, color=color, label=esc)
eje.text(0.99, 0.97, "Escenarios con agua limpia: los más rápidos.\nPara diseñar la alerta se usa el peor caso.",
         transform=eje.transAxes, ha="right", va="top", fontsize=8, color="0.3")
eje.set_xlabel("Dónde pones el sensor (km río abajo desde la laguna)")
eje.set_ylabel("Minutos de aviso para Huancayo")
eje.set_title("Mientras más arriba el sensor, más minutos para evacuar\n(sin contar el tiempo de detección, radio y sirena)")
eje.grid(alpha=0.3)
eje.legend(fontsize=8, loc="lower left")
fig.text(0.01, 0.005, AVISO, fontsize=6.5, color="#a01010")
fig.savefig(SALIDA / "minutos-de-aviso-segun-sensor.png", bbox_inches="tight")
plt.close(fig)
print("Listo →", SALIDA)
