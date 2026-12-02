"""Tablas y umbrales del motor de riesgo de RanchaAlerta (con fuentes).

Índice de riesgo AGRONÓMICO, no aviso meteorológico (los avisos oficiales son del Senamhi).
Recomienda solo el MOMENTO de aplicar, nunca productos ni dosis.
"""

# ---------------------------------------------------------------------------
# Rancha (tizón tardío, Phytophthora infestans): blight units
# Fuente: Fry, W. E., Apple, A. E., & Bruhn, J. A. (1983). Evaluation of potato late blight forecasts
# modified to incorporate host resistance and fungicide weathering. Phytopathology 73:1054-1059.
# Tabla reproducida en UC IPM: https://ipm.ucanr.edu/DISEASE/DATABASE/potatolateblight.html
# NOTA: en la página la tabla está aplanada; las celdas de las filas 13-22 °C y 8-12 °C se ubicaron
# por posición. Verificar contra el paper original antes de un uso real.
#
# Para cada banda de temperatura media y clase de resistencia: lista de (horas máximas, blight units).
# Las horas son horas CONSECUTIVAS con RH >= 90 %. Por debajo de la primera fila → 0 BU.
# ---------------------------------------------------------------------------
RH_UMBRAL_FRY = 90.0         # umbral original de Fry (RH medida en el campo, dentro del cultivo)
# ADAPTACIÓN (pendiente de calibrar con datos de campo, p. ej. INIA o estaciones de la zona):
# la RH a 2 m de una grilla de 3 km es menor que la del dosel y el modelo además suaviza los extremos
# (en feb-mar 2024 el modelo da ~la mitad de horas con RH ≥ 90 % que el WRF, y el WRF mismo casi nunca
# da rachas largas). Se usa 85 % y se cuentan como húmedas las horas con lluvia (mojado de hoja).
RH_UMBRAL = 85.0
LLUVIA_HUMECTA_MM = 0.2
BANDAS_T = [  # (t_min exclusivo, t_max inclusivo, nombre). Medias redondeadas a °C enteros.
    (27.0, 99.0, '>27'),
    (22.0, 27.0, '23-27'),
    (12.0, 22.0, '13-22'),
    (7.0, 12.0, '8-12'),
    (2.0, 7.0, '3-7'),
    (-99.0, 2.0, '<3'),
]
BLIGHT_UNITS = {
    '>27':   {'S': [(24, 0)], 'MS': [(24, 0)], 'MR': [(24, 0)]},
    '23-27': {'S': [(6, 0), (9, 1), (12, 2), (15, 3), (18, 4), (24, 5)],
              'MS': [(9, 0), (18, 1), (24, 2)],
              'MR': [(15, 0), (24, 1)]},
    '13-22': {'S': [(6, 0), (9, 5), (12, 6), (24, 7)],
              'MS': [(6, 0), (7, 1), (8, 2), (9, 3), (10, 4), (12, 5), (24, 6)],
              'MR': [(6, 0), (7, 1), (8, 2), (9, 3), (12, 4), (24, 5)]},
    '8-12':  {'S': [(6, 0), (7, 1), (9, 2), (10, 3), (12, 4), (15, 5), (24, 6)],
              'MS': [(6, 0), (9, 1), (12, 2), (15, 3), (18, 4), (24, 5)],
              'MR': [(9, 0), (12, 1), (15, 2), (24, 3)]},
    '3-7':   {'S': [(9, 0), (12, 1), (15, 2), (18, 3), (24, 4)],
              'MS': [(12, 0), (24, 1)],
              'MR': [(18, 0), (24, 1)]},
    '<3':    {'S': [(24, 0)], 'MS': [(24, 0)], 'MR': [(24, 0)]},
}
# Regla de decisión (Fry et al. 1983, tabla 3): aplicar si no se aplicó en los últimos 5 días
# Y las blight units acumuladas desde la última aplicación superan el umbral de la clase.
DIAS_MIN_ENTRE_APLICACIONES = 5
UMBRAL_BU = {'S': 30, 'MS': 35, 'MR': 40}
FRACCION_VIGILAR = 0.7          # "VIGILAR" si el acumulado (o el proyectado a 3 días) llega al 70 % del umbral

# Variedades comunes del Callejón de Huaylas → clase de resistencia (aproximación; validar con técnicos/INIA)
VARIEDADES = {
    'yungay': 'S',              # Yungay: susceptible a rancha
    'canchan': 'MS',            # Canchán-INIA: moderadamente susceptible
    'unica': 'MR',              # Única: moderadamente resistente
    'nativa': 'S',              # nativas: muy variables; se asume susceptible (conservador)
    'otra': 'S',
}

# ---------------------------------------------------------------------------
# Ventana de aplicación (próximas 72 h, de día). Buenas prácticas de pulverización:
# viento 6-10 km/h (deriva baja sin inversión térmica), T < 30 °C, RH > 50 % (menos evaporación),
# sin lluvia en las horas siguientes (lavado del producto).
# ---------------------------------------------------------------------------
VENTANA_HORAS = 72
VIENTO_MIN_MS = 1.7
VIENTO_MAX_MS = 2.8
T_MAX_C = 30.0
RH_MIN = 50.0
HORAS_SIN_LLUVIA = 5
LLUVIA_MAX_MM = 0.2
HORA_LIMA_INICIO = 6
HORA_LIMA_FIN = 18             # exclusivo
BLOQUE_MIN_HORAS = 2

# ---------------------------------------------------------------------------
# Heladas
# ---------------------------------------------------------------------------
HELADA_ALERTA_C = 0.0
HELADA_VIGILANCIA_C = 2.0

# ---------------------------------------------------------------------------
# Alerta vecinal por viento (HEURÍSTICA, no modelo epidemiológico validado)
# ---------------------------------------------------------------------------
VECINAL_RADIO_KM = 5.0
VECINAL_SECTOR_GRADOS = 45.0
VECINAL_HORAS_VIENTO = 36

ENLACE_AVISOS_OFICIALES = 'https://www.senamhi.gob.pe/?p=aviso-meteorologico'
