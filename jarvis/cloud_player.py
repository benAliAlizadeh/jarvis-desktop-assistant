"""Play a bounded raw mono response on the Windows default output. No audio file."""
import io
import sys
import wave

from .cloud_api import MAX_AUDIO


def as_wave(pcm):
    if not 480 <= len(pcm) <= MAX_AUDIO or len(pcm) % 2:
        raise ValueError("Invalid PCM")
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", ""))
        wav.writeframes(pcm)
    return audio.getvalue()


if __name__ == "__main__":
    import winsound
    winsound.PlaySound(as_wave(sys.stdin.buffer.read(MAX_AUDIO + 1)), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
