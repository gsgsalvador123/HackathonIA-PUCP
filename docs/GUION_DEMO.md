# Guion de la demo (video y final)

Duración sugerida: 3–4 minutos. Todo corre en local con el episodio guardado (no depende de internet).

**Antes de grabar:**
1. `python scripts/seed.py` (BD limpia con el episodio de lluvias de fin de enero de 2026).
2. Levanta la API y el panel (`iniciar.ps1` en Windows).
3. Abre http://localhost:3000 y entra como `admin@asociacion.local` (contraseña en `app/data_runtime/CREDENCIALES_DEMO.txt`).
4. En otra pestaña abre el **Simulador WhatsApp** con un número nuevo.

| # | Pantalla | Qué mostrar | Frase clave |
|---|---|---|---|
| 0 | Login | La imagen de la cordillera | "En la misma hora, un valle y una puna a 10 km pueden tener un clima completamente distinto. El pronóstico global ve una sola celda de 27 km." |
| 1 | Simulador WhatsApp | Escribir `Hola`, luego `2` (Runasimi) o `1`, `SI`, y tocar **Ubicación (Olleros)**, luego `1` (Yungay) | "El agricultor no instala nada: se registra por WhatsApp en su idioma, con consentimiento, y manda la ubicación de su chacra." |
| 2 | Simulador | La alerta que llega: nivel, porqué en lenguaje simple, ventana para aplicar | "Le decimos si conviene aplicar y cuándo; nunca qué producto. El porqué sale de las horas de humedad que nuestro modelo calcula para *su* chacra." |
| 3 | Simulador | `2` (vi rancha) y **Enviar foto de hoja** | "Si ve rancha, manda una foto. Un técnico la revisa." |
| 4 | Técnico de campo | Lista priorizada y **Confirmar rancha** en el reporte | "Al confirmar, el sistema usa el viento de nuestro modelo para avisar a las chacras a sotavento: las esporas viajan con el viento." |
| 5 | Panel | KPIs y mapa de riesgo a 3 km; cambiar a **Temperatura** y mover la hora a la madrugada | "La institución ve todas sus chacras, el riesgo a 3 km y las variables hora por hora." |
| 6 | Comparador | Mapas lado a lado (temperatura a las 06:00) y las dos chacras con recomendaciones distintas | "A la izquierda, lo que ve el pronóstico global. A la derecha, nuestro modelo: valles, crestas y laderas. Misma regla, otra decisión." |
| 7 | Ficha de chacra | Curvas con **Comparar con GFS 27 km** activado | "Aquí está el núcleo: el modelo de Kaggle entrega cada hora la humedad, la temperatura y el viento de la chacra." |
| 8 | Panel → Operación | **Pronóstico de hoy** (corre en segundo plano) | "Y todo esto corre con el pronóstico real de hoy, cada 6 horas." |

**Cierre:** score en Kaggle, licencias y qué sigue (piloto con una asociación en la campaña de lluvias, validación de las plantillas en runasimi con hablantes nativos y calibración con datos de campo).

**Si algo falla en vivo:** el botón **Episodio de demo** recarga el episodio guardado en segundos.
