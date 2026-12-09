# ⚽ Goles en las cinco grandes ligas de Europa

Tablero en Streamlit para Herramientas de Visualización (IDIA224, Unidad III).
Consume la API **football-data.org v4**, que requiere un token gratuito.

## Correr en local

```bash
python -m venv venv
venv\Scripts\activate          # Windows  (en Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
# crea .streamlit/secrets.toml a partir de secrets.toml.ejemplo, con tu token real
streamlit run app.py
```

## Configuración

El token **no** está en el repositorio. Se lee con `st.secrets["football_token"]`:

- En local: `.streamlit/secrets.toml` (ignorado por git).
- En Streamlit Cloud: Settings → Secrets → `football_token = "tu-token"`.
