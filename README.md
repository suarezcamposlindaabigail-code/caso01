# CrossDock Optimizer — LogiFast CR

**Universidad de Costa Rica · Ingeniería Industrial · PLM I Sem 2026**

Modelo de Programación Entera Mixta (MIP) para minimizar el makespan en un centro de distribución *cross-docking*.

---

## Estructura del proyecto

```
crossdock/
├── app.py                  # Interfaz Streamlit
├── crossdock_solver.py     # Modelo MIP (PuLP/HiGHS) + parser TS5
├── requirements.txt
├── data/
│   └── TS5.txt             # Datos de ejemplo
└── ampl/
    ├── crossdock.mod       # Modelo AMPL formal
    ├── TS5.dat             # Datos en formato AMPL
    └── crossdock.run       # Script de ejecución AMPL
```

---

## Formulación MIP

### Conjuntos
| Símbolo | Descripción |
|---------|-------------|
| I | Camiones de entrada (inbound) |
| J | Camiones de salida (outbound) |
| K | Tipos de producto |

### Parámetros
| Símbolo | Valor | Descripción |
|---------|-------|-------------|
| r[i,k] | — | Unidades del producto k en camión i |
| s[j,k] | — | Unidades del producto k requeridas por camión j |
| t_unit | 1 min | Tiempo por unidad cargada/descargada |
| t_trans | 5 min | Tiempo de traslado interno por lote |
| t_change | 10 min | Tiempo de cambio entre camiones en el muelle |

### Variables de decisión

**Continuas:**
- `x[i,j,k]` ≥ 0 — Unidades del producto k transferidas del camión i al j
- `A[i]` ≥ 0 — Tiempo de llegada del camión de entrada i al muelle
- `D[j]` ≥ 0 — Tiempo de salida del camión de salida j del muelle
- `C` ≥ 0 — Makespan (tiempo total de operación)

**Binarias:**
- `u[i,i']` ∈ {0,1} — 1 si el camión de entrada i se atiende antes que i'
- `v[j,j']` ∈ {0,1} — 1 si el camión de salida j se atiende antes que j'
- `w[i,j]` ∈ {0,1} — 1 si hay algún producto transferido del camión i al j

### Función objetivo
```
Minimizar C   (makespan)
```

### Restricciones (13)

1. **Makespan** ≥ D[j] ∀j ∈ J
2. **Conservación de flujo salida**: Σⱼ x[i,j,k] = r[i,k] ∀i,k
3. **Conservación de flujo entrada**: Σᵢ x[i,j,k] = s[j,k] ∀j,k
4. **Vínculo x→w**: x[i,j,k] ≤ M·w[i,j] ∀i,j,k
5. **Antisimetría entrada**: u[i,i'] + u[i',i] = 1 ∀i≠i'
6. **Orden de llegadas**: A[i'] ≥ A[i] + t_unit·Σk r[i,k] + t_change − M·(1−u[i,i'])
7. **Antisimetría salida**: v[j,j'] + v[j',j] = 1 ∀j≠j'
8. **Orden de salidas**: D[j'] ≥ D[j] + t_unit·Σk s[j,k] + t_change − M·(1−v[j,j'])
9–12: Sin auto-precedencia (implícitas en antisimetría)
13. **Vínculo llegada–salida**: D[j] ≥ A[i] + unload[i] + t_trans + load[j] − M·(1−w[i,j])

---

## Ejecución local

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Despliegue en Streamlit Cloud

1. Fork/push este repositorio a GitHub
2. En [share.streamlit.io](https://share.streamlit.io) → "New app"
3. Selecciona el repo, rama `main`, archivo `app.py`
4. ✅ Deploy

---

## Formato de archivo TS

```
i <n_entrada>  o <n_salida>  n <n_productos>
r <camión> <producto> <cantidad>
...
s <camión> <producto> <cantidad>
...
```

La app acepta cualquier instancia en este formato, independientemente del número de camiones o productos.
