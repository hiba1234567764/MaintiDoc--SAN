"use strict";
const $=id=>document.getElementById(id), body=document.body;
const b64=bytes=>{let s="";for(let i=0;i<bytes.length;i+=32768)s+=String.fromCharCode.apply(null,bytes.subarray(i,i+32768));return btoa(s)};
const unb64=text=>Uint8Array.from(atob(text),c=>c.charCodeAt(0));
const bytesOf=a=>new Uint8Array(a.buffer,a.byteOffset,a.byteLength);
const uid=()=>crypto.randomUUID();

/* ---------- Streamlit bridge: one request at a time, matched by id ---------- */
const toHost=(type,extra={})=>parent.postMessage({isStreamlitMessage:true,type,...extra},"*");
const queue=[]; let inflight=null, config={gemini:false,simli:false,max_minutes:30}, configured=false;
function rpc(type,data,seconds=120){
  return new Promise((resolve,reject)=>{queue.push({event:{id:uid(),call:call?.id||"",type,data},resolve,reject,seconds});pump()});
}
function pump(){
  if(inflight||!queue.length)return;
  inflight=queue.shift();
  inflight.timer=setTimeout(()=>settle(r=>r.reject(new Error("L'application met trop de temps à répondre."))),inflight.seconds*1000);
  toHost("streamlit:setComponentValue",{value:inflight.event,dataType:"json"});
}
function settle(fn){const r=inflight;if(!r)return;inflight=null;clearTimeout(r.timer);fn(r);pump()}
addEventListener("message",e=>{
  if(e.source!==parent||e.data?.type!=="streamlit:render")return;
  const {args={},theme}=e.data;
  if(theme){for(const [name,key] of [["--bg","backgroundColor"],["--fg","textColor"],["--panel","secondaryBackgroundColor"],["--accent","primaryColor"],["--font","font"]])
    if(theme[key])document.documentElement.style.setProperty(name,theme[key]);}
  if(args.config){config=args.config;showConfig()}
  const reply=args.reply;
  if(reply&&inflight&&reply.id===inflight.event.id)settle(r=>reply.ok?r.resolve(reply.data):r.reject(new Error(reply.error)));
});

/* ---------- Audio helpers ---------- */
class Resampler{ // area-averaging, keeps its position between chunks
  constructor(from,to){this.step=from/to;this.rest=new Float32Array(0);this.pos=0}
  push(input){
    const x=new Float32Array(this.rest.length+input.length);x.set(this.rest);x.set(input,this.rest.length);
    const n=Math.max(0,Math.floor((x.length-this.pos)/this.step-1e-9)),out=new Int16Array(n);
    for(let i=0;i<n;i++){
      const a=this.pos+i*this.step,b=a+this.step;let sum=0;
      for(let j=Math.floor(a);j<b&&j<x.length;j++)sum+=x[j]*(Math.min(b,j+1)-Math.max(a,j));
      out[i]=Math.max(-32768,Math.min(32767,Math.round(sum/this.step*32767)));
    }
    const used=this.pos+n*this.step,cut=Math.min(Math.floor(used),x.length);this.rest=x.slice(cut);this.pos=used-cut;return out;
  }
}
const toFloat=pcm=>{const f=new Float32Array(pcm.length);for(let i=0;i<f.length;i++)f[i]=pcm[i]/32768;return f};
const rms=pcm=>{let s=0;for(const v of pcm)s+=v*v;return Math.sqrt(s/(pcm.length||1))/32768};
const WORKLET=`registerProcessor("mic",class extends AudioWorkletProcessor{constructor(){super();this.b=new Float32Array(2048);this.n=0}
process(i){const c=i[0][0];if(c)for(const v of c){this.b[this.n++]=v;if(this.n===2048){this.port.postMessage(this.b.slice());this.n=0}}return true}})`;

/* Agent voice: through the avatar when it is live, otherwise straight to the speakers. */
class Output{
  constructor(ctx){this.ctx=ctx;this.gain=ctx.createAnalyser();this.gain.fftSize=512;this.gain.connect(ctx.destination);this.next=0;this.sources=new Set();this.mode="direct";this.held=[];this.until=0;this.wave=new Float32Array(512)}
  get speaking(){return this.sources.size>0||performance.now()<this.until||this.held.length>0}
  level(){this.gain.getFloatTimeDomainData(this.wave);let s=0;for(const v of this.wave)s+=v*v;return Math.sqrt(s/512)}
  play(pcm,rate){
    if(this.mode==="waiting"){this.held.push([pcm,rate]);return}
    if(this.mode==="avatar"){
      try{
        const out=rate===16000?pcm:this.down(pcm,rate),bytes=bytesOf(out);
        for(let i=0;i<bytes.length;i+=6000)this.simli.sendAudioData(bytes.slice(i,i+6000));
        this.until=Math.max(performance.now()+400,this.until)+out.length/16;return;
      }catch(e){console.warn("avatar audio",e);this.useDirect()}
    }
    if(!pcm.length)return;
    const buffer=this.ctx.createBuffer(1,pcm.length,rate);buffer.copyToChannel(toFloat(pcm),0);
    const node=this.ctx.createBufferSource();node.buffer=buffer;node.connect(this.gain);
    this.next=Math.max(this.next,this.ctx.currentTime+.04);node.start(this.next);this.next+=buffer.duration;
    this.sources.add(node);node.onended=()=>this.sources.delete(node);
  }
  down(pcm,rate){if(this.rate!==rate){this.rate=rate;this.sampler=new Resampler(rate,16000)}return this.sampler.push(toFloat(pcm))}
  stop(){
    this.held=[];for(const n of this.sources){try{n.stop()}catch{}}this.sources.clear();this.next=0;this.until=0;this.sampler=null;this.rate=0;
    if(this.mode==="avatar")try{this.simli.ClearBuffer()}catch{}
  }
  release(){const held=this.held;this.held=[];for(const [p,r] of held)this.play(p,r)}
  useAvatar(simli){this.simli=simli;this.mode="avatar";this.release()}
  useDirect(){this.mode="direct";this.until=0;this.release()}
}

/* ---------- Call lifecycle ---------- */
let call=null;
const LABEL={connecting:"Connexion…",listening:"À vous, je vous écoute",thinking:"Recherche dans le manuel…",speaking:"L'agent parle",reconnecting:"Reconnexion…"};
function phase(name,label){body.dataset.phase=name;$("status").textContent=label||LABEL[name]||""}
function notice(text){$("notice").textContent=text||"";$("notice").hidden=!text}
const engine=()=>document.querySelector("[name=engine]:checked")?.value;
function showConfig(){
  const g=document.querySelector("[value=gemini]"),l=document.querySelector("[value=local]");
  g.disabled=!config.gemini;
  if(!configured||(g.disabled&&g.checked)){(config.gemini?g:l).checked=true;configured=true}
  hint();
}
function hint(){
  const parts=[engine()==="gemini"?"Votre voix, et votre caméra en vidéo, sont transmises à Google.":"Reconnaissance et synthèse vocales sur le serveur de l'application. Premier appel plus long : les voix se téléchargent."];
  if(!config.gemini)parts.push("Gemini Live : ajoutez GEMINI_API_KEY aux secrets.");
  if(!config.simli)parts.push("Avatar : ajoutez SIMLI_API_KEY aux secrets.");
  $("hint").textContent=parts.join(" ");
}
document.querySelectorAll("[name=engine]").forEach(i=>i.addEventListener("change",hint));

async function media(video){
  if(!navigator.mediaDevices?.getUserMedia)throw new Error("Le micro exige une page HTTPS ou localhost.");
  const audio={echoCancellation:true,noiseSuppression:true,autoGainControl:true};
  if(video)try{return await navigator.mediaDevices.getUserMedia({audio,video:{width:{ideal:640},height:{ideal:480}}})}
    catch{notice("Caméra indisponible : l'appel continue avec le micro seul.")}
  try{return await navigator.mediaDevices.getUserMedia({audio})}
  catch(e){throw new Error(e.name==="NotAllowedError"?"Accès au micro refusé. Autorisez-le dans la barre d'adresse, puis rappelez.":"Aucun micro utilisable n'a été trouvé.")}
}

async function start(video){
  if(call)return;
  const me=call={id:uid(),engine:engine(),video,muted:false,began:Date.now(),you:"",agent:""};
  body.dataset.kind=video?"video":"voice";body.dataset.engine=me.engine;
  notice("");$("log").replaceChildren();$("clock").textContent="0:00";phase("connecting");
  try{
    me.ctx=new AudioContext();me.ctx.resume();me.out=new Output(me.ctx);
    const stream=await media(video);
    if(call!==me){stream.getTracks().forEach(t=>t.stop());return}
    me.stream=stream;
    const hasCam=stream.getVideoTracks().length>0;$("self").hidden=!hasCam;$("cam").disabled=$("show").disabled=!hasCam;if(hasCam)$("self").srcObject=stream;
    if(me.engine==="local")phase("connecting","Préparation de la voix locale…");
    const session=await rpc("start",{engine:me.engine,video},240);
    if(call!==me)return;
    if(session.notice)notice(session.notice);
    if(session.simli){me.out.mode="waiting";avatar(me,session.simli)}
    await microphone(me);
    if(call!==me)return;
    if(me.engine==="gemini"){me.session=session.gemini;await gemini(me)}else{me.vad=new Turns(me);phase("listening")}
    if(call!==me)return;
    me.began=Date.now();me.timers=[setInterval(()=>tick(me),200)];
    if(me.engine==="gemini"&&hasCam)me.timers.push(setInterval(()=>{const f=frame(me);if(f)send(me,{realtimeInput:{video:{data:f,mimeType:"image/jpeg"}}})},1000));
  }catch(e){if(call===me){await hangup("error");notice(e.message||String(e))}}
}
function tick(me){
  const s=Math.floor((Date.now()-me.began)/1000);$("clock").textContent=Math.floor(s/60)+":"+String(s%60).padStart(2,"0");
  $("disc").style.setProperty("--level",Math.min(1,me.out.level()*6).toFixed(2));
  if(body.dataset.phase==="listening"&&me.out.speaking)phase("speaking");
  else if(body.dataset.phase==="speaking"&&!me.out.speaking)phase("listening");
  if(s>=config.max_minutes*60)hangup("limit").then(()=>notice(`Appel terminé après ${config.max_minutes} minutes.`));
}
async function hangup(reason="user"){
  const me=call;if(!me)return;
  flush(me);rpc("end",{seconds:Math.round((Date.now()-me.began)/1000),reason}).catch(()=>{});
  call=null;(me.timers||[]).forEach(clearInterval);me.ws?.close();me.out?.stop();
  me.stream?.getTracks().forEach(t=>t.stop());
  try{await me.simli?.stop()}catch{}
  try{await me.ctx?.close()}catch{}
  if(call)return;
  $("self").srcObject=null;$("self").hidden=$("avatar").hidden=true;
  for(const [id,text] of [["mute","Couper le micro"],["cam","Couper la caméra"]]){$(id).textContent=text;$(id).setAttribute("aria-pressed","false")}
  phase("idle");
}

async function avatar(me,token){
  const fall=text=>{if(call!==me||me.noAvatar)return;me.noAvatar=true;$("avatar").hidden=true;me.out.useDirect();notice(text)};
  try{
    const client=me.simli=new Simli.SimliClient(token,$("avatar"),$("avatarAudio"),null,Simli.LogLevel.ERROR);
    client.on("silent",()=>{me.out.until=Math.min(me.out.until,performance.now()+250)});
    client.on("error",d=>fall(`Avatar refusé par Simli (${String(d).replace(/^ERROR:\s*/,"")}). La conversation continue en audio.`));
    client.on("stop",()=>fall("Session avatar terminée. La conversation continue en audio."));
    await Promise.race([client.start(),new Promise((_,no)=>setTimeout(()=>no(new Error("délai dépassé")),25000))]);
    if(call!==me){client.stop();return}
    if(me.noAvatar)return;
    $("avatar").hidden=false;me.out.useAvatar(client);
  }catch(e){me.simli?.stop?.().catch(()=>{});fall(`Avatar indisponible (${e?.message||e}). La conversation continue en audio.`)}
}

async function microphone(me){
  const url=URL.createObjectURL(new Blob([WORKLET],{type:"text/javascript"}));
  await me.ctx.audioWorklet.addModule(url);URL.revokeObjectURL(url);
  const node=new AudioWorkletNode(me.ctx,"mic"),down=new Resampler(me.ctx.sampleRate,16000),silent=me.ctx.createGain();silent.gain.value=0;
  me.ctx.createMediaStreamSource(me.stream).connect(node);node.connect(silent).connect(me.ctx.destination);
  node.port.onmessage=e=>{
    if(call!==me)return;
    const pcm=down.push(e.data);if(me.muted)return;
    if(me.engine==="gemini")send(me,{realtimeInput:{audio:{data:b64(bytesOf(pcm)),mimeType:"audio/pcm;rate=16000"}}});
    else me.vad?.push(pcm);
  };
}
const canvas=document.createElement("canvas");
function frame(me){
  const v=$("self");if(me.camOff||!v.videoWidth)return null;
  const k=Math.min(1,768/v.videoWidth);canvas.width=v.videoWidth*k;canvas.height=v.videoHeight*k;
  canvas.getContext("2d").drawImage(v,0,0,canvas.width,canvas.height);return canvas.toDataURL("image/jpeg",.8).split(",")[1];
}

/* ---------- Transcript ---------- */
function line(who,text){
  const log=$("log"),p=document.createElement("p"),b=document.createElement("b"),s=document.createElement("span");
  log.querySelector(".empty")?.remove();b.textContent=who;s.textContent=text;p.append(b,s);log.append(p);log.scrollTop=log.scrollHeight;return p;
}
function stream(me,key,who,text){
  me[key]+=text;const at=key+"Line";if(!me[at])me[at]=line(who,"");
  me[at].querySelector("span").textContent=me[key].trim();$("log").scrollTop=$("log").scrollHeight;
}
function cite(p,citations){for(const c of citations||[]){const s=document.createElement("small");s.textContent=`${c.id} : « ${c.quote} »`;p.append(s)}$("log").scrollTop=$("log").scrollHeight}
function flush(me){
  if(me.engine==="gemini"&&(me.you.trim()||me.agent.trim()))rpc("log",{user:me.you.trim(),agent:me.agent.trim()}).catch(()=>{});
  me.you=me.agent="";me.youLine=me.agentLine=null;
}

/* ---------- Gemini Live: native speech to speech ---------- */
const LIVE="wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained";
function send(me,message){if(me.live&&me.ws?.readyState===1)me.ws.send(JSON.stringify(message))}
function gemini(me){
  return new Promise((resolve,reject)=>{
    const ws=me.ws=new WebSocket(LIVE+"?access_token="+encodeURIComponent(me.session.token)),resumed=!!me.handle;
    me.live=false;let ready=false;const timer=setTimeout(()=>{if(!ready)ws.close()},20000);
    ws.onopen=()=>ws.send(JSON.stringify({setup:{...me.session.setup,sessionResumption:me.handle?{handle:me.handle}:{}}}));
    ws.onmessage=async e=>{
      // Decoding may be asynchronous: chain it so that audio keeps its order.
      const raw=e.data;me.chain=(me.chain||Promise.resolve()).then(async()=>{
        const m=JSON.parse(typeof raw==="string"?raw:await raw.text());
        if(call!==me||me.ws!==ws)return;
        if(m.setupComplete){
          ready=true;clearTimeout(timer);me.live=true;me.retries=0;phase("listening");
          if(!resumed)send(me,{realtimeInput:{text:"L'appel commence. Salue-moi en une phrase et demande ce que je cherche."}});
          resolve();return;
        }
        incoming(me,m);
      }).catch(err=>console.error("gemini message",err));
    };
    ws.onclose=async e=>{
      clearTimeout(timer);if(call!==me||me.ws!==ws)return;me.live=false;
      if(!ready){reject(new Error(`Gemini Live a refusé la connexion${e.reason?" : "+e.reason:` (code ${e.code})`}.`));return}
      me.retries=(me.retries||0)+1;
      if(!me.handle||me.retries>3){await hangup("connection");notice(`Connexion à Gemini perdue${e.reason?" : "+e.reason:""}.`);return}
      phase("reconnecting");
      try{await new Promise(r=>setTimeout(r,me.retries*400));if(call===me)await gemini(me)}
      catch(err){if(call===me){await hangup("connection");notice(err.message)}}
    };
  });
}
async function incoming(me,m){
  if(m.sessionResumptionUpdate?.resumable&&m.sessionResumptionUpdate.newHandle)me.handle=m.sessionResumptionUpdate.newHandle;
  if(m.goAway&&me.handle)me.ws.close();
  const c=m.serverContent;
  if(c){
    if(c.interrupted){me.out.stop();phase("listening")}
    if(c.inputTranscription?.text)stream(me,"you","Vous",c.inputTranscription.text);
    if(c.outputTranscription?.text)stream(me,"agent","Agent · Gemini",c.outputTranscription.text);
    for(const p of c.modelTurn?.parts||[])if(p.inlineData?.data&&p.inlineData.mimeType?.startsWith("audio/pcm")){
      const bytes=unb64(p.inlineData.data);me.out.play(new Int16Array(bytes.buffer,0,bytes.length>>1),+(/rate=(\d+)/.exec(p.inlineData.mimeType)?.[1]||24000));
      if(["listening","thinking"].includes(body.dataset.phase))phase("speaking");
    }
    if(c.turnComplete||c.interrupted)flush(me);
  }
  for(const f of m.toolCall?.functionCalls||[])tool(me,f);
  for(const id of m.toolCallCancellation?.ids||[])(me.cancelled??=new Set()).add(id);
}
async function tool(me,f){
  let response;if(!me.out.speaking)phase("thinking");
  try{
    if(f.name!=="consulter_agent")throw new Error("Outil inconnu.");
    response=await rpc("ask",{question:f.args?.question||""},180);
    if(call===me)cite(line("Vérification par votre agent",response.answer),response.citations);
  }catch(e){response={error:e.message}}
  if(call!==me)return;
  if(body.dataset.phase==="thinking")phase("listening");
  if(!me.cancelled?.has(f.id))send(me,{toolResponse:{functionResponses:[{id:f.id,name:f.name,response}]}});
}

/* ---------- Local model: detect the end of a sentence, then ask the agent ---------- */
class Turns{
  constructor(me){this.me=me;this.floor=.004;this.reset()}
  reset(){this.chunks=[];this.voiced=0;this.quiet=0;this.on=false}
  push(pcm){
    const me=this.me,ms=pcm.length/16,level=rms(pcm),talking=me.out.speaking;
    if(this.busy&&!talking){this.reset();return}
    // Louder threshold while the agent speaks, so its own echo does not interrupt it.
    const limit=Math.max(talking?.045:.012,this.floor*(talking?6:3)),loud=level>limit;
    if(!loud&&!this.on)this.floor=this.floor*.97+level*.03;
    this.chunks.push(pcm);
    if(loud){this.voiced+=ms;this.quiet=0}else this.quiet+=ms;
    if(!this.on){
      if(this.voiced>=(talking?320:160)){this.on=true;if(talking){me.out.stop();phase("listening")}}
      else if(this.quiet>250){this.voiced=0;this.chunks=this.chunks.slice(-4)}
      return;
    }
    const length=this.chunks.reduce((n,c)=>n+c.length,0);
    if(this.quiet>=850||length>=16000*30){
      const all=new Int16Array(length);let at=0;for(const c of this.chunks){all.set(c,at);at+=c.length}
      const enough=this.voiced>=250;this.reset();if(enough)this.answer(all);
    }
  }
  async answer(pcm){
    const me=this.me,image=me.photo;this.busy=true;me.photo=null;$("show").setAttribute("aria-pressed","false");phase("thinking");
    try{
      const r=await rpc("turn",{audio:b64(bytesOf(pcm)),image},240);
      if(call!==me)return;
      if(!r.heard){notice("Je n'ai pas compris. Pouvez-vous répéter ?")}
      else{
        notice("");line("Vous",r.heard);cite(line("Agent · votre modèle",r.answer),r.citations);
        const bytes=unb64(r.audio);me.out.play(new Int16Array(bytes.buffer),16000);
      }
      phase(me.out.speaking?"speaking":"listening");
    }catch(e){if(call===me){notice(e.message);phase("listening")}}
    finally{this.busy=false;this.reset()}
  }
}

/* ---------- Controls ---------- */
$("voice").onclick=()=>start(false);$("video").onclick=()=>start(true);$("hang").onclick=()=>hangup();
$("mute").onclick=e=>{const me=call;if(!me)return;me.muted=!me.muted;e.target.textContent=me.muted?"Réactiver le micro":"Couper le micro";e.target.setAttribute("aria-pressed",me.muted);
  if(me.muted){me.vad?.reset();send(me,{realtimeInput:{audioStreamEnd:true}})}};
$("cam").onclick=e=>{const me=call;if(!me)return;me.camOff=!me.camOff;me.stream?.getVideoTracks().forEach(t=>t.enabled=!me.camOff);$("self").hidden=me.camOff;$("show").disabled=me.camOff;
  e.target.textContent=me.camOff?"Réactiver la caméra":"Couper la caméra";e.target.setAttribute("aria-pressed",me.camOff)};
$("show").onclick=e=>{const me=call;if(!me)return;me.photo=me.photo?null:frame(me);e.target.setAttribute("aria-pressed",!!me.photo);notice(me.photo?"Image jointe à votre prochaine question.":"")};
addEventListener("pagehide",()=>{call?.ws?.close();call?.stream?.getTracks().forEach(t=>t.stop());call?.simli?.stop?.()});
phase("idle");toHost("streamlit:componentReady",{apiVersion:1});toHost("streamlit:setFrameHeight",{height:704});
