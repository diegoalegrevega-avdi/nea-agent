"""Idioma del lead y textos fijos localizados.

No es un detector lingüístico: solo elige entre es/fr/en/pt para los pocos
textos que Nea manda sin pasar por el modelo (el acuse de traspaso cuando
el modelo falla dos veces). Ante la duda devuelve español, el comportamiento
de siempre.
"""
from __future__ import annotations

import re
import unicodedata

_PALABRAS: dict[str, frozenset[str]] = {
    "es": frozenset(
        """hola buenos buenas gracias usted ustedes estoy quiero queria necesito
        precio precios presupuesto cotizacion cotizar cita citas agendar horario
        horarios manana hoy cuanto cuesta cuestan puede pueden podria tengo tiene
        tienen senor senora donde cuando nosotros empresa servicio servicios
        informacion saber buen dia tarde noches saludos disponible disponibles
        agenda reservar favor por querria gustaria""".split()
    ),
    "fr": frozenset(
        """bonjour bonsoir salut merci je vous nous est sont avec pour dans une
        des les votre vos voudrais voudrait pouvez pourriez combien demain
        aujourd'hui rendez-vous prix semaine heure heures disponible disponibles
        plait oui non bien tres beaucoup j'ai c'est n'est qu'est d'accord svp
        cordialement madame monsieur besoin envie savoir comment quand pourquoi
        qui quoi au revoir a bientot""".split()
    ),
    "en": frozenset(
        """the and you your you're i i'm i'd we they is are was were what how
        when where why who hello hi hey thanks thank please price prices cost
        want need would could can do does have has with for from this that
        appointment schedule book available availability tomorrow today tonight
        next weekend monday tuesday wednesday thursday friday saturday sunday
        january february march april may june july august september october
        november december yes sorry good morning afternoon evening
        business services interested information info quote offer""".split()
    ),
    "pt": frozenset(
        """ola oi obrigado obrigada voce voces nao sim estou gostaria quero
        queria preciso precos preco valor agendar marcar consulta horario
        horarios amanha hoje tudo bom boa dia tarde noite quanto quanta custa
        custam pode podem poderia para com uma um meu minha nosso nossa seus
        suas tem tenho atendente empresa servico servicos informacoes informacao
        orcamento orcar cotacao endereco valeu beleza tchau""".split()
    ),
}

_FIN_ES = re.compile(r"[ñ¿¡]")
_FIN_FR = re.compile(r"[çœëïûÿ]|(?:j|c|qu|n|d|l)'")
_FIN_PT = re.compile(r"[ãõ]|ção|ções|nh|lh")
_FIN_EN = re.compile(r"n't|'s\b|'re\b|'ll\b|'ve\b|i'm\b")


def _plano(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in sin if not unicodedata.combining(c))


def detectar_idioma(texto: str | None) -> str:
    """Devuelve "es", "fr", "en" o "pt" (español si no hay pistas claras)."""
    if not (texto or "").strip():
        return "es"
    crudo = texto.lower()
    plano = _plano(texto)
    tokens = set(re.findall(r"[a-z'-]+", plano))
    puntajes = {"es": 0, "fr": 0, "en": 0, "pt": 0}
    for idioma, palabras in _PALABRAS.items():
        puntajes[idioma] += sum(2 for t in tokens if t in palabras)
    # Señales de escritura que no dependen del vocabulario.
    puntajes["es"] += 2 * len(_FIN_ES.findall(crudo))
    puntajes["fr"] += 2 * len(_FIN_FR.findall(crudo))
    puntajes["pt"] += 2 * len(_FIN_PT.findall(crudo))
    puntajes["en"] += 2 * len(_FIN_EN.findall(crudo))

    maximo = max(puntajes.values())
    if maximo <= 0:
        return "es"
    ganadores = [i for i, p in puntajes.items() if p == maximo]
    if len(ganadores) == 1:
        return ganadores[0]
    return "es" if "es" in ganadores else ganadores[0]


ACUSE_ES = "Dame un momento: una persona de nuestro equipo te atiende en breve."
_ACUSES = {
    "es": ACUSE_ES,
    "fr": "Un instant : une personne de notre équipe vous répond très vite.",
    "en": "One moment: someone from our team will be with you shortly.",
    "pt": "Um momento: uma pessoa da nossa equipe fala com você em breve.",
}


def acuse_traspaso(texto: str | None) -> str:
    """Acuse de traspaso en el idioma del lead (español por defecto)."""
    return _ACUSES[detectar_idioma(texto)]
