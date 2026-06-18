export * from './widgets';

export interface TimeRange {
  from: string;
  to: string;
}

export interface GroundedContext {
  asset_id?: string;
  asset_name?: string;
  unit_id?: string;
  time_range?: TimeRange;
}

export interface Citation {
  id: string;
  source_type: 'document' | 'alarm' | 'trend' | 'work_order';
  title: string;
  snippet?: string;
  url?: string;
}

export interface VisualizationSpec {
  type: 'line' | 'bar' | 'pie' | 'scatter' | 'heatmap';
  title: string;
  data: any[];
  config?: any;
}

// Old clarification options replaced by Widget schemas

export interface ExecutionTrace {
  node_name: string;
  status: 'PENDING' | 'RUNNING' | 'SUCCESS' | 'FAILED';
  duration_ms?: number;
  output?: any;
}

export interface DeliveryCitation {
  citation_id: string;
  statement: string;
  confidence: number;
  source_agent: string;
  evidence_ids: string[];
}

export interface DeliveryRecommendation {
  recommendation_id: string;
  statement: string;
  action?: string;
  parameter_updates?: Record<string, any>;
}

export interface DeliveryFollowUp {
  question: string;
}

export interface DeliveryPanel {
  id: string;
  title: string;
  widget_type: 'trend_chart' | 'bar_chart' | 'alarm_table' | 'compliance_table' | 'kpi_card' | 'timeline' | 'setpoint_slider' | 'control_switch' | 'command_button';
  required?: boolean;
  options?: any[];
  default_value?: any;
  config?: any;
  min?: number;
  max?: number;
  step?: number;
  label?: string;
}

export interface DeliveryPayload {
  response_version: string;
  status: 'success' | 'partial_success' | 'error';
  warnings: string[];
  payload: {
    answer: string;
    citations?: DeliveryCitation[];
    confidence?: number;
    recommendations?: DeliveryRecommendation[];
    follow_up_questions?: DeliveryFollowUp[];
    visualizations?: {
      layout_type: string;
      panels: DeliveryPanel[];
    };
    reasoning_summary?: string;
  };
}

export interface AssistantResponse {
  type: 'answer' | 'clarification' | 'visualization' | 'error' | 'permission_denied' | 'no_data';
  text: string;
  citations?: Citation[];
  visualization?: VisualizationSpec;
  
  // New Phase 3.5 Clarification Fields
  clarification_id?: string;
  widgets?: import('./widgets').AnyWidget[];
  
  trace?: ExecutionTrace[];
  pipeline_trace?: any;
  answers?: Record<string, any>;
  delivery_payload?: DeliveryPayload;
}

