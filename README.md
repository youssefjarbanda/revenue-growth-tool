# Monthly Revenue Tracker

A Streamlit app: enter monthly revenue and see it as a live line chart.
Each person signs in with Google and sees **only their own data**. Data is stored in a
Supabase (Postgres) database, so it survives app restarts and redeploys.

## Using the app
- **◀ / ▶** step to the previous or next month (the year rolls over automatically).
- Type the revenue and click **Save**. The form then moves on to the next month.
- The revenue field accepts numbers only; anything else is removed automatically.
- Edit any past month directly in the **All months** table. The chart updates instantly.

---

## One-time setup for Streamlit Cloud

### 1. Database (Supabase, free)
1. Go to https://supabase.com, create an account, then **New project**. Choose a database password and save it.
2. When the project is ready, click **Connect** (top of the dashboard).
3. Under **Session pooler**, copy the connection string (`postgresql://postgres.xxxx:[YOUR-PASSWORD]@aws-0-....pooler.supabase.com:5432/postgres`)
   and replace `[YOUR-PASSWORD]` with your database password.
   Use the *Session pooler* one: Streamlit Cloud can't reach the "Direct connection".

The app creates its table automatically on first run.

### 2. Google sign-in (Google Cloud, free)
1. Go to https://console.cloud.google.com and create a project.
2. **APIs & Services → OAuth consent screen**: choose *External*, fill in the app name and your email, and save.
   Under *Audience*, click **Publish app** so anyone with a Google account can sign in.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Web application**
   - Authorized redirect URIs: add both
     - `https://YOUR-APP.streamlit.app/oauth2callback`
     - `http://localhost:8501/oauth2callback`
4. Copy the **Client ID** and **Client secret**.

### 3. Streamlit secrets
1. In Streamlit Cloud, open your app → **⋮ → Settings → Secrets**.
2. Paste the contents of `.streamlit/secrets.toml.example` and fill in:
   - `redirect_uri`: your app URL + `/oauth2callback`
   - `cookie_secret`: any long random string (e.g. run `python -c "import secrets; print(secrets.token_hex(32))"`)
   - `client_id`, `client_secret` from step 2
   - `url` from step 1
3. Save.

### 4. Deploy
Push these files to your GitHub repo (`app.py`, `requirements.txt`, `.gitignore`, `README.md`,
`.streamlit/secrets.toml.example`) and reboot the app from Streamlit Cloud.

---

## Running on your own PC
```
pip install -r requirements.txt
```
- **With Google login:** copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`, fill it in
  (`redirect_uri = "http://localhost:8501/oauth2callback"`), then double-click `run.bat`.
  If you leave out `[connections.revenue_db]`, data is stored in a local `revenue.db` file instead.
- **Quick test without login:** run the app with a fake user (local only, never on Streamlit Cloud):
  ```
  $env:REVENUE_DEV_USER = "test@example.com"; python -m streamlit run app.py
  ```

Change the currency with `CURRENCY = "$"` at the top of `app.py`.
