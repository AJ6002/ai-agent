import copy
from typing import Dict, Any, List

class VisualizationValidator:
    """
    Validates visualization payloads and interactive widgets to ensure compatibility
    with frontend schema contracts.
    """
    def validate(self, visualizations: Dict[str, Any]) -> dict:
        visualizations = copy.deepcopy(visualizations)
        warnings = []

        if not visualizations:
            return {"valid": True, "visualizations": {"layout_type": "single", "panels": []}, "warnings": []}
            
        layout_type = visualizations.get("layout_type", "single")
        valid_layouts = {"single", "grid", "split", "tabs"}
        if layout_type not in valid_layouts:
            layout_type = "single"
            warnings.append(f"Invalid layout_type '{visualizations.get('layout_type')}' corrected to 'single'.")
            
        panels = visualizations.get("panels", [])
        valid_panels = []
        
        # Permitted interactive widgets & trend plots
        permitted_widgets = {
            "asset_selector", "multi_asset_selector", "time_range_selector",
            "date_picker", "tag_selector", "dropdown", "radio_group",
            "checkbox_group", "free_text", "confirmation", "trend_chart",
            "alarm_table", "compliance_table", "setpoint_slider",
            "command_button", "control_switch"
        }
        
        for idx, panel in enumerate(panels):
            if "chart_spec" in panel:
                # Map chart_spec to flat widget format first
                spec = panel["chart_spec"] or {}
                chart_type = spec.get("chart_type", "line_chart")
                if chart_type in ["line_chart", "bar_chart", "trend_chart"]:
                    widget_type = "trend_chart"
                elif chart_type in ["table", "status_table", "alarm_table"]:
                    widget_type = "alarm_table"
                elif chart_type == "compliance_table":
                    widget_type = "compliance_table"
                elif chart_type == "setpoint_slider":
                    widget_type = "setpoint_slider"
                elif chart_type == "control_switch":
                    widget_type = "control_switch"
                elif chart_type == "command_button":
                    widget_type = "command_button"
                else:
                    widget_type = "trend_chart"
                
                panel = {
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

            panel_id = panel.get("id")
            widget_type = panel.get("widget_type")
            title = panel.get("title")
            
            if not panel_id:
                warnings.append(f"Panel at index {idx} missing 'id' was discarded.")
                continue
                
            if widget_type not in permitted_widgets:
                warnings.append(f"Blocked invalid widget type '{widget_type}' in panel '{panel_id}'.")
                continue
                
            # Basic options check for list selector widgets
            if widget_type in ["dropdown", "radio_group", "checkbox_group", "asset_selector"]:
                options = panel.get("options", [])
                if not isinstance(options, list):
                    panel["options"] = []
                    warnings.append(f"Options for widget '{panel_id}' was not a list, coerced to empty list.")
                    
            valid_panels.append(panel)
            
        visualizations["layout_type"] = layout_type
        visualizations["panels"] = valid_panels
        
        return {
            "valid": True,
            "visualizations": visualizations,
            "warnings": warnings
        }
