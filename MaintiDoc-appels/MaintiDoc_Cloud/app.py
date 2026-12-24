import asyncio, io, json, os, time
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
import streamlit as st
from PIL import Image
from maintidoc.security import authenticate
from maintidoc.config import WORK,EQUIPMENT
from maintidoc.rag import RAG
from maintidoc.llm import VLM
from maintidoc.demo import ask,review
from maintidoc.audit import export
from maintidoc.calls import CallHandler
from maintidoc.call_ui import call_panel
from maintidoc.speech import Speech

st.set_page_config(page_title="MaintiDoc SAN",page_icon="🛠️",layout="wide")
st.title("MaintiDoc SAN")
st.caption("Assistant documentaire multimodal · SAN-LAB 2000 fictif · Aucun pilotage d'équipement")
if os.getenv("MD_LOW_MEMORY")=="1":
    st.caption("Mode cloud : calcul documentaire sur CPU, génération par API distante. Données fictives autorisées uniquement. Les tickets et journaux peuvent être perdus au redémarrage de l'hébergement.")
@st.cache_resource
def resources():
    rag=RAG(); return rag,VLM(),rag.index()
@st.cache_resource
def speech():
    return Speech()   # models load on the first call with the local engine
def adapted_reranker():
    path=WORK/"adapted_reranker.json"
    if not path.exists(): path=Path(__file__).parent/"results"/"adapted_reranker.json"
    return json.loads(path.read_text()) if path.exists() else None
if not os.getenv("MD_SIGNING_KEY") or len(os.getenv("MD_SIGNING_KEY",""))<32:
    st.error("Configurer une clé MD_SIGNING_KEY robuste et les mots de passe dans les secrets du déploiement.")
    st.stop()
if "actor" not in st.session_state:
    with st.form("login"):
        st.subheader("Connexion")
        user=st.selectbox("Profil",["reader","technician"])
        password=st.text_input("Mot de passe",type="password")
        if st.form_submit_button("Se connecter"):
            try:
                st.session_state.actor=authenticate(user,password)
                st.session_state.memory=[]; st.rerun()
            except PermissionError: st.error("Identifiants invalides.")
    st.stop()
actor=st.session_state.actor
with st.sidebar:
    st.subheader("SAN-LAB 2000")
    st.write("Profil : "+actor.role)
    if st.button("Déconnexion"):
        st.session_state.clear();st.rerun()
    st.divider()
    st.download_button("Exporter mon journal JSON",json.dumps(export(actor),ensure_ascii=False,indent=2),
                       file_name="maintidoc_audit.json",mime="application/json")
    st.caption("Journal d'activité : questions, références, décisions et appels MCP. Données synthétiques uniquement.")
    if st.button("Nouvelle conversation",disabled="pending" in st.session_state):
        st.session_state.memory=[]
        st.session_state.pop("result",None);st.rerun()

def show_result(result):
    a=result["answer"]
    st.subheader("Réponse documentaire")
    if a["status"]=="answered": st.success(a["answer"])
    else: st.warning(a["answer"])
    st.caption(a["citation_check"]+" • "+str(result.get("elapsed","?"))+" s")
    if a["citations"]:
        st.markdown("**Références citées**")
        for c in a["citations"]: st.write(c["id"]+" — "+c["quote"])
    with st.expander("Preuves récupérées et appels MCP"):
        st.write(result.get("tools",[]))
        for e in result["evidence"]:
            st.caption(e["id"])
            if e.get("image_file"):
                st.image(str(WORK/"figures"/e["image_file"]),caption=e.get("figure","Image"),width=420)
            st.write(e["text"])
    if result.get("ticket"): st.json(result["ticket"])
try:
    with st.spinner("Ouverture de l'index documentaire..."):
        rag,vlm,inventory=resources()
except Exception as exc:
    st.error(f"Index indisponible : {type(exc).__name__}. Vérifier les logs du serveur et les ressources réseau.")
    st.stop()

st.sidebar.caption(f"{inventory['pages']} pages · {inventory['images']} images · {inventory['tables']} lignes de tableaux")
tab_questions,tab_call=st.tabs(["Questions","Appeler l'agent"])
with tab_call:
    call_panel(CallHandler(rag,vlm,actor,st.session_state.memory,speech(),adapted_reranker()))
with tab_questions:
    if "pending" not in st.session_state:
        with st.form("ask"):
            question=st.text_area("Votre question",value="Que signifie le code AL-01 ?",max_chars=1500)
            uploaded=st.file_uploader("Photo facultative du panneau (données fictives uniquement)",type=["png","jpg","jpeg"])
            ticket=st.checkbox("Préparer un ticket à valider",disabled=actor.role!="technician")
            submitted=st.form_submit_button("Analyser",type="primary")
        if submitted:
            if not question.strip(): st.warning("Saisissez une question.")
            else:
                try:
                    photo=None
                    if uploaded:
                        if uploaded.size>5_000_000: raise ValueError("Image trop volumineuse (5 Mo max)")
                        with Image.open(io.BytesIO(uploaded.getvalue())) as im:
                            if im.width*im.height>16_000_000: raise ValueError("Image trop grande")
                            photo=im.convert("RGB");photo.thumbnail((768,768))
                    adapted=adapted_reranker()
                    with st.spinner("Recherche, orchestration et génération..."):
                        result,graph,config=asyncio.run(ask(rag,vlm,actor,question,photo,ticket,st.session_state.memory,
                                           mode="adapted" if adapted else "cross",adapted=adapted))
                    st.session_state.result=result
                    st.session_state.memory=(st.session_state.memory+[{"question":question,"answer":result["answer"]["answer"]}])[-6:]
                    if result.get("__interrupt__"): st.session_state.pending=(graph,config,result["draft"])
                    st.rerun()
                except Exception as exc:
                    st.error(f"Échec de la demande : {type(exc).__name__}. Vérifier la configuration du modèle, MCP et les logs.")
    if "result" in st.session_state: show_result(st.session_state.result)
    if "pending" in st.session_state:
        graph,config,draft=st.session_state.pending
        st.subheader("Validation humaine obligatoire")
        st.write("Vérifiez le contenu exact du brouillon avant création.")
        st.json(draft)
        col1,col2=st.columns(2)
        approved=col1.button("Approuver et créer",type="primary")
        cancelled=col2.button("Refuser")
        if approved or cancelled:
            try:
                result=asyncio.run(review(graph,config,approved))
                st.session_state.result=result
                del st.session_state.pending
                st.rerun()
            except Exception as exc:
                st.error(f"Ticket non confirmé : {type(exc).__name__}. Vérifiez les tickets avant de réessayer.")
