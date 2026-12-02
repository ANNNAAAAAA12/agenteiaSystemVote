# SystemVote WhatsApp AI Agent

FastAPI webhook for WhatsApp Cloud API with Gemini-powered replies.

## Setup

1. Create and activate a virtual environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies and create your local environment file:

   ```powershell
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Add your Meta and Gemini credentials to `.env`. Never commit this file.

4. Start the server:

   ```powershell
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

Configure the Meta webhook URL as `https://<your-public-host>/webhook` and use the
same `VERIFY_TOKEN` value in Meta and `.env`. Subscribe the app to the `messages`
webhook field.

The root endpoint (`/`) reports server health. The `/docs` endpoint provides the
interactive API documentation.
