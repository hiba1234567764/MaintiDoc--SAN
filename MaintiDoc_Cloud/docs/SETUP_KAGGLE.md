# Kaggle – étapes A à Z
1. Sur https://www.kaggle.com/code, créer un New Notebook. Dans File > Import Notebook, choisir MaintiDoc_Kaggle.ipynb (ou Import Notebook depuis l'écran de création).
2. Créer un **dataset privé** Kaggle depuis https://www.kaggle.com/datasets ; cliquer New Dataset et envoyer MaintiDoc_Kaggle.zip sans le décompresser. Si Kaggle l'extrait, le notebook sait aussi repérer le dossier extrait.
3. Dans le notebook, choisir Add Input / Add Data, chercher le dataset privé et l'ajouter.
4. Dans Settings / Session options, choisir un GPU (T4/P100 selon disponibilité) et activer Internet. Kaggle peut demander une vérification du compte; quotas et disponibilité varient. Votre PC n'exécute que le navigateur.
5. Exécuter les cellules dans l'ordre. Les téléchargements des modèles et les index CPU peuvent être assez longs. Ne relancer pas toute la session si une seule cellule échoue : lire l'erreur et reprendre. Qwen2B utilise le GPU; E5, CLIP et cross-encoder restent CPU. Pas d'Ollama.
6. Le notebook n'ouvre pas d'URL publique. La cellule de test du ticket interrompt le graphe; lire puis modifier DECISION uniquement si vous souhaitez approuver un ticket fictif.
7. Sauvegarder le notebook et ses résultats avec Save Version / Commit. Télécharger l'archive github_ready.zip produite dans /kaggle/working (Output). Les métriques n'existent que si les cellules concernées ont réussi. Les poids et journaux privés restent dans runtime.
8. Décompresser github_ready.zip, créer un dépôt GitHub (privé jusqu'à autorisation de publication du manuel et des fichiers de cours), puis Add file > Upload files; inclure fichiers cachés .github et .gitignore via git si possible. Ne jamais envoyer clés, bases de tickets, journaux privés ou caches.
9. Pour une vraie URL web, voir README : déployer le code sur une plateforme Docker et configurer une API VLM compatible. Kaggle reste l'environnement expérimental et GPU, GitHub est le dépôt, l'hébergeur web est distinct.
