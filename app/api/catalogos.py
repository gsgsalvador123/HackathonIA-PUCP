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
    # Registro (mensajes de sesión)
    'reg_bienvenida': ('¡Hola! Soy *RanchaAlerta* 🌱\nTe aviso si viene *rancha* o *helada* a tu chacra, y cuándo '
                       'conviene aplicar.\n¿En qué idioma prefieres?'),
    'reg_nombre': 'Perfecto. ¿Cómo te llamas?',
    'reg_ubicacion': ('Gracias, *{nombre}*. Ahora envíame la ubicación de tu chacra 📍\nToca 📎 → *Ubicación* → '
                      '*Enviar tu ubicación actual* (estando en tu chacra).\n¿No estás en tu chacra? Escribe el nombre '
                      'de tu caserío.'),
    'reg_caserio_no_encontrado': ('No encontré el caserío *{texto}*. Prueba con otro nombre, por ejemplo: {ejemplos}. '
                                  'O envíame la ubicación 📍.'),
    'fuera_dominio': ('Esa ubicación está fuera de la zona que cubrimos (Callejón de Huaylas). Envíame otra ubicación '
                      'o escribe el nombre de tu caserío.'),
    'reg_confirma_chacra': 'Tu chacra está cerca de *{caserio}, {distrito}*, a unos *{altitud} m* de altura. ¿Es correcto?',
    'reg_permiso': ('Para avisarte necesito tu permiso:\n• Guardaremos tu nombre, tu número y la ubicación de tu chacra.\n'
                    '• Solo te escribiremos cuando cambie el riesgo.\n• Puedes pausar cuando quieras escribiendo '
                    '*PAUSAR*.\n¿Aceptas?'),
    'reg_no_acepta': 'Entendido, no guardamos tus datos. Si cambias de opinión, escríbenos cuando quieras 🙏',
    'reg_listo': '✅ *¡Listo, {nombre}!* Ya estás registrado.\n{hoy}\nTe aviso solo si cambia el riesgo. Escribe *AYUDA* para ver opciones.',
    'hoy': '*Hoy en tu chacra* · {lugar}, {altitud} m\n{emoji} Rancha: *{nivel}*{tendencia}\n{helada}',
    # Alertas (plantillas aprobadas por Meta fuera de la ventana de 24 h)
    'alerta_rancha_sube': '{emoji} *Rancha: riesgo {nivel}* ⬆️\nLa humedad y la lluvia de estos días favorecen la rancha en tu chacra.',
    'alerta_rancha_ventana': ('🕖 *Mejor momento para aplicar:* {dia}, de {ini} a {fin}. Sin lluvia y con poco viento.\n'
                              'Para saber qué producto usar, consulta a tu técnico.'),
    'alerta_rancha_sin_ventana': ('{emoji} *Rancha: riesgo {nivel}*\n⚠️ En los próximos 2 días *no hay un buen momento para '
                                  'aplicar*: habrá lluvia o mucho viento casi todo el tiempo.\nTe aviso apenas haya una '
                                  'ventana. Mientras tanto, revisa tus plantas.'),
    'ventana_disponible': ('🟢 *Ya hay un buen momento para aplicar*\n*{dia}, de {ini} a {fin}.* Sin lluvia y con poco '
                           'viento.\nEl riesgo de rancha sigue {emoji} {nivel}.'),
    'rancha_baja': '🟢 *Rancha: riesgo BAJO*\nEl clima de estos días ya no favorece la rancha en tu chacra. Te aviso si cambia.',
    'alerta_helada': ('❄️ *Helada esta noche* · {emoji} {nivel}\nMínima en tu chacra: *{tmin} °C a las {hora}*.\n'
                      '*Protege tu cultivo antes de las 6 p. m.* Pregunta a tu técnico cuál es la mejor forma.'),
    'alerta_vecinal': ('⚠️ *Rancha confirmada cerca de tu chacra*\nUna técnica de la Agencia Agraria *confirmó rancha* a '
                       'unos *{dist} km*. El viento sopla hacia tu chacra.\n*Revisa tus plantas hoy.* Si ves manchas '
                       'oscuras en las hojas, avisa con *FOTO*.'),
    # Consultas y comandos
    'pronostico': '📅 *Tu chacra · próximos 3 días*\n{lugar} · {altitud} m\n{dias}',
    'foto_pedir': '📸 Envíame una foto de las hojas o tallos que ves dañados.\nMejor con luz de día y de cerca.',
    'foto_recibida': ('📥 *Recibí tu foto.* {tecnico}, tu técnica, la revisará y te responderá.\nGracias, así ayudas '
                      'a avisar a tus vecinos.'),
    'foto_validada': '🔎 *{tecnico}, tu técnica, revisó tu foto*\n{resultado}{visita}\n{tecnico_completo} · {agencia}',
    'foto_sin_respuesta': ('⏳ {tecnico} todavía no revisa tu foto. Si ves que la mancha avanza, llámala.'),
    'ayuda': ('*¿Qué necesitas?* Responde con el número:\n1️⃣ Riesgo de hoy\n2️⃣ Pronóstico de 3 días\n'
              '3️⃣ Enviar foto de mi chacra\n4️⃣ Hablar con mi técnico\n5️⃣ Pausar alertas'),
    'productos': ('Sobre productos y dosis, *solo tu técnico puede recomendarte*. Yo te aviso el riesgo y el mejor '
                  'momento para aplicar. ¿Qué quieres hacer?'),
    'no_entiende_1': 'Disculpa, no entendí 🙏 Responde con el número: *1* Riesgo de hoy · *2* Pronóstico · *4* Hablar con técnico',
    'derivar_tecnico': 'Te comunico con *{tecnico}, tu técnica*. Te escribirá pronto.\n✅ Solicitud enviada a {tecnico_completo} · {hora}',
    'pausar': '⏸️ *Alertas pausadas*\nNo te escribiremos hasta que vuelvas. Escribe *ACTIVAR* cuando quieras.',
    'activar': '▶️ *Alertas activadas*\n{hoy}\nTe aviso si cambia.',
    'fuera_servicio': ('⚠️ *Tenemos un problema técnico*\nNo podemos darte el pronóstico ahora.\nSi es urgente, llama a '
                       'tu técnica: *{tecnico_completo}* · {agencia}\nTe avisaremos apenas volvamos. Disculpa.'),
    'de_vuelta': '✅ *Ya volvimos*\n{hoy}',
    'quechua': '🔊 Desde ahora cada mensaje llegará también con una nota de voz en runasimi.',
    'fumigue': '✅ Anotado: aplicaste hoy. Volvemos a contar el riesgo desde hoy.',
    'sin_corrida': 'Todavía no tengo el pronóstico de hoy. Te aviso apenas esté listo.',
    'baja': 'Te diste de baja ✅. Borramos tus datos personales. Si quieres volver, escribe HOLA.',
}
# Técnica de campo de la demo (ficticia). En producción sale del usuario técnico de la institución.
TECNICO_DEMO = dict(nombre='Ing. Rosa Quispe', corto='Rosa', agencia='Agencia Agraria Carhuaz', telefono='+51 943 000 000')
PIE_SENAMHI = 'Índice agronómico. Avisos oficiales: SENAMHI'
PIE_AYUDA = 'También: HOY · PRONÓSTICO · FOTO · TÉCNICO · PAUSAR · QUECHUA'
PIE_VECINAL = 'Por privacidad, no mostramos de quién es la chacra.'
NIVEL_RANCHA = {'APLICAR': 'ALTO', 'VIGILAR': 'MEDIO', 'NO HACE FALTA': 'BAJO'}
NIVEL_HELADA = {'ALERTA': 'ALTO', 'VIGILANCIA': 'MEDIO'}
EMOJI = {'ALTO': '🔴', 'MEDIO': '🟡', 'BAJO': '🟢'}
NIVEL_EMOJI = {k: f'{EMOJI[v]} {v}' for k, v in NIVEL_RANCHA.items()}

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
