"""Nea responde e interpreta en el idioma del lead, no solo en español."""
from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.crm import canonical_handoff_reason
from app.dias import nombra_un_dia
from app.hostility import is_hostile
from app.idioma import ACUSE_ES, acuse_traspaso, detectar_idioma
from app.llm import INSTRUCCION_LEER_IMAGEN, OpenAiLlm
from app.profile import profile_from_payload
from app.prompt import _chassis
from app.stall import es_relleno


class TestIdiomaDelLead:
    @pytest.mark.parametrize(
        "texto,esperado",
        [
            ("Hola, quiero saber el precio de una cita", "es"),
            ("Bonjour, je voudrais un rendez-vous demain", "fr"),
            ("Hello, I need information about your services", "en"),
            ("Olá, quero saber o preço do serviço", "pt"),
            ("", "es"),
            ("ok", "es"),
        ],
    )
    def test_detecta_el_idioma(self, texto: str, esperado: str) -> None:
        assert detectar_idioma(texto) == esperado

    def test_acuse_en_el_idioma_del_lead(self) -> None:
        assert acuse_traspaso("Hola, ¿cuánto cuesta?") == ACUSE_ES
        assert "personne" in acuse_traspaso("Bonjour, je voudrais un rendez-vous")
        assert "someone" in acuse_traspaso("Hello, I need help with a booking")
        assert "pessoa" in acuse_traspaso("Olá, quero agendar uma consulta")
        assert acuse_traspaso("") == ACUSE_ES


class TestPromptYModelo:
    def test_el_chasis_pide_responder_en_el_idioma_del_lead(self) -> None:
        perfil = profile_from_payload({"profile": {"name": "Negocio"}}, "Nea")
        chasis = _chassis(perfil)
        assert "responde SIEMPRE en el mismo idioma" in chasis
        assert "Español neutro" not in chasis
        assert "nunca en el idioma" in chasis

    def test_la_instruccion_de_imagen_no_fuerza_espanol(self) -> None:
        assert "en español" not in INSTRUCCION_LEER_IMAGEN
        assert "dos líneas" in INSTRUCCION_LEER_IMAGEN

    @pytest.mark.asyncio
    @respx.mock
    async def test_transcribir_por_chat_no_pide_espanol(self) -> None:
        ruta = respx.post("https://prov.test/chat/completions").mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"role": "assistant", "content": "bonjour tout le monde"}}
                    ]
                },
            )
        )
        llm = OpenAiLlm(
            "k",
            "chat-model",
            transcribe_model="oye-model",
            base_url="https://prov.test",
        )
        texto = await llm.transcribe(b"RIFF-audio-falso", "audio/ogg")
        assert texto == "bonjour tout le monde"
        enviado = json.loads(ruta.calls.last.request.content)
        texto_prompt = enviado["messages"][0]["content"][0]["text"]
        assert "idioma" in texto_prompt.lower()
        assert "español" not in texto_prompt.lower()
        assert "SOLO" in texto_prompt

    @pytest.mark.asyncio
    async def test_transcribir_openai_no_fuerza_idioma(self) -> None:
        capturado: dict[str, object] = {}

        async def create(**kwargs: object) -> SimpleNamespace:
            capturado.update(kwargs)
            return SimpleNamespace(text="bonjour")

        llm = OpenAiLlm("k", "chat-model", transcribe_model="whisper-1")
        llm._client = SimpleNamespace(  # type: ignore[assignment]
            audio=SimpleNamespace(
                transcriptions=SimpleNamespace(create=create)
            )
        )
        assert await llm.transcribe(b"audio", "audio/ogg") == "bonjour"
        assert "language" not in capturado


class TestPiezasDependientesDelIdioma:
    @pytest.mark.parametrize(
        "texto", ["merci beaucoup", "thank you", "obrigado", "d'accord", "ok 👍"]
    )
    def test_relleno_multilingue(self, texto: str) -> None:
        assert es_relleno(texto)

    @pytest.mark.parametrize("texto", ["oui", "non", "sim", "no", "bonjour", "hello"])
    def test_respuestas_claras_y_saludos_no_son_relleno(self, texto: str) -> None:
        assert not es_relleno(texto)

    @pytest.mark.parametrize(
        "texto",
        ["You are an idiot", "This is a fraud", "va te faire foutre", "connard", "seu otário", "golpista"],
    )
    def test_hostilidad_multilingue(self, texto: str) -> None:
        assert is_hostile(texto)

    @pytest.mark.parametrize(
        "texto",
        ["Hello, how much is the service?", "Bonjour, je voudrais un rendez-vous", "Bom dia, quero informações"],
    )
    def test_mensajes_normales_no_son_hostiles(self, texto: str) -> None:
        assert not is_hostile(texto)

    @pytest.mark.parametrize(
        "texto",
        [
            "Je voudrais un rendez-vous vendredi",
            "Can we do tomorrow?",
            "Pode ser amanhã?",
            "next week please",
            "aujourd'hui si possible",
            "hoy en la tarde",
        ],
    )
    def test_nombra_un_dia_en_varios_idiomas(self, texto: str) -> None:
        assert nombra_un_dia(texto)

    @pytest.mark.parametrize("texto", ["de manhã", "por la mañana", "quero saber o preço", "hello"])
    def test_no_nombra_un_dia_cuando_solo_es_franja_o_saludo(self, texto: str) -> None:
        assert not nombra_un_dia(texto)

    def test_motivos_de_handoff_en_varios_idiomas(self) -> None:
        assert canonical_handoff_reason("The lead asked to speak with a human") == "cliente"
        assert canonical_handoff_reason("demande à parler à une personne") == "cliente"
        assert canonical_handoff_reason("quer falar com um atendente") == "cliente"
        assert canonical_handoff_reason("hostile messages") == "hostilidad"
        assert canonical_handoff_reason("the user is being rude") == "hostilidad"
        assert canonical_handoff_reason("duda fuera de mis hechos") == "modelo"
