# Método, supuestos y limitaciones

## La pregunta

Si se rompe el dique de una laguna del nevado Huaytapallana, ¿en cuántos minutos llega el agua a Huancayo? ¿Y cuántos de esos minutos le quedan a un sistema de alerta, según dónde ponga su sensor?

## Contexto

- **1-oct-1969:** sismo de magnitud 6.2 en la falla del Huaytapallana. **15 días después** colapsó el dique de la laguna Lazo Huntay (INDECI-CEPIG 2016).
- **Dic-1990:** avalancha de hielo sobre la laguna Chuspicocha.
- **2016:** INDECI-CEPIG, con el modelamiento del IGP en FLO-2D (relieve de 8 m), estimó para una rotura de Chuspicocha un caudal de 1,107 m³/s, llegada a la zona urbana en «1 hora» y entre 1,934 y 7,504 personas afectadas.
- **Hoy:** INAIGEM vigila las lagunas de la subcuenca del Shullcas.

## Cómo se modeló

1. **Relieve:** FABDEM 30 m (sin edificios ni árboles), en UTM 18S.
2. **Lagunas:** el contorno sale del índice de agua (NDWI) de una mediana de Sentinel-2 en época seca (2024-2026).
3. **Camino del agua:** dirección de flujo D8 con `pyflwdir` desde el centro de la laguna. En el abanico de Huancayo (bajo 3,450 m), el D8 se desvía en lo plano, así que se sigue el trazo del Shullcas de OpenStreetMap con un cauce grabado de 2 m.
4. **Falsos diques:** el relieve de 30 m tiene errores que, para el agua, son una pared (en la primera prueba el agua quedó atrapada junto a la laguna, a 24 m de alto). A lo largo del camino la cota solo puede bajar, lo que representa la brecha abierta en el dique. Como SFINCS pasa agua solo por las caras de las celdas, en cada paso diagonal se baja también la celda vecina.
5. **Dominio activo:** un corredor de 2 km a cada lado del camino, y hasta 6 km en el abanico bajo 3,300 m. Salida libre por las celdas más bajas del borde (hacia el Mantaro).
6. **Rotura:** hidrograma triangular con el volumen de la laguna. Base = 2V/Qp; sube en 1/3 de la base y empieza en el minuto 5. El pico de Chuspicocha es el del estudio de INDECI; el de Lazo Huntay sale de la fórmula de Popov citada por Huggel et al. (2002): Qmax = 0.00077 · V^1.017.
7. **SFINCS:** celdas de 30 m, 4 horas simuladas, mapas cada 60 s.
8. **Llegada:** el primer minuto en que una celda pasa de 30 cm de agua, contado desde el inicio de la rotura.
9. **Zona urbana:** la mancha construida continua más grande de ESA WorldCover 2021 (~71 km²).
10. **Personas:** WorldPop 2020 llevado a 30 m (densidad × 900 m²).
11. **Minutos de aviso:** llegada a la zona urbana menos la llegada al punto del sensor, cada 2 km a lo largo del río.

## Escenarios

| Carpeta | Laguna | Volumen (m³) | Pico (m³/s) | n de Manning |
|---|---|---:|---:|---:|
| `huayta-chuspi-q1107-n040` | Chuspicocha | 502,857 | 1,107 | 0.04 |
| `huayta-chuspi-q1107-n080` | Chuspicocha | 502,857 | 1,107 | 0.08 |
| `huayta-lazo-v963-n040` | Lazo Huntay | 962,813 | 937 | 0.04 |
| `huayta-lazo-v1500-n040` | Lazo Huntay | 1,500,000 | 1,471 | 0.04 |
| `huayta-lazo-v1500-n080` | Lazo Huntay | 1,500,000 | 1,471 | 0.08 |

El volumen de Lazo Huntay varía según la fuente (0.54, 0.96 o 1.8 millones de m³). La cifra de 962,813 m³ viene de un resumen del SINIA que cita una batimetría de INAIGEM y **está por confirmar** en el informe original. El escenario de 1.5 millones de m³ es propio: representa una avalancha que empuja más agua fuera de la laguna.

## Limitaciones (dilas siempre)

- **Agua limpia, no lodo.** Un aluvión real arrastra lodo y rocas que le suman volumen (a menudo de 1.5 a 2 veces) y fuerza. Subir la rugosidad lo frena en el modelo, pero eso **no** es más tiempo de aviso real. Para diseñar una alerta se usa el caso más rápido.
- **Relieve de 30 m.** La quebrada angosta y el cauce del Shullcas (10-20 m de ancho) se ven suavizados. El IGP usó 8 m.
- **Sin caudal base.** No se incluye el caudal normal del Shullcas ni del Mantaro.
- **Hidrograma simplificado.** La forma real de la brecha y su velocidad de apertura cambian el pico.
- **Población 2020** y mancha urbana 2021: la ciudad creció desde entonces.
- **Sin calibrar con un evento medido.** El contraste es con otro modelo (INDECI-IGP 2016), no con mediciones de campo.
