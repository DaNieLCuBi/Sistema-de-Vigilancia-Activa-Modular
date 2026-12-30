from datetime import datetime,timezone
def seed(run):
    if not run("INSERT INTO settings VALUES ('portal_v1',1) ON CONFLICT DO NOTHING RETURNING name"):
        return
    groups={
        'Policía y atención nacional':'Central PNP / Escuadrón de Emergencia:105|Policía de Carreteras:110|UDEX:014313040|DIRCOTE:014330148|Violencia familiar:100|Denuncias Mininter:1818',
        'Bomberos y rescate':'Bomberos / Rescate urbano:116',
        'Salud y ambulancias':'SAMU:106|EsSalud STAE:117|Cruz Roja Peruana:012660481|Alerta Médica:014166777',
        'Serenazgo':'Lima Cercado:013185050|Miraflores:016177281|San Isidro:013190450|Santiago de Surco:014115555|San Borja:016311000|La Molina:013134455|San Juan de Lurigancho:926369993|Los Olivos:016138210|San Miguel:013133003|Magdalena del Mar:014180710|Pueblo Libre:013193160|Jesús María:014611070|Lince:014716389|Chorrillos:012517001|Barranco:012470366|Callao:014299520',
        'Servicios y Defensa Civil':'Defensa Civil:115|Sedapal:013178000|Luz del Sur:016175000|Pluz Energía:015171717|SUTRAN · WhatsApp:999382606'}
    for group,entries in groups.items():
        for pair in entries.split('|'):
            name,number=pair.split(':')
            run('INSERT INTO contacts VALUES (:n,:g,:t)',n=name,g=group,t=number)
    for i,(title,category,summary,body) in enumerate([
        ('Patrullaje integrado en el Cercado','Seguridad','Coordinación entre serenazgo y Policía en espacios públicos.','El recorrido piloto reúne a los equipos de atención municipal y a representantes vecinales para registrar incidencias en plazas y paraderos.'),
        ('Una jornada para recuperar los parques','Obras y Limpieza','Vecinos de Lima organizan una campaña de limpieza.','La actividad contempla recojo de residuos y clasificación de materiales aprovechables en los puntos de encuentro del barrio.'),
        ('Mantenimiento de cámaras en avenidas','Alertas Viales','Revisión preventiva de los equipos municipales.','Durante la revisión técnica se prevé señalizar los espacios de trabajo y mantener libres los cruces peatonales.'),
        ('Antes de salir de casa','Prevención','Ten a mano los contactos de emergencia.','Guarda el número de serenazgo de tu distrito y acuerda un punto de encuentro familiar. Consulta el directorio desde tu teléfono.')]):
        run('INSERT INTO news(titulo,resumen,contenido,categoria,imagen_url,publicado,fecha_creacion) VALUES (:t,:s,:b,:c,:u,1,:d)',t='[Ejemplo] '+title,s=summary,b=body,c=category,u='/ciudad'+str(i)+'.svg',d=datetime.now(timezone.utc).isoformat())
