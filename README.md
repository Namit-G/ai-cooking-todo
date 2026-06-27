# AI Cooking To-Do List

AI-powered cooking planner PWA with voice input, structured meal planning, and budget-aware ingredient substitution.

## Architecture

- **Frontend:** Next.js 15 PWA (TypeScript, Vanilla CSS)
- **Backend:** Python FastAPI
- **Auth & DB:** Supabase (PostgreSQL + Auth)
- **AI:** Google Gemini Multimodal Live API (voice + text)

## Quick Start

### Prerequisites
- Node.js 18+
- Python 3.11+
- Supabase project (with `init.sql` applied)
- Gemini API key

### Backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
cp .env.example .env   # Fill in your credentials
uvicorn main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local  # Fill in your credentials
npm run dev
```

### Database
Run `init.sql` in your Supabase SQL Editor.

## License
MIT
