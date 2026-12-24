"""Local speech: faster-whisper (speech to text) and Piper (text to speech), both on CPU.

Browser audio in and out is mono 16-bit PCM at 16 kHz. Models are downloaded on
first use and nothing is sent to a speech service.
"""
import os, re, threading
import numpy as np
from .config import WORK

RATE=16000
VOCABULARY="SAN-LAB 2000, MaintiDoc, AL-00, AL-01, AL-02, AL-03, AL-04, LUN, HBA, WWPN, zoning, Fibre Channel, MPIO, fabric, failover, INC-117."
DIGITS={"zéro":"0","zero":"0","un":"1","une":"1","deux":"2","trois":"3","quatre":"4"}

def normalize_codes(text):
    """The agent matches written codes: 'A L zéro un' or 'al 1' becomes 'AL-01'."""
    digit=r"(?:[0-4]|z[ée]ro|une?|deux|trois|quatre)"
    pattern=rf"\bA\.?\s?L\.?[\s-]*(?:(?:0|z[ée]ro)[\s-]*)?({digit})\b"
    return re.sub(pattern,lambda m:"AL-0"+DIGITS.get(m[1].lower(),m[1]),text,flags=re.I)

def speakable(text):
    text=re.sub(r"[*_`#>|]+"," ",text)
    text=re.sub(r"\bAL-0([0-4])\b",r"A L zéro \1",text)
    return " ".join(text.split())

def resample(samples,rate):
    if rate==RATE or not len(samples): return samples
    n=round(len(samples)*RATE/rate)
    # Moving average before decimation limits aliasing; enough for speech.
    if rate>RATE:
        k=max(1,round(rate/RATE)); samples=np.convolve(samples,np.ones(k)/k,mode="same")
    return np.interp(np.arange(n)*rate/RATE,np.arange(len(samples)),samples)

class Speech:
    def __init__(self):
        self.lock=threading.RLock(); self.stt=None; self.tts=None
    def warm_up(self):
        with self.lock: self._stt(); self._tts()
    def _stt(self):
        if self.stt is None:
            from faster_whisper import WhisperModel
            size=os.getenv("MD_STT_MODEL") or ("base" if os.getenv("MD_LOW_MEMORY")=="1" else "small")
            self.stt=WhisperModel(size,device="cpu",compute_type="int8",cpu_threads=int(os.getenv("OMP_NUM_THREADS","2")))
        return self.stt
    def _tts(self):
        if self.tts is None:
            from piper_tts import PiperVoice
            from piper_tts.download_voices import download_voice
            voice=os.getenv("MD_TTS_VOICE","fr_FR-siwis-medium"); folder=WORK/"voices"; folder.mkdir(parents=True,exist_ok=True)
            model=folder/f"{voice}.onnx"
            if not model.exists() or not model.with_suffix(".onnx.json").exists(): download_voice(voice,folder)
            self.tts=PiperVoice.load(model)
        return self.tts
    def transcribe(self,pcm):
        audio=np.frombuffer(pcm[:len(pcm)//2*2],dtype="<i2").astype(np.float32)/32768
        if len(audio)<RATE*0.25: return ""
        with self.lock:
            segments,_=self._stt().transcribe(audio,language=os.getenv("MD_STT_LANG","fr") or None,beam_size=1,
                        vad_filter=True,condition_on_previous_text=False,initial_prompt=VOCABULARY)
            text=" ".join(s.text.strip() for s in segments if s.no_speech_prob<0.8)
        return normalize_codes(" ".join(text.split()))
    def synthesize(self,text):
        with self.lock:
            parts=[resample(c.audio_int16_array.astype(np.float32),c.sample_rate) for c in self._tts().synthesize(speakable(text))]
        if not parts: return b""
        return np.clip(np.concatenate(parts),-32768,32767).astype("<i2").tobytes()
