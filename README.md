# Aluvión Huaytapallana → Huancayo

**¿Cuántos minutos tardaría el agua en llegar a Huancayo si se rompe una laguna del nevado Huaytapallana?** Este repositorio lo simula con el software abierto **SFINCS** (Deltares, Países Bajos) y solo con datos públicos, y deja todo listo para que cualquiera lo repita, lo revise o lo mejore.

> ⚠️ **Demostración técnica, no aviso oficial.** Quienes vigilan estas lagunas son **INAIGEM**, la **ANA** y **Defensa Civil (INDECI)**. Esto no sirve para decidir evacuaciones.

Proyecto sin fines de lucro de Arnold Torres Larriega (ingeniero industrial, PMP), del lado filantrópico de [ARNAI LAB](https://www.arnailab.com). Nació de una colaboración con un suscriptor del canal que construye un sistema de alerta temprana con ESP32. Lo hice con apoyo de inteligencia artificial (Claude Code). No soy hidrólogo: si eres especialista y ves algo mal planteado, abre un *issue*. Esa revisión es justamente lo que busco.

## Resultado en una tabla

| Escenario (agua limpia, n = 0.04) | Volumen | Caudal pico | Llega a la zona urbana | Personas con > 30 cm |
|---|---:|---:|---:|---:|
| Chuspicocha | 0.50 millones de m³ | 1,107 m³/s (INDECI 2016) | **67 min** | ~4,400 |
| Lazo Huntay, lleno | ~0.96 millones de m³ (INAIGEM, por confirmar) | 937 m³/s | **66 min** | ~8,400 |
| Lazo Huntay con avalancha (escenario propio) | 1.5 millones de m³ | 1,471 m³/s | **59 min** | ~11,100 |

**Contraste con el estudio oficial:** INDECI-CEPIG con el IGP (set-2016), con otro modelo (FLO-2D) y otro relieve (8 m), calculó para Chuspicocha **«1 hora»** hasta la zona urbana y entre 1,934 y 7,504 personas afectadas. Este modelo da 67 min y ~4,400 personas: la misma hora y el mismo orden de magnitud. No reemplaza ese estudio, se suma a él.

![Minutos de llegada según el kilómetro del Shullcas](resultados/perfil-llegada.png)

### Minutos de aviso según dónde va el sensor (peor caso)

| Dónde va el sensor | Minutos de aviso para Huancayo |
|---|---:|
| Salida de la laguna (km 0-2) | 51-58 min |
| km 10 | 31 min |
| Cerca de la Hacienda Acopalca (km 12-14) | 22-27 min |
| km 20 | 6 min |

A cada número hay que restarle lo que tarda el sistema en detectar, transmitir y hacer sonar la sirena.

![Minutos de aviso según el sensor](resultados/minutos-de-aviso-segun-sensor.png)

### La trampa de los escombros

Con la rugosidad al doble (n = 0.08, cauce con piedras) la ola tarda **187 min** en vez de 67. **Eso no es más tiempo de aviso:** SFINCS mueve agua limpia, y un aluvión real arrastra lodo y rocas que le suman volumen y fuerza. Para diseñar una alerta se usa el caso más rápido. Para simular el lodo de verdad hace falta un modelo de flujo de detritos (por ejemplo, r.avaflow, que es libre).

### Lo que sale para un sistema de alerta

- Cuando llega la ola, el agua sube de 30 cm a 5-12 m en 1 a 3 minutos. Una crecida por lluvia sube centímetros por hora. Una regla como **«más de 1 m en 2 minutos = alarma»** distingue las dos cosas. Es un umbral de partida, para afinar con pruebas de campo.
- Un sensor ultrasónico típico mide hasta ~4.5 m: una ola de 10 m lo supera o se lo lleva. **Sensor callado = alarma**, no «sin datos».
- El 1-oct-1969 un sismo en la falla del Huaytapallana precedió en 15 días a la rotura del dique de Lazo Huntay (INDECI 2016). Después de un sismo, la vigilancia dura semanas.

Método, supuestos y limitaciones: **[docs/metodo.md](docs/metodo.md)**. Fuentes y licencias de cada dato: **[docs/fuentes.md](docs/fuentes.md)**.

## Cómo repetirlo

Necesitas [pixi](https://pixi.sh), [Docker Desktop](https://www.docker.com/products/docker-desktop/) y una cuenta gratuita de [Google Earth Engine](https://earthengine.google.com/) (uso no comercial). Ocupa ~200 MB de datos y modelos; cada simulación tarda segundos o pocos minutos en una PC normal.

```bash
git clone https://github.com/arndev10/aluvion-huaytapallana
cd aluvion-huaytapallana
pixi install
cp .env.example .env          # y pon tu proyecto de Earth Engine
bash scripts/correr_todo.sh   # datos → OSM → 5 modelos → SFINCS → resultados/
```

Paso por paso:

| Script | Qué hace |
|---|---|
| `scripts/01_bajar_datos.py` | Relieve FABDEM, MERIT Hydro, Sentinel-2 (contorno de las lagunas), ESA WorldCover y WorldPop desde Earth Engine → `datos/` |
| `scripts/02_bajar_osm.py` | Lugares, vías y el río Shullcas de OpenStreetMap → `geo/` (ya vienen incluidos) |
| `scripts/03_armar_modelo.py` | Arma un modelo SFINCS por escenario: camino del agua, cauce forzado (quita los falsos diques del relieve), hidrograma de rotura |
| `scripts/04_correr_sfincs.sh` | Corre SFINCS con la imagen oficial de Docker `deltares/sfincs-cpu` |
| `scripts/05_analisis.py` | Minutos de llegada, profundidad, personas, minutos de aviso por sensor y figuras → `resultados/` |

¿Quieres probar otra laguna, otro volumen u otra rugosidad? Cambia los parámetros de `03_armar_modelo.py` (`--pico`, `--volumen`, `--manning`) o agrega una fila en `correr_todo.sh`.

```
scripts/     pipeline numerado del 01 al 05
geo/         lugares, vías y río Shullcas de OpenStreetMap (GeoJSON)
resultados/  tablas (csv, json) y figuras de los 5 escenarios
docs/        método, limitaciones y fuentes
datos/ modelos/   se generan con los scripts (no se versionan)
```

## Licencias

- **Código** (`scripts/`): [MIT](LICENSE).
- **Textos y figuras propias**: [CC BY 4.0](LICENSE-DOCS.md).
- **Resultados** (`resultados/`): derivan del relieve **FABDEM (CC BY-NC-SA 4.0)**, así que **no se pueden usar con fines comerciales** y se comparten con la misma licencia. Por eso el relieve no está en el repo: se baja de su fuente con `01_bajar_datos.py`.
- **Datos de terceros:** conservan su licencia. Los `geo/huayta-osm-*` son © colaboradores de OpenStreetMap ([ODbL](https://opendatacommons.org/licenses/odbl/)). Tabla completa en [docs/fuentes.md](docs/fuentes.md).

## Agradecimientos

A **Deltares** por publicar SFINCS y HydroMT como software abierto. Al **INDECI** y al **IGP** por el estudio de 2016 que sirvió de contraste, y al **INAIGEM** por vigilar estas lagunas. A quienes publican relieves, imágenes satelitales y mapas abiertos: sin eso, este trabajo no existiría.

---

### English summary

Open simulation of a glacial lake outburst flood (GLOF) from the Huaytapallana glacier (Chuspicocha and Lazo Huntay lakes) down the Shullcas river to the city of Huancayo, Peru, using Deltares' open-source SFINCS model and only public data (FABDEM, Sentinel-2, WorldCover, WorldPop, OpenStreetMap). The flood front reaches the urban area in 59-67 minutes, in line with the official INDECI-IGP 2016 study ("1 hour", FLO-2D, 8 m DEM). A sensor at the lake outlet would give 51-58 minutes of warning; at km 20, only 6. Doubling Manning's roughness slows the wave to 187 min, but that is not extra warning time: the model routes clear water, while a real debris flow gains volume. This is a technical demonstration, not an official warning. Code under MIT; results derive from FABDEM (CC BY-NC-SA 4.0) and are for non-commercial use only. Feedback from specialists is very welcome: please open an issue.
