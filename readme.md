## Quick Start (Database)

1. Make sure Docker & Docker Compose are installed.
2. Clone the repository.
3. From the project root run:

```bash
docker compose up -d

docker exec -it retail_postgres psql -U retail_user -d retail_chatbot -c "\dt"
docker exec -it retail_postgres psql -U retail_user -d retail_chatbot -c "SELECT name, price, stock_quantity FROM products;"

# 1. Start database
docker compose up -d

# 2. Backend setup
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate (.\venv\Scripts\Activate.ps1)
# if there is any error while the activation policy use: (Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser) 
pip install -r requirements.txt
cp .env.example .env
# → Edit .env and add your LLM_API_KEY

# 3. Run backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000


pip install sqlglot # sql parser 