import { create } from 'zustand';
import type { AssistantResponse, ExecutionTrace } from '../types';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  responsePayload?: AssistantResponse;
  timestamp: Date;
  
  // Phase 3.5 Clarification Lock
  isClarificationResolved?: boolean;
}

interface AppState {
  // Session State
  sessionId: string | null;
  conversationId: string | null;
  userId: string | null;
  token: string | null;
  
  // Chat State
  messages: ChatMessage[];
  isTyping: boolean;
  
  // Context State
  activeAssetId: string | null;
  pendingClarificationId: string | null;
  
  // Trace State
  currentTrace: ExecutionTrace[] | null;
  
  // Actions
  setSession: (sessionData: { sessionId: string; token: string; userId: string; conversationId: string }) => void;
  addMessage: (message: ChatMessage) => void;
  setTyping: (isTyping: boolean) => void;
  setActiveAssetId: (assetId: string | null) => void;
  setPendingClarificationId: (id: string | null) => void;
  resolveClarification: (clarificationId: string, answers?: Record<string, any>) => void;
  setCurrentTrace: (trace: ExecutionTrace[] | null) => void;
  clearChat: () => void;
}

export const useAppStore = create<AppState>((set) => ({
  // Initial State
  sessionId: null,
  conversationId: null,
  userId: null,
  token: null,
  messages: [],
  isTyping: false,
  activeAssetId: null,
  pendingClarificationId: null,
  currentTrace: null,

  // Actions
  setSession: (sessionData) => set({ ...sessionData }),
  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
  setTyping: (isTyping) => set({ isTyping }),
  setActiveAssetId: (assetId) => set({ activeAssetId: assetId }),
  setPendingClarificationId: (id) => set({ pendingClarificationId: id }),
  resolveClarification: (clarificationId, answers) => set((state) => ({
    pendingClarificationId: null,
    messages: state.messages.map((msg) => 
      msg.responsePayload?.clarification_id === clarificationId
        ? { 
            ...msg, 
            isClarificationResolved: true,
            responsePayload: msg.responsePayload ? {
              ...msg.responsePayload,
              answers: answers || msg.responsePayload.answers
            } : undefined
          }
        : msg
    )
  })),
  setCurrentTrace: (trace) => set({ currentTrace: trace }),
  clearChat: () => set({ messages: [], currentTrace: null, pendingClarificationId: null }),
}));
