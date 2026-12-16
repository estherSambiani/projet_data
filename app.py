import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Services numériques", layout="wide")

DOSSIER = Path(__file__).parent / "data"
ORANGE, FONCE, NOIR = "#E86F0C", "#B8520A", "#201B18"

TABLES = {
    "transactions": "transactions_analytiques.csv",
    "tickets": "tickets_assistance_analytiques.csv",
    "satisfaction": "satisfaction_usagers_analytiques.csv",
    "structures": "structures_publiques_analytiques.csv",
    "campagnes": "campagnes_sensibilisation_analytiques.csv",
}


# ================= Données =================

@st.cache_data
def charger():
    d = {nom: pd.read_csv(DOSSIER / f) for nom, f in TABLES.items()}
    d["transactions"] = d["transactions"].drop_duplicates("transaction_id")
    t = d["transactions"]
    t["canal"] = t["canal"].replace({"web": "Web"})
    t["statut_transaction"] = t["statut_transaction"].replace({"Terminee": "Terminée"})
    return d


@st.cache_resource
def base():
    con = sqlite3.connect(":memory:", check_same_thread=False)
    for nom, df in charger().items():
        df.to_sql(nom, con, index=False)
    con.execute("PRAGMA query_only = ON")   # lecture seule
    return con


# ================= Style =================

st.markdown(f"""<style>
.bandeau {{background:linear-gradient(#3d2010,#5c3317 55%,#24110a 55%);color:white;
          border-radius:28px;padding:40px 48px;margin:8px 0 20px}}
.bandeau h1 {{color:white;margin:0}}
.kpis {{background:{FONCE};color:white;border-radius:24px;padding:24px 32px;margin:12px 0;
       display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:16px}}
.kpis b {{font-size:2.3rem;display:block}}
</style>""", unsafe_allow_html=True)


# ================= Outils =================

def bandeau(titre, texte):
    st.markdown(f"<div class='bandeau'><h1>{titre}</h1>{texte}</div>", unsafe_allow_html=True)


def kpis(valeurs):
    blocs = "".join(f"<div><b>{v}</b>{nom}</div>" for nom, v in valeurs)
    st.markdown(f"<div class='kpis'>{blocs}</div>", unsafe_allow_html=True)


def pct(masque):
    return 100 * masque.mean() if len(masque) else 0


def carte(colonne, titre, serie, unite="", lecture=True):
    with colonne.container(border=True):
        st.subheader(titre)
        serie = serie.dropna()
        if serie.empty:
            st.info("Aucune donnée pour ces filtres.")
            return
        fig = go.Figure(go.Bar(
            x=serie.index.astype(str), y=serie.values,
            marker_color=[NOIR if i % 2 == 0 else ORANGE for i in range(len(serie))],
            text=serie.round(1), textposition="outside",
        ))
        fig.update_layout(height=340, margin=dict(t=30, b=10, l=0, r=0), yaxis_visible=False)
        st.plotly_chart(fig, width="stretch", key=titre)
        if lecture:
            st.caption(f"Maximum : {serie.idxmax()} ({serie.max():,.1f}{unite}). "
                       f"Minimum : {serie.idxmin()} ({serie.min():,.1f}{unite}).")


# ================= Navigation et filtres =================

donnees = charger()
PAGES = ["Exécutive", "Adoption", "Qualité", "Territoires", "Sensibilisation", "Base SQL"]

st.markdown(f"### :orange[●] Services numériques")
page = st.segmented_control("Page", PAGES, default=PAGES[0], label_visibility="collapsed") or PAGES[0]


# ================= Page SQL =================

if page == "Base SQL":
    bandeau("Base de données", "Interrogez vos fichiers avec SQL (SQLite, lecture seule).")

    with st.expander("Tables et colonnes"):
        for nom, df in donnees.items():
            st.markdown(f"**{nom}** : {', '.join(df.columns)}")

    exemples = {
        "Transactions par région": "SELECT region, COUNT(*) AS total\nFROM transactions\nGROUP BY region\nORDER BY total DESC;",
        "Taux de rejet par service": "SELECT nom_service,\n       ROUND(100.0 * AVG(statut_transaction = 'Rejetée'), 1) AS taux_rejet\nFROM transactions\nGROUP BY nom_service\nORDER BY taux_rejet DESC;",
        "Tickets par catégorie": "SELECT categorie_ticket, COUNT(*) AS total\nFROM tickets\nGROUP BY categorie_ticket\nORDER BY total DESC;",
    }
    choix = st.selectbox("Exemple", list(exemples))
    requete = st.text_area("Votre requête", exemples[choix], height=170, key=choix)

    if st.button("Exécuter", type="primary"):
        try:
            resultat = pd.read_sql_query(requete, base())
            st.write(f"{len(resultat)} lignes")
            st.dataframe(resultat, width="stretch")
            st.download_button("Télécharger en CSV", resultat.to_csv(index=False), "resultat.csv")
        except Exception as erreur:
            st.error(f"Requête refusée : {erreur}")
    st.stop()


# ================= Filtres =================

DATES = {"transactions": "date_soumission", "tickets": "date_ouverture",
         "satisfaction": "date_reponse", "campagnes": "date_debut"}

tr = donnees["transactions"]
f1, f2, f3, f4 = st.columns(4)
canal = f1.selectbox("Canal (transactions)", ["Tous"] + sorted(tr["canal"].dropna().unique()))
service = f2.selectbox("Service", ["Tous"] + sorted(tr["nom_service"].dropna().unique()))
mois = sorted(tr["date_soumission"].dropna().str[:7].unique())
debut, fin = f3.select_slider("Mois", mois, value=(mois[0], mois[-1]))
region = f4.selectbox("Région", ["Toutes"] + sorted(tr["region"].dropna().unique()))


def filtrer(nom):
    df = donnees[nom]
    if region != "Toutes":
        df = df[df["region"] == region]
    if service != "Tous" and "nom_service" in df:
        df = df[df["nom_service"] == service]
    if canal != "Tous" and "canal" in df:
        df = df[df["canal"] == canal]
    if nom in DATES:
        df = df[df[DATES[nom]].str[:7].between(debut, fin)]
    return df


t, k, s, c = (filtrer(n) for n in ["transactions", "tickets", "satisfaction", "campagnes"])

if t.empty:
    st.warning("Aucune transaction pour ces filtres.")
    st.stop()

t = t.assign(
    mois=t["date_soumission"].str[:7],
    a_temps=(t["delai_traitement_jours"] <= t["delai_cible_jours"]).where(t["delai_traitement_jours"].notna()),
)
statut = t["statut_transaction"]


def taux(df, groupe, valeur):
    return 100 * df.assign(v=df["statut_transaction"] == valeur).groupby(groupe)["v"].mean()


# ================= Pages =================

if page == "Exécutive":
    bandeau("Vue exécutive", "Les KPI majeurs et les alertes, en un regard.")
    kpis([("transactions", len(t)), ("taux de réussite", f"{pct(statut == 'Terminée'):.0f} %"),
          ("délai cible respecté", f"{100 * t['a_temps'].mean():.0f} %"),
          ("satisfaction", f"{s['satisfaction_globale'].mean():.1f} / 5")])

elif page == "Adoption":
    bandeau("Adoption & transactions", "Qui utilise quoi, par quel canal, et comment cela évolue.")
    kpis([("transactions", len(t)), ("services actifs", t["service_id"].nunique()),
          ("part du mobile", f"{pct(t['canal'] == 'Mobile'):.0f} %"),
          ("taux de conversion (terminées)", f"{pct(statut == 'Terminée'):.0f} %")])

elif page == "Qualité":
    bandeau("Qualité de service", "Délais, rejets, abandons et assistance aux usagers.")
    kpis([("délai médian", f"{t['delai_traitement_jours'].median():.0f} j"),
          ("taux de rejet", f"{pct(statut == 'Rejetée'):.0f} %"),
          ("taux d’abandon", f"{pct(statut == 'Abandonnée'):.0f} %"),
          ("tickets résolus", f"{pct(k['statut_ticket'] == 'Résolu'):.0f} %")])

elif page == "Territoires":
    bandeau("Expérience & territoires", "Satisfaction, connectivité et écarts entre territoires.")
    communes = t.drop_duplicates("commune_id")
    kpis([("satisfaction", f"{s['satisfaction_globale'].mean():.1f} / 5"),
          ("recommandation", f"{pct(s['recommanderait_service'] == 'Oui'):.0f} %"),
          ("couverture 4G", f"{communes['couverture_4g_pct'].mean():.0f} %"),
          ("indice d’accessibilité", f"{communes['indice_accessibilite_numerique'].mean():.0f}")])

else:
    bandeau("Sensibilisation", "Portée, interactions et inscriptions des campagnes.")
    touchees = c["personnes_touchees"].sum() or float("nan")
    kpis([("personnes touchées", f"{c['personnes_touchees'].sum():,.0f}"),
          ("taux d’interaction", f"{100 * c['interactions'].sum() / touchees:.1f} %"),
          ("taux de conversion", f"{100 * c['clics_ou_inscriptions'].sum() / touchees:.1f} %"),
          ("campagnes", len(c))])

graphiques, tableau = st.tabs(["Graphiques", "Tableau"])

with graphiques:
    a, b = st.columns(2)
    d, e = st.columns(2)

    if page == "Exécutive":
        carte(a, "Transactions par mois", t.groupby("mois").size())
        rejets = taux(t, "nom_service", "Rejetée")
        retard = t.groupby("region")["delai_traitement_jours"].median()
        with b.container(border=True):
            st.subheader("Points d’attention")
            st.write(f"Rejet le plus élevé : **{rejets.idxmax()}** ({rejets.max():.1f} %)")
            if retard.notna().any():
                st.write(f"Délai médian le plus long : **{retard.idxmax()}** ({retard.max():.0f} j)")
            if not k.empty:
                parts = k["categorie_ticket"].value_counts(normalize=True)
                st.write(f"Catégorie de tickets dominante : **{parts.index[0]}** ({100 * parts.iloc[0]:.0f} %)")
        carte(d, "Taux de rejet par service (%)", rejets, " %")
        carte(e, "Délai cible respecté par service (%)", 100 * t.groupby("nom_service")["a_temps"].mean(), " %")

    elif page == "Adoption":
        carte(a, "Transactions par mois", t.groupby("mois").size())
        carte(b, "Transactions par canal", t["canal"].value_counts())
        carte(d, "Transactions par service", t["nom_service"].value_counts())
        carte(e, "Transactions par statut (%)", 100 * statut.value_counts(normalize=True), " %")

    elif page == "Qualité":
        carte(a, "Délai médian par service (jours)", t.groupby("nom_service")["delai_traitement_jours"].median(), " j")
        carte(b, "Taux d’abandon par canal (%)", taux(t, "canal", "Abandonnée"), " %")
        carte(d, "Tickets par catégorie", k["categorie_ticket"].value_counts())
        carte(e, "Résolution par catégorie (jours, médiane)",
              k.groupby("categorie_ticket")["delai_resolution_heures"].median() / 24, " j")

    elif page == "Territoires":
        carte(a, "Satisfaction par service (/5)", s.groupby("nom_service")["satisfaction_globale"].mean(), "/5")
        carte(b, "Satisfaction par région (/5)", s.groupby("region")["satisfaction_globale"].mean(), "/5")
        carte(d, "Couverture 4G par région (%)",
              t.drop_duplicates("commune_id").groupby("region")["couverture_4g_pct"].mean(), " %")
        carte(e, "Transactions par région", t.groupby("region").size())
        st.caption("4G et transactions se lisent côte à côte, sans conclure à une causalité.")

    else:
        g = c.groupby("canal_diffusion")[["personnes_touchees", "interactions",
                                           "clics_ou_inscriptions", "budget_fcfa"]].sum()
        carte(a, "Personnes touchées par canal", g["personnes_touchees"])
        carte(b, "Taux d’interaction par canal (%)", 100 * g["interactions"] / g["personnes_touchees"], " %")
        carte(d, "Inscriptions par canal", g["clics_ou_inscriptions"])
        carte(e, "Coût par inscription (FCFA)", g["budget_fcfa"] / g["clics_ou_inscriptions"], " FCFA")

with tableau:
    detail = {"Qualité": k, "Territoires": s, "Sensibilisation": c}.get(page, t)
    st.dataframe(detail, width="stretch")
    st.download_button("Télécharger en CSV", detail.to_csv(index=False), "donnees.csv")

st.caption("Togo AI Lab, test pratique Data Analyst, décembre 2026. Données synthétiques, non officielles.")
