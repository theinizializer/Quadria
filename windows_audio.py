"""Play one WAV or MP3 response in a cancellable process, without external codecs."""
import io
from pathlib import Path
import sys
import wave


def decode(path):
    import miniaudio
    audio = miniaudio.decode(Path(path).read_bytes(), nchannels=1, sample_rate=24000)
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as output:
        output.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        output.writeframes(audio.samples.tobytes())
    return stream.getvalue()


if __name__ == '__main__':
    import winsound
    winsound.PlaySound(decode(sys.argv[1]), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
