---
title: ShelfVision AI
emoji: 🏪
colorFrom: red
colorTo: yellow
sdk: docker
pinned: false
---

# 🏪 ShelfVision AI

### Planogram-Grounded Retail Shelf Compliance & Merchandising Agent

[![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61dafb?style=flat&logo=react)](https://react.dev)
[![LangGraph](https://img.shields.io/badge/LangGraph-1.1-blue?style=flat)](https://langchain.com)
[![Gemini](https://img.shields.io/badge/Gemini-3.5_Flash_Lite-orange?style=flat&logo=google)](https://ai.google.dev)
[![HuggingFace](https://img.shields.io/badge/🤗-Live_Demo-yellow?style=flat)](https://ahsantahir1-shelfvision-ai.hf.space)

## 🔗 Live Demo

**[https://ahsantahir1-shelfvision-ai.hf.space](https://ahsantahir1-shelfvision-ai.hf.space)**

> Upload or 1-click sample a shelf photo → Audit against planogram rules → Inspect visual bounding box overlays → Chat with a stateful RAG agent → Export Markdown/JSON reports

---

## 📌 Key Capabilities

- **Planogram-Grounded Deterministic Scoring (0–100):** Select industry presets (`General Retail`, `Cereal & Dry Goods`, `Packaged Juices`, `Spreads, Jams & Honey`) or write custom rules; scores are computed deterministically in Python from rule verdicts (`PASS / WARNING / FAIL`) and verified issues.
- **2-Pass Visual Verification & Click-to-Zoom Overlays:** Pass 1 inspects every shelf tier row-by-row; Pass 2 verifies candidate gaps/violations to filter false positives. Click any shelf photo to open the full-screen zoom modal.
- **Saved Sample Results + Live Run + Rate Limiting:** Demo Store A/B/C load saved sample results instantly (0 quota) with an optional **Run live** button, protected by per-IP (`X-Forwarded-For`) rate limits and a global daily cap.
- **Expandable Zone Breakdown:** Inspect `Top Shelf`, `Eye Level`, `Golden Zone`, and `Bottom Shelf` with detected products and detailed findings.
- **Stateful LangGraph ReAct Agent + Semantic RAG:** Multi-turn chat memory, automatic session recovery from ChromaDB, visible tool-call badges, and Markdown-formatted responses.
- **Audit History & Report Export:** Click any historical audit to inspect past images/results, and export full audit reports in `.md` or `.json`.

---

## 🧠 LLM & Agent Concepts Covered

| Concept                   | Implementation                                                      |
| ------------------------- | ------------------------------------------------------------------- |
| **Multimodal Grounding**  | Gemini Vision audits shelves against planogram rules + `box_2d`     |
| **Structured Output**     | Native Gemini `response_schema` + Pydantic v2 validation            |
| **Semantic RAG**          | ChromaDB + `gemini-embedding-001` retrieves relevant past audits    |
| **Conversation Memory**   | Full multi-turn history + DB-backed session recovery                |
| **LLM Agents & Tool Use** | LangGraph ReAct agent with 5 analytical & semantic search tools     |
| **Production Packaging**  | FastAPI + React 19 + Tailwind + Docker + Hugging Face Spaces        |

---

## 🤖 AI Agent Tools

The LangGraph ReAct agent autonomously selects and surfaces tool calls in the UI:

- `calculate_compliance_trend` — computes score trends over time for a store
- `get_worst_performing_zones` — identifies zones failing most frequently
- `generate_audit_summary` — builds comprehensive multi-audit reports
- `get_all_stores_stats` — returns cross-store database statistics
- `search_past_audits` — performs semantic RAG search across past audits in ChromaDB

---

## 🚀 Run Locally

```bash
# Clone repo
git clone https://github.com/Ahsan-Tahir-Programming/shelf_vision_ai
cd shelf_vision_ai

# Backend setup
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
copy .env.example .env  # Add GEMINI_API_KEY

# Run tests
pytest -v

# Start backend
uvicorn server:app --reload --port 8000

# Frontend setup (new terminal)
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173`

### Run With Docker

```bash
docker build -t shelfvision-ai .
docker run -p 7860:7860 -e GEMINI_API_KEY=your_key shelfvision-ai
```

---

## 📂 Project Structure

```text
shelf_vision_ai/
├── app/
│   ├── api/routes.py          # FastAPI endpoints, samples, audits & stateful chat
│   ├── core/
│   │   ├── analyzer.py        # Gemini Vision + planogram + bounding box grounding
│   │   ├── planogram.py       # Built-in B2B planogram presets & sample definitions
│   │   ├── demo_seed.py       # Initial demo store history seeding
│   │   ├── rag.py             # ChromaDB RAG pipeline
│   │   └── config.py          # Central configuration
│   ├── agents/
│   │   ├── agent.py           # LangGraph ReAct agent + tool-call extraction
│   │   └── tools.py           # 5 analytical & RAG tools
│   ├── demo_assets/           # Optimized sample retail shelf images
│   └── models/schemas.py      # Pydantic data models
├── frontend/                  # React 19 + Vite 8 + Tailwind CSS
├── tests/                     # Pytest unit & API integration tests
├── server.py                  # FastAPI entry point + startup seeding
├── Dockerfile                 # Multi-stage Node + Python HF Spaces container
└── requirements.txt
```

---

## 👨‍💻 Author

**Ahsan Tahir** — Python / AI Engineer  
Lahore, Pakistan

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-blue?style=flat&logo=linkedin)](https://www.linkedin.com/in/ahsan-tahir-880b5324a)
[![GitHub](https://img.shields.io/badge/GitHub-Follow-black?style=flat&logo=github)](https://github.com/Ahsan-Tahir-Programming)
[![HuggingFace](https://img.shields.io/badge/🤗-HuggingFace-yellow?style=flat)](https://huggingface.co/AhsanTahir1)

---

> **Disclaimer:** Sample images from Unsplash. Not affiliated with any brand. Free-tier AI demo — don't upload private or client photos.
