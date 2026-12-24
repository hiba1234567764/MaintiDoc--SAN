# Publier MaintiDoc sur Streamlit Community Cloud

Cette variante de l'export Kaggle conserve les résultats réellement mesurés, le RAG multimodal, LangGraph, MCP, Qdrant local et la validation humaine. Elle ajoute un point d'entrée cloud et une gestion mémoire limitant le cache à un encodeur. Elle n'a pas encore été déployée ni testée en conditions réelles sur le serveur Streamlit. La mémoire de l'offre gratuite est limitée ; le premier chargement et les recherches peuvent être lents et le démarrage peut échouer si les modèles dépassent le quota.

1. Créer un dépôt GitHub vide **privé**, nommé MaintiDoc-SAN, et déposer tous les fichiers du ZIP extrait (pas le ZIP lui-même). Ne pas publier le manuel de cours sans l'accord de l'enseignant. Garder les secrets hors de Git.
2. Créer une clé OpenRouter sur https://openrouter.ai/settings/keys. Vérifier que le modèle vision `qwen/qwen3.8-27b:free` est servi et à coût nul au moment du déploiement, sinon choisir un modèle Qwen vision disponible (les offres gratuites changent). Les résultats Kaggle ont été obtenus avec Qwen3-VL-2B, pas ce modèle distant.
3. Générer une clé de signature privée (`python -c "import secrets; print(secrets.token_hex(32))"` dans PowerShell) et choisir deux mots de passe distincts.
4. Ouvrir https://share.streamlit.io/ et connecter son compte GitHub. Autoriser l'accès au dépôt privé. Choisir Create app > Yup, I have an app.
5. Sélectionner le dépôt, la branche main, le chemin **cloud/app.py**. Choisir éventuellement un sous-domaine disponible. Dans Advanced settings, sélectionner Python 3.11 et déposer les secrets ci-dessous, en remplaçant les exemples. Ne pas communiquer la clé API ni la clé de signature.
```toml
MD_SIGNING_KEY = "REMPLACER_PAR_64_CARACTERES_ALEATOIRES"
MD_READER_PASSWORD = "REMPLACER_PAR_UN_MOT_DE_PASSE_LECTEUR"
MD_TECH_PASSWORD = "REMPLACER_PAR_UN_MOT_DE_PASSE_TECHNICIEN"
MD_LLM_BACKEND = "api"
MD_API_BASE = "https://openrouter.ai/api/v1"
MD_API_MODEL = "qwen/qwen3.8-27b:free"
MD_API_KEY = "REMPLACER_PAR_VOTRE_CLE_API"
```
6. Enregistrer puis Deploy. Attendre le démarrage. Se connecter comme reader, puis tester « Quelle est la signification de AL-02 ? ». Tester la photo d'un panneau fictif, la lecture MCP, et vérifier que le lecteur ne crée aucun ticket. Se connecter comme technician ; demander puis approuver un ticket fictif.
7. L'application privée peut être partagée avec l'adresse de l'enseignant depuis Sharing. Partager aussi le dépôt GitHub privé si autorisé. Le domaine streamlit.app sera attribué au déploiement ; il n'existe pas encore.
8. Les données envoyées à l'API comprennent la question, les preuves récupérées et les images. Utiliser uniquement des données fictives que l'enseignant autorise à transmettre au fournisseur distant. La base Qdrant et SQLite utilisent le disque temporaire de l'hébergement ; tickets et journal ne sont pas garantis persistants après réinitialisation.
9. Si un dépassement mémoire apparaît, conserver le déploiement privé et vérifier les logs. Les offres gratuites ne garantissent pas assez de RAM ou un service API disponible. Un hébergeur Docker avec plus de mémoire peut être nécessaire.

Appels vocaux et vidéo (Gemini Live, voix locales, avatar Simli) : voir [APPELS.md](APPELS.md).

## Résultats Kaggle
Voir results/retrieval_metrics.json, results/neural_reranker_metrics.json et results/answer_review.csv. Recall@5, nDCG@5 et MRR@10 = 1,0 pour le reranking sur neuf questions de test. Sur cinq réponses évaluées avant déploiement, trois sont rejetées par la validation de citations, une est répondue avec citation structurellement valide, une demande une clarification. Les champs d'évaluation humaine restent vides.
