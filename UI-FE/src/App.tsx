import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Cpu,
  Check,
  ChevronLeft,
  ChevronRight,
  Loader,
  ArrowUpRight,
  Plus,
  Terminal,
  Network,
  ClipboardList,
  ShieldAlert,
  ShieldCheck,
  CornerDownRight,
  CheckCircle,
  AlertCircle,
  Code,
  HelpCircle,
  Eye,
  X,
  Brain
} from 'lucide-react';

import { marked } from 'marked';
import { useAppStore } from './store';
import { sendChatMessage, sendChatMessageStream } from './api/assistantApi';
import { ResponseRenderer } from './renderers/ResponseRenderer';


// Marked GFM options
marked.setOptions({
  gfm: true,
  breaks: true,
});

const PIPELINE_STEPS = [
  { num: 1, title: 'Input Router', desc: 'Determines input query syntax framing' },
  { num: 2, title: 'Mention Parser', desc: "Extracts explicit asset mentions prefixed with '@'" },
  { num: 3, title: 'Slash Command Parser', desc: "Identifies command triggers prefixed with '/'" },
  { num: 4, title: 'Free Text Parser', desc: 'Extracts target asset candidates and KPI keywords from text' },
  { num: 5, title: 'Session & Conversation Context', desc: 'Resolves authenticated profile credentials and thread context' },
  { num: 6, title: 'Entity & Time Resolution', desc: 'Formats parsed variables and relative chronological bounds' },
  { num: 7, title: 'Intent Detection Service', desc: 'Classifies query intent schema mapping and confidence' },
  { num: 8, title: 'Asset Context Resolver', desc: 'Resolves the target asset using 5 levels of priority resolution' },
  { num: 9, title: 'Permission Resolver', desc: 'Validates unit and type permissions against resolved asset and intent capability' },
  { num: 10, title: 'Command Resolution', desc: 'Resolves command name and parameters based on intent' },
  { num: 11, title: 'Task Planner (Handoff Contract)', desc: 'Compiles the task execution itinerary plan' }
];

const ORCHESTRATOR_STEPS = [
  { num: 12, title: 'Validate Request Node', desc: 'LangGraph StateGraph request validation', nodeName: 'validate_request' },
  { num: 13, title: 'Bind Parameters Node', desc: 'LangGraph StateGraph parameter binding & dynamic enrichment', nodeName: 'bind_parameters' },
  { num: 14, title: 'Dispatch Workers Node', desc: 'LangGraph StateGraph parallel worker execution', nodeName: 'execute_agent' },
  { num: 15, title: 'Join Results Node', desc: 'LangGraph StateGraph worker barrier join', nodeName: 'join_results' },
  { num: 16, title: 'Package Grounded Context Node', desc: 'LangGraph StateGraph final packaging', nodeName: 'build_grounded_context' },
  { num: 17, title: 'Reason About Context Node', desc: 'LangGraph StateGraph AI reasoning pipeline', nodeName: 'reason_about_context' },
  { num: 18, title: 'Answer Synthesizer Node', desc: 'LangGraph StateGraph Phase 8 answer synthesis', nodeName: 'answer_synthesizer' },
  { num: 19, title: 'Response Validator Node', desc: 'Validates facts, security, visualizations and freshness', nodeName: 'validate_delivery' },
  { num: 20, title: 'Audit Logger Node', desc: 'Saves audit record for safety analysis', nodeName: 'audit_delivery' },
  { num: 21, title: 'Compose Delivery Node', desc: 'Packages finalized telemetry values with response versioning', nodeName: 'compose_delivery' },
  { num: 22, title: 'FE Output Render', desc: 'Phase 9 delivery received and rendered in the React UI-FE', nodeName: 'fe_output' }
];

interface NetworkLog {
  id: string;
  timestamp: string;
  method: string;
  url: string;
  status: number;
  requestBody?: any;
  responseBody?: any;
}

function App() {
  const {
    messages,
    isTyping,
    addMessage,
    setTyping,
    pendingClarificationId,
    setPendingClarificationId,
    resolveClarification,
    clearChat
  } = useAppStore();

  // Selected Authorization Profile
  const [profile, setProfile] = useState({
    name: 'Priya Sharma',
    role: 'Operator',
    token: 'mock-token-operator'
  });

  // UI state
  const [activeTab, setActiveTab] = useState<'inspector' | 'network' | 'activity' | 'output'>('inspector');
  const [selectedStepNum, setSelectedStepNum] = useState<number>(1);
  const [selectedReasoningSubStepNum, setSelectedReasoningSubStepNum] = useState<number>(1);
  
  // Trace and log history
  const [activeRequestData, setActiveRequestData] = useState<any>(null);
  const [networkLogs, setNetworkLogs] = useState<NetworkLog[]>([]);
  const [expandedLogId, setExpandedLogId] = useState<string | null>(null);

  // Sidebar resize + collapse state
  const [leftWidth, setLeftWidth] = useState(320);
  const [rightWidth, setRightWidth] = useState(420);
  const [isLeftCollapsed, setIsLeftCollapsed] = useState(false);
  const [isRightCollapsed, setIsRightCollapsed] = useState(false);
  const leftResizerRef = useRef<HTMLDivElement>(null);
  const rightResizerRef = useRef<HTMLDivElement>(null);
  const isDraggingLeft = useRef(false);
  const isDraggingRight = useRef(false);
  const dragStartX = useRef(0);
  const dragStartWidth = useRef(0);

  // Output Panel state
  const [activeCenterViewMessage, setActiveCenterViewMessage] = useState<any>(null);

  // Live thinking step (0-based index of THINKING_PHASES)
  const [liveThinkingStep, setLiveThinkingStep] = useState<number>(-1);

  interface StreamTraceStep {
    step: string;
    label: string;
    status: 'running' | 'completed' | 'failed' | 'pending';
    details: string[];
  }
  
  const [streamTrace, setStreamTrace] = useState<Record<string, StreamTraceStep>>({});

  // Chat inputs & suggestion autocomplete
  const [queryVal, setQueryVal] = useState('');
  const [mentionsCache, setMentionsCache] = useState<any[]>([]);
  const [commandsCache, setCommandsCache] = useState<any[]>([]);
  
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [dropdownItems, setDropdownItems] = useState<any[]>([]);
  const [dropdownType, setDropdownType] = useState<'slash' | 'mention' | null>(null);
  const [replaceStartIndex, setReplaceStartIndex] = useState(0);
  const [dropdownIndex, setDropdownIndex] = useState(0);

  const chatHistoryRef = useRef<HTMLDivElement>(null);
  const queryInputRef = useRef<HTMLTextAreaElement>(null);

  // Profile Definitions
  const PROFILES = [
    { name: 'Priya Sharma', role: 'Operator', token: 'mock-token-operator' },
    { name: 'Rajesh Kumar', role: 'Engineer', token: 'mock-token-engineer' },
    { name: 'Anil Mehta', role: 'Manager', token: 'mock-token-manager' },
    { name: 'External Auditor', role: 'Customer', token: 'mock-token-external' }
  ];

  // Fetch autocompletion caches once profile token changes
  useEffect(() => {
    setMentionsCache([]);
    setCommandsCache([]);
  }, [profile]);

  const fetchMentions = async () => {
    if (mentionsCache.length > 0) return mentionsCache;
    try {
      const res = await fetch(`http://localhost:8000/assistant/mentions?q=`, {
        headers: { Authorization: `Bearer ${profile.token}` }
      });
      const data = await res.json();
      logNetwork('GET', '/assistant/mentions?q=', res.status, null, data);
      setMentionsCache(data);
      return data;
    } catch (err) {
      console.error(err);
      return [];
    }
  };

  const fetchCommands = async () => {
    if (commandsCache.length > 0) return commandsCache;
    try {
      const res = await fetch(`http://localhost:8000/assistant/commands`, {
        headers: { Authorization: `Bearer ${profile.token}` }
      });
      const data = await res.json();
      logNetwork('GET', '/assistant/commands', res.status, null, data);
      setCommandsCache(data);
      return data;
    } catch (err) {
      console.error(err);
      return [];
    }
  };

  const logNetwork = (method: string, url: string, status: number, reqBody?: any, respBody?: any) => {
    const log: NetworkLog = {
      id: Math.random().toString(36).substring(7),
      timestamp: new Date().toLocaleTimeString(),
      method,
      url,
      status,
      requestBody: reqBody,
      responseBody: respBody
    };
    setNetworkLogs((prev) => [log, ...prev]);
  };

  const scrollChatToBottom = () => {
    if (chatHistoryRef.current) {
      chatHistoryRef.current.scrollTop = chatHistoryRef.current.scrollHeight;
    }
  };

  useEffect(() => {
    scrollChatToBottom();
  }, [messages, isTyping]);

  // Define the phases shown during live thinking animation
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

  // Cycle live thinking animation while isTyping
  useEffect(() => {
    if (!isTyping) {
      setLiveThinkingStep(-1);
      return;
    }
    setLiveThinkingStep(0);
    const intervalMs = 220;
    const timer = setInterval(() => {
      setLiveThinkingStep((prev) => {
        if (prev >= THINKING_PHASES.length - 1) {
          clearInterval(timer);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);
    return () => clearInterval(timer);
  }, [isTyping]);

  // Drag-to-resize left panel
  const handleLeftResizerMouseDown = useCallback((e: React.MouseEvent) => {
    if ((e.target as HTMLElement).closest('.resizer-toggle-btn')) return;
    e.preventDefault();
    isDraggingLeft.current = true;
    dragStartX.current = e.clientX;
    dragStartWidth.current = leftWidth;
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  }, [leftWidth]);

  const handleRightResizerMouseDown = useCallback((e: React.MouseEvent) => {
    if ((e.target as HTMLElement).closest('.resizer-toggle-btn')) return;
    e.preventDefault();
    isDraggingRight.current = true;
    dragStartX.current = e.clientX;
    dragStartWidth.current = rightWidth;
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  }, [rightWidth]);

  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (isDraggingLeft.current && !isLeftCollapsed) {
        const delta = e.clientX - dragStartX.current;
        const newW = Math.min(600, Math.max(200, dragStartWidth.current + delta));
        setLeftWidth(newW);
      }
      if (isDraggingRight.current && !isRightCollapsed) {
        const delta = dragStartX.current - e.clientX;
        const newW = Math.min(700, Math.max(300, dragStartWidth.current + delta));
        setRightWidth(newW);
      }
    };
    const onMouseUp = () => {
      isDraggingLeft.current = false;
      isDraggingRight.current = false;
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
    };
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    return () => {
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };
  }, [isLeftCollapsed, isRightCollapsed]);

  const handleProfileChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const selected = PROFILES.find((p) => p.token === e.target.value);
    if (selected) {
      setProfile(selected);
      // Append system message
      addMessage({
        id: Math.random().toString(),
        role: 'assistant',
        content: `Switched active authorization token to: ${selected.name}`,
        timestamp: new Date()
      });
    }
  };

  const handleSuggestionClick = (text: string) => {
    setQueryVal(text);
    if (queryInputRef.current) {
      queryInputRef.current.focus();
    }
  };

  const triggerAttachmentMenu = () => {
    setQueryVal((prev) => prev + '@');
    if (queryInputRef.current) {
      queryInputRef.current.focus();
    }
    handleInputChange('@');
  };

  const handleInputChange = async (value: string) => {
    setQueryVal(value);
    const selectionStart = queryInputRef.current?.selectionStart || 0;
    const textBeforeCursor = value.substring(0, selectionStart);

    if (textBeforeCursor.startsWith('/') && !textBeforeCursor.includes(' ')) {
      const search = textBeforeCursor.substring(1).toLowerCase();
      const commands = await fetchCommands();
      const matches = commands.filter((c: any) =>
        c.command.toLowerCase().startsWith('/' + search)
      );

      if (matches.length > 0) {
        setDropdownItems(matches);
        setDropdownType('slash');
        setReplaceStartIndex(textBeforeCursor.length - 1);
        setDropdownOpen(true);
        setDropdownIndex(0);
      } else {
        setDropdownOpen(false);
      }
      return;
    }

    const words = textBeforeCursor.split(/[\s,]+/);
    const lastWord = words[words.length - 1];
    if (lastWord && lastWord.startsWith('@')) {
      const search = lastWord.substring(1).toLowerCase();
      const mentions = await fetchMentions();
      const matches = mentions.filter((m: any) =>
        m.asset_name.toLowerCase().includes(search) || m.label.toLowerCase().includes(search)
      );

      if (matches.length > 0) {
        setDropdownItems(matches);
        setDropdownType('mention');
        setReplaceStartIndex(textBeforeCursor.length - lastWord.length);
        setDropdownOpen(true);
        setDropdownIndex(0);
      } else {
        setDropdownOpen(false);
      }
      return;
    }

    setDropdownOpen(false);
  };

  const selectDropdownItem = (item: any) => {
    const text = queryVal;
    const cursor = queryInputRef.current?.selectionStart || 0;
    const insertVal = dropdownType === 'slash' ? item.command : item.label;

    const before = text.substring(0, replaceStartIndex);
    const after = text.substring(cursor);

    const newVal = before + insertVal + ' ' + after;
    setQueryVal(newVal);
    setDropdownOpen(false);

    setTimeout(() => {
      if (queryInputRef.current) {
        queryInputRef.current.focus();
        const newCursor = replaceStartIndex + insertVal.length + 1;
        queryInputRef.current.setSelectionRange(newCursor, newCursor);
      }
    }, 10);
  };

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (dropdownOpen) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setDropdownIndex((prev) => (prev + 1) % dropdownItems.length);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setDropdownIndex((prev) => (prev - 1 + dropdownItems.length) % dropdownItems.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        selectDropdownItem(dropdownItems[dropdownIndex]);
      } else if (e.key === 'Escape') {
        e.preventDefault();
        setDropdownOpen(false);
      }
    } else {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        submitQuery(queryVal, null, pendingClarificationId);
      }
    }
  };

  const submitQuery = async (
    query: string,
    forcedAssetId: string | null = null,
    clarificationId: string | null = null,
    answers: Record<string, any> | null = null
  ) => {
    if (!query.trim() && !answers) return;

    if (!clarificationId) {
      setQueryVal('');
    }
    setDropdownOpen(false);

    // Add User Message
    const userMsgId = Math.random().toString();
    addMessage({
      id: userMsgId,
      role: 'user',
      content: clarificationId ? `Submitted clarification parameters` : query,
      timestamp: new Date()
    });

    setStreamTrace({});
    setTyping(true);

    try {
      const stream = await sendChatMessageStream(
        query,
        profile.token,
        'sess-playground-001',
        'conv-playground-001',
        forcedAssetId,
        clarificationId,
        answers
      );

      logNetwork('POST', '/assistant/chat/stream', 200, {
        message: query,
        session_id: 'sess-playground-001',
        conversation_id: 'conv-playground-001',
        selected_asset_id: forcedAssetId,
        clarification_id: clarificationId,
        answers
      }, { status: 'streaming_started' });

      const reader = stream.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let res: any = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          const cleanLine = line.trim();
          if (cleanLine.startsWith('data: ')) {
            const jsonStr = cleanLine.replace('data: ', '').trim();
            if (jsonStr) {
              try {
                const event = JSON.parse(jsonStr);
                
                if (event.event === 'progress') {
                  setStreamTrace((prev) => {
                    const existing = prev[event.step] || { details: [] };
                    return {
                      ...prev,
                      [event.step]: {
                        step: event.step,
                        label: event.label,
                        status: event.status,
                        details: event.details.length > 0 ? event.details : existing.details
                      }
                    };
                  });
                } else if (event.event === 'result') {
                  res = event.payload;
                } else if (event.event === 'error') {
                  throw new Error(event.message || 'Stream execution failed');
                }
              } catch (parseErr) {
                console.error('SSE parser error:', parseErr);
              }
            }
          }
        }
      }

      setTyping(false);

      if (!res) {
        throw new Error('Stream ended unexpectedly without a result payload.');
      }

      if (res.clarification_id && res.widgets) {
        setPendingClarificationId(res.clarification_id);
      } else {
        if (clarificationId) {
          resolveClarification(clarificationId, answers || undefined);
        }
        setPendingClarificationId(null);
      }

      // Add Assistant response message
      addMessage({
        id: res.request_id,
        role: 'assistant',
        content: res.response_text || '',
        timestamp: new Date(),
        responsePayload: {
          type: res.response_type || (res.status === 'clarification_needed' ? 'clarification' : 'answer'),
          text: res.response_text || '',
          citations: res.sources || [],
          visualization: res.visualization_intent ? { type: 'line', title: res.visualization_intent, data: [] } : undefined,
          clarification_id: res.clarification_id,
          widgets: res.widgets || [],
          pipeline_trace: res.pipeline_trace,
          delivery_payload: res.pipeline_trace?.orchestrator_trace?.delivery_payload
        }
      });

      // Load pipeline traces
      if (res.pipeline_trace) {
        setActiveRequestData(res);
      }
    } catch (err: any) {
      setTyping(false);
      logNetwork('POST', '/assistant/chat', 500, null, { error: err.message });
      addMessage({
        id: Math.random().toString(),
        role: 'assistant',
        content: err.message || 'Server connection failed. Ensure the backend is running on port 8000.',
        timestamp: new Date(),
        responsePayload: {
          type: 'error',
          text: err.message || 'Pipeline evaluation encountered an error.'
        }
      });
    }
  };

  const handleClarificationSubmit = (clarId: string, answersVal: Record<string, any>) => {
    submitQuery('', null, clarId, answersVal);
  };

  const getStepsToRender = () => {
    const steps = [...PIPELINE_STEPS];
    // Always show full E2E pipeline (Orch + FE) as soon as there is any response data,
    // even if the orchestrator trace is not present (e.g. blocked/clarification flows).
    if (activeRequestData) {
      steps.push(...ORCHESTRATOR_STEPS);
    }
    return steps;
  };

  const getStepStatusClass = (stepNum: number) => {
    if (!activeRequestData) return '';
    const trace = activeRequestData.pipeline_trace || {};
    const isClarification = activeRequestData.status === 'clarification_needed';
    const isBlocked = trace.status === 'blocked_by_permissions';

    if (stepNum <= 11) {
      if (isBlocked) {
        if (stepNum <= 8) return 'status-complete';
        if (stepNum === 9) return 'status-blocked';
      } else if (isClarification) {
        if (stepNum <= 8) return 'status-complete';
      } else {
        return 'status-complete';
      }
    } else if (stepNum === 22) {
      // FE Output step — always complete if we have a delivery payload
      const deliveryPayload =
        trace.orchestrator_trace?.delivery_payload ||
        activeRequestData.delivery_payload;
      return deliveryPayload ? 'status-complete' : '';
    } else {
      const nodeMeta = ORCHESTRATOR_STEPS.find((s) => s.num === stepNum);
      if (!nodeMeta) return '';
      const nodeTrace = trace.orchestrator_trace?.node_execution_trace?.find(
        (n: any) =>
          n.node === nodeMeta.nodeName ||
          (nodeMeta.nodeName === 'execute_agent' && n.node.startsWith('execute_agent')) ||
          (nodeMeta.nodeName === 'reason_about_context' && n.node === 'retrieval_formatter')
      );
      if (nodeTrace) {
        if (nodeTrace.status === 'SUCCESS') return 'status-complete';
        if (nodeTrace.status === 'FAILED') return 'status-blocked';
      }
    }
    return '';
  };

  const stepsToRender = getStepsToRender();

  // Progress Bar Percentage
  const getProgressPercentage = () => {
    if (!activeRequestData) return 0;
    const trace = activeRequestData.pipeline_trace || {};
    const isClarification = activeRequestData.status === 'clarification_needed';
    const isBlocked = trace.status === 'blocked_by_permissions';
    const allSteps = [...PIPELINE_STEPS, ...ORCHESTRATOR_STEPS];
    const totalSteps = allSteps.length; // always 22

    if (isBlocked) return Math.round((9 / totalSteps) * 100);
    if (isClarification) return Math.round((8 / totalSteps) * 100);

    if (trace.orchestrator_trace?.node_execution_trace) {
      let completedOrchSteps = 0;
      ORCHESTRATOR_STEPS.forEach((step) => {
        if (step.nodeName === 'fe_output') {
          // FE step: count as complete if delivery payload is present
          const hasDelivery = !!(trace.orchestrator_trace?.delivery_payload || activeRequestData.delivery_payload);
          if (hasDelivery) completedOrchSteps++;
        } else {
          const hasMatch = trace.orchestrator_trace.node_execution_trace.some(
            (n: any) =>
              n.node === step.nodeName ||
              (step.nodeName === 'execute_agent' && n.node.startsWith('execute_agent')) ||
              (step.nodeName === 'reason_about_context' && n.node === 'retrieval_formatter')
          );
          if (hasMatch) completedOrchSteps++;
        }
      });
      return Math.round(((11 + completedOrchSteps) / totalSteps) * 100);
    }
    return 100;
  };

  const renderStepDetailContent = () => {
    if (!activeRequestData) return null;
    const trace = activeRequestData.pipeline_trace || {};
    const isClarification = activeRequestData.status === 'clarification_needed';

    const stepMeta = [...PIPELINE_STEPS, ...ORCHESTRATOR_STEPS].find(
      (s) => s.num === selectedStepNum
    );

    if (!stepMeta) return null;

    return (
      <div className="step-detail-card">
        <div className="step-detail-header" style={{ borderBottom: '1px solid var(--border-clean)', paddingBottom: '16px' }}>
          <h2 style={{ fontSize: '1.15rem', fontWeight: 800, fontFamily: 'var(--font-display)' }}>
            Step {stepMeta.num}: {stepMeta.title}
          </h2>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginTop: '4px' }}>{stepMeta.desc}</p>
        </div>

        {selectedStepNum === 1 && (
          <>
            <div className="form-section">
              <span className="form-label">Raw User Query</span>
              <div className="form-value-box">{trace.message || activeRequestData.response_text || 'N/A'}</div>
            </div>
            <div className="form-section">
              <span className="form-label">Routed Input Frame</span>
              <div className="radio-status-list">
                <div className={`radio-status-item ${trace.input_type === 'FREE_TEXT' ? 'selected' : ''}`}>
                  <div className="radio-dot" />
                  <span>FREE_TEXT (Natural conversational phrasing)</span>
                </div>
                <div className={`radio-status-item ${trace.input_type === 'SLASH' ? 'selected' : ''}`}>
                  <div className="radio-dot" />
                  <span>SLASH (Command prefix shortcut triggers)</span>
                </div>
                <div className={`radio-status-item ${trace.input_type === 'MENTION' ? 'selected' : ''}`}>
                  <div className="radio-dot" />
                  <span>MENTION (Explicit target tag references)</span>
                </div>
              </div>
            </div>
          </>
        )}

        {selectedStepNum === 2 && (
          <div className="form-section">
            <span className="form-label">Parsed Asset Mentions</span>
            <div className="pill-tags-group">
              {(trace.mentions || []).length > 0 ? (
                (trace.mentions || []).map((m: string) => (
                  <span key={m} className="pill-tag blue">
                    @{m}
                  </span>
                ))
              ) : (
                <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                  No mentions parsed.
                </span>
              )}
            </div>
          </div>
        )}

        {selectedStepNum === 3 && (
          <>
            <div className="form-section">
              <span className="form-label">Command Name Trigger</span>
              <div className="form-value-box">
                {trace.parsed_slash ? <b>{trace.parsed_slash.command}</b> : 'None detected'}
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Command Arguments</span>
              <div className="form-value-box mono">
                {trace.parsed_slash ? trace.parsed_slash.arguments || 'None' : 'N/A'}
              </div>
            </div>
          </>
        )}

        {selectedStepNum === 4 && (
          <>
            <div className="form-section">
              <span className="form-label">Unstructured Asset Candidates</span>
              <div className="pill-tags-group">
                {(trace.free_text_entities?.asset_candidates || []).length > 0 ? (
                  (trace.free_text_entities.asset_candidates).map((ac: string) => (
                    <span key={ac} className="pill-tag blue">
                      {ac}
                    </span>
                  ))
                ) : (
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                    None extracted.
                  </span>
                )}
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">KPI Context Keywords</span>
              <div className="pill-tags-group">
                {(trace.free_text_entities?.kpis || []).length > 0 ? (
                  (trace.free_text_entities.kpis).map((k: string) => (
                    <span key={k} className="pill-tag purple">
                      {k}
                    </span>
                  ))
                ) : (
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                    None extracted.
                  </span>
                )}
              </div>
            </div>
          </>
        )}

        {selectedStepNum === 5 && (
          <>
            <div className="form-grid-2">
              <div className="form-section">
                <span className="form-label">Active User Session</span>
                <div className="form-value-box">
                  <b>{trace.session_context?.user_name || 'N/A'}</b>
                </div>
              </div>
              <div className="form-section">
                <span className="form-label">Role Constraint</span>
                <div className="form-value-box">{trace.session_context?.role || 'N/A'}</div>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Historical Conversation Asset</span>
              <div className="form-value-box">
                {trace.conversation_context?.active_asset_id ? (
                  <b>{trace.conversation_context.active_asset_id}</b>
                ) : (
                  'None (New Thread)'
                )}
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Authorized Site Units</span>
              <div className="pill-tags-group">
                {(trace.session_context?.authorized_units || []).length > 0 ? (
                  (trace.session_context.authorized_units).map((au: string) => (
                    <span key={au} className="pill-tag green">
                      {au}
                    </span>
                  ))
                ) : (
                  <span className="pill-tag red">None</span>
                )}
              </div>
            </div>
          </>
        )}

        {selectedStepNum === 6 && (
          <>
            <div className="form-section">
              <span className="form-label">Parsed Chronological Expression</span>
              <div className="form-value-box">
                {trace.entities?.time?.expression_found
                  ? `"${trace.entities.time.expression_found}"`
                  : 'None detected (Default: Real-time)'}
              </div>
            </div>
            <div className="form-grid-2">
              <div className="form-section">
                <span className="form-label">Time Bounds From</span>
                <div className="form-value-box mono">{trace.entities?.time?.from_ts || 'N/A'}</div>
              </div>
              <div className="form-section">
                <span className="form-label">Time Bounds To</span>
                <div className="form-value-box mono">{trace.entities?.time?.to_ts || 'N/A'}</div>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Normalized Mapped Entities</span>
              <pre>{JSON.stringify(trace.entities?.resolved_entities || {}, null, 2)}</pre>
            </div>
          </>
        )}

        {selectedStepNum === 7 && (
          <>
            <div className="form-section">
              <span className="form-label">Primary Target Class</span>
              <div className="form-value-box">
                <b>{trace.intent_result?.primary_intent || 'UNKNOWN'}</b>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Intent Confidence Metric</span>
              <div className="confidence-gauge-container">
                <div className="confidence-bar">
                  <div
                    className="confidence-fill"
                    style={{ width: `${Math.round((trace.intent_result?.confidence || 0) * 100)}%` }}
                  />
                </div>
                <span className="confidence-value">
                  {Math.round((trace.intent_result?.confidence || 0) * 100)}%
                </span>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Secondary Intent Mappings</span>
              <div className="pill-tags-group">
                {(trace.intent_result?.secondary_intents || []).length > 0 ? (
                  (trace.intent_result.secondary_intents).map((si: string) => (
                    <span key={si} className="pill-tag blue">
                      {si}
                    </span>
                  ))
                ) : (
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                    None classified
                  </span>
                )}
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Classification Justification</span>
              <div className="form-value-box">{trace.intent_result?.reason || 'N/A'}</div>
            </div>
          </>
        )}

        {selectedStepNum === 8 && (
          <>
            <div className="form-section">
              <span className="form-label">Precedence Resolution Strategy Path</span>
              <div className="radio-status-list">
                <div
                  className={`radio-status-item ${
                    trace.asset_context?.resolution_strategy?.startsWith('1') ? 'selected' : ''
                  }`}
                >
                  <div className="radio-dot" />
                  <span>1. EXPLICIT_MENTION (Prefix match)</span>
                </div>
                <div
                  className={`radio-status-item ${
                    trace.asset_context?.resolution_strategy?.startsWith('2') ? 'selected' : ''
                  }`}
                >
                  <div className="radio-dot" />
                  <span>2. SLASH_PARAMETER (Shortcut argument)</span>
                </div>
                <div
                  className={`radio-status-item ${
                    trace.asset_context?.resolution_strategy?.startsWith('3') ? 'selected' : ''
                  }`}
                >
                  <div className="radio-dot" />
                  <span>3. SELECTED_ASSET (UI target selection)</span>
                </div>
                <div
                  className={`radio-status-item ${
                    trace.asset_context?.resolution_strategy?.startsWith('4') ? 'selected' : ''
                  }`}
                >
                  <div className="radio-dot" />
                  <span>4. CONVERSATION_CONTEXT (Historical carryover)</span>
                </div>
                <div
                  className={`radio-status-item ${
                    trace.asset_context?.resolution_strategy?.startsWith('5') ? 'selected' : ''
                  }`}
                >
                  <div className="radio-dot" />
                  <span>5. USER_DEFAULT_ASSET (Fallback)</span>
                </div>
              </div>
            </div>
            <div className="form-grid-2">
              <div className="form-section">
                <span className="form-label">Resolved Asset ID</span>
                <div className="form-value-box">
                  {trace.asset_context?.asset_id ? (
                    <b>{trace.asset_context.asset_id}</b>
                  ) : isClarification ? (
                    <span style={{ color: 'var(--accent-purple)', fontWeight: 700 }}>AMBIGUOUS</span>
                  ) : (
                    'N/A'
                  )}
                </div>
              </div>
              <div className="form-section">
                <span className="form-label">Asset Name</span>
                <div className="form-value-box">
                  {trace.asset_context?.asset_name || (isClarification ? 'Clarification Required' : 'N/A')}
                </div>
              </div>
            </div>
          </>
        )}

        {selectedStepNum === 9 && (
          <>
            <div className={`banner-block ${trace.permissions?.authorized ? 'success' : 'failed'}`}>
              {trace.permissions?.authorized ? (
                <ShieldCheck style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
              ) : (
                <ShieldAlert style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
              )}
              <span className="banner-text">
                {trace.permissions?.authorized
                  ? 'ACCESS PRIVILEGES GRANTED'
                  : 'SECURITY DENIAL: UNPRIVILEGED ACCESS'}
              </span>
            </div>
            <div className="form-section" style={{ marginTop: '10px' }}>
              <span className="form-label">Policy Evaluation Reason</span>
              <div className="form-value-box">{trace.permissions?.reason || 'N/A'}</div>
            </div>
          </>
        )}

        {selectedStepNum === 10 && (
          <>
            <div className="form-section">
              <span className="form-label">Mapped Tool Command ID</span>
              <div className="form-value-box">
                <b>{trace.command?.command_name || 'None mapped'}</b>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Arguments Payload</span>
              <pre>{JSON.stringify(trace.command?.arguments || {}, null, 2)}</pre>
            </div>
          </>
        )}

        {selectedStepNum === 11 && (
          <>
            <div className="form-grid-2">
              <div className="form-section">
                <span className="form-label">Plan Execution Status</span>
                <div className="form-value-box">
                  <b>{(trace.task_plan?.plan_status || 'PENDING').toUpperCase()}</b>
                </div>
              </div>
              <div className="form-section">
                <span className="form-label">Planner Confidence</span>
                <div className="confidence-gauge-container">
                  <div className="confidence-bar">
                    <div
                      className="confidence-fill"
                      style={{ width: `${Math.round((trace.task_plan?.planning_confidence || 0) * 100)}%` }}
                    />
                  </div>
                  <span className="confidence-value">
                    {Math.round((trace.task_plan?.planning_confidence || 0) * 100)}%
                  </span>
                </div>
              </div>
            </div>
            <div className="form-section">
              <span className="form-label">Downstream Execution Itinerary Tasks</span>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                {(trace.task_plan?.execution_plan || []).length > 0 ? (
                  trace.task_plan.execution_plan.map((task: any) => (
                    <div
                      key={task.task_id}
                      style={{
                        border: '1px solid var(--border-clean)',
                        borderRadius: '8px',
                        padding: '12px',
                        background: 'var(--bg-card)',
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          fontSize: '0.8rem',
                          fontWeight: 700,
                          marginBottom: '6px',
                        }}
                      >
                        <span style={{ color: 'var(--accent-blue)', fontFamily: 'var(--font-display)' }}>
                          {task.task_id} ({task.agent})
                        </span>
                        <span
                          className={`pill-tag ${task.priority === 'high' ? 'red' : 'blue'}`}
                          style={{ fontSize: '0.65rem', padding: '2px 6px' }}
                        >
                          {task.priority.toUpperCase()}
                        </span>
                      </div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                        <b>Intent Match:</b> <code>{task.intent}</code>
                      </div>
                      <pre style={{ marginTop: '6px', padding: '8px', fontSize: '0.7rem' }}>
                        {JSON.stringify(task.inputs, null, 2)}
                      </pre>
                    </div>
                  ))
                ) : (
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                    No tasks generated.
                  </span>
                )}
              </div>
            </div>
          </>
        )}

        {selectedStepNum >= 12 && (() => {
          const nodeMeta = ORCHESTRATOR_STEPS[selectedStepNum - 12];
          const nodeTrace = trace.orchestrator_trace?.node_execution_trace?.find(
            (n: any) =>
              n.node === nodeMeta.nodeName ||
              (nodeMeta.nodeName === 'execute_agent' && n.node.startsWith('execute_agent')) ||
              (nodeMeta.nodeName === 'reason_about_context' && n.node === 'retrieval_formatter')
          );

          if (selectedStepNum === 16) {
            const groundedCtx = trace.orchestrator_trace?.grounded_context;
            if (!groundedCtx) {
              return (
                <div className="banner-block failed">
                  <ShieldAlert style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  <span className="banner-text">GROUNDED CONTEXT NOT GENERATED</span>
                </div>
              );
            }
            const success = trace.orchestrator_trace?.execution_status?.build_evidence_package !== 'failed';
            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className={`banner-block ${success ? 'success' : 'failed'}`}>
                  {success ? (
                    <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  ) : (
                    <AlertCircle style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  )}
                  <span className="banner-text">PHASE 6 GROUNDING PACKAGE GENERATED</span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Grounding Confidence Score</span>
                    <div className="confidence-gauge-container">
                      <div className="confidence-bar">
                        <div
                          className="confidence-fill"
                          style={{ width: `${Math.round((groundedCtx.confidence || 0) * 100)}%` }}
                        />
                      </div>
                      <span className="confidence-value">
                        {Math.round((groundedCtx.confidence || 0) * 100)}%
                      </span>
                    </div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Retrieval Completeness</span>
                    <div className="confidence-gauge-container">
                      <div className="confidence-bar">
                        <div
                          className="confidence-fill"
                          style={{ width: `${Math.round((groundedCtx.retrieval_completeness || 0) * 100)}%` }}
                        />
                      </div>
                      <span className="confidence-value">
                        {Math.round((groundedCtx.retrieval_completeness || 0) * 100)}%
                      </span>
                    </div>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Ready for Reasoning</span>
                    <div className="form-value-box">
                      <b>{groundedCtx.ready_for_reasoning ? 'YES (READINESS SATISFIED)' : 'NO (DATA GAP DETECTED)'}</b>
                    </div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Grounding Version</span>
                    <div className="form-value-box">{groundedCtx.version || '1.0.0'}</div>
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Conflicts Detected ({(groundedCtx.conflicts_detected || []).length})</span>
                  <pre>{JSON.stringify(groundedCtx.conflicts_detected || [], null, 2)}</pre>
                </div>

                <div className="form-section">
                  <span className="form-label">Data Gaps Found ({(groundedCtx.data_gaps || []).length})</span>
                  <pre>{JSON.stringify(groundedCtx.data_gaps || [], null, 2)}</pre>
                </div>

                <div className="form-section">
                  <span className="form-label">Retrieval Errors ({(groundedCtx.retrieval_errors || []).length})</span>
                  <pre>{JSON.stringify(groundedCtx.retrieval_errors || [], null, 2)}</pre>
                </div>

                <div className="form-section">
                  <span className="form-label">Grounded Context Package Payload</span>
                  <pre>{JSON.stringify(groundedCtx, null, 2)}</pre>
                </div>
              </div>
            );
          }

          if (selectedStepNum === 17) {
            const reasoningPkg = trace.orchestrator_trace?.reasoning_package;
            if (!reasoningPkg) {
              return (
                <div className="banner-block failed">
                  <ShieldAlert style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  <span className="banner-text">REASONING PACKAGE NOT GENERATED</span>
                </div>
              );
            }

            const ans = reasoningPkg.answer || {};
            const traces = reasoningPkg.reasoning_trace || [];
            const debugInfo = reasoningPkg.debug || {};

            if (ans.reasoning_mode === 'Retrieval') {
              return (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                  <div
                    className="banner-block success"
                    style={{
                      background: 'var(--accent-green-bg)',
                      color: 'var(--accent-green)',
                      borderColor: 'rgba(21, 128, 61, 0.3)',
                    }}
                  >
                    <ShieldCheck style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                    <span className="banner-text">FACTUAL RETRIEVAL SYNTHESIS COMPLETE</span>
                  </div>

                  <div
                    style={{
                      border: '1px solid var(--border-clean)',
                      borderRadius: '8px',
                      padding: '16px',
                      background: 'rgba(0, 0, 0, 0.01)',
                    }}
                  >
                    <p style={{ fontSize: '0.8rem', lineHeight: 1.5, color: 'var(--text-secondary)' }}>
                      <b>Note:</b> Analytical LLM Reasoning was bypassed for this query (routed to{' '}
                      <code>retrieval_formatter</code>). Factual telemetry/logs are formatted directly below:
                    </p>
                  </div>

                  <div className="form-grid-2">
                    <div className="form-section">
                      <span className="form-label">Retrieval Mode</span>
                      <div className="form-value-box">
                        <b>Factual (Zero LLM calls)</b>
                      </div>
                    </div>
                    <div className="form-section">
                      <span className="form-label">Confidence Score</span>
                      <div className="form-value-box">100% (Factual)</div>
                    </div>
                  </div>

                  <div className="form-section">
                    <span className="form-label">Formatted Records Summary Output</span>
                    <pre
                      style={{
                        whiteSpace: 'pre-wrap',
                        fontFamily: 'monospace',
                        fontSize: '0.8rem',
                        background: 'var(--bg-secondary)',
                        padding: '12px',
                        borderRadius: '8px',
                      }}
                    >
                      {ans.summary || 'No records retrieved.'}
                    </pre>
                  </div>

                  <div className="form-section">
                    <span className="form-label">Factual Context Conflicts</span>
                    <pre>{JSON.stringify(ans.unresolved_conflicts || [], null, 2)}</pre>
                  </div>
                </div>
              );
            }

            const subStepMeta = [
              { num: 1, title: 'Context Interpreter' },
              { num: 2, title: 'Strategy Selector' },
              { num: 3, title: 'Prompt Builder' },
              { num: 4, title: 'LLM Executor' },
              { num: 5, title: 'Claim Parser' },
              { num: 6, title: 'Evidence Verifier' },
              { num: 7, title: 'Rec Validator' },
              { num: 8, title: 'Confidence Engine' },
              { num: 9, title: 'Package Builder' },
            ];

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className="banner-block success">
                  <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  <span className="banner-text">PHASE 7 REASONING PACKAGE GENERATED</span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Reasoning Confidence Score</span>
                    <div className="confidence-gauge-container">
                      <div className="confidence-bar">
                        <div
                          className="confidence-fill"
                          style={{ width: `${Math.round((ans.reasoning_confidence || 0) * 100)}%` }}
                        />
                      </div>
                      <span className="confidence-value">
                        {Math.round((ans.reasoning_confidence || 0) * 100)}%
                      </span>
                    </div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Reasoning Mode</span>
                    <div className="form-value-box">
                      <b>{ans.reasoning_mode || 'N/A'}</b>
                    </div>
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Reasoning Pipeline Sub-Steps (Click to Inspect)</span>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '10px', marginTop: '8px' }}>
                    {subStepMeta.map((step) => {
                      const traceItem = traces.find(
                        (t: any) =>
                          t.step.includes(step.title) ||
                          (step.num === 6 && t.step.includes('Verifier')) ||
                          (step.num === 7 && t.step.includes('Validator')) ||
                          (step.num === 8 && t.step.includes('Confidence'))
                      );
                      const status = traceItem ? traceItem.status : 'pending';
                      const duration = traceItem ? `${traceItem.duration_ms}ms` : '0ms';
                      const isSelected = selectedReasoningSubStepNum === step.num;

                      let borderColor = 'var(--border-clean)';
                      let bg = 'var(--bg-card)';
                      let shadow = 'none';

                      if (isSelected) {
                        borderColor = 'var(--accent-blue)';
                        bg = 'var(--accent-blue-bg)';
                        shadow = 'var(--glow-blue)';
                      }

                      let dotColor = 'var(--text-muted)';
                      if (status === 'success') dotColor = 'var(--accent-green)';
                      else if (status === 'failed') dotColor = 'var(--accent-red)';

                      return (
                        <div
                          key={step.num}
                          onClick={() => setSelectedReasoningSubStepNum(step.num)}
                          style={{
                            padding: '10px',
                            border: '1px solid',
                            borderRadius: '8px',
                            cursor: 'pointer',
                            transition: 'all 0.2s',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '4px',
                            borderColor,
                            background: bg,
                            boxShadow: shadow,
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                              {step.num}. {step.title}
                            </span>
                            <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: dotColor }} />
                          </div>
                          <span style={{ fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
                            {duration} | {status.toUpperCase()}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div
                  style={{
                    border: '1px solid var(--border-clean)',
                    borderRadius: '12px',
                    padding: '20px',
                    background: 'var(--bg-primary)',
                  }}
                >
                  <h3
                    style={{
                      fontSize: '0.9rem',
                      fontWeight: 800,
                      borderBottom: '1px solid var(--border-clean)',
                      paddingBottom: '8px',
                      marginBottom: '12px',
                      fontFamily: 'var(--font-display)',
                    }}
                  >
                    Sub-Step {selectedReasoningSubStepNum}: {subStepMeta[selectedReasoningSubStepNum - 1].title}
                  </h3>

                  {selectedReasoningSubStepNum === 1 && (() => {
                    const mode = ans.reasoning_mode || 'UNKNOWN';
                    const allowRecs = mode === 'RCA' || mode.includes('DIAGNOSTIC');
                    const allowHypo = mode === 'RCA' || mode.includes('DIAGNOSTIC');
                    const budget = 20;
                    const maxFnd = 5;
                    return (
                      <>
                        <div className="form-grid-2">
                          <div className="form-section">
                            <span className="form-label">Reasoning Mode</span>
                            <div className="form-value-box">
                              <b>{mode}</b>
                            </div>
                          </div>
                          <div className="form-section">
                            <span className="form-label">Evidence Budget Limit</span>
                            <div className="form-value-box">{budget} items</div>
                          </div>
                        </div>
                        <div className="form-grid-2" style={{ marginTop: '10px' }}>
                          <div className="form-section">
                            <span className="form-label">Allow Recommendations</span>
                            <div className="form-value-box">{allowRecs ? '✅ YES' : '❌ NO'}</div>
                          </div>
                          <div className="form-section">
                            <span className="form-label">Allow Hypotheses</span>
                            <div className="form-value-box">{allowHypo ? '✅ YES' : '❌ NO'}</div>
                          </div>
                        </div>
                        <div className="form-section" style={{ marginTop: '10px' }}>
                          <span className="form-label">Max Target Findings Count</span>
                          <div className="form-value-box">{maxFnd} findings max</div>
                        </div>
                      </>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 2 && (() => {
                    const strategyName = ans.reasoning_mode === 'RCA' ? 'RootCauseStrategy' : 'GenericSummaryStrategy';
                    const templateFile = ans.reasoning_mode === 'RCA' ? 'rca.txt' : 'asset_summary.txt';
                    return (
                      <>
                        <div className="form-section">
                          <span className="form-label">Strategy Mapped</span>
                          <div className="form-value-box">
                            <b>{strategyName}</b>
                          </div>
                        </div>
                        <div className="form-section" style={{ marginTop: '10px' }}>
                          <span className="form-label">Template Path</span>
                          <div className="form-value-box">
                            <code>assistant_api/reasoning/templates/{templateFile}</code>
                          </div>
                        </div>
                      </>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 3 && (() => {
                    const promptText = debugInfo.prompt || '';
                    return (
                      <>
                        <div className="form-section">
                          <span className="form-label">Prompt Character Length</span>
                          <div className="form-value-box">
                            <b>{promptText.length} characters</b>
                          </div>
                        </div>
                        <div className="form-section" style={{ marginTop: '10px' }}>
                          <span className="form-label">Generated Grounded Prompt Sent to LLM</span>
                          <textarea
                            readOnly
                            style={{
                              width: '100%',
                              height: '250px',
                              fontFamily: 'monospace',
                              fontSize: '0.75rem',
                              background: 'var(--bg-card)',
                              border: '1px solid var(--border-clean)',
                              borderRadius: '8px',
                              padding: '12px',
                              marginTop: '6px',
                              resize: 'none',
                              color: 'var(--text-primary)',
                            }}
                            value={promptText}
                          />
                        </div>
                      </>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 4 && (() => {
                    const rawOutput = debugInfo.raw_llm_output || {};
                    return (
                      <div className="form-section">
                        <span className="form-label">Raw Response JSON Payload</span>
                        <pre style={{ maxHeight: '250px', overflowY: 'auto' }}>
                          {JSON.stringify(rawOutput, null, 2)}
                        </pre>
                      </div>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 5 && (() => {
                    const rawOutput = debugInfo.raw_llm_output || {};
                    const rawFindings = rawOutput.findings || [];
                    return (
                      <div className="form-section">
                        <span className="form-label">Raw Extracted Findings ({rawFindings.length})</span>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                          {rawFindings.length > 0 ? (
                            rawFindings.map((f: any, idx: number) => (
                              <div
                                key={idx}
                                style={{
                                  border: '1px solid var(--border-clean)',
                                  borderRadius: '8px',
                                  padding: '10px',
                                  background: 'var(--bg-card)',
                                  fontSize: '0.75rem',
                                }}
                              >
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700 }}>
                                  <span>
                                    {f.finding_id} [{f.finding_type}]
                                  </span>
                                </div>
                                <div style={{ marginTop: '4px', color: 'var(--text-secondary)' }}>{f.statement}</div>
                              </div>
                            ))
                          ) : (
                            <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                              No raw claims found.
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 6 && (() => {
                    const verifiedClaims = debugInfo.verified_claims || [];
                    return (
                      <div className="form-section">
                        <span className="form-label">Evidence-Attributed Verified Claims ({verifiedClaims.length})</span>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                          {verifiedClaims.length > 0 ? (
                            verifiedClaims.map((f: any, idx: number) => (
                              <div
                                key={idx}
                                style={{
                                  border: '1px solid var(--border-clean)',
                                  borderRadius: '8px',
                                  padding: '10px',
                                  background: 'var(--bg-card)',
                                  fontSize: '0.75rem',
                                }}
                              >
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700 }}>
                                  <span style={{ color: 'var(--accent-green)' }}>
                                    {f.finding_id} ({f.finding_type.toUpperCase()})
                                  </span>
                                  <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>
                                    Citations: {(f.evidence_ids || []).join(', ')}
                                  </span>
                                </div>
                                <div style={{ marginTop: '4px', color: 'var(--text-secondary)' }}>{f.statement}</div>
                              </div>
                            ))
                          ) : (
                            <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                              No claims verified.
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 7 && (() => {
                    const recommendations = ans.recommendations || [];
                    return (
                      <div className="form-section">
                        <span className="form-label">Trace-Validated Recommendations ({recommendations.length})</span>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                          {recommendations.length > 0 ? (
                            recommendations.map((r: any, idx: number) => (
                              <div
                                key={idx}
                                style={{
                                  border: '1px solid var(--border-clean)',
                                  borderRadius: '8px',
                                  padding: '10px',
                                  background: 'var(--bg-card)',
                                  fontSize: '0.75rem',
                                }}
                              >
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700 }}>
                                  <span style={{ color: 'var(--accent-purple)' }}>{r.recommendation_id}</span>
                                  <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>
                                    Basis: {(r.basis_finding_ids || []).join(', ')}
                                  </span>
                                </div>
                                <div style={{ marginTop: '4px', color: 'var(--text-secondary)' }}>{r.statement}</div>
                              </div>
                            ))
                          ) : (
                            <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                              No recommendations.
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 8 && (() => {
                    const cc = ans.context_confidence ?? 1.0;
                    const rc = ans.reasoning_confidence ?? 1.0;
                    return (
                      <>
                        <div className="form-grid-2">
                          <div className="form-section">
                            <span className="form-label">Context Confidence Input</span>
                            <div className="form-value-box">{Math.round(cc * 100)}%</div>
                          </div>
                          <div className="form-section">
                            <span className="form-label">Reasoning Confidence Output</span>
                            <div className="form-value-box">
                              <b>{Math.round(rc * 100)}%</b>
                            </div>
                          </div>
                        </div>
                        <div className="form-section" style={{ marginTop: '10px' }}>
                          <span className="form-label">Calculation Rules Evaluated</span>
                          <div
                            style={{
                              fontSize: '0.75rem',
                              color: 'var(--text-secondary)',
                              lineHeight: 1.6,
                              border: '1px solid var(--border-clean)',
                              padding: '12px',
                              borderRadius: '8px',
                              background: 'var(--bg-card)',
                              marginTop: '6px',
                            }}
                          >
                            • Start with **Context Confidence** ({Math.round(cc * 100)}%)
                            <br />
                            • Subtract **0.05** per unsupported/rejected LLM claim
                            <br />
                            • Subtract **0.10** per active telemetry/alarm data conflict
                            <br />• Enforce floor at **0.0** and ceiling at **1.0**
                          </div>
                        </div>
                      </>
                    );
                  })()}

                  {selectedReasoningSubStepNum === 9 && (() => {
                    const limitations = ans.limitations || [];
                    return (
                      <>
                        <div className="form-section">
                          <span className="form-label">Final Synthesized Summary Response</span>
                          <div className="form-value-box" style={{ fontStyle: 'italic' }}>
                            {ans.summary || 'N/A'}
                          </div>
                        </div>
                        <div className="form-section" style={{ marginTop: '10px' }}>
                          <span className="form-label">Limitations and Warnings Proposed ({limitations.length})</span>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', marginTop: '4px' }}>
                            {limitations.length > 0 ? (
                              limitations.map((l: string, idx: number) => (
                                <div
                                  key={idx}
                                  style={{
                                    fontSize: '0.75rem',
                                    color: 'var(--accent-red)',
                                    fontWeight: 600,
                                    padding: '6px 10px',
                                    borderRadius: '6px',
                                    border: '1px solid rgba(185, 28, 28, 0.1)',
                                    background: 'var(--accent-red-bg)',
                                  }}
                                >
                                  • {l}
                                </div>
                              ))
                            ) : (
                              <span
                                style={{
                                  fontStyle: 'italic',
                                  fontSize: '0.8rem',
                                  color: 'var(--accent-green)',
                                  fontWeight: 600,
                                }}
                              >
                                No limitations or warnings triggered.
                              </span>
                            )}
                          </div>
                        </div>
                      </>
                    );
                  })()}
                </div>
              </div>
            );
          }

          if (selectedStepNum === 18) {
            const responsePkg = trace.orchestrator_trace?.response_package;
            if (!responsePkg) {
              return (
                <div className="banner-block failed">
                  <ShieldAlert style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  <span className="banner-text">RESPONSE PACKAGE NOT GENERATED</span>
                </div>
              );
            }

            const answer = responsePkg.answer || '';
            const citations = responsePkg.citations || [];
            const confidence = responsePkg.confidence ?? 0.0;
            const followUps = responsePkg.follow_up_questions || [];
            const visualizations = responsePkg.visualizations || {};
            const panels = visualizations.panels || [];
            const summary = responsePkg.reasoning_summary || 'N/A';

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className="banner-block success">
                  <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  <span className="banner-text">PHASE 8 RESPONSE PACKAGE SYNTHESIZED</span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Composite Confidence Score</span>
                    <div className="confidence-gauge-container">
                      <div className="confidence-bar">
                        <div
                          className="confidence-fill"
                          style={{ width: `${Math.round(confidence * 100)}%` }}
                        />
                      </div>
                      <span className="confidence-value">{Math.round(confidence * 100)}%</span>
                    </div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Reasoning Summary</span>
                    <div className="form-value-box">
                      <b>{summary}</b>
                    </div>
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Synthesized Response Answer</span>
                  <div
                    className="form-value-box markdown-content"
                    style={{ minHeight: '100px', background: 'var(--bg-card)' }}
                    dangerouslySetInnerHTML={{ __html: marked.parse(answer) as string }}
                  />
                </div>

                <div className="form-section">
                  <span className="form-label">Citations Evidence Traceability ({citations.length})</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                    {citations.length > 0 ? (
                      citations.map((cit: any, idx: number) => {
                        const isCitExpanded = expandedLogId === `cit-${idx}`;
                        return (
                          <div
                            key={idx}
                            style={{
                              border: '1px solid var(--border-clean)',
                              borderRadius: '8px',
                              padding: '12px',
                              background: 'var(--bg-card)',
                              cursor: 'pointer',
                            }}
                            onClick={() => setExpandedLogId(isCitExpanded ? null : `cit-${idx}`)}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem', fontWeight: 700 }}>
                              <span style={{ color: 'var(--accent-blue)' }}>
                                {cit.citation_id}: "{cit.statement.substring(0, 50)}
                                {cit.statement.length > 50 ? '...' : ''}"
                              </span>
                              <span className="pill-tag green" style={{ fontSize: '0.65rem' }}>
                                {Math.round(cit.confidence * 100)}% Conf
                              </span>
                            </div>
                            {isCitExpanded && (
                              <div
                                style={{
                                  fontSize: '0.75rem',
                                  color: 'var(--text-secondary)',
                                  marginTop: '8px',
                                  borderTop: '1px solid var(--border-clean)',
                                  paddingTop: '8px',
                                }}
                              >
                                <p style={{ marginBottom: '4px' }}>
                                  <b>Full Statement:</b> {cit.statement}
                                </p>
                                <p style={{ marginBottom: '4px' }}>
                                  <b>Source Agent:</b> <code>{cit.source_agent}</code>
                                </p>
                                <p>
                                  <b>Supporting Evidence IDs:</b>{' '}
                                  {(cit.evidence_ids || []).map((eid: string) => (
                                    <span
                                      key={eid}
                                      className="pill-tag blue"
                                      style={{ fontSize: '0.65rem', padding: '1px 4px', marginRight: '4px' }}
                                    >
                                      {eid}
                                    </span>
                                  ))}
                                </p>
                              </div>
                            )}
                          </div>
                        );
                      })
                    ) : (
                      <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        No citations generated.
                      </span>
                    )}
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Suggested Follow-Up Questions (Click to Ask)</span>
                  <div className="actions-container" style={{ marginTop: '8px' }}>
                    {followUps.length > 0 ? (
                      followUps.map((fu: any, idx: number) => (
                        <button
                          key={idx}
                          className="action-chip"
                          onClick={() => handleSuggestionClick(fu.question)}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            cursor: 'pointer',
                          }}
                        >
                          <HelpCircle style={{ width: '12px', height: '12px' }} />
                          <span>{fu.question}</span>
                        </button>
                      ))
                    ) : (
                      <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        No suggestions.
                      </span>
                    )}
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">
                    UI Layout & Visualization Specifications ({panels.length} panels, Layout:{' '}
                    {visualizations.layout_type || 'single'})
                  </span>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '12px', marginTop: '8px' }}>
                    {panels.length > 0 ? (
                      panels.map((p: any, idx: number) => {
                        const vis = p.chart_spec || {};
                        return (
                          <div
                            key={idx}
                            style={{
                              border: '1px solid var(--border-clean)',
                              borderRadius: '8px',
                              padding: '12px',
                              background: 'var(--bg-card)',
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem', fontWeight: 700, marginBottom: '6px' }}>
                              <span style={{ color: 'var(--accent-purple)', fontFamily: 'var(--font-display)' }}>
                                {vis.title}
                              </span>
                              <span className="pill-tag purple" style={{ fontSize: '0.65rem' }}>
                                {(p.position || 'main').toUpperCase()} ({Math.round((p.weight || 0) * 100)}%)
                              </span>
                            </div>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                              <div>
                                <b>Chart Type:</b> <code style={{ color: 'var(--accent-blue)' }}>{vis.chart_type}</code>
                              </div>
                              <div>
                                <b>Data Source Agent:</b> <code>{vis.data_source_agent}</code>
                              </div>
                              <div>
                                <b>Data Key:</b> <code>{vis.data_key}</code>
                              </div>
                              {vis.x_axis && (
                                <div>
                                  <b>X Axis:</b> <code>{vis.x_axis}</code>
                                </div>
                              )}
                              {vis.y_axis && (
                                <div>
                                  <b>Y Axis:</b> <code>{vis.y_axis}</code>
                                </div>
                              )}
                              {vis.aggregation && (
                                <div>
                                  <b>Aggregation:</b> <code>{vis.aggregation}</code>
                                </div>
                              )}
                              <div>
                                <b>Color Scheme:</b> <code>{vis.color_scheme}</code>
                              </div>
                            </div>
                          </div>
                        );
                      })
                    ) : (
                      <span style={{ fontStyle: 'italic', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        No visualization specs generated.
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          }

          if (selectedStepNum === 19) {
            const validationStatus = trace.orchestrator_trace?.validation_status || 'unknown';
            const warnings = trace.orchestrator_trace?.warnings || [];
            const responsePackage = trace.orchestrator_trace?.response_package || {};
            
            const isSuccess = validationStatus === 'success';
            const isPartial = validationStatus === 'partial_success';
            const statusLabel = isSuccess ? 'VALIDATION SUCCESS' : (isPartial ? 'PARTIAL SUCCESS' : 'VALIDATION FAILED');

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div 
                  className={`banner-block ${isSuccess || isPartial ? 'success' : 'failed'}`}
                  style={isPartial ? { background: '#fffbeb', borderColor: '#fde68a', color: '#b45309' } : {}}
                >
                  {isSuccess ? (
                    <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  ) : isPartial ? (
                    <AlertCircle style={{ width: '20px', height: '20px', color: '#b45309' }} />
                  ) : (
                    <AlertCircle style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  )}
                  <span className="banner-text">{statusLabel}</span>
                </div>

                <div className="form-section">
                  <span className="form-label">Active Warnings Flagged ({warnings.length})</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '6px' }}>
                    {warnings.length > 0 ? (
                      warnings.map((w: string, idx: number) => (
                        <div key={idx} style={{ fontSize: '0.75rem', color: '#b45309', fontWeight: 600, padding: '6px 10px', borderRadius: '6px', border: '1px solid #fde68a', background: '#fffbeb' }}>
                          • {w}
                        </div>
                      ))
                    ) : (
                      <span style={{ fontSize: '0.8rem', color: 'var(--accent-green)', fontWeight: 600, fontStyle: 'italic' }}>
                        No validation warnings or redactions triggered.
                      </span>
                    )}
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Validated Response Package Content</span>
                  <pre style={{ maxHeight: '250px', overflowY: 'auto' }}>
                    {JSON.stringify(responsePackage, null, 2)}
                  </pre>
                </div>
              </div>
            );
          }

          if (selectedStepNum === 20) {
            const auditRecord = trace.orchestrator_trace?.audit_log || {};
            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className="banner-block success">
                  <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  <span className="banner-text">AUDIT TRANSACTION RECORD LOGGED</span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Correlation ID</span>
                    <div className="form-value-box mono" style={{ fontSize: '0.75rem' }}>{auditRecord.correlation_id || 'N/A'}</div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Request ID</span>
                    <div className="form-value-box mono" style={{ fontSize: '0.75rem' }}>{auditRecord.request_id || 'N/A'}</div>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Authenticated Role</span>
                    <div className="form-value-box" style={{ fontSize: '0.75rem' }}><b>{auditRecord.role || 'N/A'}</b></div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">User ID</span>
                    <div className="form-value-box mono" style={{ fontSize: '0.75rem' }}>{auditRecord.user_id || 'N/A'}</div>
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Complete Audit Log Record</span>
                  <pre style={{ maxHeight: '250px', overflowY: 'auto' }}>
                    {JSON.stringify(auditRecord, null, 2)}
                  </pre>
                </div>
              </div>
            );
          }

          if (selectedStepNum === 21) {
            const deliveryPayload = trace.orchestrator_trace?.delivery_payload || {};
            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className="banner-block success">
                  <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  <span className="banner-text">PHASE 9 PACKAGED DELIVERY PAYLOAD READY</span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Response Schema Version</span>
                    <div className="form-value-box" style={{ fontSize: '0.75rem' }}><b>Version {deliveryPayload.response_version || '1.0'}</b></div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Delivery Status</span>
                    <div className="form-value-box" style={{ fontSize: '0.75rem', textTransform: 'uppercase' }}><b>{deliveryPayload.status || 'SUCCESS'}</b></div>
                  </div>
                </div>

                <div className="form-section">
                  <span className="form-label">Final Serialized delivery_payload</span>
                  <pre style={{ maxHeight: '350px', overflowY: 'auto' }}>
                    {JSON.stringify(deliveryPayload, null, 2)}
                  </pre>
                </div>
              </div>
            );
          }

          if (selectedStepNum === 22) {
            const delivery = trace.orchestrator_trace?.delivery_payload || activeRequestData.delivery_payload || {};
            const answer = delivery.payload?.answer || delivery.answer || '';
            const citations = delivery.payload?.citations || delivery.citations || [];
            const followUps = delivery.payload?.follow_up_questions || delivery.follow_up_questions || [];
            const visuals = delivery.payload?.visualizations || delivery.visualizations || {};
            const panels = visuals.panels || [];
            const recommendations = delivery.payload?.recommendations || delivery.recommendations || [];
            const hasDelivery = !!delivery && (!!answer || panels.length > 0);

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                <div className={`banner-block ${hasDelivery ? 'success' : 'failed'}`}>
                  {hasDelivery ? (
                    <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                  ) : (
                    <AlertCircle style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                  )}
                  <span className="banner-text">
                    {hasDelivery ? 'PHASE 9 PAYLOAD RENDERED IN UI-FE' : 'FE OUTPUT NOT YET RECEIVED'}
                  </span>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Panels Rendered</span>
                    <div className="form-value-box"><b>{panels.length} widget(s)</b></div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Follow-Up Questions</span>
                    <div className="form-value-box"><b>{followUps.length} suggestion(s)</b></div>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-section">
                    <span className="form-label">Citations Displayed</span>
                    <div className="form-value-box"><b>{citations.length} source(s)</b></div>
                  </div>
                  <div className="form-section">
                    <span className="form-label">Recommendations Checklist</span>
                    <div className="form-value-box"><b>{recommendations.length} item(s)</b></div>
                  </div>
                </div>

                {answer && (
                  <div className="form-section">
                    <span className="form-label">Rendered Answer Markdown (preview)</span>
                    <div
                      className="form-value-box markdown-content"
                      style={{ minHeight: '80px', background: 'var(--bg-card)', fontSize: '0.8rem', maxHeight: '200px', overflowY: 'auto' }}
                      dangerouslySetInnerHTML={{ __html: (marked.parse(answer.substring(0, 800) + (answer.length > 800 ? '…' : ''))) as string }}
                    />
                  </div>
                )}

                {panels.length > 0 && (
                  <div className="form-section">
                    <span className="form-label">Rendered Widgets</span>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                      {panels.map((p: any, idx: number) => (
                        <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem', padding: '8px 10px', border: '1px solid var(--border-clean)', borderRadius: '8px', background: 'var(--bg-card)' }}>
                          <span style={{ fontWeight: 700, color: 'var(--text-primary)' }}>{p.title || p.id}</span>
                          <span className="pill-tag purple" style={{ fontSize: '0.65rem' }}>{(p.widget_type || 'unknown').replace('_', ' ').toUpperCase()}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {followUps.length > 0 && (
                  <div className="form-section">
                    <span className="form-label">Follow-Up Suggestions Displayed</span>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '6px' }}>
                      {followUps.map((fu: any, idx: number) => (
                        <div key={idx} style={{ fontSize: '0.8rem', color: 'var(--accent-purple)', padding: '6px 10px', border: '1px solid rgba(124,58,237,0.2)', borderRadius: '20px', background: 'rgba(124,58,237,0.04)', display: 'inline-flex', alignItems: 'center', gap: '6px', width: 'fit-content' }}>
                          <HelpCircle style={{ width: '12px', height: '12px' }} />
                          {fu.question}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          }

          // generic steps 12-21
          const isNodeExecuted = !!nodeTrace;
          return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
              <div className={`banner-block ${isNodeExecuted ? (nodeTrace.status === 'SUCCESS' ? 'success' : 'failed') : 'failed'}`}>
                {isNodeExecuted && nodeTrace.status === 'SUCCESS' ? (
                  <CheckCircle style={{ width: '20px', height: '20px', color: 'var(--accent-green)' }} />
                ) : (
                  <AlertCircle style={{ width: '20px', height: '20px', color: 'var(--accent-red)' }} />
                )}
                <span className="banner-text">
                  NODE: {nodeMeta.title.toUpperCase()} ({nodeTrace?.status || 'NOT EXECUTED'})
                </span>
              </div>

              {isNodeExecuted && (
                <div className="form-section">
                  <span className="form-label">Node Output Payload</span>
                  <pre>{JSON.stringify(nodeTrace.output || nodeTrace.error || {}, null, 2)}</pre>
                </div>
              )}

              {nodeMeta.nodeName === 'execute_agent' && isNodeExecuted && nodeTrace.output && nodeTrace.output.raw_results && (
                <div className="form-section">
                  <span className="form-label">Executed API Sub-tasks</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
                    {Object.keys(nodeTrace.output.raw_results).map((taskKey) => {
                      const task = nodeTrace.output.raw_results[taskKey];
                      const isTaskSuccess = task.status === 'SUCCESS';
                      return (
                        <div
                          key={taskKey}
                          style={{
                            border: '1px solid var(--border-clean)',
                            borderRadius: '8px',
                            padding: '12px',
                            background: 'var(--bg-card)',
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem', fontWeight: 700 }}>
                            <span style={{ color: 'var(--text-primary)' }}>{taskKey.toUpperCase()}</span>
                            <span className={`network-status-badge ${isTaskSuccess ? 'success' : 'failed'}`}>
                              {task.status}
                            </span>
                          </div>
                          <pre style={{ marginTop: '8px', fontSize: '0.7rem' }}>
                            {JSON.stringify(task.data || task.error || {}, null, 2)}
                          </pre>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          );
        })()}

        {/* Collapsible raw step JSON */}
        <div
          className="raw-json-trigger"
          onClick={() => {
            const isJsonExpanded = expandedLogId === `raw-step-${selectedStepNum}`;
            setExpandedLogId(isJsonExpanded ? null : `raw-step-${selectedStepNum}`);
          }}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', cursor: 'pointer', marginTop: '12px' }}
        >
          <Code style={{ width: '12px', height: '12px' }} />
          <span>Inspect Raw Step JSON payload</span>
        </div>
        {expandedLogId === `raw-step-${selectedStepNum}` && (
          <pre style={{ marginTop: '10px' }}>
            {JSON.stringify(
              (() => {
                if (selectedStepNum <= 11) {
                  return trace;
                }
        const stepMeta = ORCHESTRATOR_STEPS.find((s) => s.num === selectedStepNum);
                return (
                  stepMeta?.nodeName === 'fe_output'
                    ? { message: 'FE Output: payload rendered in React UI-FE (no backend node JSON available)', delivery: trace.orchestrator_trace?.delivery_payload || activeRequestData.delivery_payload }
                    : (
                      trace.orchestrator_trace?.node_execution_trace?.find(
                        (n: any) =>
                          n.node === stepMeta?.nodeName ||
                          (stepMeta?.nodeName === 'execute_agent' && n.node.startsWith('execute_agent')) ||
                          (stepMeta?.nodeName === 'reason_about_context' && n.node === 'retrieval_formatter')
                      ) || { message: 'Node executed successfully in LangGraph loop.' }
                    )
                );
              })(),
              null,
              2
            )}
          </pre>
        )}
      </div>
    );
  };

  const renderTraceConsole = () => {
    const orderedSteps = [
      { id: 'input_routing', label: 'Input Router' },
      { id: 'parsers', label: 'Query Parsers' },
      { id: 'session_resolver', label: 'Session Context Resolver' },
      { id: 'entity_resolution', label: 'Entity & Time Resolver' },
      { id: 'intent_detection', label: 'Intent Detection Service' },
      { id: 'asset_resolver', label: 'Asset Resolver' },
      { id: 'permission_resolver', label: 'Permission Guard' },
      { id: 'command_resolver', label: 'Command Resolver' },
      { id: 'task_planner', label: 'Task Planner' },
      
      // Workers
      { id: 'agent_asset_agent', label: 'Worker: Asset Agent' },
      { id: 'agent_alarm_agent', label: 'Worker: Alarm Agent' },
      { id: 'agent_trend_agent', label: 'Worker: Trend Agent' },
      { id: 'agent_document_agent', label: 'Worker: Document Agent' },
      { id: 'agent_failure_agent', label: 'Worker: Failure Agent' },
      { id: 'agent_maintenance_agent', label: 'Worker: Maintenance Agent' },
      
      // LangGraph nodes
      { id: 'node_validate_request', label: 'Validate Request Node' },
      { id: 'node_bind_parameters', label: 'Bind Parameters Node' },
      { id: 'node_join_results', label: 'Join Results Node' },
      { id: 'node_build_grounded_context', label: 'Package Grounded Context Node' },
      { id: 'node_reason_about_context', label: 'Reason About Context Node' },
      { id: 'node_retrieval_formatter', label: 'Retrieval Formatter Node' },
      { id: 'node_answer_synthesizer', label: 'Answer Synthesizer Node' },
      { id: 'node_validate_delivery', label: 'Response Validator Node' },
      { id: 'node_audit_delivery', label: 'Audit Logger Node' },
      { id: 'node_compose_delivery', label: 'Compose Delivery Node' }
    ];

    const stepsToDisplay = orderedSteps.filter((step) => {
      const data = streamTrace[step.id];
      return data && (data.status === 'running' || data.status === 'completed' || data.status === 'failed');
    });

    if (stepsToDisplay.length === 0) {
      return (
        <div className="console-line">
          <span className="console-prompt">▶</span> Processing Query...
        </div>
      );
    }

    return (
      <div className="console-tree-box">
        <div className="console-line header-row">
          <span className="console-prompt">▶</span> Processing Query
        </div>
        
        {stepsToDisplay.map((step, idx) => {
          const data = streamTrace[step.id];
          const isLast = idx === stepsToDisplay.length - 1;
          const branchChar = isLast ? '└──' : '├──';
          const pipeChar = isLast ? '   ' : '│  ';

          return (
            <div key={step.id} className="console-step-group">
              <div className="console-line step-header-row">
                <span className="console-branch">{branchChar}</span>{' '}
                <span className="console-step-title">{data.label}</span>
              </div>
              
              {data.status === 'running' && (
                <div className="console-line step-detail-row">
                  <span className="console-pipe">{pipeChar}</span>
                  <span className="console-status-running">⟳</span>{' '}
                  <span className="console-detail-text">
                    {data.details[data.details.length - 1] || 'Executing...'}
                  </span>
                </div>
              )}

              {data.status === 'completed' && (
                <>
                  {data.details.map((detail, dIdx) => (
                    <div key={dIdx} className="console-line step-detail-row">
                      <span className="console-pipe">{pipeChar}</span>
                      <span className="console-status-success">✓</span>{' '}
                      <span className="console-detail-text">{detail}</span>
                    </div>
                  ))}
                  {data.details.length === 0 && (
                    <div className="console-line step-detail-row">
                      <span className="console-pipe">{pipeChar}</span>
                      <span className="console-status-success">✓</span>{' '}
                      <span className="console-detail-text">Completed</span>
                    </div>
                  )}
                </>
              )}

              {data.status === 'failed' && (
                <div className="console-line step-detail-row">
                  <span className="console-pipe">{pipeChar}</span>
                  <span className="console-status-failed">✗</span>{' '}
                  <span className="console-detail-text">
                    {data.details[0] || 'Execution failed'}
                  </span>
                </div>
              )}
              
              {!isLast && (
                <div className="console-line spacing-row">
                  <span className="console-pipe">│</span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* ── Stepper Header ── */}
      <header className="stepper-header">
        <div className="logo-section">
          <Cpu className="logo-icon" style={{ width: '20px', height: '20px' }} />
          <h1>ADVAIT Assistant</h1>
        </div>

        <div className="stepper-steps">
          <div className="stepper-step complete">
            <span className="step-status">COMPLETE</span>
            <span className="step-label">1. Session Profile</span>
            <span className="step-desc">{profile.name}</span>
            <Check className="step-check-icon" />
          </div>
          <div
            className={`stepper-step ${
              activeRequestData
                ? activeRequestData.status === 'clarification_needed'
                  ? 'blocked'
                  : 'complete'
                : 'current'
            }`}
          >
            <span className="step-status">
              {activeRequestData
                ? activeRequestData.status === 'clarification_needed'
                  ? 'AMBIGUOUS'
                  : 'COMPLETE'
                : 'CURRENT'}
            </span>
            <span className="step-label">2. Target Asset</span>
            <span className="step-desc">
              {activeRequestData?.resolved_asset_id ||
                (activeRequestData?.status === 'clarification_needed'
                  ? 'Ambiguous input'
                  : 'Pending resolution')}
            </span>
            {activeRequestData && <Check className="step-check-icon" />}
          </div>
          <div
            className={`stepper-step ${
              activeRequestData
                ? activeRequestData.pipeline_trace?.status === 'blocked_by_permissions'
                  ? 'blocked'
                  : 'complete'
                : 'pending'
            }`}
          >
            <span className="step-status">
              {activeRequestData
                ? activeRequestData.pipeline_trace?.status === 'blocked_by_permissions'
                  ? 'BLOCKED'
                  : 'COMPLETE'
                : 'PENDING'}
            </span>
            <span className="step-label">3. Intent Detected</span>
            <span className="step-desc">
              {activeRequestData?.primary_intent || 'Pending detection'}
            </span>
            {activeRequestData && <Check className="step-check-icon" />}
          </div>
        </div>

        <div className="header-profile-select">
          <label htmlFor="profile-select">Profile:</label>
          <select id="profile-select" value={profile.token} onChange={handleProfileChange}>
            {PROFILES.map((p) => (
              <option key={p.token} value={p.token}>
                {p.name} ({p.role})
              </option>
            ))}
          </select>
        </div>
      </header>

      {/* ── Main Layout Container ── */}
      <div className="main-container">
        {/* ── Left Sidebar (Step Tracker) ── */}
        <div
          className={`left-panel${isLeftCollapsed ? ' collapsed' : ''}`}
          style={isLeftCollapsed ? {} : { width: `${leftWidth}px`, minWidth: `${leftWidth}px` }}
        >
          <div className="panel-heading">
            <h3>
              {selectedStepNum <= 11
                ? 'Pre-Orchestration'
                : selectedStepNum <= 17
                ? 'LangGraph Orchestration'
                : selectedStepNum <= 21
                ? 'Phase 8–9 Processing'
                : 'FE Output'}
            </h3>
            <p>
              {selectedStepNum <= 11
                ? 'Verify intermediate contextual variables and constraints parsed prior to downstream handoff.'
                : selectedStepNum <= 17
                ? 'LangGraph node execution: agents, grounding, and AI reasoning pipeline.'
                : selectedStepNum <= 21
                ? 'Response validation, audit logging, and delivery packaging.'
                : 'Phase 9 payload received and rendered by the React UI-FE layer.'}
            </p>
          </div>

          <div className="steps-list">
            {stepsToRender.map((step) => {
              const isActive = selectedStepNum === step.num;
              const statusClass = getStepStatusClass(step.num);
              const SECTION_DIVIDERS: Record<number, string> = {
                1:  'Pre-Orchestration  ·  Steps 1–11',
                12: 'LangGraph Orchestration  ·  Steps 12–17',
                18: 'Phase 8–9 Processing  ·  Steps 18–21',
                22: 'FE Output Render  ·  Step 22',
              };
              const sectionLabel = SECTION_DIVIDERS[step.num];

              return (
                <div key={step.num}>
                  {sectionLabel && (
                    <div style={{
                      fontSize: '0.62rem',
                      fontWeight: 700,
                      letterSpacing: '0.07em',
                      textTransform: 'uppercase',
                      color: 'var(--text-muted)',
                      padding: '12px 12px 4px 12px',
                      borderTop: step.num !== 1 ? '1px solid var(--border-clean)' : 'none',
                      marginTop: step.num !== 1 ? '6px' : '0'
                    }}>
                      {sectionLabel}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedStepNum(step.num)}
                    className={`sidebar-step-item ${isActive ? 'active' : ''} ${statusClass}`}
                    style={{ width: '100%', border: 'none', background: 'transparent', display: 'flex', textAlign: 'left' }}
                  >
                    <div className="step-circle">{step.num}</div>
                    <div className="step-info">
                      <span className="step-title">{step.title}</span>
                      <span className="step-badge-mini">{step.desc}</span>
                    </div>
                  </button>
                </div>
              );
            })}
          </div>

          <div className="left-footer">
            <div className="progress-label-row">
              <span>Pipeline Progress</span>
              <span>{getProgressPercentage()}% Complete</span>
            </div>
            <div className="progress-container">
              <div className="progress-fill" style={{ width: `${getProgressPercentage()}%` }} />
            </div>
            <div className="footer-nav-buttons">
              <button
                className="footer-btn"
                disabled={selectedStepNum <= 1}
                onClick={() => setSelectedStepNum((p) => p - 1)}
              >
                <ChevronLeft style={{ width: '14px', height: '14px' }} />
                <span>Previous Step</span>
              </button>
              <button
                className="footer-btn"
                disabled={selectedStepNum >= stepsToRender[stepsToRender.length - 1]?.num}
                onClick={() => setSelectedStepNum((p) => p + 1)}
              >
                <span>Next Step</span>
                <ChevronRight style={{ width: '14px', height: '14px' }} />
              </button>
            </div>
          </div>
        </div>

        {/* ── Left Divider Resizer ── */}
        <div
          className="panel-resizer"
          ref={leftResizerRef}
          onMouseDown={handleLeftResizerMouseDown}
          style={{ width: '6px', background: 'transparent', cursor: 'col-resize', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 5 }}
        >
          <div style={{ width: '1px', height: '100%', background: 'var(--border-clean)', position: 'absolute' }} />
          <button
            className="resizer-toggle-btn"
            onClick={() => setIsLeftCollapsed(c => !c)}
            title={isLeftCollapsed ? 'Expand left panel' : 'Collapse left panel'}
          >
            <ChevronRight style={{ width: '10px', height: '10px', transform: isLeftCollapsed ? 'none' : 'rotate(180deg)', transition: 'transform 0.25s' }} />
          </button>
        </div>

        {/* ── Center Panel (Inspector & Traffic) ── */}
        <div className="center-panel">
          <div className="center-tabs">
            <button
              className={`tab-btn ${activeTab === 'inspector' ? 'active' : ''}`}
              onClick={() => setActiveTab('inspector')}
            >
              Step Inspector
            </button>
            <button
              className={`tab-btn ${activeTab === 'network' ? 'active' : ''}`}
              onClick={() => setActiveTab('network')}
            >
              Network Traffic
            </button>
            <button
              className={`tab-btn ${activeTab === 'output' ? 'active' : ''}`}
              onClick={() => setActiveTab('output')}
              style={{ display: 'flex', alignItems: 'center', gap: '5px' }}
            >
              <Eye style={{ width: '13px', height: '13px' }} />
              Output View
              {activeCenterViewMessage && (
                <span style={{ background: 'var(--accent-purple)', color: '#fff', borderRadius: '99px', fontSize: '0.6rem', fontWeight: 800, padding: '1px 6px', marginLeft: '2px' }}>1</span>
              )}
            </button>
          </div>

          {activeTab === 'inspector' && (
            <div className="inspector-content-area">
              {!activeRequestData ? (
                <div className="empty-inspector-state">
                  <ClipboardList style={{ width: '48px', height: '48px', color: 'var(--text-muted)' }} />
                  <h3>No Trace Loaded</h3>
                  <p>
                    Enter a query in the chat panel to execute the Pre-Orchestration Pipeline and inspect intermediate
                    results.
                  </p>
                </div>
              ) : (
                renderStepDetailContent()
              )}
            </div>
          )}

          {activeTab === 'network' && (
            <div className="inspector-content-area">
              {networkLogs.length === 0 ? (
                <div className="empty-inspector-state">
                  <Network style={{ width: '48px', height: '48px', color: 'var(--text-muted)' }} />
                  <h3>No API Requests Recorded</h3>
                  <p>Autocomplete fetches and chat submissions will be tracked here in real-time.</p>
                </div>
              ) : (
                <div className="network-log-list">
                  {networkLogs.map((log) => {
                    const isExpanded = expandedLogId === log.id;
                    const success = log.status < 400;
                    return (
                      <div key={log.id} className="network-log-card">
                        <button
                          type="button"
                          className="network-log-header-row"
                          onClick={() => setExpandedLogId(isExpanded ? null : log.id)}
                          style={{ border: 'none', background: 'transparent', width: '100%', textAlign: 'left' }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center' }}>
                            <span className={`network-method-badge ${log.method.toLowerCase()}`}>
                              {log.method}
                            </span>
                            <span style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>{log.url}</span>
                          </div>
                          <span
                            className={`network-status-badge ${success ? 'success' : 'failed'}`}
                          >
                            {log.status}
                          </span>
                        </button>
                        {isExpanded && (
                          <div className="network-log-details" style={{ display: 'block' }}>
                            {log.requestBody && (
                              <div className="network-detail-section">
                                <div className="network-detail-title">Request Body</div>
                                <pre>{JSON.stringify(log.requestBody, null, 2)}</pre>
                              </div>
                            )}
                            <div className="network-detail-section">
                              <div className="network-detail-title">Response Content</div>
                              <pre>{JSON.stringify(log.responseBody || 'No content.', null, 2)}</pre>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {activeTab === 'output' && (
            <div className="inspector-content-area">
              {!activeCenterViewMessage ? (
                <div className="empty-inspector-state">
                  <Eye style={{ width: '48px', height: '48px', color: 'var(--text-muted)' }} />
                  <h3>No Output Selected</h3>
                  <p>Click <strong>View in Output Panel</strong> on any assistant response in the chat to display it here.</p>
                </div>
              ) : (
                <div className="output-panel-container">
                  <div className="output-panel-header">
                    <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <Eye style={{ width: '13px', height: '13px', color: 'var(--accent-purple)' }} />
                      Output Panel — {activeCenterViewMessage.timestamp?.toLocaleTimeString?.() ?? ''}
                    </span>
                    <button className="output-panel-close-btn" onClick={() => setActiveCenterViewMessage(null)} title="Close output panel">
                      <X style={{ width: '14px', height: '14px' }} />
                    </button>
                  </div>
                  <div className="output-panel-content">
                    <ResponseRenderer
                      payload={activeCenterViewMessage.responsePayload}
                      isClarificationResolved={activeCenterViewMessage.isClarificationResolved}
                      onClarificationSubmit={handleClarificationSubmit}
                      onSuggestionClick={(q: string) => submitQuery(q)}
                    />
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* ── Right Divider Resizer ── */}
        <div
          className="panel-resizer"
          ref={rightResizerRef}
          onMouseDown={handleRightResizerMouseDown}
          style={{ width: '6px', background: 'transparent', cursor: 'col-resize', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 5 }}
        >
          <div style={{ width: '1px', height: '100%', background: 'var(--border-clean)', position: 'absolute' }} />
          <button
            className="resizer-toggle-btn"
            onClick={() => setIsRightCollapsed(c => !c)}
            title={isRightCollapsed ? 'Expand right panel' : 'Collapse right panel'}
          >
            <ChevronLeft style={{ width: '10px', height: '10px', transform: isRightCollapsed ? 'none' : 'rotate(180deg)', transition: 'transform 0.25s' }} />
          </button>
        </div>

        {/* ── Right Panel (Chat Pane) ── */}
        <div
          className={`right-panel${isRightCollapsed ? ' collapsed' : ''}`}
          style={isRightCollapsed ? {} : { width: `${rightWidth}px`, minWidth: `${rightWidth}px` }}
        >
          <div className="chat-header">
            <div className="chat-agent-info">
              <div className="agent-avatar">AD</div>
              <div className="agent-name-stack">
                <h4>{profile.name}</h4>
                <span>Active Conversation Session</span>
              </div>
            </div>
            <button
              onClick={() => {
                clearChat();
                setActiveRequestData(null);
              }}
              style={{
                background: 'transparent',
                border: 'none',
                color: 'var(--text-muted)',
                cursor: 'pointer',
                fontSize: '0.75rem',
                fontWeight: 600
              }}
            >
              Clear
            </button>
          </div>

          <div className="chat-history" ref={chatHistoryRef}>
            {messages.map((msg) => {
              const isAssistant = msg.role === 'assistant';
              return (
                <div key={msg.id} className={`message ${msg.role}`}>
                  {isAssistant && msg.responsePayload ? (
                    <div className="message-bubble">
                      <ResponseRenderer
                        payload={msg.responsePayload}
                        isClarificationResolved={msg.isClarificationResolved}
                        onClarificationSubmit={handleClarificationSubmit}
                        onSuggestionClick={(q) => submitQuery(q)}
                      />
                    </div>
                  ) : (
                    <div className="message-bubble">{msg.content}</div>
                  )}
                  <div className="message-meta">
                    <span>{msg.timestamp.toLocaleTimeString()}</span>
                    {isAssistant && msg.responsePayload && (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            if (activeRequestData?.request_id === msg.id) {
                              setActiveTab('inspector');
                            } else {
                              console.log('Reloading historical trace:', msg.id);
                            }
                          }}
                          className="message-clickable-indicator"
                          style={{ background: 'transparent', border: 'none' }}
                        >
                          <Terminal style={{ width: '12px', height: '12px' }} />
                          <span>Inspect Trace</span>
                        </button>
                        <button
                          type="button"
                          className="view-output-btn"
                          onClick={() => {
                            setActiveCenterViewMessage(msg);
                            setActiveTab('output');
                          }}
                        >
                          <Eye style={{ width: '10px', height: '10px' }} />
                          View in Output Panel
                        </button>
                      </>
                    )}
                  </div>
                </div>
              );
            })}

            {isTyping && (
              <div className="message assistant">
                <div className="live-thinking-bubble stream-console">
                  <div className="live-thinking-header">
                    <Brain className="live-thinking-spinner" style={{ width: '14px', height: '14px' }} />
                    <span>ADVAIT E2E Pipeline Syncing...</span>
                  </div>
                  <div className="console-wrapper">
                    {renderTraceConsole()}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Chat input panel */}
          <div className="input-panel">
            {dropdownOpen && dropdownItems.length > 0 && (
              <div className="autocomplete-dropdown" style={{ display: 'block', bottom: '100%', left: 0, width: '100%' }}>
                {dropdownItems.map((item, idx) => {
                  const isSelected = idx === dropdownIndex;
                  return (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => selectDropdownItem(item)}
                      className={`dropdown-item ${isSelected ? 'selected' : ''}`}
                      style={{ border: 'none', width: '100%', textAlign: 'left' }}
                    >
                      {dropdownType === 'slash' ? (
                        <>
                          <span className="item-label">{item.command}</span>
                          <span className="item-meta">{item.description}</span>
                        </>
                      ) : (
                        <>
                          <span className="item-label">{item.label}</span>
                          <span className="item-meta">
                            {item.asset_type} (Unit: {item.unit_id})
                          </span>
                        </>
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            <div className="suggestion-links">
              <button
                type="button"
                className="suggestion-link"
                style={{ background: 'transparent', border: 'none', textAlign: 'left' }}
                onClick={() => handleSuggestionClick('Why did @Compressor-1 trip yesterday?')}
              >
                <CornerDownRight style={{ width: '12px', height: '12px' }} />
                <span>Try: "Why did @Compressor-1 trip yesterday?"</span>
              </button>
              <button
                type="button"
                className="suggestion-link"
                style={{ background: 'transparent', border: 'none', textAlign: 'left' }}
                onClick={() => handleSuggestionClick('/alarms list active alarms')}
              >
                <CornerDownRight style={{ width: '12px', height: '12px' }} />
                <span>Try: "/alarms list active alarms"</span>
              </button>
            </div>

            <div className="input-container">
              <textarea
                ref={queryInputRef}
                value={queryVal}
                placeholder="Ask a question or type / command..."
                onChange={(e) => handleInputChange(e.target.value)}
                onKeyDown={handleInputKeyDown}
                rows={1}
              />
              <div className="input-actions">
                <button
                  type="button"
                  className="add-attachment-btn"
                  title="Add mention (@)"
                  onClick={triggerAttachmentMenu}
                >
                  <Plus style={{ width: '16px', height: '16px' }} />
                </button>
                <button
                  type="button"
                  className="send-btn"
                  onClick={() => submitQuery(queryVal, null, pendingClarificationId)}
                  disabled={isTyping}
                >
                  <span>Send</span>
                  <ArrowUpRight style={{ width: '14px', height: '14px' }} />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
