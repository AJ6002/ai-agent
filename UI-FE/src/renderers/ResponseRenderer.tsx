import React, { useState } from 'react';
import type { AssistantResponse } from '../types';
import { ClarificationCard } from '../features/clarification/ClarificationCard';
import { marked } from 'marked';
import { ChartWidget } from '../widgets/ChartWidget';
import { BarChartWidget } from '../widgets/BarChartWidget';
import { TableWidget } from '../widgets/TableWidget';
import { ActionWidget } from '../widgets/ActionWidget';
import { CitationWidget } from '../widgets/CitationWidget';
import { KPIWidget } from '../widgets/KPIWidget';
import { TimelineWidget } from '../widgets/TimelineWidget';
import {
  Brain,
  ChevronDown,
  ChevronRight,
  CheckCircle,
  AlertCircle,
  Clock,
  AlertTriangle,
  ShieldAlert,
  FileText,
  HelpCircle
} from 'lucide-react';

// Marked options for GFM
marked.setOptions({
  gfm: true,
  breaks: true,
});

export const ThinkingProcess: React.FC<ThinkingProcessProps> = ({ trace }) => {
  const [expanded, setExpanded] = useState(false);

  if (!trace) return null;

  const isClarificationNeeded = trace.status === 'clarification_needed';
  const isBlocked = trace.status === 'blocked_by_permissions';
  
  const orchTrace = trace.orchestrator_trace || {};
  const nodeTraceList = orchTrace.node_execution_trace || [];
  const totalDuration = nodeTraceList.reduce((sum: number, node: any) => sum + (node.duration_ms || 0), 0);

  const THINKING_PHASES = [
    { num: 1, label: 'Input Router — parsing query syntax' },
    { num: 2, label: 'Mention & Slash Parser — extracting targets' },
    { num: 3, label: 'Session Context — resolving credentials' },
    { num: 4, label: 'Entity & Time Resolution — mapping bounds' },
    { num: 5, label: 'Intent Detection — classifying intent' },
    { num: 6, label: 'Asset Context Resolver — priority lookup' },
    { num: 7, label: 'Permission Resolver — access validation' },
    { num: 8, label: 'Task Planner — compiling handoff contract' },
    { num: 9, label: 'LangGraph Orchestrator — executing agents' },
    { num: 10, label: 'AI Reasoning & Context Grounding — attributing facts' },
    { num: 11, label: 'Response Validator — checking security & compliance' },
    { num: 12, label: 'Compose Delivery — packaging outputs' },
  ];

  let completedStepsCount = 12;
  if (isBlocked) completedStepsCount = 7;
  else if (isClarificationNeeded) completedStepsCount = 8;
  else if (nodeTraceList.length > 0) {
    let orchCompleted = 0;
    const hasAgents = nodeTraceList.some((n: any) => n.node === 'execute_agent' && n.status === 'SUCCESS');
    if (hasAgents) orchCompleted = 1;
    
    const hasReasoning = nodeTraceList.some((n: any) => n.node === 'reason_about_context' && n.status === 'SUCCESS');
    if (hasReasoning) orchCompleted = 2;
    
    const hasValidation = nodeTraceList.some((n: any) => n.node === 'validate_delivery' && n.status === 'SUCCESS');
    if (hasValidation) orchCompleted = 3;
    
    const hasCompose = nodeTraceList.some((n: any) => n.node === 'compose_delivery' && n.status === 'SUCCESS');
    if (hasCompose) orchCompleted = 4;
    
    completedStepsCount = 8 + orchCompleted;
  }

  return (
    <div className="thinking-container">
      <div 
        className={`thinking-header ${expanded ? 'expanded' : ''}`}
        onClick={() => setExpanded(!expanded)}
      >
        <div className="thinking-title-row">
          <Brain style={{ width: '14px', height: '14px' }} />
          <span>Execution Trace ({completedStepsCount}/12 Steps)</span>
        </div>
        <div className="thinking-meta-row">
          {totalDuration > 0 && (
            <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              <Clock style={{ width: '12px', height: '12px' }} />
              {totalDuration}ms
            </span>
          )}
          {expanded ? (
            <ChevronDown style={{ width: '14px', height: '14px' }} />
          ) : (
            <ChevronRight style={{ width: '14px', height: '14px' }} />
          )}
        </div>
      </div>

      {expanded && (
        <div className="thinking-content">
          <div className="live-thinking-steps">
            {THINKING_PHASES.map((phase) => {
              const isDone = phase.num <= completedStepsCount;
              const isFailed = (isBlocked && phase.num === 7) || (!isDone && phase.num === completedStepsCount + 1 && completedStepsCount < 12);
              return (
                <div key={phase.num} className={`live-thinking-step ${isDone ? 'done' : ''} ${isFailed ? 'active' : ''}`} style={isFailed ? {color: 'var(--accent-red)'} : {}}>
                  <div className="live-step-dot" style={isFailed ? {background: 'var(--accent-red)', borderColor: 'var(--accent-red)'} : {}} />
                  {phase.num}. {phase.label} {isFailed && '(Failed/Blocked)'}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};



interface ResponseRendererProps {
  payload: AssistantResponse;
  isClarificationResolved?: boolean;
  onClarificationSubmit?: (clarificationId: string, answers: Record<string, any>) => void;
  onSuggestionClick?: (question: string) => void;
}

export const ResponseRenderer: React.FC<ResponseRendererProps> = ({
  payload,
  isClarificationResolved = false,
  onClarificationSubmit,
  onSuggestionClick,
}) => {
  const [activeCitationIdx, setActiveCitationIdx] = useState<number | null>(null);
  const [showTrace, setShowTrace] = useState(false);
  const containerRef = React.useRef<HTMLDivElement>(null);

  const renderMarkdown = (text: string) => {
    try {
      const parsedHtml = marked.parse(text) as string;
      return <div className="markdown-content" dangerouslySetInnerHTML={{ __html: parsedHtml }} />;
    } catch (e) {
      return <div style={{ whiteSpace: 'pre-wrap' }}>{text}</div>;
    }
  };

  const delivery = payload.delivery_payload || payload.pipeline_trace?.orchestrator_trace?.delivery_payload;

  React.useEffect(() => {
    if (!containerRef.current) return;
    const citationLinks = containerRef.current.querySelectorAll('.citation-link');
    const handlers: Array<{ el: Element; fn: any }> = [];

    citationLinks.forEach((el) => {
      const idxAttr = el.getAttribute('data-idx');
      if (idxAttr === null) return;
      const idx = parseInt(idxAttr);

      const handler = (e: MouseEvent) => {
        e.preventDefault();
        setActiveCitationIdx(idx);
      };
      el.addEventListener('click', handler as any);
      handlers.push({ el, fn: handler });
    });

    return () => {
      handlers.forEach(({ el, fn }) => {
        el.removeEventListener('click', fn);
      });
    };
  }, [payload, delivery]);

  if (delivery) {
    const status = delivery.status || 'success';
    const warnings = delivery.warnings || [];
    const deliveryPayload = delivery.payload || {};
    const answerText = deliveryPayload.answer || '';
    const citations = deliveryPayload.citations || [];
    const recommendations = deliveryPayload.recommendations || [];
    const visuals = deliveryPayload.visualizations || {};
    const panels = visuals.panels || [];
    const followUps = deliveryPayload.follow_up_questions || [];
    const role = payload.pipeline_trace?.session_context?.role || 'Operator';

    // Banner HTML for warning or factual check failed
    let banner = null;
    if (status === 'partial_success') {
      banner = (
        <div style={{ background: '#fffbeb', border: '1px solid #fde68a', color: '#b45309', marginBottom: '12px', padding: '10px 14px', borderRadius: '8px', fontSize: '0.75rem', fontWeight: 600, display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
          <AlertTriangle style={{ width: '16px', height: '16px', flexShrink: 0, marginTop: '2px' }} />
          <div>
            <div style={{ fontWeight: 700 }}>Partial Data Retrieval</div>
            <div style={{ fontWeight: 500, fontSize: '0.7rem', opacity: 0.95, marginTop: '2px' }}>{warnings.join(' ')}</div>
          </div>
        </div>
      );
    } else if (status === 'error') {
      banner = (
        <div style={{ background: 'var(--accent-red-bg)', border: '1px solid rgba(239, 68, 68, 0.25)', color: 'var(--accent-red)', marginBottom: '12px', padding: '10px 14px', borderRadius: '8px', fontSize: '0.75rem', fontWeight: 600, display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
          <ShieldAlert style={{ width: '16px', height: '16px', flexShrink: 0, marginTop: '2px' }} />
          <div>
            <div style={{ fontWeight: 700 }}>Factual Check Failed</div>
            <div style={{ fontWeight: 500, fontSize: '0.7rem', opacity: 0.95, marginTop: '2px' }}>{warnings.join(' ')}</div>
          </div>
        </div>
      );
    }

    // Replace citations [1] etc with custom sup elements in clean answer markdown.
    // Two issues to handle:
    //   1. The backend wraps finding IDs in bold: **[FND-001]** → citation_builder → **[CIT-001]**.
    //      Replacing only [CIT-001] leaves orphan ** around the <sup> tag, which breaks marked's
    //      bold parser and causes raw HTML + asterisks to render as literal text.
    //   2. cit.statement is a multi-line paragraph — embedding it as a title="" attribute with
    //      raw newlines causes marked's inline HTML regex to fail, again rendering as literal text.
    //   Fix: strip newlines from the title, and match **[CIT-XXX]** first before [CIT-XXX].
    let cleanAnswer = answerText;
    citations.forEach((cit: any, idx: number) => {
      const cid = cit.citation_id;
      // Sanitize statement for use as an HTML attribute value (collapse all whitespace runs)
      const safeTitle = (cit.statement || '')
        .replace(/"/g, '&quot;')
        .replace(/[\r\n]+/g, ' ')
        .replace(/\s{2,}/g, ' ')
        .trim();
      const supTag = `<sup class="citation-link" data-idx="${idx}" style="color:var(--accent-purple); font-weight:800; cursor:pointer; margin-left: 2px; padding: 0 2px;" title="${safeTitle}">[${idx + 1}]</sup>`;
      // Replace bold-wrapped form first: **[CIT-XXX]** → <sup> (no orphan asterisks)
      const boldRegex = new RegExp(`\\*\\*\\[${cid}\\]\\*\\*`, 'g');
      cleanAnswer = cleanAnswer.replace(boldRegex, supTag);
      // Then replace any remaining plain [CIT-XXX]
      const plainRegex = new RegExp(`\\[${cid}\\]`, 'g');
      cleanAnswer = cleanAnswer.replace(plainRegex, supTag);
    });

    // Extract timestamp from trace or default to current time
    const timestampStr = payload.pipeline_trace?.metadata?.timestamp 
      ? new Date(payload.pipeline_trace.metadata.timestamp).toLocaleTimeString('en-US', { hour12: false })
      : new Date().toLocaleTimeString('en-US', { hour12: false });

    return (
      <div style={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'stretch', gap: '8px' }} ref={containerRef}>
        {/* Main white card container for response and widgets */}
        <div className="delivery-card-content" style={{ 
          background: '#ffffff', 
          borderRadius: '12px', 
          padding: '20px', 
          border: '1px solid var(--border-clean)', 
          boxShadow: 'var(--card-shadow)',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px'
        }}>
          {banner}
          
          <div className="markdown-content">
            {renderMarkdown(cleanAnswer)}
          </div>

          {activeCitationIdx !== null && citations[activeCitationIdx] && (
            <CitationWidget
              citation={citations[activeCitationIdx]}
              citationIndex={activeCitationIdx}
              onClose={() => setActiveCitationIdx(null)}
            />
          )}

          {/* Recommendations Checklist */}
          {recommendations.length > 0 && (
            <div style={{ marginTop: '8px', borderTop: '1px solid var(--border-clean)', paddingTop: '14px' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {recommendations.map((r: any) => (
                  <div key={r.recommendation_id} style={{ display: 'flex', alignItems: 'flex-start', gap: '10px', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                    <input 
                      type="checkbox" 
                      defaultChecked 
                      style={{ 
                        accentColor: '#2563eb', 
                        width: '15px', 
                        height: '15px', 
                        marginTop: '2px', 
                        cursor: 'pointer' 
                      }} 
                    />
                    <span>
                      <strong style={{ color: 'var(--text-primary)', marginRight: '6px' }}>{r.recommendation_id}:</strong>
                      {r.statement}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Visualizations & Control Widgets */}
          {panels.length > 0 && (
            <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {(() => {
                const trendSeries: Record<string, { timestamps: string[]; values: number[]; unit?: string }> = {};
                const normalizedTrends = payload.pipeline_trace?.orchestrator_trace?.normalized_context?.trends || {};
                Object.entries(normalizedTrends).forEach(([tag, stats]: [string, any]) => {
                  if (stats?.values?.length) {
                    trendSeries[tag] = { timestamps: stats.timestamps || [], values: stats.values, unit: stats.unit };
                  }
                });
                return panels.map((p: any) => {
                  if (p.widget_type === 'trend_chart') {
                    return <ChartWidget key={p.id} panel={p} trendSeries={trendSeries} />;
                  } else if (p.widget_type === 'bar_chart') {
                    return <BarChartWidget key={p.id} panel={p} trendSeries={trendSeries} />;
                  } else if (p.widget_type === 'kpi_card') {
                    return <KPIWidget key={p.id} panel={p} />;
                  } else if (p.widget_type === 'timeline') {
                    return <TimelineWidget key={p.id} panel={p} />;
                  } else if (p.widget_type === 'alarm_table' || p.widget_type === 'compliance_table') {
                    return <TableWidget key={p.id} panel={p} />;
                  } else if (p.widget_type === 'setpoint_slider' || p.widget_type === 'control_switch' || p.widget_type === 'command_button') {
                    return <ActionWidget key={p.id} panel={p} role={role} />;
                  }
                  return null;
                });
              })()}
            </div>
          )}
          
          {/* Inline References/Sources list */}
          {citations.length > 0 && (
            <div className="sources-container" style={{ marginTop: '8px', display: 'flex', flexWrap: 'wrap', gap: '6px', borderTop: '1px solid var(--border-clean)', paddingTop: '12px' }}>
              {citations.map((cit: any, idx: number) => (
                <div
                  key={idx}
                  className="source-chip"
                  style={{ 
                    cursor: 'pointer', 
                    display: 'inline-flex', 
                    alignItems: 'center', 
                    gap: '4px', 
                    padding: '4px 8px', 
                    background: 'var(--bg-secondary)', 
                    border: '1px solid var(--border-clean)', 
                    borderRadius: '6px', 
                    fontSize: '0.7rem', 
                    color: 'var(--text-secondary)' 
                  }}
                  onClick={() => setActiveCitationIdx(idx)}
                  title={cit.statement}
                >
                  <FileText style={{ width: '12px', height: '12px', color: 'var(--accent-purple)' }} />
                  <span>[{idx + 1}] {cit.source_agent || 'Attribution'}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Trace toggle and follow-ups container (rendered in light gray bubble area) */}
        <div style={{ padding: '4px 6px' }}>
          {payload.pipeline_trace && (
            <div className="inspect-pipeline-container" style={{ margin: '8px 0', display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.75rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
                <span>{timestampStr}</span>
                <span>&gt;_</span>
                <button 
                  onClick={() => setShowTrace(!showTrace)}
                  style={{
                    background: 'none',
                    border: 'none',
                    color: 'var(--text-primary)',
                    fontWeight: 800,
                    textTransform: 'uppercase',
                    letterSpacing: '0.03em',
                    cursor: 'pointer',
                    padding: 0,
                    fontSize: '0.75rem',
                    fontFamily: 'var(--font-display)',
                  }}
                  className="inspect-pipeline-btn"
                >
                  INSPECT PIPELINE DETAILS
                </button>
              </div>
              {showTrace && (
                <div style={{ marginTop: '4px', borderRadius: '8px', overflow: 'hidden', border: '1px solid var(--border-clean)' }}>
                  <ThinkingProcess trace={payload.pipeline_trace} />
                </div>
              )}
            </div>
          )}

          {/* Follow-up suggestions */}
          {followUps.length > 0 && onSuggestionClick && (
            <div className="followup-suggestions-container" style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '12px', alignItems: 'flex-start' }}>
              {followUps.map((fu: any, idx: number) => (
                <button
                  key={idx}
                  className="followup-suggestion-pill"
                  onClick={() => onSuggestionClick(fu.question)}
                >
                  <HelpCircle style={{ width: '13px', height: '13px', flexShrink: 0 }} />
                  <span>{fu.question}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  const renderContent = () => {
    switch (payload.type) {
      case 'answer':
        return renderMarkdown(payload.text);
      case 'clarification':
        if (payload.widgets && payload.clarification_id && onClarificationSubmit) {
          return (
            <div className="response-clarification">
              <div style={{ marginBottom: '8px' }}>{renderMarkdown(payload.text)}</div>
              <ClarificationCard
                clarificationId={payload.clarification_id}
                widgets={payload.widgets}
                isResolved={isClarificationResolved}
                onSubmit={onClarificationSubmit}
                resolvedAnswers={payload.answers}
              />
            </div>
          );
        }
        return (
          <div className="response-clarification">
            <div>{renderMarkdown(payload.text)}</div>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Clarification request missing widgets metadata.
            </span>
          </div>
        );
      case 'visualization':
        return (
          <div className="response-visualization">
            <div style={{ marginBottom: '8px' }}>{renderMarkdown(payload.text)}</div>
            <div className="viz-placeholder" style={{ padding: '16px', border: '1px dashed var(--border-clean)', borderRadius: '8px', background: 'var(--bg-secondary)', textAlign: 'center' }}>
              [Chart: {payload.visualization?.title || 'Visualization Data'}]
            </div>
          </div>
        );
      case 'error':
        return <div className="response-error" style={{ color: 'var(--accent-red)' }}>{payload.text}</div>;
      case 'permission_denied':
        return <div className="response-denied" style={{ color: 'var(--accent-red)' }}>{payload.text}</div>;
      case 'no_data':
        return <div className="response-nodata" style={{ color: 'var(--text-secondary)' }}>{payload.text}</div>;
      default:
        return <div className="response-default">{payload.text}</div>;
    }
  };

  return (
    <div style={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'stretch' }} ref={containerRef}>
      {payload.pipeline_trace && (
        <ThinkingProcess trace={payload.pipeline_trace} />
      )}
      {renderContent()}
    </div>
  );
};

