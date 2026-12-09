"""
Tablero: goles en las cinco grandes ligas de Europa
Herramientas de Visualización · IDIA224 · Unidad III

API: football-data.org v4 - https://www.football-data.org
El token se lee de st.secrets["football_token"]. Nunca se escribe en el código.
"""

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Configuración general
# ---------------------------------------------------------------------------
URL_API = "https://api.football-data.org/v4/competitions/{codigo}/matches"
LIGAS = {
    "PL": "Premier League",
    "PD": "LaLiga",
    "SA": "Serie A",
    "BL1": "Bundesliga",
    "FL1": "Ligue 1",
}

# Paleta del curso
GRIS = "#B9C3D1"            # contexto
AZUL = "#1C4C9A"            # lo que se destaca
VARIOS = ["#E69F00", "#56B4E9", "#009E73", "#0072B2"]

RESULTADOS = ["Gana local", "Empate", "Gana visitante"]


def con_articulo(liga):
    """'la Premier League', pero 'LaLiga' (ya trae el artículo)."""
    return liga if liga == "LaLiga" else f"la {liga}"


def mayuscula(texto):
    return texto[0].upper() + texto[1:]


def goles(n):
    return f"{n} gol" if n == 1 else f"{n} goles"


class ErrorAPI(Exception):
    """Error con un mensaje listo para mostrarse al usuario."""


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------
def leer_token():
    """Devuelve el token o None si no está configurado."""
    try:
        token = st.secrets["football_token"]
    except Exception:  # no existe secrets.toml o falta la llave
        return None
    token = str(token).strip()
    if not token or token == "AQUI_VA_TU_TOKEN":
        return None
    return token


@st.cache_data(ttl=3 * 60 * 60, show_spinner="Consultando football-data.org…")
def descargar_partidos(token):
    """Descarga los partidos terminados de cada liga. Devuelve (partidos, ligas_con_error)."""
    partidos, fallidas = [], []
    for codigo, nombre in LIGAS.items():
        try:
            r = requests.get(URL_API.format(codigo=codigo), headers={"X-Auth-Token": token},
                             params={"status": "FINISHED"}, timeout=30)
        except requests.exceptions.RequestException:
            raise ErrorAPI("No se pudo conectar con football-data.org. Revisa tu conexión e inténtalo más tarde.")

        if r.status_code in (400, 401):
            raise ErrorAPI("La API rechazó el token. Revisa que el valor de `football_token` en Secrets sea correcto.")
        if r.status_code == 429:
            raise ErrorAPI("Se superó el límite de peticiones por minuto de la API (429). Espera un minuto y recarga.")
        if r.status_code == 403:
            fallidas.append(nombre)      # liga no incluida en el plan gratuito
            continue
        if r.status_code != 200:
            raise ErrorAPI(f"La API respondió con un error ({r.status_code}). Inténtalo más tarde.")

        try:
            lista = r.json()["matches"]
        except (ValueError, KeyError, TypeError):
            raise ErrorAPI("La API respondió algo que no es el JSON esperado.")

        for p in lista:
            p["_liga"] = nombre
            partidos.append(p)

    if not partidos and fallidas:
        raise ErrorAPI("La API rechazó el token para todas las ligas (403). Revisa `football_token` en Secrets.")
    return partidos, fallidas


def limpiar(partidos):
    """Convierte el JSON en una tabla limpia, una fila por partido."""
    filas = []
    for p in partidos:
        try:
            marcador = p["score"]["fullTime"]
            gl, gv = marcador["home"], marcador["away"]
            if gl is None or gv is None:
                continue
            filas.append({
                "id": p["id"],
                "fecha": p["utcDate"],
                "liga": p["_liga"],
                "jornada": p.get("matchday"),
                "local": p["homeTeam"].get("shortName") or p["homeTeam"]["name"],
                "visitante": p["awayTeam"].get("shortName") or p["awayTeam"]["name"],
                "goles_local": int(gl),
                "goles_visitante": int(gv),
            })
        except (KeyError, TypeError, ValueError):
            continue  # registro incompleto: se descarta

    df = pd.DataFrame(filas)
    if df.empty:
        return df
    df["fecha"] = (pd.to_datetime(df["fecha"], utc=True, errors="coerce")
                     .dt.tz_convert("America/Mexico_City").dt.tz_localize(None))
    df = df.dropna(subset=["fecha", "local", "visitante"]).drop_duplicates(subset="id")
    df["total_goles"] = df["goles_local"] + df["goles_visitante"]
    df["resultado"] = "Empate"
    df.loc[df["goles_local"] > df["goles_visitante"], "resultado"] = "Gana local"
    df.loc[df["goles_local"] < df["goles_visitante"], "resultado"] = "Gana visitante"
    return df.sort_values("fecha").reset_index(drop=True)


def tabla_equipos(df):
    """Goles a favor y en contra por partido de cada equipo."""
    casa = df[["liga", "local", "goles_local", "goles_visitante"]].set_axis(
        ["liga", "equipo", "a_favor", "en_contra"], axis=1)
    fuera = df[["liga", "visitante", "goles_visitante", "goles_local"]].set_axis(
        ["liga", "equipo", "a_favor", "en_contra"], axis=1)
    todos = pd.concat([casa, fuera])
    eq = todos.groupby(["liga", "equipo"]).agg(partidos=("a_favor", "size"),
                                               a_favor=("a_favor", "sum"),
                                               en_contra=("en_contra", "sum")).reset_index()
    eq["favor_pp"] = eq["a_favor"] / eq["partidos"]
    eq["contra_pp"] = eq["en_contra"] / eq["partidos"]
    return eq


# ---------------------------------------------------------------------------
# Títulos con hallazgo (se calculan con lo que el usuario está viendo)
# ---------------------------------------------------------------------------
def titulo_distribucion(df):
    moda = int(df["total_goles"].mode().iloc[0])
    pct_moda = (df["total_goles"] == moda).mean() * 100
    pct_5 = (df["total_goles"] >= 5).mean() * 100
    return (f"El marcador más común suma {goles(moda)} ({pct_moda:.0f}% de los partidos); "
            f"solo el {pct_5:.0f}% llega a 5 o más")


def titulo_comparacion(prom):
    if len(prom) == 1:
        return f"{mayuscula(con_articulo(prom.index[0]))} promedia {prom.iloc[0]:.2f} goles por partido"
    return (f"{mayuscula(con_articulo(prom.idxmax()))} es la más goleadora "
            f"con {prom.max():.2f} goles por partido; {con_articulo(prom.idxmin())} la que menos ({prom.min():.2f})")


def titulo_relacion(eq):
    if len(eq) < 3 or eq["favor_pp"].nunique() < 2 or eq["contra_pp"].nunique() < 2:
        return "Hay muy pocos equipos para medir si anotar y recibir goles se relacionan"
    # Spearman = Pearson sobre los rangos (así no se necesita scipy)
    rho = eq["favor_pp"].rank().corr(eq["contra_pp"].rank())
    if abs(rho) < 0.2:
        frase = "Anotar mucho no garantiza recibir poco"
    elif rho < 0:
        frase = "Los equipos que más anotan son también los que menos reciben"
    else:
        frase = "Los equipos que más anotan también reciben más goles"
    return f"{frase} (correlación de Spearman = {rho:.2f})"


def titulo_evolucion(semanal):
    pico = semanal.loc[semanal["promedio"].idxmax()]
    return (f"El promedio va de {semanal['promedio'].min():.1f} a {semanal['promedio'].max():.1f} goles por partido "
            f"según la semana; la más goleadora empezó el {pico['semana']:%d/%m}")


# ---------------------------------------------------------------------------
# Gráficas
# ---------------------------------------------------------------------------
def partir_titulo(titulo):
    """Parte el título en dos renglones para que no se corte en columnas angostas."""
    if "; " in titulo:
        return titulo.replace("; ", ";<br>", 1)
    if " (" in titulo:
        return titulo.replace(" (", "<br>(", 1)
    return titulo


def estilo(fig, titulo, eje_x, eje_y, leyenda=False):
    fig.update_layout(
        title=dict(text=partir_titulo(titulo), font=dict(size=14), x=0, xanchor="left"),
        xaxis_title=eje_x,
        yaxis_title=eje_y,
        showlegend=leyenda,
        plot_bgcolor="white",
        paper_bgcolor="white",
        height=430,
        margin=dict(t=90, l=70, r=30, b=60),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRIS, automargin=True)
    fig.update_yaxes(gridcolor="#EEF1F5", linecolor=GRIS, automargin=True)
    return fig


def grafica_distribucion(df):
    conteo = df["total_goles"].value_counts().sort_index()
    conteo = conteo.reindex(range(0, int(conteo.index.max()) + 1), fill_value=0)
    moda = conteo.idxmax()
    colores = [AZUL if g == moda else GRIS for g in conteo.index]
    fig = go.Figure(go.Bar(x=conteo.index, y=conteo.values, marker_color=colores,
                           hovertemplate="%{x} goles<br>%{y} partidos<extra></extra>"))
    fig.update_xaxes(dtick=1)
    return estilo(fig, titulo_distribucion(df), "Goles totales en el partido (goles)", "Número de partidos")


def grafica_comparacion(df):
    prom = df.groupby("liga")["total_goles"].mean().sort_values()
    colores = [AZUL if liga == prom.idxmax() else GRIS for liga in prom.index]
    fig = go.Figure(go.Bar(x=prom.values, y=prom.index, orientation="h", marker_color=colores,
                           text=[f"{v:.2f}" for v in prom.values], textposition="outside",
                           hovertemplate="%{y}<br>%{x:.2f} goles por partido<extra></extra>"))
    fig.update_xaxes(range=[0, prom.max() * 1.18])
    return estilo(fig, titulo_comparacion(prom), "Promedio de goles por partido (goles)", "")


def grafica_relacion(df):
    eq = tabla_equipos(df)
    eq = eq[eq["partidos"] >= 3] if (eq["partidos"] >= 3).sum() >= 3 else eq
    mejor = eq.loc[(eq["favor_pp"] - eq["contra_pp"]).idxmax()]
    fig = go.Figure(go.Scatter(
        x=eq["favor_pp"], y=eq["contra_pp"], mode="markers",
        marker=dict(color=GRIS, size=9, line=dict(width=0.5, color="white")),
        text=eq["equipo"] + " (" + eq["liga"] + ")",
        hovertemplate="%{text}<br>%{x:.2f} a favor · %{y:.2f} en contra<extra></extra>"))
    fig.add_scatter(x=[mejor["favor_pp"]], y=[mejor["contra_pp"]], mode="markers+text",
                    marker=dict(color=AZUL, size=12), text=[mejor["equipo"]], textposition="top center",
                    textfont=dict(color=AZUL), hoverinfo="skip")
    return estilo(fig, titulo_relacion(eq), "Goles a favor por partido (goles)",
                  "Goles en contra por partido (goles)")


def grafica_evolucion(df):
    semanal = (df.set_index("fecha").resample("W-MON", label="left", closed="left")["total_goles"]
                 .agg(["mean", "size"]).reset_index())
    semanal.columns = ["semana", "promedio", "partidos"]
    semanal = semanal[semanal["partidos"] > 0]
    media = df["total_goles"].mean()
    fig = go.Figure()
    fig.add_hline(y=media, line_dash="dash", line_color=GRIS,
                  annotation_text=f"promedio general {media:.2f}", annotation_position="bottom right")
    fig.add_scatter(x=semanal["semana"], y=semanal["promedio"], mode="lines+markers",
                    line=dict(color=AZUL, width=3), marker=dict(size=6),
                    customdata=semanal["partidos"],
                    hovertemplate="Semana del %{x|%d/%m/%Y}<br>%{y:.2f} goles por partido"
                                  "<br>%{customdata} partidos<extra></extra>")
    return estilo(fig, titulo_evolucion(semanal), "Semana (fecha de inicio)", "Goles por partido (promedio)")


# ---------------------------------------------------------------------------
# Aplicación
# ---------------------------------------------------------------------------
def main():
    st.set_page_config(page_title="Goles en las ligas de Europa", page_icon="⚽", layout="wide")
    st.title("⚽ ¿Dónde se meten más goles? Las cinco grandes ligas de Europa")
    st.caption("Datos: football-data.org · partidos terminados de la temporada actual · "
               "Premier League, LaLiga, Serie A, Bundesliga y Ligue 1")

    # 1) Token
    token = leer_token()
    if token is None:
        st.error("Falta el token de la API. Agrega `football_token = \"...\"` en `.streamlit/secrets.toml` "
                 "(local) o en la sección **Secrets** de Streamlit Cloud.")
        st.stop()

    # 2) Descarga (con caché)
    try:
        crudo, fallidas = descargar_partidos(token)
    except ErrorAPI as e:
        st.error(str(e))
        st.stop()
    if fallidas:
        st.warning("No se pudieron descargar: " + ", ".join(fallidas) + ". Se muestran las demás ligas.")

    df = limpiar(crudo)
    if df.empty:
        st.warning("La API no devolvió partidos terminados.")
        st.stop()

    # 3) Controles en la barra lateral
    st.sidebar.header("Filtros")
    f_min, f_max = df["fecha"].min().date(), df["fecha"].max().date()
    rango = st.sidebar.date_input("Rango de fechas", value=(f_min, f_max), min_value=f_min, max_value=f_max,
                                  format="DD/MM/YYYY")
    if not isinstance(rango, (tuple, list)) or len(rango) != 2:
        st.info("Elige la fecha final del rango en la barra lateral.")
        st.stop()
    desde, hasta = rango

    disponibles = [l for l in LIGAS.values() if l in set(df["liga"])]
    ligas = st.sidebar.multiselect("Ligas", disponibles, default=disponibles)
    resultados = st.sidebar.multiselect("Resultado del partido", RESULTADOS, default=RESULTADOS)
    equipos = ["Todos"] + sorted(set(df["local"]) | set(df["visitante"]))
    equipo = st.sidebar.selectbox("Equipo (opcional)", equipos)

    filtro = (
        (df["fecha"].dt.date >= desde) & (df["fecha"].dt.date <= hasta)
        & df["liga"].isin(ligas) & df["resultado"].isin(resultados)
    )
    if equipo != "Todos":
        filtro &= (df["local"] == equipo) | (df["visitante"] == equipo)
    vista = df[filtro]

    if vista.empty:
        st.warning("No hay partidos con esos filtros. Amplía el rango de fechas o cambia la selección.")
        st.stop()

    st.sidebar.markdown(f"**{len(vista):,}** de {len(df):,} partidos descargados")

    # 4) Indicadores
    goleada = vista.loc[vista["total_goles"].idxmax()]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Partidos en la vista", f"{len(vista):,}")
    c2.metric("Goles por partido", f"{vista['total_goles'].mean():.2f}")
    c3.metric("Gana el local", f"{(vista['resultado'] == 'Gana local').mean() * 100:.0f} %",
              help="Porcentaje de partidos que ganó el equipo de casa")
    c4.metric("Partido con más goles", f"{goleada['goles_local']}–{goleada['goles_visitante']}",
              help=f"{goleada['local']} vs {goleada['visitante']} · {goleada['fecha']:%d/%m/%Y}")

    # 5) Gráficas
    g1, g2 = st.columns(2)
    g1.plotly_chart(grafica_distribucion(vista), use_container_width=True, theme=None)
    g2.plotly_chart(grafica_comparacion(vista), use_container_width=True, theme=None)
    g3, g4 = st.columns(2)
    g3.plotly_chart(grafica_relacion(vista), use_container_width=True, theme=None)
    g4.plotly_chart(grafica_evolucion(vista), use_container_width=True, theme=None)

    with st.expander("Ver los partidos con más goles"):
        top = vista.nlargest(10, "total_goles")[["fecha", "liga", "local", "goles_local",
                                                  "goles_visitante", "visitante"]]
        top = top.assign(fecha=top["fecha"].dt.strftime("%d/%m/%Y"))
        top.columns = ["Fecha", "Liga", "Local", "Goles local", "Goles visitante", "Visitante"]
        st.dataframe(top, hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
