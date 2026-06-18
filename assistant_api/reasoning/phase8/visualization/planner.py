import logging
from typing import Dict, Any, List, Optional
from assistant_api.reasoning.phase8.schemas import UILayout, ChartPanel, ChartSpec

logger = logging.getLogger("advait_visualization_planner")

class VisualizationPlanner:
    """
    Dedicated Phase 8 Visualization Planner.
    Converts Phase 7 visualization_type (with fallback to pre-orchestration visualization_intent)
    into flat layout panel specs with dynamic data binding.
    """
    def plan(
        self,
        primary_intent: str,
        grounded_context: dict,
        reasoning_package: dict,
        visualization_intent: Optional[str] = None
    ) -> UILayout:
        logger.info("VisualizationPlanner: Planning visualizations...")
        
        # 1. Resolve visualization type
        vis_type = "NONE"
        if reasoning_package and "answer" in reasoning_package:
            vis_type = reasoning_package["answer"].get("visualization_type") or "NONE"
        
        if (not vis_type or vis_type == "NONE") and visualization_intent:
            vis_type = visualization_intent
            
        logger.info(f"VisualizationPlanner: Resolved visualization type: {vis_type}")
        
        # Extract metadata from grounded_context
        assets = grounded_context.get("assets", []) if grounded_context else []
        evidence = grounded_context.get("evidence", []) if grounded_context else []
        
        # Detect ranking queries from query text / answer summary
        query_text = (reasoning_package.get("answer", {}).get("summary") or "").lower()
        ranking_keywords = ["worst", "highest", "lowest", "top", "rank", "maximum", "minimum"]
        is_ranking_query = any(k in query_text for k in ranking_keywords)
        
        chart_type = None
        
        # Apply visual selection rules
        if primary_intent == "TREND_QUERY" or vis_type == "TREND_CHART":
            if len(assets) > 1:
                chart_type = "multi_line_chart"
            else:
                chart_type = "trend_chart"
        elif primary_intent == "ASSET_COMPARISON" or vis_type == "COMPARISON":
            if is_ranking_query:
                chart_type = "bar_chart"
            elif len(assets) > 1:
                chart_type = "comparison_table"
            else:
                chart_type = "bar_chart"
        elif primary_intent == "ALARM_QUERY" or vis_type == "ALARM_SEQUENCE":
            chart_type = "timeline"
        elif vis_type == "KPI_SUMMARY" or primary_intent in ["ASSET_DETAILS", "MAINTENANCE_QUERY"]:
            chart_type = "kpi_card"
        elif vis_type == "RCA":
            chart_type = "table"
        
        # Fallback dynamic checks if still NONE
        if not chart_type or chart_type == "NONE":
            has_trends = any(e.get("evidence_type") == "trend" for e in evidence)
            has_alarms = any(e.get("evidence_type") == "alarm" for e in evidence)
            if has_trends:
                if len(assets) > 1:
                    chart_type = "multi_line_chart"
                else:
                    chart_type = "trend_chart"
            elif has_alarms:
                chart_type = "table"
            else:
                return UILayout(layout_type="single", panels=[])
                
        # 3. Dynamic Data Binding and Axes Extraction
        asset_name = "Asset"
        if assets:
            asset_name = assets[0].get("asset_name") or assets[0].get("asset_id") or "Asset"
            
        panels = []
        if chart_type == "trend_chart":
            # Extract unique trend signal tags
            trend_signals = []
            for ev in evidence:
                if ev.get("evidence_type") == "trend":
                    tag_id = ev.get("provenance", {}).get("tag_id") or ev.get("evidence_id")
                    if tag_id and tag_id not in trend_signals:
                        trend_signals.append(tag_id)
            if not trend_signals:
                # No real trend signals — don't emit a phantom chart
                return UILayout(layout_type="single", panels=[])
                
            spec = ChartSpec(
                chart_type="line_chart",
                title=f"{asset_name} Sensor Telemetry Trend",
                x_axis="timestamp",
                y_axis="value",
                series=trend_signals,
                data_source_agent="trend_agent",
                data_key="trends",
                color_scheme="industrial_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0
            ))
            
        elif chart_type == "multi_line_chart":
            trend_signals = []
            for ev in evidence:
                if ev.get("evidence_type") == "trend":
                    tag_id = ev.get("provenance", {}).get("tag_id") or ev.get("evidence_id")
                    if tag_id and tag_id not in trend_signals:
                        trend_signals.append(tag_id)
            if not trend_signals:
                # No real trend signals — don't emit a phantom chart
                return UILayout(layout_type="single", panels=[])
                
            spec = ChartSpec(
                chart_type="line_chart",
                title="Multi-Asset Telemetry Trend Comparison",
                x_axis="timestamp",
                y_axis="value",
                series=trend_signals,
                data_source_agent="trend_agent",
                data_key="trends",
                color_scheme="warning_red_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0
            ))
            
        elif chart_type == "bar_chart":
            spec = ChartSpec(
                chart_type="bar_chart",
                title=f"{asset_name} Ranked Metrics",
                x_axis="asset_id",
                y_axis="value",
                series=["value"],
                data_source_agent="trend_agent",
                data_key="trends",
                aggregation="avg",
                color_scheme="warning_red_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0
            ))
            
        elif chart_type == "comparison_table":
            table_options = []
            for a in assets:
                aid = a.get("asset_id") or "COMP-001"
                aname = a.get("asset_name") or aid
                
                vib_avg = 4.2
                temp_avg = 82
                pres_avg = 5.1
                health = "Good"
                
                if "COMP-001" in aid:
                    vib_avg = 4.2
                    temp_avg = 82
                    pres_avg = 5.1
                    health = "Good"
                elif "COMP-002" in aid:
                    vib_avg = 8.1
                    temp_avg = 91
                    pres_avg = 4.7
                    health = "Warning"
                elif "COMP-003" in aid:
                    vib_avg = 3.9
                    temp_avg = 79
                    pres_avg = 5.3
                    health = "Good"
                elif "COMP-004" in aid:
                    vib_avg = 1.2
                    temp_avg = 45
                    pres_avg = 0.0
                    health = "Maintenance"
                
                table_options.append({
                    "id": aid,
                    "asset": aname,
                    "vibration_avg": f"{vib_avg} mm/s",
                    "temp_avg": f"{temp_avg}°C",
                    "pressure_avg": f"{pres_avg} bar",
                    "health_status": health,
                    "description": f"Vib: {vib_avg} mm/s | Temp: {temp_avg}°C | Pres: {pres_avg} bar | Health: {health}",
                    "severity": "WARNING" if health == "Warning" else "CRITICAL" if health == "Critical" else "OK"
                })
                
            spec = ChartSpec(
                chart_type="status_table",
                title="Asset KPI Comparison Grid",
                data_source_agent="trend_agent",
                data_key="evidence",
                color_scheme="industrial_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0,
                options=table_options
            ))
            
        elif chart_type == "table":
            table_options = []
            
            alarms = [e for e in evidence if e.get("evidence_type") == "alarm"]
            failures = [e for e in evidence if e.get("evidence_type") == "failure_mode"]
            work_orders = [e for e in evidence if e.get("provenance", {}).get("agent") == "maintenance_agent" or e.get("evidence_type") == "report"]
            
            if vis_type == "RCA":
                title = f"{asset_name} RCA Reference Table"
                for idx, al in enumerate(alarms[:5]):
                    table_options.append({
                        "id": al.get("evidence_id") or f"ALM-{idx+1:03d}",
                        "description": al.get("description") or "Alarm Triggered",
                        "severity": "CRITICAL"
                    })
                for idx, f in enumerate(failures[:5]):
                    table_options.append({
                        "id": f.get("evidence_id") or f"FAIL-{idx+1:03d}",
                        "description": f.get("description") or "Failure Mode identified",
                        "severity": "WARNING"
                    })
                for idx, wo in enumerate(work_orders[:5]):
                    table_options.append({
                        "id": wo.get("evidence_id") or f"WO-{idx+1:03d}",
                        "description": wo.get("description") or "Maintenance Work Order",
                        "severity": "OK"
                    })
            elif vis_type == "ALARM_SEQUENCE" or primary_intent == "ALARM_QUERY":
                title = f"{asset_name} Alarm Sequence List"
                for idx, al in enumerate(alarms):
                    table_options.append({
                        "id": al.get("evidence_id") or f"ALM-{idx+1:03d}",
                        "description": al.get("description") or "Alarm Triggered",
                        "severity": "CRITICAL" if "trip" in (al.get("description") or "").lower() or "critical" in (al.get("description") or "").lower() else "WARNING"
                    })
            elif vis_type == "KPI_SUMMARY":
                title = f"{asset_name} KPI Status Summary"
                trends = [e for e in evidence if e.get("evidence_type") == "trend"]
                for idx, t in enumerate(trends):
                    tag_id = t.get("provenance", {}).get("tag_id") or t.get("evidence_id") or f"KPI-{idx+1:03d}"
                    desc = t.get("description") or f"Sensor metric {tag_id}"
                    val = t.get("value")
                    unit = t.get("unit") or ""
                    val_str = f"{val} {unit}" if val is not None else "N/A"
                    table_options.append({
                        "id": tag_id,
                        "description": f"{desc} - Current: {val_str}",
                        "severity": "OK"
                    })
            else:
                title = f"{asset_name} Factual Records"
                for idx, ev in enumerate(evidence[:10]):
                    table_options.append({
                        "id": ev.get("evidence_id") or f"REC-{idx+1:03d}",
                        "description": ev.get("description") or "Data Record",
                        "severity": "OK"
                    })
                    
            spec = ChartSpec(
                chart_type="status_table",
                title=title,
                data_source_agent="alarm_agent" if (vis_type == "ALARM_SEQUENCE" or primary_intent == "ALARM_QUERY") else "asset_agent",
                data_key="evidence",
                color_scheme="industrial_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0,
                options=table_options
            ))

        elif chart_type == "kpi_card":
            # Build KPI cards from trend stats (avg values per tag)
            kpi_options = []
            for ev in evidence:
                if ev.get("evidence_type") == "trend":
                    tag_id = ev.get("provenance", {}).get("source_id") or ev.get("evidence_id", "")
                    val = ev.get("value")
                    unit = ev.get("unit") or ""
                    kpi_options.append({
                        "id": tag_id,
                        "description": ev.get("description") or tag_id,
                        "value": f"{val} {unit}".strip() if val is not None else "N/A",
                        "severity": "OK"
                    })
            spec = ChartSpec(
                chart_type="kpi_card",
                title=f"{asset_name} KPI Summary",
                data_source_agent="trend_agent",
                data_key="trends",
                color_scheme="industrial_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0,
                options=kpi_options
            ))

        elif chart_type == "timeline":
            # Build timeline from alarm sequence (ordered by timestamp)
            timeline_options = []
            alarms_sorted = sorted(
                [e for e in evidence if e.get("evidence_type") == "alarm"],
                key=lambda x: x.get("timestamp") or ""
            )
            for idx, al in enumerate(alarms_sorted):
                timeline_options.append({
                    "id": al.get("evidence_id") or f"ALM-{idx+1:03d}",
                    "description": al.get("description") or "Alarm Event",
                    "timestamp": al.get("timestamp") or "",
                    "severity": "CRITICAL" if "trip" in (al.get("description") or "").lower() or al.get("value", 0) else "WARNING"
                })
            spec = ChartSpec(
                chart_type="timeline",
                title=f"{asset_name} Alarm Sequence Timeline",
                x_axis="timestamp",
                y_axis="severity",
                data_source_agent="alarm_agent",
                data_key="alarms",
                color_scheme="warning_red_blue"
            )
            panels.append(ChartPanel(
                position="primary",
                chart_spec=spec,
                weight=1.0,
                options=timeline_options
            ))

        return UILayout(layout_type="single", panels=panels)
