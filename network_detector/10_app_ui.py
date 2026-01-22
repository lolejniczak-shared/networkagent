import mesop as me
import json
import datetime
from dataclasses import field
from typing import List, Dict
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# Import logic from the other file
import uiservices as backend

# --- STATE MODELS (Mesop Specific) ---

@me.stateclass
class AnomalyState:
    id: str = ""
    slice_id: str = ""
    type: str = ""          
    severity: str = ""      
    status: str = ""
    start_time: str = ""
    description: str = ""
    recommended_config: str = ""
    metrics_snapshot: str = "{}"
    agent_root_cause: str = ""
    last_agent_session_id: str = ""

@me.stateclass
class MetricPointState:
    time: str = ""
    value: float = 0.0

@me.stateclass
class LogEntryState:
    timestamp: str = ""
    event_type: str = ""
    agent: str = ""
    summary: str = ""
    raw_content: str = ""
    status: str = ""
    latency_ms: str = ""

@me.stateclass
class AppState:
    current_view: str = "list"
    show_only_active: bool = True
    anomalies: List[AnomalyState] = field(default_factory=list)
    selected_anomaly_id: str = ""
    selected_anomaly: AnomalyState = field(default_factory=AnomalyState)
    active_tab: str = "dashboard"
    chart_data: Dict[str, List[MetricPointState]] = field(default_factory=dict)
    agent_logs: List[LogEntryState] = field(default_factory=list)
    snackbar_message: str = ""

# --- EVENT HANDLERS ---

def refresh_anomalies(state: AppState):
    """Helper to reload list from backend."""
    raw_data = backend.fetch_anomalies_list(state.show_only_active)
    # Convert backend dataclasses to Mesop State classes
    state.anomalies = [
        AnomalyState(
            id=d.id, slice_id=d.slice_id, type=d.type, severity=d.severity,
            status=d.status, start_time=d.start_time, description=d.description,
            recommended_config=d.recommended_config, metrics_snapshot=d.metrics_snapshot,
            agent_root_cause=d.agent_root_cause, last_agent_session_id=d.last_agent_session_id
        ) for d in raw_data
    ]

def on_load(e: me.LoadEvent):
    state = me.state(AppState)
    refresh_anomalies(state)

def on_filter_toggle(e: me.ClickEvent):
    state = me.state(AppState)
    state.show_only_active = not state.show_only_active
    refresh_anomalies(state)

def on_view_detail(e: me.ClickEvent):
    state = me.state(AppState)
    anomaly_id = e.key
    state.selected_anomaly_id = anomaly_id
    
    found = [a for a in state.anomalies if a.id == anomaly_id]
    if found:
        state.selected_anomaly = found[0]
        
        # --- CHANGED HERE ---
        # Now passing slice_id instead of metrics_snapshot
        raw_metrics = backend.get_metrics_for_anomaly(
            state.selected_anomaly.slice_id, 
            state.selected_anomaly.start_time
        )
        
        state.chart_data = {
            k: [MetricPointState(time=p.time, value=p.value) for p in v] 
            for k, v in raw_metrics.items()
        }
        # --------------------

        # 2. Fetch Logs
        raw_logs = backend.get_logs_for_session(state.selected_anomaly.last_agent_session_id)
        state.agent_logs = [
            LogEntryState(
                timestamp=l.timestamp, event_type=l.event_type, 
                agent=l.agent, summary=l.summary, raw_content=l.raw_content,
                status=l.status, latency_ms=l.latency_ms
            ) for l in raw_logs
        ]
        
        state.current_view = "detail"


def on_back(e: me.ClickEvent):
    state = me.state(AppState)
    state.current_view = "list"
    state.selected_anomaly = AnomalyState()
    state.chart_data = {}
    state.agent_logs = []
    refresh_anomalies(state)

def on_tab_click(e: me.ClickEvent):
    state = me.state(AppState)
    state.active_tab = e.key

def on_action_mute(e: me.ClickEvent):
    state = me.state(AppState)
    if state.selected_anomaly.id:
        backend.set_anomaly_status(state.selected_anomaly.id, "MUTED")
        state.snackbar_message = f"Anomaly {state.selected_anomaly.id} MUTED."
        state.current_view = "list"
        refresh_anomalies(state)

def on_action_apply(e: me.ClickEvent):
    state = me.state(AppState)
    if state.selected_anomaly.id:
        success = backend.publish_configuration(state.selected_anomaly.recommended_config)
        if success:
            backend.set_anomaly_status(state.selected_anomaly.id, "SENT_FOR_EXECUTION")
            state.snackbar_message = f"✅ Config sent for execution."
        else:
            state.snackbar_message = "❌ Failed to send configuration."
        state.current_view = "list"
        refresh_anomalies(state)

# --- UI COMPONENTS ---

def render_chart(title: str, data: List[MetricPointState], anomaly_start_str: str, threshold: float, unit: str):
    if not data: 
        return me.text("No data available")
    
    fig, ax = plt.subplots(figsize=(5, 3))
    
    try:
        # --- ROBUST DATA ACCESS HELPER ---
        # Handles both Object (p.time) and Dict (p['time']) access
        def get_val(p, key):
            if isinstance(p, dict):
                return p.get(key)
            return getattr(p, key)

        # Use the helper for list comprehensions
        times = [datetime.datetime.fromisoformat(get_val(p, 'time')) for p in data]
        vals = [get_val(p, 'value') for p in data]
        
        # --- PLOTTING LOGIC ---
        start_dt = datetime.datetime.now()
        if anomaly_start_str:
            try: 
                start_dt = datetime.datetime.fromisoformat(anomaly_start_str)
            except: 
                pass
        
        ax.plot(times, vals, color="#1976d2", linewidth=2)
        ax.axhline(y=threshold, color="orange", linestyle="--", label="Threshold")
        ax.axvline(x=start_dt, color="red", linestyle="-", alpha=0.7)
        ax.set_title(title, fontsize=10)
        ax.set_ylabel(unit, fontsize=8)
        ax.grid(True, linestyle=":", alpha=0.6)
        
        # Format X-Axis
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
        plt.xticks(rotation=45, fontsize=8)
        plt.yticks(fontsize=8)
        plt.tight_layout()
        
        return me.plot(fig, style=me.Style(width="100%"))
        
    except Exception as e:
        return me.text(f"Chart Error: {e}")

def detail_view_logs(state: AppState):
    with me.box(style=me.Style(
        background="#fff", 
        border=me.Border.all(me.BorderSide(width=1, color="#e0e0e0")), 
        border_radius=8, 
        height="500px", 
        overflow_y="auto", 
        padding=me.Padding.all(20)
    )):
        if not state.agent_logs:
            me.text("-- No logs found for this session --", style=me.Style(color="#777", font_style="italic"))
            if not state.selected_anomaly.last_agent_session_id:
                 me.text(f"(Missing Session ID for Anomaly {state.selected_anomaly.id})", style=me.Style(font_size=12, color="red"))
        else:
            # --- FIX: Correct Nested Border Usage ---
            with me.box(style=me.Style(
                display="grid", 
                grid_template_columns="130px 180px 1fr 80px", 
                gap=10, 
                margin=me.Margin(bottom=10), 
                # ERROR WAS HERE: Replaced border_bottom with proper nesting
                border=me.Border(bottom=me.BorderSide(width=2, color="#eee")) 
            )):
                me.text("Time", style=me.Style(font_weight="bold"))
                me.text("Event", style=me.Style(font_weight="bold"))
                me.text("Details", style=me.Style(font_weight="bold"))
                me.text("Stat", style=me.Style(font_weight="bold"))

            for log in state.agent_logs:
                row_color = "#333"
                bg_color = "transparent"
                
                if log.status == "ERROR" or "ERROR" in log.event_type:
                    row_color = "#d32f2f"
                    bg_color = "#ffebee"
                elif "LLM_RESPONSE" in log.event_type:
                    row_color = "#1565c0"
                elif "USER" in log.event_type:
                    row_color = "#2e7d32"
                
                with me.box(style=me.Style(
                    display="grid", 
                    grid_template_columns="130px 180px 1fr 80px", 
                    gap=10, 
                    padding=me.Padding.symmetric(vertical=8), 
                    # FIX: Correct Nested Border Usage
                    border=me.Border(bottom=me.BorderSide(width=1, color="#f5f5f5")), 
                    background=bg_color, 
                    color=row_color, 
                    font_family="monospace", 
                    font_size=12
                )):
                    ts_display = log.timestamp.split("T")[1][:12] if "T" in log.timestamp else log.timestamp
                    me.text(ts_display)
                    me.text(log.event_type, style=me.Style(font_weight="500"))
                    me.text(log.summary)
                    stat_display = log.latency_ms if log.latency_ms else log.status
                    me.text(stat_display, style=me.Style(font_size=11, color="#777"))

def detail_view_actions(state: AppState):
    anom = state.selected_anomaly
    if not anom.id: return
    
    # --- LOGIC UPDATE: Check 'Handled' Statuses ---
    is_handled = anom.status in ["PROPOSED", "SENT_FOR_EXECUTION", "MUTED"]

    with me.box(style=me.Style(display="flex", flex_direction="column", gap=20, max_width="800px")):
        me.text("Recommended Action Configuration", style=me.Style(font_weight="bold", font_size=16))
        
        display_txt = anom.recommended_config
        try: display_txt = json.dumps(json.loads(anom.recommended_config), indent=2)
        except: pass
        
        with me.box(style=me.Style(background="#f5f5f5", padding=me.Padding.all(15), border=me.Border.all(me.BorderSide(width=1, color="#ccc")), border_radius=4)):
            me.text(display_txt, style=me.Style(font_family="monospace", white_space="pre-wrap"))
        
        if is_handled:
            me.text(f"🔒 Status is '{anom.status}'. Actions are locked.", style=me.Style(color="#666", font_style="italic", margin=me.Margin(bottom=5)))

        with me.box(style=me.Style(display="flex", gap=20)):
            me.button(
                "Mute (False Positive)", 
                on_click=on_action_mute, 
                color="warn", 
                type="stroked",
                disabled=is_handled # Disable if handled
            )
            me.button(
                "Apply Configuration", 
                on_click=on_action_apply, 
                color="primary", 
                type="raised",
                disabled=is_handled # Disable if handled
            )

def detail_view_dashboard(state: AppState):
    anom = state.selected_anomaly
    if not anom.id: return 
    with me.box(style=me.Style(display="grid", grid_template_columns="1fr 1fr 1fr", gap=20, margin=me.Margin(top=20))):
        with me.box(style=me.Style(border=me.Border.all(me.BorderSide(width=1, color="#e0e0e0")), padding=me.Padding.all(10), border_radius=8)):
            render_chart("Latency", state.chart_data.get("latency", []), anom.start_time, 60.0, "ms")
        with me.box(style=me.Style(border=me.Border.all(me.BorderSide(width=1, color="#e0e0e0")), padding=me.Padding.all(10), border_radius=8)):
            render_chart("Throughput", state.chart_data.get("throughput", []), anom.start_time, 50.0, "Mbps")
        with me.box(style=me.Style(border=me.Border.all(me.BorderSide(width=1, color="#e0e0e0")), padding=me.Padding.all(10), border_radius=8)):
            render_chart("Packet Loss", state.chart_data.get("packet_loss", []), anom.start_time, 0.08, "%")

# --- MAIN PAGE ---
@me.page(path="/", on_load=on_load)
def main():
    state = me.state(AppState)
    with me.box(style=me.Style(background="#f8f9fa", padding=me.Padding.all(24), border=me.Border(bottom=me.BorderSide(width=1, color="#ddd")))):
        me.text("📡 Telco Network Anomaly Manager", style=me.Style(font_size=24, font_weight="bold", color="#1565c0"))
        if state.snackbar_message:
             with me.box(style=me.Style(background="#333", color="white", padding=me.Padding.all(12), border_radius=4, margin=me.Margin(top=10))):
                me.text(state.snackbar_message)

    with me.box(style=me.Style(padding=me.Padding.all(30), max_width="1200px", margin=me.Margin.symmetric(horizontal="auto"))):
        if state.current_view == "list":
            with me.box(style=me.Style(display="flex", justify_content="space-between", align_items="center", margin=me.Margin(bottom=20))):
                me.text("Anomaly Feed", style=me.Style(font_size=20, font_weight="500"))
                label = "Showing: Active Only" if state.show_only_active else "Showing: All History"
                me.button(label, on_click=on_filter_toggle, type="stroked")
            
            if not state.anomalies: me.text("No anomalies found.", style=me.Style(color="#777"))

            for anom in state.anomalies:
                is_handled = anom.status in ["PROPOSED", "SENT_FOR_EXECUTION", "MUTED"]
                
                # Visual Styles
                bg_color = "#f5f5f5" if is_handled else "#fff"
                card_border = "#ccc" if is_handled else "#e0e0e0"

                with me.box(style=me.Style(
                    display="flex", 
                    justify_content="space-between", 
                    align_items="center", 
                    padding=me.Padding.all(20), 
                    margin=me.Margin(bottom=15), 
                    border=me.Border.all(me.BorderSide(width=1, color=card_border)), 
                    border_radius=8, 
                    box_shadow="0 2px 4px rgba(0,0,0,0.05)",
                    background=bg_color
                )):
                    with me.box(style=me.Style(display="flex", gap=15, align_items="center")):
                        # Icon logic
                        if is_handled:
                            icon_color = "#999"
                        else:
                            icon_color = "red" if "CRITICAL" in anom.severity else "#ff9800"
                            
                        me.icon("warning", style=me.Style(color=icon_color, font_size=24))
                        with me.box():
                            title_color = "#666" if is_handled else "#000"
                            me.text(f"{anom.slice_id} | {anom.type}", style=me.Style(font_weight="bold", font_size=16, color=title_color))
                            ts_display = anom.start_time.split("T")[1][:5] if "T" in anom.start_time else anom.start_time
                            me.text(f"Started: {ts_display} • Status: {anom.status}", style=me.Style(color="#666", font_size=13))
                    
                    # --- FIX: CONDITIONAL BUTTON RENDERING ---
                    if is_handled:
                        # Render simple button (defaults to grey/black text)
                        me.button("View Details", key=anom.id, on_click=on_view_detail, type="stroked")
                    else:
                        # Render active primary button
                        me.button("View Details", key=anom.id, on_click=on_view_detail, type="flat", color="primary")

        elif state.current_view == "detail" and state.selected_anomaly.id:
            with me.box(style=me.Style(margin=me.Margin(bottom=20))): me.button("← Back to List", on_click=on_back)
            with me.box(style=me.Style(margin=me.Margin(bottom=20))):
                me.text(f"Anomaly {state.selected_anomaly.id}: {state.selected_anomaly.type}", style=me.Style(font_size=22, font_weight="bold"))
                me.text(state.selected_anomaly.description, style=me.Style(color="#555", font_size=16))
            
            with me.box(style=me.Style(display="flex", gap=0, border=me.Border(bottom=me.BorderSide(width=1, color="#ddd")), margin=me.Margin(bottom=20))):
                for tab_id, label in [("dashboard", "📊 Dashboard"), ("logs", "📝 Agent Logs"), ("action", "⚡ Actions")]:
                    active = state.active_tab == tab_id
                    border_side = me.BorderSide(width=2, color="#1976d2") if active else me.BorderSide(width=2, color="transparent")
                    me.button(label, key=tab_id, on_click=on_tab_click, style=me.Style(padding=me.Padding.symmetric(vertical=10, horizontal=20), border=me.Border(bottom=border_side), color="#1976d2" if active else "#555", font_weight="bold" if active else "normal"))

            if state.active_tab == "dashboard": detail_view_dashboard(state)
            elif state.active_tab == "logs": detail_view_logs(state)
            elif state.active_tab == "action": detail_view_actions(state)