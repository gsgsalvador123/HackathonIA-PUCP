"""Catálogos de la demo: caseríos y plantillas de mensajes.

CASERÍOS: coordenadas APROXIMADAS (verificado=False). Para producción, reemplazar por el Directorio
Nacional de Centros Poblados del INEI (Censos 2017) filtrado al dominio del modelo.
"""

# (nombre, distrito, provincia, lat, lon)
CASERIOS = [
    ('Huaraz', 'Huaraz', 'Huaraz', -9.528, -77.528),
    ('Monterrey', 'Independencia', 'Huaraz', -9.470, -77.540),
    ('Jangas', 'Jangas', 'Huaraz', -9.401, -77.577),
    ('Taricá', 'Tarica', 'Huaraz', -9.394, -77.574),
    ('Paltay', 'Tarica', 'Huaraz', -9.425, -77.566),
    ('Olleros', 'Olleros', 'Huaraz', -9.667, -77.465),
    ('Pira', 'Pira', 'Huaraz', -9.585, -77.708),
    ('Cochabamba', 'Cochabamba', 'Huaraz', -9.494, -77.859),
    ('Pariacoto', 'Pariacoto', 'Huaraz', -9.555, -77.887),
    ('Llupa', 'Independencia', 'Huaraz', -9.490, -77.470),
    ('Unchus', 'Independencia', 'Huaraz', -9.505, -77.495),
    ('Carhuaz', 'Carhuaz', 'Carhuaz', -9.282, -77.646),
    ('Acopampa', 'Acopampa', 'Carhuaz', -9.297, -77.638),
    ('Marcará', 'Marcara', 'Carhuaz', -9.324, -77.600),
    ('Vicos', 'Marcara', 'Carhuaz', -9.343, -77.558),
    ('Anta', 'Anta', 'Carhuaz', -9.358, -77.597),
    ('Pariahuanca', 'Pariahuanca', 'Carhuaz', -9.364, -77.580),
    ('San Miguel de Aco', 'San Miguel de Aco', 'Carhuaz', -9.360, -77.560),
    ('Shilla', 'Shilla', 'Carhuaz', -9.230, -77.623),
    ('Amashca', 'Amashca', 'Carhuaz', -9.222, -77.655),
    ('Tinco', 'Carhuaz', 'Carhuaz', -9.268, -77.666),
    ('Ataquero', 'Carhuaz', 'Carhuaz', -9.249, -77.693),
    ('Yungay', 'Yungay', 'Yungay', -9.139, -77.745),
    ('Mancos', 'Mancos', 'Yungay', -9.187, -77.714),
    ('Ranrahirca', 'Ranrahirca', 'Yungay', -9.174, -77.723),
    ('Matacoto', 'Matacoto', 'Yungay', -9.167, -77.750),
    ('Shupluy', 'Shupluy', 'Yungay', -9.218, -77.692),
    ('Cascapara', 'Cascapara', 'Yungay', -9.225, -77.708),
    ('Yanama', 'Yanama', 'Yungay', -9.022, -77.471),
    ('Quillo', 'Quillo', 'Yungay', -9.335, -78.010),
]

# Plantillas. 'qu' (quechua de Áncash): deben ser escritas o validadas por un hablante nativo.
# No se usa traducción automática. Mientras no estén validadas, se envía el castellano con aviso.
PLANTILLAS_ES = {
    'bienvenida': ('¡Hola! Soy *RanchaAlerta* 🌱🥔\nTe aviso cuándo el clima de *tu chacra* favorece la rancha '
                   'y cuál es el mejor momento para fumigar.\n\nElige tu idioma:\n1️⃣ Castellano\n2️⃣ Runasimi'),
    'consentimiento': ('Para darte avisos guardaremos tu número, la ubicación de tu chacra y tu variedad de papa. '
                       'Solo se usan para estas alertas y para tu institución (Ley 29733). Tu número se guarda '
                       'cifrado. Puedes darte de baja cuando quieras escribiendo *BAJA*.\n\n¿Aceptas? Responde *SI* o *NO*.'),
    'ubicacion': ('📍 Envía la *ubicación de tu chacra* (clip 📎 → Ubicación) o escribe el número de tu caserío:\n{lista}'),
    'fuera_dominio': 'Esa ubicación está fuera de la zona que cubrimos (Callejón de Huaylas). Intenta otra vez.',
    'variedad': '¿Qué variedad sembraste?\n1️⃣ Yungay\n2️⃣ Canchán\n3️⃣ Única\n4️⃣ Nativa\n5️⃣ Otra',
    'registrado': ('✅ ¡Listo! Tu chacra quedó registrada cerca de *{caserio}* ({altitud} m).\n\n{menu}'),
    'menu': ('Responde con un número:\n1️⃣ Ya fumigué\n2️⃣ Vi rancha en mi chacra\n3️⃣ Recibir audio\n'
             '4️⃣ Pronóstico de 3 días de mi chacra\nAYUDA · BAJA'),
    'alerta': ('🥔 *RanchaAlerta* · {fecha}\nRiesgo de rancha en tu chacra: *{nivel}*\n{porque}\n\n{ventana}{helada}'
               '\n_Índice de riesgo agronómico, no es un aviso meteorológico. Avisos oficiales: Senamhi._\n'
               '_Siga la etiqueta del producto y a su técnico._'),
    'ventana': '🕐 *Mejor momento para aplicar:* {bloques}\n',
    'sin_ventana': '🕐 No hay un buen momento para aplicar en las próximas 72 h (viento, lluvia o humedad).\n',
    'helada': '❄️ *Helada* posible el {texto}. Protege tus cultivos.\n',
    'fumigue': '✅ Anotado: fumigaste hoy. Volvemos a contar el riesgo desde hoy.',
    'vi_rancha': ('Gracias por avisar. Envía una *foto* de la hoja afectada para revisarla. '
                  'Un técnico la confirmará.'),
    'foto_recibida': ('📷 Foto recibida. Un técnico la revisará pronto.\nEl clima en tu chacra esta semana: '
                      'riesgo *{nivel}*. _Diagnóstico orientativo: confírmelo con su técnico._'),
    'audio': '🔊 Desde ahora te enviaremos también un audio con cada alerta.',
    'pronostico': '📅 *Pronóstico de tu chacra* ({altitud} m)\n{dias}\n_Modelo RanchaAlerta 3 km sobre GFS._',
    'ayuda': 'Soy RanchaAlerta. {menu}',
    'baja': ('Te diste de baja ✅. Borramos tus datos personales. Si quieres volver, escribe HOLA.'),
    'no_entendi': 'No entendí 🤔. {menu}',
    'vecinal': ('⚠️ Se confirmó rancha a {dist} km de tu chacra y el viento de los próximos días sopla hacia tu '
                'zona. Tu riesgo sube a *VIGILAR*. Revisa tus plantas.'),
}
NIVEL_EMOJI = {'APLICAR': '🔴 ALTO · conviene aplicar', 'VIGILAR': '🟠 MEDIO · vigila tu chacra',
               'NO HACE FALTA': '🟢 BAJO · no hace falta aplicar'}

# Agricultores y parcelas FICTICIOS de la demo (teléfonos de prueba +51 900 000 1xx, no reales).
# (nombre, teléfono, idioma, caserío, desplazamiento lat, desplazamiento lon, variedad)
DEMO_AGRICULTORES = [
    ('Rosa Huamán', '+51900000101', 'es', 'Carhuaz', 0.000, 0.000, 'yungay'),
    ('Teodoro Shuan', '+51900000102', 'qu', 'Ataquero', 0.004, -0.010, 'yungay'),
    ('Juana Milla', '+51900000103', 'es', 'Marcará', 0.003, 0.004, 'canchan'),
    ('Felipe Cacha', '+51900000104', 'qu', 'Vicos', -0.004, 0.006, 'nativa'),
    ('Marcelina Tarazona', '+51900000105', 'es', 'Yungay', 0.002, 0.006, 'unica'),
    ('Alberto Rosales', '+51900000106', 'es', 'Mancos', -0.003, -0.004, 'yungay'),
    ('Victoria Obregón', '+51900000107', 'qu', 'Shilla', 0.003, 0.005, 'nativa'),
    ('Eusebio Jamanca', '+51900000108', 'es', 'Jangas', -0.002, 0.003, 'canchan'),
    ('Hilda Colonia', '+51900000109', 'es', 'Olleros', 0.003, 0.004, 'yungay'),
    ('Nicanor Broncano', '+51900000110', 'qu', 'Llupa', -0.003, 0.004, 'unica'),
]
