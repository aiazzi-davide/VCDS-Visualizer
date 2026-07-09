import io
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


@dataclass
class Recording:
    name: str
    dataframe: pd.DataFrame
    units: Dict[str, str]


def _decode_csv(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _to_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    text = value.strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_recordings(csv_text: str) -> List[Recording]:
    rows = list(csv.reader(io.StringIO(csv_text)))
    recordings: List[Recording] = []
    i = 0
    while i < len(rows):
        if rows[i] and str(rows[i][0]).strip() == "Marcatore" and i + 2 < len(rows):
            names_row = [str(v).strip() for v in rows[i + 1]]
            units_row = [str(v).strip() for v in rows[i + 2]]
            sensors: List[str] = []
            units: Dict[str, str] = {}
            col = 2
            while col < len(names_row):
                name = names_row[col]
                if name:
                    sensors.append(name)
                    units[name] = units_row[col] if col < len(units_row) else ""
                col += 2

            data_rows: List[Dict[str, float]] = []
            j = i + 3
            while j < len(rows):
                row = rows[j]
                if row and str(row[0]).strip() == "Marcatore":
                    break
                if len(row) < 3:
                    j += 1
                    continue

                global_time = _to_float(row[1] if len(row) > 1 else None)
                if global_time is None:
                    j += 1
                    continue

                item: Dict[str, float] = {"Tempo globale (s)": global_time}
                for sensor_index, sensor in enumerate(sensors):
                    value_col = 2 + (sensor_index * 2)
                    value = _to_float(row[value_col] if value_col < len(row) else None)
                    if value is not None:
                        item[sensor] = value
                data_rows.append(item)
                j += 1

            df = pd.DataFrame(data_rows).sort_values("Tempo globale (s)")
            if not df.empty:
                rec_number = len(recordings) + 1
                t0 = df["Tempo globale (s)"].min()
                t1 = df["Tempo globale (s)"].max()
                recordings.append(
                    Recording(
                        name=f"Registrazione {rec_number} ({t0:.2f}s → {t1:.2f}s)",
                        dataframe=df.reset_index(drop=True),
                        units=units,
                    )
                )
            i = j
            continue
        i += 1
    return recordings


def _build_dynamic_axis_figure(
    df: pd.DataFrame, selected_sensors: List[str], units: Dict[str, str], x_col: str, height: int = 760
) -> go.Figure:
    fig = go.Figure()
    for idx, sensor in enumerate(selected_sensors, start=1):
        axis_name = "y" if idx == 1 else f"y{idx}"
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df[sensor],
                mode="lines",
                name=sensor,
                yaxis=axis_name,
            )
        )

    axis_layout = {}
    for idx, sensor in enumerate(selected_sensors, start=1):
        key = "yaxis" if idx == 1 else f"yaxis{idx}"
        unit = units.get(sensor, "")
        title = f"{sensor} ({unit})" if unit else sensor
        if idx == 1:
            axis_layout[key] = {"title": title}
        else:
            side = "right" if idx % 2 == 0 else "left"
            shift = ((idx - 2) // 2) * 0.06
            position = 1.0 - shift if side == "right" else 0.0 + shift
            position = min(0.98, max(0.02, position))
            axis_layout[key] = {
                "title": title,
                "overlaying": "y",
                "side": side,
                "anchor": "free",
                "position": position,
                "showgrid": False,
            }

    fig.update_layout(
        **axis_layout,
        xaxis={"title": x_col},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        margin={"l": 60, "r": 90, "t": 40, "b": 50},
        height=height,
    )
    return fig


def _find_sensor_by_keywords(columns: List[str], keywords: List[str]) -> Optional[str]:
    lower_cols = {col.lower(): col for col in columns}
    for key in keywords:
        for lower_name, original in lower_cols.items():
            if key in lower_name:
                return original
    return None


def _show_presets(df: pd.DataFrame, units: Dict[str, str], chart_height: int = 760) -> None:
    st.subheader("Preset grafici")
    presets = {}

    desired_boost = _find_sensor_by_keywords(df.columns.tolist(), ["desiderato pressione di sovralimentazione"])
    actual_boost = _find_sensor_by_keywords(df.columns.tolist(), ["pressione di sovralimentazione 1: valore attuale"])
    if desired_boost and actual_boost:
        presets["Pressione turbo: desiderata vs reale"] = [desired_boost, actual_boost]

    temp_candidates = [c for c in df.columns if c != "Tempo globale (s)" and ("temperatura" in c.lower() or "temp." in c.lower())]
    if temp_candidates:
        presets["Temperature principali"] = temp_candidates[:6]

    knock_keywords = [
        "knock",
        "battito",
        "rilevamento battito",
        "correzione anticipo cilindro",
        "ritardo accensione cilindro",
    ]
    knock_candidates = [c for c in df.columns if c != "Tempo globale (s)" and any(k in c.lower() for k in knock_keywords)]
    if knock_candidates:
        presets["Rilevamenti knock"] = knock_candidates
    else:
        presets["Rilevamenti knock"] = []

    airflow = _find_sensor_by_keywords(df.columns.tolist(), ["massa d'aria"])
    rpm = _find_sensor_by_keywords(df.columns.tolist(), ["rpm motore"])
    torque = _find_sensor_by_keywords(df.columns.tolist(), ["coppia motrice"])
    perf = [x for x in [rpm, torque, airflow] if x]
    if perf:
        presets["Prestazioni base (RPM, coppia, MAF)"] = perf

    choice = st.selectbox("Seleziona preset", list(presets.keys()))
    sensors = presets[choice]
    if not sensors:
        st.info("Nessun sensore knock trovato in questa registrazione.")
        return

    available = [s for s in sensors if s in df.columns]
    fig = _build_dynamic_axis_figure(df, available, units, "Tempo globale (s)", height=chart_height)
    st.plotly_chart(fig, use_container_width=True)


def _show_power_section(df: pd.DataFrame, chart_height: int = 760) -> None:
    st.subheader("Grafico CV / Nm da MAF")
    rpm_col = _find_sensor_by_keywords(df.columns.tolist(), ["rpm motore"])
    maf_col = _find_sensor_by_keywords(df.columns.tolist(), ["massa d'aria"])

    if not rpm_col or not maf_col:
        st.warning("Servono i sensori 'RPM Motore' e 'Massa d'aria' per calcolare CV/Nm.")
        return

    calc = df[[rpm_col, maf_col]].copy()
    calc = calc.dropna()
    calc = calc[calc[rpm_col] > 0]
    if calc.empty:
        st.warning("Dati insufficienti per il calcolo CV/Nm.")
        return

    calc["CV calcolati"] = calc[maf_col] / 0.8
    calc["Nm calcolati"] = (calc["CV calcolati"] * 7022.0) / calc[rpm_col]
    calc = calc.sort_values(rpm_col)

    cv_peak = calc.loc[calc["CV calcolati"].idxmax()]
    nm_peak = calc.loc[calc["Nm calcolati"].idxmax()]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=calc[rpm_col], y=calc["CV calcolati"], mode="lines", name="CV calcolati", yaxis="y"))
    fig.add_trace(go.Scatter(x=calc[rpm_col], y=calc["Nm calcolati"], mode="lines", name="Nm calcolati", yaxis="y2"))
    fig.add_trace(
        go.Scatter(
            x=[cv_peak[rpm_col]],
            y=[cv_peak["CV calcolati"]],
            mode="markers+text",
            text=[f"Picco CV: {cv_peak['CV calcolati']:.1f} @ {int(cv_peak[rpm_col])} rpm"],
            textposition="top center",
            name="Picco CV",
            yaxis="y",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[nm_peak[rpm_col]],
            y=[nm_peak["Nm calcolati"]],
            mode="markers+text",
            text=[f"Picco Nm: {nm_peak['Nm calcolati']:.1f} @ {int(nm_peak[rpm_col])} rpm"],
            textposition="bottom center",
            name="Picco Nm",
            yaxis="y2",
        )
    )
    fig.update_layout(
        xaxis={"title": "RPM"},
        yaxis={"title": "CV"},
        yaxis2={"title": "Nm", "overlaying": "y", "side": "right"},
        margin={"l": 60, "r": 60, "t": 40, "b": 50},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        height=chart_height,
    )
    st.plotly_chart(fig, use_container_width=True)

    export = calc.rename(columns={rpm_col: "RPM", maf_col: "Massa d'aria (g/s)"})
    st.download_button(
        "Scarica tabella CV/Nm (CSV)",
        export.to_csv(index=False).encode("utf-8"),
        file_name="cv_nm_calcolati.csv",
        mime="text/csv",
    )
    st.download_button(
        "Scarica grafico CV/Nm (HTML)",
        fig.to_html(include_plotlyjs="cdn").encode("utf-8"),
        file_name="grafico_cv_nm.html",
        mime="text/html",
    )


def main() -> None:
    st.set_page_config(page_title="VCDS Visualizer", layout="wide")
    st.title("VCDS Visualizer")
    st.caption("Parser CSV VCDS con timestamp globale, preset e grafico CV/Nm da MAF.")

    repo_dir = Path(__file__).resolve().parent
    sample_files = sorted([p.name for p in repo_dir.glob("*.CSV")] + [p.name for p in repo_dir.glob("*.csv")])
    source = st.radio("Origine dati", ["File di esempio nel repository", "Upload CSV"], horizontal=True)

    raw: Optional[bytes] = None
    if source == "File di esempio nel repository":
        if not sample_files:
            st.warning("Nessun file CSV di esempio trovato nel repository.")
            return
        selected = st.selectbox("Scegli file", sample_files)
        raw = (repo_dir / selected).read_bytes()
    else:
        uploaded = st.file_uploader("Carica un file CSV VCDS", type=["csv", "CSV"])
        if uploaded:
            raw = uploaded.getvalue()

    if not raw:
        st.info("Carica o seleziona un CSV per iniziare.")
        return

    csv_text = _decode_csv(raw)
    recordings = _parse_recordings(csv_text)
    if not recordings:
        st.error("Nessuna registrazione VCDS valida rilevata nel file.")
        return

    st.success(f"Rilevate {len(recordings)} registrazioni nel file.")
    selected_name = st.selectbox("Seleziona la registrazione", [r.name for r in recordings])
    recording = next(r for r in recordings if r.name == selected_name)
    df = recording.dataframe
    units = recording.units

    st.subheader("Selettore pull")
    rpm_col = _find_sensor_by_keywords(df.columns.tolist(), ["rpm motore"])
    min_time = float(df["Tempo globale (s)"].min())
    max_time = float(df["Tempo globale (s)"].max())
    default_time_range = (min_time, max_time)
    step = round(max((max_time - min_time) / 1000.0, 0.01), 3)

    if rpm_col and rpm_col in df.columns:
        mini_fig = go.Figure()
        mini_fig.add_trace(go.Scatter(x=df["Tempo globale (s)"], y=df[rpm_col], mode="lines", name="RPM"))
        mini_fig.update_layout(
            height=220,
            margin={"l": 40, "r": 20, "t": 20, "b": 30},
            xaxis={"title": "Tempo globale (s)"},
            yaxis={"title": "RPM"},
            showlegend=False,
        )
        st.plotly_chart(mini_fig, use_container_width=True)

    time_range = st.slider(
        "Intervallo pull (inizio/fine)",
        min_value=min_time,
        max_value=max_time,
        value=default_time_range,
        step=step,
        format="%.2f s",
    )
    filtered_df = df[(df["Tempo globale (s)"] >= time_range[0]) & (df["Tempo globale (s)"] <= time_range[1])].copy()
    if filtered_df.empty:
        st.warning("Nessun dato nell'intervallo selezionato.")
        return
    st.caption(f"Dati nel pull selezionato: {time_range[0]:.2f}s → {time_range[1]:.2f}s ({len(filtered_df)} campioni)")

    st.subheader("Grafico generico")
    sensors = [c for c in filtered_df.columns if c != "Tempo globale (s)"]
    default = sensors[:2] if len(sensors) > 1 else sensors
    selected_sensors = st.multiselect("Seleziona sensori", sensors, default=default)
    if selected_sensors:
        fig = _build_dynamic_axis_figure(filtered_df, selected_sensors, units, "Tempo globale (s)", height=820)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Seleziona almeno un sensore.")

    _show_presets(filtered_df, units, chart_height=820)
    _show_power_section(filtered_df, chart_height=780)


if __name__ == "__main__":
    main()
