"""
app.py — CrossDock Optimizer — Streamlit UI
Universidad de Costa Rica — IE — I Sem 2026
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import tempfile, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from crossdock_solver import parse_ts5, build_and_solve

st.set_page_config(page_title="CrossDock Optimizer — LogiFast CR", page_icon="🚛", layout="wide")
st.title("🚛 CrossDock Optimizer — LogiFast CR")
st.caption("Universidad de Costa Rica · Ingeniería Industrial · PLM I Sem 2026")

with st.sidebar:
    st.header("⚙️ Configuración")
    uploaded   = st.file_uploader("Subir archivo TS (formato TS5)", type=["txt"])
    time_limit = st.number_input("Tiempo máximo de solución (s)", 30, 600, 120, 30)
    mip_gap    = st.number_input("MIP Gap (%)", 0.1, 10.0, 1.0, 0.5) / 100
    run_btn    = st.button("▶ Resolver", type="primary", use_container_width=True)
    st.markdown("---")
    st.markdown("**Parámetros operativos**\n- 1 min / unidad\n- 5 min traslado interno\n- 10 min cambio entre camiones")

# ── LOAD DATA ────────────────────────────────────────────────────────────────
data = None
if uploaded:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        tmp.write(uploaded.read())
        tmp_path = tmp.name
    try:
        data = parse_ts5(tmp_path)
        os.unlink(tmp_path)
        st.success(f"Archivo cargado: {len(data['I'])} camiones entrada · {len(data['J'])} camiones salida · {len(data['K'])} productos")
    except Exception as e:
        st.error(f"Error al parsear el archivo: {e}")
else:
    default_path = Path(__file__).parent / "data" / "TS5.txt"
    if default_path.exists():
        data = parse_ts5(str(default_path))
        st.info("📂 Usando datos de ejemplo TS5")

# ── DATA PREVIEW ─────────────────────────────────────────────────────────────
if data:
    with st.expander("📋 Vista previa de datos", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Camiones de Entrada (R)")
            r_rows = [{"Camión": f"R{i}", "Producto": f"P{k}", "Unidades": data["r"][i][k]}
                      for i in data["I"] for k in data["K"] if data["r"][i][k] > 0]
            if r_rows:
                df_r = pd.DataFrame(r_rows).pivot(index="Camión", columns="Producto", values="Unidades").fillna(0).astype(int)
                st.dataframe(df_r, use_container_width=True)
        with col2:
            st.subheader("Camiones de Salida (S)")
            s_rows = [{"Camión": f"S{j}", "Producto": f"P{k}", "Unidades": data["s"][j][k]}
                      for j in data["J"] for k in data["K"] if data["s"][j][k] > 0]
            if s_rows:
                df_s = pd.DataFrame(s_rows).pivot(index="Camión", columns="Producto", values="Unidades").fillna(0).astype(int)
                st.dataframe(df_s, use_container_width=True)

# ── SOLVE ─────────────────────────────────────────────────────────────────────
if run_btn and data:
    with st.spinner("Resolviendo MIP..."):
        try:
            res = build_and_solve(data, time_limit=int(time_limit), mip_gap=mip_gap)
        except Exception as e:
            st.error(f"Error en el solver: {e}")
            st.stop()

    st.markdown("---")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📦 Makespan mínimo", f"{res['makespan']:.1f} min" if res['makespan'] else "N/A")
    k2.metric("🚛 Camiones entrada", len(data["I"]))
    k3.metric("🚚 Camiones salida", len(data["J"]))
    k4.metric("⏱ Tiempo de solución", f"{res['solve_time_s']} s")
    st.success(f"✅ Estado: {res['status']}")

    # ── SEQUENCES ────────────────────────────────────────────────────────────
    st.markdown("---")
    col_in, col_out = st.columns(2)
    with col_in:
        st.subheader("🟢 Secuencia Camiones de Entrada")
        rows_in = []
        for rank, i in enumerate(res["inbound_sequence"], 1):
            t = res["arrival_times"][i] or 0
            unload = sum(data["r"][i][k] for k in data["K"])
            rows_in.append({"Orden": rank, "Camión": f"R{i}", "Inicio (min)": round(t, 1), "Fin (min)": round(t + unload, 1), "Unidades": unload})
        st.dataframe(pd.DataFrame(rows_in), use_container_width=True, hide_index=True)

    with col_out:
        st.subheader("🔴 Secuencia Camiones de Salida")
        rows_out = []
        for rank, j in enumerate(res["outbound_sequence"], 1):
            t = res["departure_times"][j] or 0
            load = sum(data["s"][j][k] for k in data["K"])
            rows_out.append({"Orden": rank, "Camión": f"S{j}", "Salida (min)": round(t, 1), "Unidades": load})
        st.dataframe(pd.DataFrame(rows_out), use_container_width=True, hide_index=True)

    # ── GANTT ────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("📊 Diagrama de Gantt")
    gantt_rows = []
    for i in data["I"]:
        t0 = res["arrival_times"][i] or 0
        unload = sum(data["r"][i][k] for k in data["K"])
        gantt_rows.append({"Task": f"R{i}", "Start": t0, "Finish": t0 + unload, "Type": "Entrada"})
    for j in data["J"]:
        t0 = res["departure_times"][j] or 0
        load = sum(data["s"][j][k] for k in data["K"])
        gantt_rows.append({"Task": f"S{j}", "Start": max(0, t0 - load), "Finish": t0, "Type": "Salida"})

    df_gantt = pd.DataFrame(gantt_rows)
    df_gantt["Start_dt"]  = pd.to_datetime(df_gantt["Start"],  unit="m", origin="2000-01-01")
    df_gantt["Finish_dt"] = pd.to_datetime(df_gantt["Finish"], unit="m", origin="2000-01-01")
    fig_gantt = px.timeline(
        df_gantt, x_start="Start_dt", x_end="Finish_dt", y="Task",
        color="Type",
        color_discrete_map={"Entrada": "#2196F3", "Salida": "#F44336"},
        title="Diagrama de Gantt — Centro CrossDock",
        hover_data={"Start": True, "Finish": True, "Start_dt": False, "Finish_dt": False},
    )
    fig_gantt.update_xaxes(tickformat="%H:%M", title="Tiempo (min desde inicio)")
    st.plotly_chart(fig_gantt, use_container_width=True)

    # ── FLOWS ────────────────────────────────────────────────────────────────
    if res["flows"]:
        st.markdown("---")
        st.subheader("🔀 Flujos de Productos")
        df_flows = pd.DataFrame(res["flows"])
        df_flows["inbound"]  = df_flows["inbound"].apply(lambda x: f"R{int(x)}")
        df_flows["outbound"] = df_flows["outbound"].apply(lambda x: f"S{int(x)}")
        df_flows["product"]  = df_flows["product"].apply(lambda x: f"P{int(x)}")
        df_flows["units"]    = df_flows["units"].apply(lambda x: int(round(x)))
        df_flows.columns     = ["Entrada", "Salida", "Producto", "Unidades"]

        all_nodes = [f"R{i}" for i in data["I"]] + [f"P{k}" for k in data["K"]] + [f"S{j}" for j in data["J"]]
        node_idx  = {n: idx for idx, n in enumerate(all_nodes)}
        src, tgt, val = [], [], []
        for _, row in df_flows.iterrows():
            src.append(node_idx[row["Entrada"]]);  tgt.append(node_idx[row["Producto"]]); val.append(row["Unidades"])
            src.append(node_idx[row["Producto"]]); tgt.append(node_idx[row["Salida"]]);   val.append(row["Unidades"])

        colors = ["#2196F3"] * len(data["I"]) + ["#9C27B0"] * len(data["K"]) + ["#F44336"] * len(data["J"])
        fig_sankey = go.Figure(go.Sankey(
            node=dict(label=all_nodes, color=colors, pad=15, thickness=20),
            link=dict(source=src, target=tgt, value=val),
        ))
        fig_sankey.update_layout(title="Flujo: Entrada → Producto → Salida")
        st.plotly_chart(fig_sankey, use_container_width=True)
        st.dataframe(df_flows, use_container_width=True, hide_index=True)

elif run_btn and not data:
    st.warning("Sube un archivo TS primero.")

st.markdown("---")
st.caption("Modelo MIP · 13 restricciones · Solver HiGHS/CBC vía PuLP · UCR IE 2026")
