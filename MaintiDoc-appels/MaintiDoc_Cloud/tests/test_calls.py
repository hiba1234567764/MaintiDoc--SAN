import base64,io,json
import numpy as np
import pytest
from PIL import Image
from maintidoc import calls
from maintidoc.audit import export
from maintidoc.calls import CallHandler,gemini_setup,manual_context
from maintidoc.security import Actor
from maintidoc.speech import RATE,Speech,normalize_codes,resample,speakable
from test_project import FakeModel,FakeRag

class CallRag(FakeRag):
    records={"a":{"id":"a","page":1,"text":"public","access_groups":["reader","technician"]},
             "b":{"id":"b","page":2,"text":"secret","access_groups":["technician"]}}
class FakeSpeech:
    heard="Que signifie AL-01 ?"
    def warm_up(self): pass
    def transcribe(self,pcm): return self.heard
    def synthesize(self,text): return b"\x01\x00"*1600

def handler(user="caller",role="reader",memory=None):
    return CallHandler(CallRag(),FakeModel(["search_manual"]),Actor(user,role),[] if memory is None else memory,FakeSpeech())
def event(kind,**data): return {"id":kind+"-1","call":"c1","type":kind,"data":data}
@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","gem-secret");monkeypatch.setenv("SIMLI_API_KEY","sim-secret")

def test_codes_and_speech_text():
    for spoken in ("AL01","al 1","A L zéro un","A.L. 01","AL-01"): assert "AL-01" in normalize_codes("code "+spoken+" ?")
    assert normalize_codes("Il y a l'un des chemins et la LUN 4")=="Il y a l'un des chemins et la LUN 4"
    assert "*" not in speakable("**AL-01** dégradé") and len(resample(np.zeros(22050),22050))==RATE

def test_manual_respects_roles():
    assert "secret" not in manual_context(CallRag(),Actor("r","reader"))
    assert "secret" in manual_context(CallRag(),Actor("t","technician"))

def test_start_sends_only_short_lived_tokens(keys,monkeypatch):
    seen=[]
    def post(service,url,headers,body):
        seen.append((service,headers,body));return {"name":"auth_tokens/x","session_token":"sim-token"}
    monkeypatch.setattr(calls,"_post",post)
    reply=handler().handle(event("start",engine="gemini",video=True))
    assert reply["ok"] and reply["data"]["gemini"]["token"]=="auth_tokens/x" and reply["data"]["simli"]=="sim-token"
    assert "secret" not in json.dumps(reply["data"]).replace("gem-secret","LEAK").replace("sim-secret","LEAK") and "LEAK" not in json.dumps(reply)
    assert [s[0] for s in seen]==["Gemini","Simli"] and seen[0][2]["uses"]==1

def test_missing_keys_and_avatar_failure(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY",raising=False);monkeypatch.delenv("SIMLI_API_KEY",raising=False)
    reply=handler().handle(event("start",engine="gemini"))
    assert not reply["ok"] and "GEMINI_API_KEY" in reply["error"]
    reply=handler().handle(event("start",engine="local",video=True))
    assert reply["ok"] and "simli" not in reply["data"] and "SIMLI_API_KEY" in reply["data"]["notice"]
    monkeypatch.setenv("SIMLI_API_KEY","x")
    def refuse(*a): raise calls.CallError("Quota Simli atteint.")
    monkeypatch.setattr(calls,"_post",refuse)
    reply=handler().handle(event("start",engine="local",video=True))
    assert reply["ok"] and "Quota" in reply["data"]["notice"]

def test_local_turn_uses_agent_memory_and_audit():
    memory=[];h=handler("call-audit",memory=memory)
    f=io.BytesIO();Image.new("RGB",(900,700)).save(f,"JPEG")
    reply=h.handle(event("turn",audio=base64.b64encode(b"\0\0"*RATE).decode(),image=base64.b64encode(f.getvalue()).decode()))
    assert reply["ok"],reply
    assert reply["data"]["citations"] and base64.b64decode(reply["data"]["audio"])
    assert memory[0]["question"]==FakeSpeech.heard
    turn=[r for r in export(h.actor) if r["event"]=="call.turn"][0]["payload"]
    assert turn["photo"] is True and turn["user"]==FakeSpeech.heard

def test_call_never_creates_ticket_and_hides_errors():
    h=handler(role="technician")
    assert set(h.handle(event("ask",question="Crée un ticket pour AL-01"))["data"])=={"status","answer","citations"}
    assert not h.handle(event("delete"))["ok"]
    h.speech.transcribe=lambda pcm:1/0
    assert h.handle(event("turn",audio=""))["error"].startswith("Échec côté serveur (ZeroDivisionError)")

def test_whisper_and_piper_interfaces():
    """No model download: only checks that the installed versions expose what we call."""
    import inspect
    whisper=pytest.importorskip("faster_whisper");piper=pytest.importorskip("piper_tts")
    from piper_tts.download_voices import download_voice
    assert {"beam_size","vad_filter","initial_prompt","language","condition_on_previous_text"}<=set(inspect.signature(whisper.WhisperModel.transcribe).parameters)
    assert list(inspect.signature(download_voice).parameters)[:2]==["voice","download_dir"]
    class Chunk: sample_rate=22050;audio_int16_array=np.ones(22050,dtype=np.int16)
    assert hasattr(piper.voice.AudioChunk,"audio_int16_array")
    s=Speech();s.tts=type("V",(),{"synthesize":lambda self,text:[Chunk()]})()
    assert len(s.synthesize("bonjour"))==RATE*2
