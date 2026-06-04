"""
app.py — CrossDock Optimizer — Streamlit UI
Universidad de Costa Rica — IE — I Sem 2026
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.figure_factory as ff
import plotly.graph_objects as go
import io, tempfile, os, sys
from pathlib import Path

# make local solver importable
sys.path.insert(0, str(Path(__file__).parent))
from crossdock_solver import parse_ts5, build_and_solve

# ─── PAGE CONFIG ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CrossDock Optimizer — LogiFast CR",
    page_icon="🚛",
    layout="wide",
)

# ─── HEADER ─────────────────────────────────────────────────────────────────
st.title("🚛 CrossDock Optimizer — LogiFast CR")
st.caption("Universidad de Costa Rica · Ingeniería Industrial · PLM I Sem 2026")

# ─── SIDEBAR ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Configuración")
    uploaded = st.file_uploader("Subir archivo TS (formato TS5)", type=["txt"])
    time_limit = st.number_input("Tiempo máximo de solución (s)", 30, 600, 120, 30)
    mip_gap    = st.number_input("MIP Gap (%)", 0.1, 10.0, 1.0, 0.5) / 100
    run_btn    = st.button("▶ Resolver", type="primary", use_container_width=True)

    st.markdown("---")
    st.markdown("**Parámetros operativos**")
    st.markdown("""
- 1 min / unidad (carga/descarga)
- 5 min traslado interno por lote
- 10 min cambio entre camiones
    """)

# ─── LOAD DATA ──────────────────────────────────────────────────────────────
data = None

if uploaded:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        tmp.write(uploaded.read())
        tmp_path = tmp.name
    try:
        data = parse_ts5(tmp_path)
        os.unlink(tmp_path)
        st.success(f"Archivo cargado: {len(data['I'])} camiones entrada · "
                   f"{len(data['J'])} camiones salida · {len(data['K'])} productos")
    except Exception as e:
        st.error(f"Error al parsear el archivo: {e}")
else:
    # Load bundled TS5
    default_path = Path(__file__).parent / "data" / "TS5.txt"
    if default_path.exists():
        data = parse_ts5(str(default_path))
        st.info("📂 Usando datos de ejemplo TS5 (sube tu propio archivo en la barra lateral)")

# ─── DATA PREVIEW ────────────────────────────────────────────────────────────
if data:
    with st.expander("📋 Vista previa de datos", expanded=False):
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Camiones de Entrada (R)")
            r_rows = []
            for i in data["I"]:
                for k in data["K"]:
                    qty = data["r"][i].get(k, 0)
                    if qty > 0:
                        r_rows.append({"Camión": f"R{i}", "Producto": f"P{k}", "Unidades": qty})
            if r_rows:
                df_r = pd.DataFrame(r_rows).pivot(index="Camión", columns="Producto", values="Unidades").fillna(0).astype(int)
                st.dataframe(df_r, use_container_width=True)

        with col2:
            st.subheader("Camiones de Salida (S)")
            s_rows = []
            for j in data["J"]:
                for k in data["K"]:
                    qty = data["s"][j].get(k, 0)
                    if qty > 0:
                        s_rows.append({"Camión": f"S{j}", "Producto": f"P{k}", "Unidades": qty})
            if s_rows:
                df_s = pd.DataFrame(s_rows).pivot(index="Camión", columns="Producto", values="Unidades").fillna(0).astype(int)
                st.dataframe(df_s, use_container_width=True)

# ─── SOLVE ───────────────────────────────────────────────────────────────────
if run_btn and data:
    with st.spinner("Resolviendo MIP... esto puede tomar varios segundos."):
        try:
            res = build_and_solve(data, time_limit=int(time_limit), mip_gap=mip_gap)
        except Exception as e:
            st.error(f"Error en el solver: {e}")
            st.stop()

    # ── KPI CARDS ──────────────────────────────────────────────────────────
    st.markdown("---")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📦 Makespan mínimo", f"{res['makespan']:.1f} min" if res['makespan'] else "N/A")
    k2.metric("🚛 Camiones entrada", len(data["I"]))
    k3.metric("🚚 Camiones salida",  len(data["J"]))
    k4.metric("⏱ Tiempo de solución", f"{res['solve_time_s']} s")

    if res["status"] not in ("Optimal", "Not Solved"):
        st.warning(f"Estado del solver: {res['status']}")
    else:
        st.success(f"✅ Solución {res['status'].lower()} encontrada")

    # ── SEQUENCES ──────────────────────────────────────────────────────────
    st.markdown("---")
    col_in, col_out = st.columns(2)

    with col_in:
        st.subheader("🟢 Secuencia Camiones de Entrada")
        rows_in = []
        for rank, i in enumerate(res["inbound_sequence"], 1):
            t = res["arrival_times"][i]
            unload = sum(data["r"][i][k] for k in data["K"])
            rows_in.append({
                "Orden": rank,
                "Camión": f"R{i}",
                "Inicio (min)": round(t, 1) if t else 0,
                "Fin (min)": round((t or 0) + unload, 1),
                "Unidades": unload,
            })
        st.dataframe(pd.DataFrame(rows_in), use_container_width=True, hide_index=True)

    with col_out:
        st.subheader("🔴 Secuencia Camiones de Salida")
        rows_out = []
        for rank, j in enumerate(res["outbound_sequence"], 1):
            t = res["departure_times"][j]
            load = sum(data["s"][j][k] for k in data["K"])
            rows_out.append({
                "Orden": rank,
                "Camión": f"S{j}",
                "Salida (min)": round(t, 1) if t else 0,
                "Unidades": load,
            })
        st.dataframe(pd.DataFrame(rows_out), use_container_width=True, hide_index=True)

    # ── GANTT ──────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("📊 Diagrama de Gantt")

    gantt_rows = []
    for i in data["I"]:
        t0 = res["arrival_times"][i] or 0
        unload = sum(data["r"][i][k] for k in data["K"])
        gantt_rows.append({
            "Task": f"R{i}",
            "Start": t0,
            "Finish": t0 + unload,
            "Type": "Entrada",
        })
    for j in data["J"]:
        t0 = res["departure_times"][j] or 0
        load = sum(data["s"][j][k] for k in data["K"])
        gantt_rows.append({
            "Task": f"S{j}",
            "Start": max(0, t0 - load),
            "Finish": t0,
            "Type": "Salida",
        })

    df_gantt = pd.DataFrame(gantt_rows)
    fig_gantt = px.bar(
        df_gantt, x="Start", y="Task",
        color="Type",
        color_discrete_map={"Entrada": "#2196F3", "Salida": "#F44336"},
        base="Start",
        orientation="h",
        labels={"Start": "Tiempo (min)", "Task": "Camión"},
        title="Operaciones en el Centro de Distribución",
    )
    # Convert to range bars
    fig_gantt2 = px.timeline(
        df_gantt.assign(
            Start=pd.to_datetime(df_gantt["Start"], unit="m", origin="2000-01-01"),
            Finish=pd.to_datetime(df_gantt["Finish"], unit="m", origin="2000-01-01"),
        ),
        x_start="Start", x_end="Finish", y="Task",
        color="Type",
        color_discrete_map={"Entrada": "#2196F3", "Salida": "#F44336"},
        title="Diagrama de Gantt — Centro CrossDock",
    )
    fig_gantt2.update_xaxes(
        tickformat="%M",
        title="Tiempo (min desde inicio)"
    )
    st.plotly_chart(fig_gantt2, use_container_width=True)

    # ── FLOW MATRIX ────────────────────────────────────────────────────────
    if res["flows"]:
        st.markdown("---")
        st.subheader("🔀 Flujos de Productos")
        df_flows = pd.DataFrame(res["flows"])
        df_flows["inbound"]  = df_flows["inbound"].apply(lambda x: f"R{int(x)}")
        df_flows["outbound"] = df_flows["outbound"].apply(lambda x: f"S{int(x)}")
        df_flows["product"]  = df_flows["product"].apply(lambda x: f"P{int(x)}")
        df_flows["units"]    = df_flows["units"].apply(lambda x: int(round(x)))
        df_flows.columns     = ["Entrada", "Salida", "Producto", "Unidades"]

        # Sankey
        all_nodes = (
            [f"R{i}" for i in data["I"]] +
            [f"P{k}" for k in data["K"]] +
            [f"S{j}" for j in data["J"]]
        )
        node_idx = {n: i for i, n in enumerate(all_nodes)}

        src, tgt, val = [], [], []
        for _, row in df_flows.iterrows():
            src.append(node_idx[row["Entrada"]])
            tgt.append(node_idx[row["Producto"]])
            val.append(row["Unidades"])
            src.append(node_idx[row["Producto"]])
            tgt.append(node_idx[row["Salida"]])
            val.append(row["Unidades"])

        colors = (
            ["#2196F3"] * len(data["I"]) +
            ["#9C27B0"] * len(data["K"]) +
            ["#F44336"] * len(data["J"])
        )

        fig_sankey = go.Figure(go.Sankey(
            node=dict(label=all_nodes, color=colors, pad=15, thickness=20),
            link=dict(source=src, target=tgt, value=val),
        ))
        fig_sankey.update_layout(title="Flujo de Productos: Entrada → Producto → Salida")
        st.plotly_chart(fig_sankey, use_container_width=True)

        st.dataframe(df_flows, use_container_width=True, hide_index=True)

elif run_btn and not data:
    st.warning("Sube un archivo TS primero.")

# ─── FOOTER ──────────────────────────────────────────────────────────────────
st.markdown("---")
st.caption("Modelo MIP con 13 restricciones · Solver: HiGHS/CBC vía PuLP · UCR IE 2026")
