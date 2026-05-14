# ⚡ JEE PYQ Mastery

A production-grade Streamlit app for adaptive JEE question practice.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) add your question database
#    Place jee_pyq_db.json in the project root.
#    If absent, the app uses built-in demo questions.

# 3. (Optional) enable semantic search
pip install chromadb sentence-transformers
#    Point CHROMA_PATH in retrieval/engine.py to your ChromaDB folder.

# 4. Run
streamlit run app.py
```

## Project Structure

```
jee_pyq_app/
├── app.py                    ← Streamlit entry point (all UI lives here)
├── requirements.txt
├── jee_pyq_db.json           ← Your question database (optional)
├── user_data.db              ← Auto-created SQLite store
│
├── data/
│   └── loader.py             ← JSON loader, filter helpers, demo data
│
├── retrieval/
│   └── engine.py             ← ChromaDB + query expansion + reranking
│
├── practice/
│   ├── adaptive_engine.py    ← Spaced-repetition queue + weakness targeting
│   └── daily_generator.py   ← Balanced daily set generator
│
└── tracker/
    └── user_store.py         ← SQLite-backed performance tracker
```

## jee_pyq_db.json Format

Either a list:
```json
[
  {
    "id": "JEE_0001",
    "question": "Find $x$ if ...",
    "options": ["A", "B", "C", "D"],
    "answer": "B",
    "explanation": "Because ...",
    "metadata": {
      "subject": "Physics",
      "chapter": "Mechanics",
      "topic": "Kinematics",
      "subtopic": "Projectile Motion",
      "year": 2019,
      "difficulty": "Medium",
      "type": "MCQ"
    }
  }
]
```
Or a dict `{"questions": [...]}` or `{"id": question_dict}`.

## Features

| Mode | Description |
|---|---|
| Custom Practice | Filter by subject/chapter/topic/year/difficulty |
| Adaptive Practice | Spaced-repetition with weakness targeting |
| Daily Practice | Balanced 17-20 question sets across subjects |
| Analytics | Accuracy trends, topic heatmap, weak area detection |

## Semantic Search (Optional)

If `chromadb` and `sentence-transformers` are installed and a ChromaDB
collection exists at `chroma_db/`, the app automatically enables semantic
retrieval. Otherwise it falls back to metadata-only filtering — fully functional.
