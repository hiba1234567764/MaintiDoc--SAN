# MaintiDoc SAN — architecture cible
Application académique, corpus fictif. Basée sur le manuel SAN-MAN-001 fourni par le professeur, et le Lab 3 (LangChain, LangGraph, MCP).

```mermaid
flowchart TD
  U[Utilisateur authentifié] --> P[LangGraph: planification Qwen]
  P --> T[Outils LangChain bornés]
  T --> V[Qdrant texte et images]
  T --> M[Serveur MCP: lectures]
  V --> R[RRF + reranker]
  R --> A[Qwen vision + preuves]
  M --> A
  A --> C[Validation JSON et citations]
  C --> U
  C -->|Ticket demandé et rôle technicien| D[Brouillon]
  D --> H[Interruption et approbation humaine]
  H -->|Oui| W[MCP création signée]
  H -->|Non| X[Annulé]
  W --> DB[(SQLite)]
  P --> J[(Audit SQLite)]
  T --> J
  C --> J
  H --> J
```

## Sept étapes
1. Qdrant local persistant sous Kaggle; deux collections et version basée sur le SHA256 du corpus. Docker Compose utilise un vrai service Qdrant. Métadonnées d'accès et provenance. Un seul manuel autorisé, pas de gestion multi-site.
2. Multilingual E5-small, CLIP image et encodeur texte CLIP multilingue, recherche lexicale, fusion RRF, cross-encoder multilingue, OCR de secours, citations exactes. Photo utilisateur explicite.
3. LangChain StructuredTool, LangGraph StateGraph, planification par Qwen, liste finie d'outils (pas de boucle libre), réponse/clarification, mémoire de conversation et interruption.
4. MCP FastMCP avec discovery, STDIO par défaut (sans réseau), HTTP streamable facultatif. Historique et tickets fictifs, autorisation HMAC, approbation du contenu exact, idempotence. Outils d'écriture inaccessibles au planificateur.
5. Authentification démonstration (deux comptes partagés), rôle lecteur/technicien, filtre Qdrant, protection structurelle contre injections, journal SQLite, secrets hors Git. Pas de garantie contre toutes les injections ni authentification entreprise.
6. Jeu de 22 questions annotées au niveau page, séparation par pages, trois variantes du retrieval, calibration supervisée et adaptation neuronale optionnelle; contrôle humain de l'exactitude. Pas de prétention à 800–1500 triplets vérifiés. MLflow en SQLite et fichiers.
7. Application Streamlit déployable (Dockerfile, Compose), journal exportable, latence, CI GitHub, client Telegram facultatif en lecture seule. Kaggle n'héberge pas un service web permanent. Le déploiement nécessite un compte et une API vision accessible ou un serveur GPU.

## Sécurité & limites
- Corpus synthétique et historique issu de la page 7. Ne pas soumettre de vraies données confidentielles, photos ou identifiants.
- Un modèle peut inventer une affirmation malgré une citation textuellement valide; contrôle sémantique humain obligatoire.
- Le serveur accepte des jetons signés courts, le code client doit être de confiance; ne jamais exposer MD_SIGNING_KEY.
- Tickets et audits locaux; en cloud le disque éphémère peut perdre l'état, prévoir volume persistant. Les comptes démonstration sont partagés, pas de véritable attribution individuelle. En production ajouter OIDC, base centralisée, révocation, chiffrement, durée de conservation, limites de débit, audit immuable.
- Modèles, corpus, jeux de questions et fichiers de métriques doivent être versionnés. Aucun résultat n'est présumé.
