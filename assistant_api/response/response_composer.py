from typing import Dict, Any, List

class ResponseComposer:
    """
    Assembles final response fields into a standardized intermediate payload structure.
    Formats interactive clarification/visual widgets under schema contracts.
    """
    def compose(self, response_package: Dict[str, Any], reasoning_summary: str) -> dict:
        answer = response_package.get("answer", "")
        citations = response_package.get("citations", [])
        confidence = response_package.get("confidence", 1.0)
        recommendations = response_package.get("recommendations", [])
        follow_ups = response_package.get("follow_up_questions", [])
        visuals = response_package.get("visualizations", {})
        
        # Ensure interactive widgets conform to a standard schema contract
        panels = visuals.get("panels", [])
        structured_panels = []
        for idx, panel in enumerate(panels):
            if "chart_spec" in panel:
                # 1. This is a visualization panel (ChartPanel structure)
                spec = panel["chart_spec"] or {}
                chart_type = spec.get("chart_type", "line_chart")
                
                # Map chart_type string to frontend permitted widget_type
                if chart_type == "bar_chart":
                    widget_type = "bar_chart"
                elif chart_type in ["line_chart", "trend_chart"]:
                    widget_type = "trend_chart"
                elif chart_type in ["table", "status_table", "alarm_table"]:
                    widget_type = "alarm_table"
                elif chart_type == "compliance_table":
                    widget_type = "compliance_table"
                elif chart_type == "kpi_card":
                    widget_type = "kpi_card"
                elif chart_type == "timeline":
                    widget_type = "timeline"
                elif chart_type == "setpoint_slider":
                    widget_type = "setpoint_slider"
                elif chart_type == "control_switch":
                    widget_type = "control_switch"
                elif chart_type == "command_button":
                    widget_type = "command_button"
                else:
                    widget_type = "trend_chart"
                
                structured_panel = {
                    "id": panel.get("id") or spec.get("id") or f"panel_{idx + 1}",
                    "title": spec.get("title") or "Visualization Spec",
                    "widget_type": widget_type,
                    "required": False,
                    "options": panel.get("options") or spec.get("options") or [],
                    "default_value": panel.get("default_value") or spec.get("default_value"),
                    "config": {
                        "data_source_agent": spec.get("data_source_agent"),
                        "data_key": spec.get("data_key"),
                        "color_scheme": spec.get("color_scheme") or "emerald",
                        "x_axis": spec.get("x_axis"),
                        "y_axis": spec.get("y_axis"),
                        "aggregation": spec.get("aggregation"),
                        "position": panel.get("position"),
                        "weight": panel.get("weight")
                    }
                }
            else:
                # 2. This is a pre-formatted flat widget (e.g. clarification or control widget)
                widget_type = panel.get("widget_type")
                structured_panel = {
                    "id": panel.get("id"),
                    "title": panel.get("title", "Selection Panel"),
                    "widget_type": widget_type,
                    "required": panel.get("required", False),
                    "options": panel.get("options", []),
                    "default_value": panel.get("default_value")
                }
                if "config" in panel:
                    structured_panel["config"] = panel["config"]
            
            structured_panels.append(structured_panel)
            
        visuals["panels"] = structured_panels
        
        return {
            "answer": answer,
            "citations": citations,
            "confidence": confidence,
            "recommendations": recommendations,
            "follow_up_questions": follow_ups,
            "visualizations": visuals,
            "reasoning_summary": reasoning_summary
        }
