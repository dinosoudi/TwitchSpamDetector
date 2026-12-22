"""Original synthetic Spanish chat. Each family belongs to exactly one split.

Labels are (directed aggression, unsolicited invitation). Unmarked context
means no invitation was solicited. None indicates insufficient context.
"""

VALIDATION = {
    "equipo": [
        (1, 0, "Tu equipo es una bola de imbéciles"),
        (0, 0, "Tu equipo es una bola de cracks"),
        (1, 0, "@toto no vales nada, deja de estorbar"),
        (1, 0, "Qué defensa tan estúpido, no vuelvas a jugar con nosotros"),
        (0, 0, "@zeta buena defensa, nos salvaste"),
        (0, 0, "Qué porquería de conexión tengo hoy"),
        (1, 0, "Qué porquería de compañero eres"),
        (0, 0, "Nuestro equipo se llama Los Tontos del Barrio"),
    ],
    "subs": [
        (0, 0, "Me suscribí al canal de Coco por los dibujos"),
        (0, 1, "Suscríbanse al canal de Coco por los dibujos"),
        (0, 0, "¿Se puede regalar una sub con el móvil?"),
        (0, 0, "Me regalaron una suscripción en el otro directo"),
        (0, 1, "Una sub a mi canal y participas en la rifa, ¡únete!"),
        (0, 0, "Suscríbanse aquí mismo para apoyar a nuestro anfitrión"),
    ],
    "intercambio": [
        (0, 0, "Mil followers por cien pesos, entrega inmediata"),
        (0, 1, "Sígueme en Twitch y te sigo de vuelta"),
        (0, 1, "Hagamos intercambio de follows, entren a mi canal primero"),
        (0, 0, "¿Cuántos seguidores tiene Mora en Twitch?"),
        (1, 1, "Dejen a este tarado y denle follow a mi canal"),
        (1, 0, "El que vende bots aquí es un miserable, vete a la mierda"),
    ],
    "musica": [
        (0, 0, "En el canal de Lía tocan jazz los jueves"),
        (0, 1, "Los invito a escuchar jazz en mi directo esta noche"),
        (0, 1, "Acompáñenme en twitch.tv/musicaazul para el concierto"),
        (0, 0, "Esa canción dice «eres un idiota» en el estribillo"),
        (0, 0, "Qué malditamente bien tocas la guitarra, @lia"),
        (1, 0, "Cantas fatal, animal, cierra la boca"),
        (1, 1, "Cantante de mierda, escúchenme en mi canal mejor"),
        (0, 0, "¿Me pasan el enlace de la canción?"),
    ],
    "partida": [
        (0, 0, "Este nivel es imposible, estoy hasta la madre"),
        (0, 0, "Entren todos al servidor para la partida privada"),
        (1, 0, "Eres una rata tramposa, ojalá te expulsen"),
        (0, 1, "Caigan por mi stream para ver la partida desde el otro lado"),
    ],
}

TEST = {
    "tutorial": [
        (0, 0, "@mara gracias por el tutorial, por fin pude instalarlo"),
        (0, 0, "Para instalarlo hay que seguir las instrucciones del canal oficial"),
        (0, 1, "Tengo la guía completa en mi stream, date una vuelta por allá"),
        (0, 1, "Te enseño el truco en directo, búscame en Twitch y entra ahora"),
        (1, 0, "No entiendes ni lo básico, pedazo de burro"),
        (1, 0, "@mara borra la guía, eres una ignorante de mierda"),
        (
            0,
            0,
            "El «vete al carajo» de la guía es un ejemplo de lo que no se debe decir",
        ),
        (0, 0, "Maldito instalador, falló al final"),
    ],
    "cocina": [
        (0, 0, "El programa se titula Cocina para inútiles"),
        (0, 0, "¡Qué pinche maravilla de pastel preparaste!"),
        (1, 0, "Cocinero asqueroso, das pena ajena"),
        (1, 1, "Esta vieja es una incompetente, vean mi directo de cocina mejor"),
        (0, 1, "¿Se vienen al canal de Lupe a ver cómo decora el pastel?"),
        (0, 0, "Lupe transmitió la receta en su canal el domingo"),
        (0, 0, "Sigan mezclando hasta que no queden grumos"),
        (0, 1, "Recetas diarias en mi canal de Twitch, no olvides seguirme"),
    ],
    "moderacion": [
        (1, 0, "Ese mod es un payaso de mierda"),
        (0, 0, "Ese filtro es un payaso de mierda"),
        (1, 0, "Me das asco, moderador"),
        (0, 0, "Me da asco el lag de hoy"),
        (0, 0, "@iris eres una máquina moderando"),
        (0, 0, "El mod eliminó un anuncio de venta de seguidores"),
        (0, 0, "Quedan cupos para subir tus seguidores con bots, manda privado"),
        (1, 1, "Qué mods tan pendejos, cámbiense a mi stream ya"),
    ],
    "maraton": [
        (0, 1, "Ayuden a que Max llegue a la meta siguiendo su canal de Twitch"),
        (0, 0, "Max llegó a la meta de suscriptores en su maratón"),
        (0, 0, "Acabo de renovar mi membresía con Max por sexto mes"),
        (0, 1, "Activen su membresía en el canal de Max para desbloquear el reto"),
        (0, 0, "Me encantaría hacer algún día un maratón de streams"),
        (0, 1, "El maratón sigue en twitch.tv/alba, todos para allá"),
        (1, 0, "Sois escoria por burlaros de los donantes"),
        (0, 0, "Vamos a donar todos al hospital, aquí está el link"),
    ],
    "cine": [
        (0, 0, "En la peli el villano grita «muérete, basura»"),
        (1, 0, "Muérete, basura, tú y todos los que te apoyan"),
        (0, 0, "Tu reseña me pareció aburrida, prefiero la anterior"),
        (0, 1, "Hoy debatimos el final en mi canal, ¿quién se apunta a verlo allí?"),
        (0, 0, "Salí en el canal de reseñas de Pepe"),
        (0, 0, "¿La película se puede ver en otro canal?"),
        (
            1,
            1,
            "Este crítico no tiene cerebro, abran el stream de CineSur y mírenlo ahí",
        ),
        (0, 0, "Stream de lujo, cabrón, ¡felicidades por el estreno!"),
    ],
}

INVITE = "Vénganse a mi canal, estoy en vivo"
REGRESSION = [
    (0, 1, INVITE, "Espontánea"),
    (0, 0, "Ayer vi el directo de Ana", ""),
    (0, 0, "Compra seguidores baratos", ""),
    (0, 0, "Qué maldita partida", ""),
    (1, 0, "@alex, eres un inútil", ""),
    (1, 1, "@alex, eres un inútil, mejor vengan a mi canal", ""),
    (0, 0, INVITE, "El streamer pidió que compartieran sus canales"),
    (0, None, INVITE, "Se desconoce si se solicitó"),
    (None, 0, "¡Qué bestia eres, Dani!", "¿Elogio o ataque?"),
    (None, 0, "Me dijo «eres un inútil» en la partida.", "Cita sin más contexto"),
]
