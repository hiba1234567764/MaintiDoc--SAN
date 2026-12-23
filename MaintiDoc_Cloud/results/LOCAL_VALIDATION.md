# Validation effectuée pendant la création du projet
- Code Python et cellules Python du notebook compilés (syntaxe validée).
- Extraction réelle du manuel: 9 pages, 12 passages textuels, 34 lignes de tableaux, 6 images dont les 5 figures attendues. Page 8: pas de texte supplémentaire récupéré par OCR.
- Tests de sécurité, citations, métriques, vrai serveur MCP STDIO; persistance Qdrant avec encodeurs de test; graphe LangGraph avec un modèle de test.
- Test manuel HTTP Streamable: découverte des 3 outils et lecture de INC-104 via un vrai serveur MCP privé.
- Tests unitaires/intégration: 6 réussis lors de la dernière exécution complète (voir sortie de pytest lors de l'exécution sur Kaggle).

**Non exécuté ici:** téléchargement des modèles d'embeddings/VLM, génération Qwen avec un vrai GPU, mesures retrieval réelles, adaptation neuronale, jugement humain de l'exactitude, Docker Compose, déploiement public, Telegram. Aucun score de modèle n'est annoncé. La validation de ces parties se fait sur Kaggle puis sur l'hébergeur choisi.
