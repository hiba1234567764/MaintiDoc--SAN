---
title: MaintiDoc SAN
emoji: 🛠️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# MaintiDoc SAN — Kaggle → GitHub → application web

Projet intégrateur IA générative multimodale et agentique. Prototype pédagogique sur le SAN-LAB 2000 fictif, construit à partir de votre manuel SAN et du Lab 3 transmis. Aucun contrôle d'équipement réel.

## Démarrage (Kaggle, recommandé)

Vous avez besoin de **deux fichiers** : `MaintiDoc_Kaggle.ipynb` (importer dans Kaggle Notebooks) et `MaintiDoc_Kaggle.zip` (ajouter comme dataset privé). Voir [guide Kaggle pas à pas](docs/SETUP_KAGGLE.md). Activez Internet et un GPU. Le notebook installe les dépendances, indexe, évalue, entraîne l'adaptation ciblée si demandée, exécute Qwen, démontre MCP et exporte un dépôt GitHub.

Choix techniques : Qwen3-VL-2B-Instruct (Transformers, GPU), multilingual E5-small et CLIP (CPU), Qdrant, reranker mMARCO MiniLM, LangChain, LangGraph, MCP, SQLite, MLflow, Streamlit. Le modèle original 27B et Ollama ont été remplacés pour mieux convenir au GPU Kaggle. Les chemins de stockage et versions exactes sont exportés par le notebook. Aucune clé API requise pour le mode Kaggle si les modèles publics sont accessibles.

## Contenu du dépôt

- `maintidoc/ingest.py` : extraction texte, lignes de tableaux, figures avec métadonnées, OCR de secours.
- `maintidoc/rag.py` : collections texte/image persistantes, ACL, RRF, reranking.
- `maintidoc/workflow.py` : planification Qwen, LangChain tools, LangGraph, citations, approbation.
- `maintidoc/mcp_server.py`, `mcp_client.py` : protocole MCP, stdio et HTTP facultatif.
- `maintidoc/security.py`, `audit.py` : rôles, jetons HMAC, journal.
- `maintidoc/evaluate.py`, `finetune.py`, `answer_eval.py` : évaluation et adaptation du reranker.
- `app.py` : interface web avec connexion, question + photo, sources et validation.
- `maintidoc/telegram_bot.py` : intégration Telegram facultative en lecture seule.
- `Dockerfile`, `docker-compose.yml`, `.github/workflows/tests.yml` : déploiement et CI.
- `data/` : manuel fictif et jeu d'évaluation.
- `docs/` : architecture, mode d'emploi et démonstration de soutenance.

## Exécution des tests

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```
Les tests utilisent des embeddings et un LLM factices pour certaines parties, et un serveur MCP et Qdrant véritables; ils ne mesurent pas la qualité du modèle.

## Déploiement public (ne pas héberger l'application finale sur Kaggle)

Kaggle exécute le notebook et permet de conserver les résultats, mais une URL d'application durable nécessite un hébergeur. GitHub stocke le code, et GitHub Pages seul ne peut pas exécuter l'application Python.

### Option A — Hugging Face Spaces Docker

1. Créer un Space privé Docker (Blank template). Autoriser la publication du corpus avant de rendre public.
2. Envoyer les fichiers du dépôt via Git ou Upload files (y compris README.md et Dockerfile).
3. Settings > Variables and secrets : configurer `MD_SIGNING_KEY` (au moins 32 caractères aléatoires), `MD_READER_PASSWORD`, `MD_TECH_PASSWORD`, `MD_LLM_BACKEND=api`, `MD_API_BASE`, `MD_API_MODEL`, `MD_API_KEY`. Choisir un modèle API vision compatible disponibles chez le fournisseur (ex. OpenRouter; la disponibilité et les coûts peuvent varier). Ne jamais mettre la clé dans Git ou notebook.
4. Le Dockerfile construit l'image CPU; l'API exécute la génération multimodale, E5/CLIP/reranker restent CPU. Le premier démarrage télécharge les encodeurs. Testez connexion, photo, sources et refus/approbation du ticket. Si la mémoire CPU ou le temps de chargement est insuffisant, utiliser un hébergement plus puissant.
5. Partager le lien HTTPS du Space après avoir vérifié qu'il fonctionne. Activer la persistance du disque si souhaitée. Si le professeur exige Qwen précisément, sélectionner un modèle Qwen vision compatible chez le fournisseur.

### Option B — Serveur Docker Compose avec volume persistant
Copier .env.example dans .env; renseigner les secrets et le modèle API vision. Sur un serveur capable d'héberger les encodeurs :
```bash
docker compose up --build -d
docker compose logs -f web
```
Le service web écoute sur 7860, Qdrant reste sur le réseau privé Docker. Configurer HTTPS, domaine et contrôle d'accès du serveur (reverse proxy) avant ouverture publique. Ne pas exposer le port MCP directement. Les tickets, audits, index et modèles sont conservés dans des volumes. MLflow est utilisé pendant l'évaluation Kaggle, pas comme serveur public dans cette composition.

### Telegram facultatif
Configurer TELEGRAM_BOT_TOKEN et TELEGRAM_ALLOWED_CHAT_ID en secrets, utiliser une instance séparée (MD_WORK_DIR distinct, ou Qdrant serveur avec corpus identique) et lancer `python -m maintidoc.telegram_bot`. Bot lecture seule, texte uniquement, aucun ticket. À tester avec votre propre compte et avec l'autorisation d'envoyer les données fictives au fournisseur.

### MCP Streamable HTTP (comme Lab 3)
Le mode stdio est activé par défaut et lance automatiquement le serveur dans un processus enfant. Pour tester le transport HTTP en environnement privé:
```bash
MD_MCP_TRANSPORT=streamable-http MD_MCP_HOST=127.0.0.1 python -m maintidoc.mcp_server
```
Puis configurer MD_MCP_URL=http://127.0.0.1:2222/mcp dans le client, même secret de signature et même répertoire runtime. Ne pas exposer publiquement cet endpoint.

## Résultats et limites
Les fichiers de résultats ne sont générés **que** par exécution. Le notebook propose un pilote de 22 questions annotées au niveau des pages, pas 800–1500 triplets indépendamment vérifiés. Calibration supervisée, adaptation neuronale partielle sur faibles labels et comparaison sont fournies. Ne pas inventer de scores. La qualité sémantique des réponses et des citations exige une annotation humaine. Les performances réelles Qwen/CLIP/E5/reranker, l'adaptation et l'hébergement sont à vérifier sur Kaggle / votre déploiement. Une app démonstration n'est pas une solution de maintenance industrielle certifiée. Voir les [limites](docs/ARCHITECTURE.md).

**Propriété intellectuelle :** le manuel de cours est fourni par votre enseignant. Conserver le dépôt et le dataset privés jusqu'à autorisation explicite de diffusion. Le Lab 3 complet n'est pas redistribué.

## Déploiement Streamlit Community Cloud

Voir [le guide de déploiement](docs/DEPLOY_STREAMLIT.md). Point d’entrée cloud : `cloud/app.py`. Les dépendances et résultats Kaggle d’origine sont conservés.
