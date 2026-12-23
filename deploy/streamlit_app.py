import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))
import sys
import time
from datetime import datetime
import joblib
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.append("src")
from db import connect, create_tables

st.set_page_config(page_title="AI DDoS Defense", page_icon="🛡️", layout="wide")
create_tables()

st.markdown("""<style>
.stApp {background:radial-gradient(circle at top,#112240,#050914 60%); color:#e2e8f0;}
.hero {padding:1.6rem 2rem; border-radius:20px; color:white;
 background:linear-gradient(270deg,#0b1220,#0e7490,#065f46,#0b1220);
 background-size:600% 600%; animation:flow 9s ease infinite;
 border:1px solid #22d3ee; box-shadow:0 0 35px #22d3ee55; margin-bottom:1rem;}
.hero h1 {color:white; margin:0; padding:0; font-size:2.1rem;}
@keyframes flow {0%,100%{background-position:0% 50%} 50%{background-position:100% 50%}}

div[data-testid="stMetric"], div[data-testid="stPlotlyChart"],
div[data-testid="stDataFrame"] {background:#0b1324cc; border:1px solid #22d3ee44;
 border-radius:16px; box-shadow:0 0 14px #22d3ee22;
 transition:translate .3s, box-shadow .3s; animation:rise .8s ease both;}
div[data-testid="stMetric"] {padding:14px; border-top:3px solid #34d399;}
div[data-testid="stMetric"]:hover, div[data-testid="stPlotlyChart"]:hover {
 translate:0 -5px; box-shadow:0 0 30px #22d3ee88;}
@keyframes rise {from{opacity:0; transform:translateY(25px)} to{opacity:1; transform:none}}

[role="tab"] {transition:.3s; border-radius:10px; padding:6px 14px;}
[role="tab"]:hover {background:#22d3ee22; translate:0 -3px;}
[role="tabpanel"] {animation:slide .6s ease;}
@keyframes slide {from{opacity:0; translate:40px 0} to{opacity:1; translate:0}}
.stButton button, .stDownloadButton button {border-radius:12px; transition:.25s;}
.stButton button:hover, .stDownloadButton button:hover {
 scale:1.05; box-shadow:0 0 22px #34d399aa;}
.stButton button:active {scale:.95;}

.splash {position:fixed; inset:0; z-index:999999; background:#050914;
 display:flex; flex-direction:column; align-items:center; justify-content:center;
 color:#22d3ee; font-size:1.5rem; animation:hide .6s ease 2.3s forwards;}
.splash span {font-size:5rem; animation:spin 1.2s linear infinite;}
@keyframes spin {to{transform:rotateY(360deg)}}
@keyframes hide {to{opacity:0; visibility:hidden}}
</style>
<div class="hero"><h1>🛡️ AI DDoS Defense Center</h1>
Kafka · Spark · XGBoost · near real-time detection</div>
""", unsafe_allow_html=True)

if "opened" not in st.session_state:
    st.session_state.opened = True
    st.markdown('<div class="splash"><span>🛡️</span>'
                'Starting AI Defense Center...</div>', unsafe_allow_html=True)

COLORS = {"Normal": "#22c55e", "Attack": "#ef4444"}


@st.cache_resource
def load_model():
    return joblib.load("models/best_model.joblib")


@st.cache_data
def load_samples():
    df = pd.read_csv("data/sample.csv")
    return df.groupby("target").sample(1000, random_state=7)


def query(sql, params=()):
    conn = connect()
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


auto = st.sidebar.toggle("Live refresh", value=True)
demo = st.sidebar.toggle("Run live demo", value=True)
rate = st.sidebar.slider("Refresh every (seconds)", 1, 10, 2)
window = st.sidebar.slider("Threat window (latest flows)", 100, 2000, 500, 100)


def demo_step(n=200):
    saved, data = load_model(), pd.read_csv("data/sample.csv")
    conn = connect()
    pos = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    if pos >= len(data):
        for t in ["predictions", "alerts", "blocked_ips", "metrics"]:
            conn.execute(f"DELETE FROM {t}")
        pos = 0
    batch = data.iloc[pos:pos + n]
    start = time.perf_counter()
    probs = saved["model"].predict_proba(batch[saved["features"]])[:, 1].tolist()
    now = datetime.now().strftime("%H:%M:%S")
    for ip, actual, p in zip(batch.src_ip, batch.target.tolist(), probs):
        conn.execute("INSERT INTO predictions (time, src_ip, prediction, actual,"
                     " probability) VALUES (?,?,?,?,?)",
                     (now, ip, int(p >= 0.5), actual, p))
    new = conn.execute(
        "SELECT src_ip FROM predictions WHERE prediction=1 AND src_ip NOT IN"
        " (SELECT src_ip FROM blocked_ips) GROUP BY src_ip"
        " HAVING COUNT(*)>=5").fetchall()
    for (ip,) in new:
        conn.execute("INSERT INTO blocked_ips VALUES (?,?,?)",
                     (ip, now, "5 attack flows"))
        conn.execute("INSERT INTO alerts (time, src_ip, message) VALUES (?,?,?)",
                     (now, ip, "DDoS detected, IP blocked"))
    sec = time.perf_counter() - start
    conn.execute("INSERT INTO metrics (time, latency_ms, throughput)"
                 " VALUES (?,?,?)", (now, sec * 1000, len(batch) / sec))
    conn.commit()
    conn.close()


def live_view():
    if demo:
        demo_step()
    s = query("SELECT COUNT(*) total, COALESCE(SUM(prediction),0) attacks "
              "FROM predictions")
    total, attacks = int(s.total[0]), int(s.attacks[0])
    if total == 0:
        st.info("No data yet. Start the simulation, or Spark and the producer.")
        return

    recent = query("SELECT AVG(prediction) r FROM (SELECT prediction "
                   "FROM predictions ORDER BY id DESC LIMIT ?)", (window,))
    threat = float(recent.r[0]) * 100
    metrics = query("SELECT latency_ms, throughput FROM metrics ORDER BY id")
    blocked = query("SELECT * FROM blocked_ips")

    cols = st.columns(5)
    cols[0].metric("Total flows", f"{total:,}")
    cols[1].metric("Attack flows", f"{attacks:,}")
    cols[2].metric("Blocked IPs", len(blocked))
    if not metrics.empty:
        cols[3].metric("Median latency", f"{metrics.latency_ms.median():,.0f} ms")
        cols[4].metric("Processing rate",
                       f"{metrics.throughput.median():,.0f}/s")

    if threat >= 50:
        st.error(f"HIGH THREAT: {threat:.0f}% of the latest flows are attacks")
    elif threat >= 10:
        st.warning(f"ELEVATED: {threat:.0f}% of the latest flows are attacks")
    else:
        st.success(f"NORMAL: {threat:.0f}% of the latest flows are attacks")

    left, right = st.columns([1, 2])
    gauge = go.Figure(go.Indicator(
        mode="gauge+number", value=threat, number={"suffix": "%"},
        title={"text": "Threat level"},
        gauge={"axis": {"range": [0, 100]}, "bar": {"color": "#ef4444"},
               "steps": [{"range": [0, 10], "color": "#bbf7d0"},
                         {"range": [10, 50], "color": "#fde68a"},
                         {"range": [50, 100], "color": "#fecaca"}]}))
    gauge.update_layout(height=300, margin=dict(t=60, b=10))
    left.plotly_chart(gauge, width="stretch")

    timeline = query("SELECT time, COUNT(*)-SUM(prediction) Normal, "
                     "SUM(prediction) Attack FROM predictions "
                     "GROUP BY time ORDER BY time")
    fig = px.area(timeline, x="time", y=["Normal", "Attack"],
                  color_discrete_map=COLORS, title="Live traffic")
    fig.update_layout(height=300, legend_title_text="")
    right.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    pie = px.pie(names=["Normal", "Attack"], values=[total - attacks, attacks],
                 hole=0.6, color=["Normal", "Attack"],
                 color_discrete_map=COLORS, title="Traffic split")
    a.plotly_chart(pie, width="stretch")
    top = query("SELECT src_ip, COUNT(*) flows FROM predictions "
                "WHERE prediction=1 GROUP BY src_ip "
                "ORDER BY flows DESC LIMIT 10")
    bar = px.bar(top, x="flows", y="src_ip", orientation="h",
                 title="Top attacking IPs")
    bar.update_traces(marker_color="#ef4444")
    bar.update_yaxes(autorange="reversed")
    b.plotly_chart(bar, width="stretch")

    if not metrics.empty:
        with st.expander("Latency and throughput history"):
            st.line_chart(metrics["latency_ms"])
            st.line_chart(metrics["throughput"])


tab1, tab2, tab3, tab4 = st.tabs(
    ["📡 Live monitor", "🔍 IP investigator", "🤖 Test the AI", "📊 Model"])

with tab1:
    st.fragment(run_every=rate if auto else None)(live_view)()

with tab2:
    st.button("Reload data")
    ips = query("SELECT DISTINCT src_ip FROM predictions ORDER BY src_ip")
    if ips.empty:
        st.info("No IPs yet.")
    else:
        ip = st.selectbox("Choose a source IP", ips.src_ip)
        hist = query("SELECT time, prediction, probability FROM predictions "
                     "WHERE src_ip=? ORDER BY id DESC", (ip,))
        is_blocked = not query("SELECT 1 FROM blocked_ips WHERE src_ip=?",
                               (ip,)).empty
        c1, c2, c3 = st.columns(3)
        c1.metric("Flows", len(hist))
        c2.metric("Attack flows", int(hist.prediction.sum()))
        c3.metric("Status", "Blocked" if is_blocked else "Allowed")
        st.dataframe(hist.head(200), width="stretch")
    alerts = query("SELECT time, src_ip, message FROM alerts ORDER BY id DESC")
    st.subheader("Alert log")
    st.dataframe(alerts, width="stretch")
    st.download_button("Download alerts CSV", alerts.to_csv(index=False),
                       "alerts.csv", "text/csv")

with tab3:
    st.write("Pick a real flow from the dataset and let the model judge it. "
             "Some of these flows were used in training, so this is a demo, "
             "not an accuracy test.")
    saved = load_model()
    model, features = saved["model"], saved["features"]
    kind = st.radio("Flow type", ["Normal", "Attack"], horizontal=True)
    if st.button("Analyze a random flow", type="primary"):
        samples = load_samples()
        row = samples[samples.target == int(kind == "Attack")].sample(1)
        p = float(model.predict_proba(row[features])[0, 1])
        if p >= 0.5:
            st.error(f"Model says ATTACK (attack probability {p:.1%})")
        else:
            st.success(f"Model says NORMAL (attack probability {p:.1%})")
        st.progress(p)
        if hasattr(model, "feature_importances_"):
            names = pd.Series(model.feature_importances_,
                              index=features).nlargest(8).index
            st.caption("This flow's values for the model's most used features")
            st.dataframe(row[names].T.rename(columns=lambda _: "value"),
                         width="stretch")

with tab4:
    st.subheader("Model comparison (test set)")
    st.dataframe(pd.read_csv("results/comparison.csv"), width="stretch")
    saved = load_model()
    if hasattr(saved["model"], "feature_importances_"):
        imp = pd.Series(saved["model"].feature_importances_,
                        index=saved["features"]).nlargest(10).sort_values()
        fig = px.bar(x=imp.values, y=imp.index, orientation="h",
                     title="Features the model uses most",
                     labels={"x": "importance", "y": ""})
        st.plotly_chart(fig, width="stretch")
