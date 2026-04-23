---
title: Agent SQL LangGraph
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# Agent SQL LangGraph

API FastAPI conteneurisee pour interroger une base SQLite en langage naturel.

## Deploiement sur Hugging Face Spaces

Cree un Space avec le SDK `Docker`, puis ajoute les secrets suivants dans les parametres du Space :

- `ANTHROPIC_API_KEY`
- `DB_PATH` si la base est presente dans le conteneur ou dans un volume persistant
- `EXCEL_DIR` si tu veux changer le dossier d'export

Le fichier `.env` n'est pas copie dans l'image Docker grace a `.dockerignore`.
En production, privilegie toujours les `Secrets` et `Variables` Hugging Face au lieu d'un `.env` versionne.

## Lancement local

```bash
docker build -t agent-sql .
docker run --rm -p 7860:7860 --env-file .env agent-sql
```

## Endpoints

- `GET /health`
- `POST /ask`
- `POST /ask-upload`
- `GET /download?filepath=<nom_du_fichier.xlsx>`

## Utiliser une base locale qui n'est pas dans le Space

Si ta base SQLite est sur ton PC et pas dans le Space, utilise `POST /ask-upload`.
Le client envoie le fichier SQLite avec la question, puis le serveur traite la
base temporairement.

Exemple Python :

```python
import requests

base_url = "https://koulou-bddrequestor.hf.space"

with open("db.sqlite3", "rb") as db_handle:
    response = requests.post(
        f"{base_url}/ask-upload",
        data={
            "question": "/sql repartition des appels par prestataire en fichier excel",
            "verbose": "false",
        },
        files={"db_file": ("db.sqlite3", db_handle, "application/octet-stream")},
        timeout=300,
    )

print(response.status_code)
print(response.text)
```

https://huggingface.co/spaces/koulou/bddrequestor/tree/main

https://koulou-bddrequestor.hf.space/docs#/
"# bdrequestor" 
