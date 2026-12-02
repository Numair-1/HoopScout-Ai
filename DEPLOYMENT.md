# Launch and deployment

## Local

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The existing `.env` supplies the private Groq key. Do not paste keys into the UI. Open the local URL printed by Streamlit (normally http://localhost:8501).

Choose natural language or manual filters, select **Review request**, read the prepared request, check approval, then select **Run recruitment**. Changing comparisons does not repeat API calls. Every new execution requires a new review and approval. Agent execution can stop for clarification, empty results, verification errors or free-tier limits; there is no automatic rate-limit retry.

## Streamlit Community Cloud

1. Push the project to a GitHub repository. Include `app.py`, `hoopscout/`, `requirements.txt`, `.streamlit/config.toml`, and **`data/processed/players.csv`**. Do not commit `.env`, `.venv`, or `.streamlit/secrets.toml`. No data-preparation step is needed on Cloud.
2. Create an app at [Streamlit Community Cloud](https://share.streamlit.io/), select the repository/branch, and set the entrypoint to **`app.py`**.
3. In Advanced settings, select **Python 3.14** to match the locally checked environment. Paste these settings into the private Secrets editor, replacing only the placeholder privately:

```toml
GROQ_API_KEY = "your_private_key_here"
GROQ_MODEL = "openai/gpt-oss-20b"
```

4. Deploy. Keep the Groq account on the Free Plan. Restrict app sharing for the university demo: visitors execute against the app owner's quota. Human approval controls execution, not access to the app.

The app reads owner-managed Streamlit secrets or environment variables, with local `.env` fallback. Keys are not rendered, stored in widget state or accepted from visitors. Raw exceptions are not shown. Keep the existing `.gitignore` rules.

Cloud installs `requirements.txt`; all paths resolve relative to the repository. No database, OS packages, external dataset or paid service is required. Deployment itself has not been performed.

Official instructions: [Deploy an app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [private secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Essential frontend checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_app.py -v
```

These use Streamlit AppTest and mocked recruitment responses. They do not call Groq or repeat live backend tests. All displayed data is historical 2022–23 NBA data; salaries are not current salary-cap or trade eligibility assessments.
