import React, { useCallback, useState, useEffect, useRef } from 'react';
import {
  sendChatQueryApi,
  sendChatQueryStreamApi,
  sendClipboardApi,
  listAgentModelsApi,
  getPendingActionsApi,
  approvePendingActionApi,
  rejectPendingActionApi,
  AgentModelsInfo,
  AgentAction,
  ChatStreamMetrics,
  PendingAction,
} from '../api/backend';
import { useI18n } from '../i18n';

interface ChatInterfaceProps {
  projectId: number;
  attachedFiles: string[];
  defaultLocalAi?: string;
  onRemoveAttachment: (filename: string) => void;
  onFilesChanged?: () => void;
}

type ChatSender = 'you' | 'clipboard' | 'ai';

interface ChatMessage {
  sender: ChatSender;
  text: string;
  actions?: AgentAction[];
  metrics?: ChatStreamMetrics;
}

const ChatInterface: React.FC<ChatInterfaceProps> = ({
  projectId,
  attachedFiles,
  defaultLocalAi = '',
  onRemoveAttachment,
  onFilesChanged,
}) => {
  const { t } = useI18n();
  const [query, setQuery] = useState<string>('');
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [agents, setAgents] = useState<AgentModelsInfo[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<string>('');
  const [modelsLoading, setModelsLoading] = useState<boolean>(false);
  const [modelsError, setModelsError] = useState<string | null>(null);

  const [pendingActions, setPendingActions] = useState<PendingAction[]>([]);
  const [pendingBusyId, setPendingBusyId] = useState<number | null>(null);
  const [pendingError, setPendingError] = useState<string | null>(null);
  const [pendingStatus, setPendingStatus] = useState<string | null>(null);
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null);
  const [streamingEnabled, setStreamingEnabled] = useState<boolean>(false);

  const historyRef = useRef<HTMLDivElement>(null);
  const defaultLocalAiRef = useRef(defaultLocalAi);
  defaultLocalAiRef.current = defaultLocalAi;

  const refreshPendingActions = useCallback(async () => {
    try {
      const pending = await getPendingActionsApi(projectId);
      setPendingActions(pending);
    } catch (err) {
      setPendingError(err instanceof Error ? err.message : t('chat.pending_loading_error'));
    }
  }, [projectId, t]);

  useEffect(() => {
    setPendingActions([]);
    setPendingError(null);
    setPendingStatus(null);
    void refreshPendingActions();
  }, [refreshPendingActions]);

  useEffect(() => {
    const handlePendingChanged = () => {
      void refreshPendingActions();
    };
    window.addEventListener('localforge:pending-changed', handlePendingChanged);
    return () => window.removeEventListener('localforge:pending-changed', handlePendingChanged);
  }, [refreshPendingActions]);

  useEffect(() => {
    let cancelled = false;

    const loadModels = async () => {
      setModelsLoading(true);
      setModelsError(null);
      try {
        const data = await listAgentModelsApi();
        if (cancelled) return;

        setAgents(data.agents);

        const options = data.agents.flatMap((agent) =>
          agent.models.map((m) => `${agent.engine}::${m.id}`)
        );
        const preferred = defaultLocalAiRef.current;
        const initial = preferred && options.includes(preferred) ? preferred : options[0];
        if (initial) {
          setSelectedAgent(initial);
        }

        const errors = data.agents
          .filter((agent) => !agent.available && agent.error)
          .map((agent) => `${agent.name || agent.engine}: ${agent.error}`);
        if (errors.length > 0) {
          setModelsError(errors.join(' | '));
        }
      } catch (err) {
        if (!cancelled) {
          setModelsError(err instanceof Error ? err.message : t('chat.models_load_error'));
        }
      } finally {
        if (!cancelled) {
          setModelsLoading(false);
        }
      }
    };

    loadModels();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Applica subito l'AI locale predefinita scelta nelle impostazioni, se disponibile.
  useEffect(() => {
    if (!defaultLocalAi) return;
    const options = agents.flatMap((agent) =>
      agent.models.map((m) => `${agent.engine}::${m.id}`)
    );
    if (options.includes(defaultLocalAi)) {
      setSelectedAgent(defaultLocalAi);
    }
  }, [defaultLocalAi, agents]);

  // Chat al contrario: l'ultimo messaggio (in alto) resta vicino alla textarea
  useEffect(() => {
    if (historyRef.current) {
      historyRef.current.scrollTop = 0;
    }
  }, [chatHistory.length, isLoading]);

  const hasModels = agents.some((agent) => agent.models.length > 0);

  const selectedAgentInfo = agents.find(
    (agent) => selectedAgent.indexOf(`${agent.engine}::`) === 0
  );
  const isCloudAgentSelected =
    selectedAgent.startsWith('cloud:')
    || selectedAgent.startsWith('plugin:')
    || selectedAgentInfo?.kind === 'cloud'
    || selectedAgentInfo?.kind === 'plugin';

  const parseSelectedAgent = (): { engine?: string; model?: string } => {
    const separatorIndex = selectedAgent.indexOf('::');
    if (separatorIndex === -1) return {};
    return {
      engine: selectedAgent.slice(0, separatorIndex),
      model: selectedAgent.slice(separatorIndex + 2),
    };
  };

  const handleChatSubmit = async () => {
    const trimmedQuery = query.trim();
    if (!trimmedQuery || isLoading) return;

    setIsLoading(true);
    setError(null);
    setCopyFeedback(null);
    setChatHistory((prev) => [...prev, { sender: 'you', text: trimmedQuery }]);

    try {
      const { engine, model } = parseSelectedAgent();
      if (streamingEnabled) {
        const aiIndex = chatHistory.length + 1;
        setChatHistory((prev) => [...prev, { sender: 'ai', text: '' }]);
        await sendChatQueryStreamApi(
          projectId,
          trimmedQuery,
          attachedFiles,
          engine,
          model,
          (event) => {
            if (event.type === 'token') {
              setChatHistory((prev) =>
                prev.map((msg, idx) =>
                  idx === aiIndex ? { ...msg, text: msg.text + event.content } : msg
                )
              );
            } else if (event.type === 'done') {
              setChatHistory((prev) =>
                prev.map((msg, idx) =>
                  idx === aiIndex ? { ...msg, metrics: event.metrics } : msg
                )
              );
            } else if (event.type === 'error') {
              setError(t('chat.stream_error', { message: event.error }));
            }
          }
        );
        setChatHistory((prev) =>
          prev.map((msg, idx) =>
            idx === aiIndex && !msg.text && !msg.metrics
              ? { ...msg, text: t('chat.error_chat') }
              : msg
          )
        );
      } else {
        const data = await sendChatQueryApi(
          projectId,
          trimmedQuery,
          attachedFiles,
          engine,
          model
        );
        setChatHistory((prev) => [
          ...prev,
          { sender: 'ai', text: data.response, actions: data.actions },
        ]);
        if (data.pending_actions && data.pending_actions.length > 0) {
          await refreshPendingActions();
        }
        if (data.actions && data.actions.some((action) => action.ok && !action.pending)) {
          onFilesChanged?.();
        }
      }
      setQuery('');
    } catch (err) {
      setError(err instanceof Error ? err.message : t('chat.error_chat'));
    } finally {
      setIsLoading(false);
    }
  };

  const handleClipboardSubmit = async () => {
    if (isLoading) return;

    setIsLoading(true);
    setError(null);
    setCopyFeedback(null);

    try {
      const clipboardText = (await navigator.clipboard.readText()).trim();
      if (!clipboardText) {
        setError(t('fb.clipboard_empty'));
        return;
      }

      setChatHistory((prev) => [...prev, { sender: 'clipboard', text: clipboardText }]);
      const data = await sendClipboardApi(projectId, clipboardText);
      setChatHistory((prev) => [
        ...prev,
        { sender: 'ai', text: data.response, actions: data.actions },
      ]);
      if (data.pending_actions && data.pending_actions.length > 0) {
        await refreshPendingActions();
      }
      if (data.actions && data.actions.some((action) => action.ok && !action.pending)) {
        onFilesChanged?.();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t('chat.error_clipboard'));
    } finally {
      setIsLoading(false);
    }
  };

  const handleApprovePending = async (action: PendingAction) => {
    if (pendingBusyId !== null) return;
    setPendingBusyId(action.id);
    setPendingError(null);
    setPendingStatus(null);
    try {
      const response = await approvePendingActionApi(projectId, action.id);
      setPendingActions((prev) => prev.filter((item) => item.id !== action.id));
      const message = response.result?.message || t('chat.pending_executed');
      setPendingStatus(
        response.status === 'approved'
          ? t('chat.pending_approved', { summary: action.summary, message })
          : t('chat.pending_failed', { message })
      );
      onFilesChanged?.();
    } catch (err) {
      setPendingError(
        err instanceof Error ? err.message : t('chat.pending_approve_error')
      );
    } finally {
      setPendingBusyId(null);
    }
  };

  const handleRejectPending = async (action: PendingAction) => {
    if (pendingBusyId !== null) return;
    setPendingBusyId(action.id);
    setPendingError(null);
    setPendingStatus(null);
    try {
      await rejectPendingActionApi(projectId, action.id);
      setPendingActions((prev) => prev.filter((item) => item.id !== action.id));
      setPendingStatus(t('chat.pending_rejected', { summary: action.summary }));
    } catch (err) {
      setPendingError(
        err instanceof Error ? err.message : t('chat.pending_reject_error')
      );
    } finally {
      setPendingBusyId(null);
    }
  };

  const renderDiff = (diff: string) =>
    diff.split('\n').map((line, index) => {
      let className = 'diff-line';
      if (line.startsWith('+++') || line.startsWith('---')) {
        className += ' file';
      } else if (line.startsWith('@@')) {
        className += ' hunk';
      } else if (line.startsWith('+')) {
        className += ' add';
      } else if (line.startsWith('-')) {
        className += ' del';
      }
      return (
        <span key={index} className={className}>
          {line}
          {'\n'}
        </span>
      );
    });

  const senderLabel = (sender: ChatSender): string => {
    if (sender === 'you') return t('chat.sender_you');
    if (sender === 'clipboard') return t('chat.sender_clipboard');
    return 'AI';
  };

  const handleCopyChat = async () => {
    if (chatHistory.length === 0) return;
    const chatText = chatHistory
      .map((msg) => {
        const actionLines = (msg.actions || []).map((action) => {
          const state = action.pending
            ? t('chat.copy_state_pending')
            : action.ok
              ? t('chat.copy_state_ok')
              : t('chat.copy_state_error');
          return `  [${state}] ${action.tool}${action.filename ? ` → ${action.filename}` : ''}`;
        });
        return [`${senderLabel(msg.sender)}: ${msg.text}`, ...actionLines].join('\n');
      })
      .join('\n\n');
    try {
      await navigator.clipboard.writeText(chatText);
      setCopyFeedback(t('chat.copy_feedback_ok'));
    } catch (err) {
      setCopyFeedback(
        err instanceof Error
          ? t('chat.copy_feedback_err', { message: err.message })
          : t('chat.copy_feedback_err_generic')
      );
    }
  };

  const reversedHistory = [...chatHistory].reverse();

  return (
    <div className="chat-interface">
      <h2>{t('chat.title')}</h2>

      <textarea
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && e.shiftKey) {
            e.preventDefault();
            if (!isLoading && query.trim()) {
              void handleChatSubmit();
            }
          }
        }}
        placeholder={t('chat.placeholder')}
        disabled={isLoading}
        rows={4}
        style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical' }}
      />

      <div
        style={{
          display: 'flex',
          gap: '8px',
          marginTop: '8px',
          marginBottom: '10px',
          flexWrap: 'wrap',
          alignItems: 'center',
        }}
      >
        <button type="button" onClick={handleChatSubmit} disabled={isLoading}>
          {isLoading ? t('chat.wait') : t('chat.send')}
        </button>
        <button type="button" onClick={handleClipboardSubmit} disabled={isLoading}>
          {t('chat.paste')}
        </button>
        <button
          type="button"
          onClick={() => {
            void handleCopyChat();
          }}
          disabled={chatHistory.length === 0}
          title={t('chat.copy_title')}
        >
          {t('chat.copy')}
        </button>

        <label
          style={{ display: 'flex', alignItems: 'center', gap: '4px' }}
          title={t('chat.streaming_hint')}
        >
          <input
            type="checkbox"
            checked={streamingEnabled}
            onChange={(e) => setStreamingEnabled(e.target.checked)}
            disabled={isLoading}
          />
          <span>{t('chat.streaming')}</span>
        </label>

        <label style={{ display: 'flex', alignItems: 'center', gap: '4px', marginLeft: 'auto' }}>
          <span>{t('chat.model')}</span>
          <select
            value={selectedAgent}
            onChange={(e) => setSelectedAgent(e.target.value)}
            disabled={isLoading || modelsLoading || !hasModels}
          >
            {modelsLoading && <option value="">{t('chat.models_loading')}</option>}
            {!modelsLoading && !hasModels && (
              <option value="">{t('chat.no_models')}</option>
            )}
            {agents.map(
              (agent) =>
                agent.models.length > 0 && (
                  <optgroup
                    key={agent.engine}
                    label={
                      agent.name ||
                      (agent.engine === 'ollama'
                        ? 'Ollama'
                        : agent.engine === 'magnitude'
                          ? 'Magnitude'
                          : agent.engine)
                    }
                  >
                    {agent.models.map((model) => {
                      const value = `${agent.engine}::${model.id}`;
                      return (
                        <option key={value} value={value}>
                          {model.label}
                        </option>
                      );
                    })}
                  </optgroup>
                )
            )}
          </select>
        </label>
      </div>

      {isCloudAgentSelected && (
        <div className="cloud-privacy-warning" role="alert">
          <span className="cloud-privacy-warning-icon" aria-hidden="true">⚠️</span>
          <div>
            <strong>{t('chat.cloud_privacy_title')}</strong>
            <p>{t('chat.cloud_privacy_warning')}</p>
          </div>
        </div>
      )}

      {modelsError && (
        <p style={{ color: '#b36b00', fontSize: '0.9em', marginTop: 0 }}>{modelsError}</p>
      )}

      {copyFeedback && <p className="chat-copy-feedback">{copyFeedback}</p>}

      {error && <p className="chat-error">{error}</p>}

      {pendingActions.length > 0 && (
        <div className="pending-panel">
          <div className="pending-panel-header">
            <h3>{t('chat.pending_title')}</h3>
            <span className="pending-count">{pendingActions.length}</span>
          </div>
          {pendingError && <p className="chat-error">{pendingError}</p>}
          {pendingStatus && <p className="file-status">{pendingStatus}</p>}
          <div className="pending-list">
            {pendingActions.map((action) => (
              <div key={action.id} className="pending-card">
                <div className="pending-card-top">
                  <div className="pending-card-title">
                    <span className="pending-tool">{action.tool}</span>
                    {action.filename && (
                      <code className="pending-filename">{action.filename}</code>
                    )}
                  </div>
                  <div className="pending-buttons">
                    <button
                      type="button"
                      className="pending-approve"
                      onClick={() => { void handleApprovePending(action); }}
                      disabled={pendingBusyId !== null}
                    >
                      {pendingBusyId === action.id ? '...' : t('chat.approve')}
                    </button>
                    <button
                      type="button"
                      className="pending-reject"
                      onClick={() => { void handleRejectPending(action); }}
                      disabled={pendingBusyId !== null}
                    >
                      {t('chat.reject')}
                    </button>
                  </div>
                </div>
                <p className="pending-summary">{action.summary}</p>
                {action.diff && <pre className="pending-diff">{renderDiff(action.diff)}</pre>}
              </div>
            ))}
          </div>
        </div>
      )}

      {pendingStatus && pendingActions.length === 0 && (
        <p className="file-status">{pendingStatus}</p>
      )}

      <div className="chat-history" ref={historyRef}>
        <div className="chat-messages">
          {isLoading && (
            <div className="message ai loading">{t('chat.loading_reply')}</div>
          )}

          {reversedHistory.map((msg, index) => (
            <div
              key={chatHistory.length - 1 - index}
              className={`message ${msg.sender}`}
            >
              <strong>{senderLabel(msg.sender)}:</strong> {msg.text}
              {msg.metrics && (
                <div className="chat-stream-metrics">
                  {t('chat.stream_metrics', {
                    tps: msg.metrics.tokens_per_second ?? '—',
                    elapsed: msg.metrics.elapsed_ms ?? '—',
                    chunks: msg.metrics.chunks ?? msg.metrics.eval_count ?? '—',
                  })}
                </div>
              )}
              {msg.actions && msg.actions.length > 0 && (
                <div className="message-actions">
                  {msg.actions.map((action, actionIndex) => (
                    <div
                      key={actionIndex}
                      className={`message-action ${
                        action.pending ? 'pending' : action.ok ? 'ok' : 'fail'
                      }`}
                      title={action.message}
                    >
                      {action.pending ? '⏳' : action.ok ? '✓' : '✗'} {action.tool}
                      {action.filename ? ` → ${action.filename}` : ''}
                      {action.pending ? t('chat.pending_badge') : ''}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}

          {chatHistory.length === 0 && !isLoading && (
            <p className="chat-empty">{t('chat.empty')}</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default ChatInterface;
