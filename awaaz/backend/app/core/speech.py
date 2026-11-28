from typing import Protocol


class TranscriptionProvider(Protocol):
    """Optional speech provider contract; implementations must document retention and region."""

    def transcribe(self, audio: bytes, language: str) -> str:
        ...


class SpeechProviderUnavailable(RuntimeError):
    pass


class NoSpeechProvider:
    def transcribe(self, audio: bytes, language: str) -> str:
        raise SpeechProviderUnavailable(
            "Backend speech transcription is not configured. Use browser dictation or editable text."
        )
