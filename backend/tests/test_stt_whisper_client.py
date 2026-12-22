from pathlib import Path
from types import SimpleNamespace

import pytest

from app.stt import whisper_client
from app.stt.whisper_client import SttIndisponivelError, WhisperSttClient

_FIXTURES_DIR = Path(__file__).parent / "fixtures"


class _WhisperModelFalso:
    """Dublê de `WhisperModel` que registra as cargas e pode simular cache vazio."""

    cargas: list[bool] = []
    cache_vazio = False

    def __init__(self, *_args, local_files_only: bool = False, **_kwargs) -> None:
        type(self).cargas.append(local_files_only)
        if local_files_only and type(self).cache_vazio:
            raise FileNotFoundError("modelo fora do cache local")

    def transcribe(self, _audio, language: str):
        return [SimpleNamespace(text=" quero agendar ")], None


@pytest.fixture
def whisper_falso(monkeypatch):
    _WhisperModelFalso.cargas = []
    _WhisperModelFalso.cache_vazio = False
    monkeypatch.setattr(whisper_client, "WhisperModel", _WhisperModelFalso)
    return _WhisperModelFalso


async def test_carrega_do_cache_local_sem_consultar_a_rede(whisper_falso):
    # Com o modelo no cache, a carga não pode ir ao Hugging Face: com o IPv6
    # sem rota, essa consulta levava ~136 s e travava o primeiro áudio.
    client = WhisperSttClient(model_size="small")

    texto = await client.transcribe(b"audio")

    assert texto == "quero agendar"
    assert whisper_falso.cargas == [True]


async def test_baixa_o_modelo_quando_nao_esta_no_cache(whisper_falso):
    whisper_falso.cache_vazio = True
    client = WhisperSttClient(model_size="small")

    texto = await client.transcribe(b"audio")

    assert texto == "quero agendar"
    assert whisper_falso.cargas == [True, False]


@pytest.mark.gpu
async def test_transcreve_wav():
    client = WhisperSttClient(model_size="small")
    audio_bytes = (_FIXTURES_DIR / "stt_sample.wav").read_bytes()

    texto = await client.transcribe(audio_bytes)

    assert "agendar" in texto.lower()


@pytest.mark.gpu
async def test_transcreve_mp3():
    client = WhisperSttClient(model_size="small")
    audio_bytes = (_FIXTURES_DIR / "stt_sample.mp3").read_bytes()

    texto = await client.transcribe(audio_bytes)

    assert "agendar" in texto.lower()


@pytest.mark.gpu
async def test_erro_de_infraestrutura_vira_stt_indisponivel_error():
    # Tamanho de modelo inexistente força falha no carregamento — verifica que
    # o wrapper embrulha o erro em `SttIndisponivelError` (não propaga a
    # exceção interna do faster-whisper/huggingface_hub).
    client = WhisperSttClient(model_size="modelo-que-nao-existe-8x")

    with pytest.raises(SttIndisponivelError):
        await client.transcribe(b"conteudo-qualquer")
