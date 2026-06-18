
const API_BASE_URL = 'http://localhost:8000';

export const sendChatMessage = async (
  message: string,
  token: string,
  sessionId: string,
  conversationId: string,
  selectedAssetId?: string | null,
  clarificationId?: string | null,
  answers?: Record<string, any> | null
): Promise<any> => {
  const payload: any = {
    message,
    session_id: sessionId,
    conversation_id: conversationId,
    selected_asset_id: selectedAssetId || null,
  };

  if (clarificationId) {
    payload.clarification_id = clarificationId;
    payload.answers = answers || {};
  }

  const response = await fetch(`${API_BASE_URL}/assistant/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new Error(errorData?.detail?.message || 'Failed to communicate with assistant API');
  }

  return response.json();
};

export const sendChatMessageStream = async (
  message: string,
  token: string,
  sessionId: string,
  conversationId: string,
  selectedAssetId?: string | null,
  clarificationId?: string | null,
  answers?: Record<string, any> | null
): Promise<ReadableStream<Uint8Array>> => {
  const payload: any = {
    message,
    session_id: sessionId,
    conversation_id: conversationId,
    selected_asset_id: selectedAssetId || null,
  };

  if (clarificationId) {
    payload.clarification_id = clarificationId;
    payload.answers = answers || {};
  }

  const response = await fetch(`${API_BASE_URL}/assistant/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new Error(errorData?.detail?.message || 'Failed to communicate with assistant API');
  }

  if (!response.body) {
    throw new Error('No response stream returned from API');
  }

  return response.body;
};
