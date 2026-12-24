# Appels vocaux et vidéo

L'onglet **Appeler l'agent** propose un appel vocal ou vidéo, avec deux moteurs :

| Moteur | Fonctionnement | Données |
|---|---|---|
| Gemini Live | Voix à voix en direct, interruption possible. Le manuel est fourni au modèle ; `consulter_agent` interroge l'agent MaintiDoc. | Voix, et caméra en appel vidéo (1 image/s), envoyées à Google |
| Mon modèle | faster-whisper → agent LangGraph existant → Piper. Une question à la fois. | Voix traitée sur le serveur de l'application ; le texte va au modèle configuré par `MD_LLM_BACKEND` |

En appel vidéo, la voix de l'agent est envoyée à Simli, qui renvoie l'avatar. Sans clé Simli ou en cas de panne, l'appel continue en audio. Aucun ticket ne peut être créé pendant un appel. Les transcriptions sont inscrites dans le journal d'activité.

## 1. Clé Gemini
1. Ouvrir https://aistudio.google.com/apikey et se connecter avec un compte Google.
2. Accepter les conditions, puis **Create API key**, et copier la clé.

## 2. Clé Simli
1. Ouvrir https://app.simli.com et créer un compte.
2. Copier la clé API affichée dans le tableau de bord.
3. Facultatif : copier l'identifiant (Face ID) d'un autre visage.

## 3. Secrets Streamlit
Sur https://share.streamlit.io : menu ⋮ de l'application > **Settings** > **Secrets**. Ajouter sous les lignes existantes :
```toml
GEMINI_API_KEY = "VOTRE_CLE_GEMINI"
SIMLI_API_KEY = "VOTRE_CLE_SIMLI"
```
Ne jamais mettre ces clés dans GitHub. Le navigateur ne reçoit que des jetons temporaires.

Réglages facultatifs : `SIMLI_FACE_ID`, `SIMLI_MAX_SECONDS` (600), `GEMINI_LIVE_MODEL` (gemini-3.8-live), `GEMINI_VOICE` (Kore), `MD_STT_MODEL` (base ou small), `MD_STT_LANG` (fr), `MD_TTS_VOICE` (fr_FR-siwis-medium).

## Utiliser un modèle vraiment local
L'application hébergée ne peut pas joindre `localhost` sur votre ordinateur. Pour un modèle local, lancer l'application sur votre machine avec Ollama et ce fichier `.env` :
```
MD_LLM_BACKEND=api
MD_API_BASE=http://localhost:11434/v1
MD_API_MODEL=qwen3-vl:2b
MD_API_KEY=ollama
```
puis `ollama pull qwen3-vl:2b` et `streamlit run app.py`. Conserver aussi `MD_SIGNING_KEY`, les deux mots de passe et les clés ci-dessus dans `.env`.

## Limites
- Voix locales : téléchargement au premier appel, puis quelques centaines de Mo de mémoire. Si l'offre gratuite Streamlit redémarre, essayer `MD_STT_MODEL = "tiny"`.
- `simli-client.js` est `simli-client` 3.2.0 (MIT) avec `livekit-client` (Apache-2.0). Piper est distribué sous GPL-3.0.
- Tests : `pytest`. Ils utilisent des doublures et n'appellent ni Gemini ni Simli.
