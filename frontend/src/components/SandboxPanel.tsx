import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  connectSandboxTerminalApi,
  detectSandboxProjectApi,
  getSandboxHistoryApi,
  getSandboxToolchainsApi,
  PendingActionResult,
  proposeSandboxRunApi,
  SandboxDetection,
  SandboxProposal,
  SandboxRunRecord,
  SandboxTerminalConnection,
  SandboxToolchain,
} from '../api/backend';
import { useI18n } from '../i18n';
import SandboxTerminal, { SandboxTerminalIo } from './SandboxTerminal';

interface SandboxPanelProps {
  projectId: number;
  onClose: () => void;
  onFilesChanged?: () => void;
}

type TerminalStatus = 'connecting' | 'running' | 'stopping' | 'done' | 'closed';

interface TerminalState {
  actionId: number;
  connection: SandboxTerminalConnection;
  command: string[];
  pty: string | null;
  status: TerminalStatus;
  error: string | null;
  sawOutput: boolean;
  exitCode: number | null;
}

interface RecordFallback {
  actionId: number;
  language: string;
  action: string;
  command: string[];
}

const buildSandboxRecord = (
  result: PendingActionResult,
  fallback: RecordFallback
): SandboxRunRecord => ({
  id: typeof result.history_id === 'number' ? result.history_id : fallback.actionId,
  language: typeof result.language === 'string' ? result.language : fallback.language,
  action: typeof result.action === 'string' ? result.action : fallback.action,
  command: Array.isArray(result.command)
    ? (result.command as string[])
    : fallback.command,
  status: result.ok
    ? 'ok'
    : result.status === 'timeout'
      ? 'timeout'
      : result.status === 'blocked'
        ? 'blocked'
        : 'failed',
  exit_code: typeof result.exit_code === 'number' ? result.exit_code : null,
  stdout: typeof result.stdout === 'string' ? result.stdout : '',
  stderr: typeof result.stderr === 'string' ? result.stderr : String(result.message || ''),
  truncated: Boolean(result.truncated),
  duration_ms: typeof result.duration_ms === 'number' ? result.duration_ms : 0,
  created_at:
    typeof result.created_at === 'string' ? result.created_at : new Date().toISOString(),
});

const SandboxPanel: React.FC<SandboxPanelProps> = ({
  projectId,
  onClose,
  onFilesChanged,
}) => {
  const { t } = useI18n();
  const [toolchains, setToolchains] = useState<Record<string, SandboxToolchain>>({});
  const [detection, setDetection] = useState<SandboxDetection>({ languages: {}, build_files: [] });
  const [history, setHistory] = useState<SandboxRunRecord[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [language, setLanguage] = useState<string>('python');
  const [action, setAction] = useState<'compile' | 'run' | 'test'>('run');
  const [file, setFile] = useState<string>('');
  const [timeoutSec, setTimeoutSec] = useState<number>(30);
  const [proposing, setProposing] = useState<boolean>(false);
  const [proposal, setProposal] = useState<SandboxProposal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<SandboxRunRecord | null>(null);
  const [terminal, setTerminal] = useState<TerminalState | null>(null);

  const terminalIoRef = useRef<SandboxTerminalIo>({ writer: null, buffer: [] });
  const terminalConnectionRef = useRef<SandboxTerminalConnection | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [tc, det, runs] = await Promise.all([
        getSandboxToolchainsApi(projectId),
        detectSandboxProjectApi(projectId),
        getSandboxHistoryApi(projectId),
      ]);
      setToolchains(tc);
      setDetection(det);
      setHistory(runs);
      const detectedLanguages = Object.keys(det.languages);
      setLanguage((current) =>
        detectedLanguages.includes(current) ? current : detectedLanguages[0] || 'python'
      );
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : t('sandbox.load_error'));
    } finally {
      setLoading(false);
    }
  }, [projectId, t]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    return () => {
      const connection = terminalConnectionRef.current;
      if (connection) {
        connection.stop();
        connection.close();
      }
    };
  }, []);

  const fileOptions = useMemo(() => detection.languages[language] || [], [detection, language]);

  useEffect(() => {
    setFile((current) => (fileOptions.includes(current) ? current : fileOptions[0] || ''));
  }, [fileOptions]);

  const terminalActive =
    terminal !== null &&
    (terminal.status === 'connecting' ||
      terminal.status === 'running' ||
      terminal.status === 'stopping');
  const busy = proposing || terminalActive;
  const proposalAction =
    typeof proposal?.pending_action?.arguments?.action === 'string'
      ? (proposal.pending_action.arguments.action as string)
      : action;

  const appendTerminalText = useCallback((text: string) => {
    if (!text) return;
    const io = terminalIoRef.current;
    if (io.writer) {
      io.writer(text);
    } else {
      io.buffer.push(text);
    }
  }, []);

  const clearTerminalView = useCallback(() => {
    const connection = terminalConnectionRef.current;
    if (connection) {
      connection.close();
    }
    terminalConnectionRef.current = null;
    terminalIoRef.current.writer = null;
    terminalIoRef.current.buffer = [];
    setTerminal(null);
  }, []);

  const handlePropose = async () => {
    setError(null);
    setLastResult(null);
    if (terminal && !terminalActive) {
      clearTerminalView();
    }
    setProposing(true);
    try {
      const result = await proposeSandboxRunApi(projectId, {
        language,
        action,
        file: file || undefined,
        timeout: timeoutSec,
      });
      if (result.status === 'blocked') {
        setProposal(null);
        setError(result.error || t('sandbox.blocked'));
        return;
      }
      setProposal(result);
      window.dispatchEvent(new Event('localforge:pending-changed'));
    } catch (err) {
      setProposal(null);
      setError(err instanceof Error ? err.message : t('sandbox.load_error'));
    } finally {
      setProposing(false);
    }
  };

  const handleStartTerminal = () => {
    if (!proposal?.action_id) return;
    const actionId = proposal.action_id;
    const command = proposal.command || [];
    const fallback: RecordFallback = {
      actionId,
      language,
      action: proposalAction,
      command,
    };
    setError(null);
    setLastResult(null);
    if (terminal && !terminalActive) {
      clearTerminalView();
    }
    setProposal(null);
    window.dispatchEvent(new Event('localforge:pending-changed'));
    const io = terminalIoRef.current;
    io.writer = null;
    io.buffer = [];

    let finished = false;
    let opened = false;
    let sawOutput = false;
    let lastServerError: string | null = null;
    let connection: SandboxTerminalConnection;
    try {
      connection = connectSandboxTerminalApi(
        projectId,
        actionId,
        (event) => {
          if (event.type === 'meta') {
            opened = true;
            window.dispatchEvent(new Event('localforge:pending-changed'));
            setTerminal((prev) =>
              prev && prev.actionId === actionId
                ? {
                    ...prev,
                    pty: event.pty || null,
                    status: prev.status === 'stopping' ? 'stopping' : 'running',
                  }
                : prev
            );
          } else if (event.type === 'stdout' || event.type === 'stderr') {
            if (event.text) sawOutput = true;
            appendTerminalText(event.text);
          } else if (event.type === 'error') {
            lastServerError = event.error;
            setTerminal((prev) =>
              prev && prev.actionId === actionId ? { ...prev, error: event.error } : prev
            );
          } else if (event.type === 'done') {
            finished = true;
            const record = buildSandboxRecord(event.result, fallback);
            setTerminal((prev) =>
              prev && prev.actionId === actionId
                ? {
                    ...prev,
                    status: 'done',
                    sawOutput,
                    exitCode: record.exit_code,
                  }
                : prev
            );
            setLastResult(record);
            setHistory((prev) => [record, ...prev]);
            window.dispatchEvent(new Event('localforge:pending-changed'));
            onFilesChanged?.();
          }
        },
        () => {
          if (finished) return;
          const message =
            lastServerError ||
            (opened ? t('sandbox.terminal_disconnected') : t('sandbox.terminal_connect_failed'));
          setTerminal((prev) =>
            prev && prev.actionId === actionId
              ? { ...prev, status: 'closed', error: prev.error || message }
              : prev
          );
          window.dispatchEvent(new Event('localforge:pending-changed'));
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : t('sandbox.load_error'));
      return;
    }

    terminalConnectionRef.current = connection;
    setTerminal({
      actionId,
      connection,
      command: fallback.command,
      pty: null,
      status: 'connecting',
      error: null,
      sawOutput: false,
      exitCode: null,
    });
  };

  const handleStopTerminal = () => {
    if (!terminal || !terminalActive) return;
    terminal.connection.stop();
    setTerminal((prev) => (prev ? { ...prev, status: 'stopping' } : prev));
  };

  const handleCloseTerminalView = () => {
    clearTerminalView();
  };

  const requiresFile = action !== 'test' || language === 'python' || language === 'kotlin';

  const terminalStatusLabel = terminal
    ? terminal.status === 'connecting'
      ? t('sandbox.terminal_connecting')
      : terminal.status === 'running'
        ? t('sandbox.terminal_running')
        : terminal.status === 'stopping'
          ? t('sandbox.terminal_stopping')
          : terminal.status === 'done'
            ? t('sandbox.terminal_done')
            : t('sandbox.terminal_closed')
    : '';

  return (
    <div
      className="modal-overlay settings-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={t('sandbox.title')}
    >
      <div className="settings-modal sandbox-modal">
        <div className="settings-header">
          <div>
            <h2>{t('sandbox.title')}</h2>
            <p className="settings-subtitle">{t('sandbox.desc')}</p>
          </div>
          <button
            type="button"
            className="settings-close-btn"
            onClick={onClose}
            disabled={proposing}
            aria-label={t('sandbox.close')}
            title={t('sandbox.close')}
          >
            ✕
          </button>
        </div>

        <div className="settings-body">
          {loadError && <p className="form-error">{loadError}</p>}
          {loading && <p className="settings-loading">{t('settings.loading')}</p>}

          <section className="settings-section">
            <h3>{t('sandbox.toolchains_title')}</h3>
            <div className="sandbox-toolchains">
              {Object.entries(toolchains).map(([key, info]) => (
                <span
                  key={key}
                  className={`sandbox-chip ${info.available ? 'ready' : 'missing'}`}
                  title={Object.entries(info.binaries)
                    .map(([bin, path]) => `${bin}: ${path || '—'}`)
                    .join('\n')}
                >
                  {info.label}: {info.available ? t('sandbox.available') : t('sandbox.missing')}
                </span>
              ))}
            </div>
            {toolchains.python?.available && (
              <p className="field-hint">
                {toolchains.python.source === 'project'
                  ? t('sandbox.python_project_env')
                  : t('sandbox.python_localforge_env')}
                : {toolchains.python.binaries.python || '—'}
              </p>
            )}
            {detection.build_files.length > 0 && (
              <p className="field-hint">
                {t('sandbox.detected_title')}: {detection.build_files.join(', ')}
              </p>
            )}
          </section>

          <section className="settings-section">
            <div className="sandbox-form-grid">
              <label className="form-field">
                <span>{t('sandbox.language')}</span>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  disabled={busy}
                >
                  {Object.entries(toolchains).map(([key, info]) => (
                    <option key={key} value={key}>
                      {info.label} {info.available ? '✓' : '·'}
                    </option>
                  ))}
                </select>
              </label>

              <label className="form-field">
                <span>{t('sandbox.action')}</span>
                <select
                  value={action}
                  onChange={(e) => setAction(e.target.value as 'compile' | 'run' | 'test')}
                  disabled={busy}
                >
                  <option value="compile">{t('sandbox.action_compile')}</option>
                  <option value="run">{t('sandbox.action_run')}</option>
                  <option value="test">{t('sandbox.action_test')}</option>
                </select>
              </label>

              {requiresFile && (
                <label className="form-field">
                  <span>{t('sandbox.file')}</span>
                  <select
                    value={file}
                    onChange={(e) => setFile(e.target.value)}
                    disabled={busy || fileOptions.length === 0}
                  >
                    {fileOptions.length === 0 && <option value="">{t('sandbox.no_file')}</option>}
                    {fileOptions.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <label className="form-field">
                <span>{t('sandbox.timeout')}</span>
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={timeoutSec}
                  onChange={(e) => setTimeoutSec(Number(e.target.value))}
                  disabled={busy}
                />
              </label>
            </div>

            <p className="field-hint">{t('sandbox.action_hint')}</p>

            <div className="settings-actions">
              <button
                type="button"
                className="btn-primary"
                onClick={() => {
                  void handlePropose();
                }}
                disabled={busy || loading}
              >
                {proposing ? t('sandbox.proposing') : t('sandbox.propose')}
              </button>
            </div>

            {error && <p className="form-error">{error}</p>}

            {proposal && (
              <div className="sandbox-proposal">
                <h4>{t('sandbox.proposal_title')}</h4>
                <p className="field-hint">{t('sandbox.proposal_note')}</p>
                <pre className="sandbox-command">$ {proposal.command.join(' ')}</pre>
                <p className="field-hint">{t('sandbox.proposal_terminal_hint')}</p>
                <div className="settings-actions">
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={handleStartTerminal}
                    disabled={busy}
                    title={t('sandbox.terminal_desc')}
                  >
                    {t('sandbox.run_terminal')}
                  </button>
                </div>
              </div>
            )}

            {terminal && (
              <div className="sandbox-terminal">
                <div className="sandbox-terminal-header">
                  <div>
                    <strong>{t('sandbox.terminal_title')}</strong>
                    <span className="sandbox-terminal-status">
                      {' · '}
                      {terminalStatusLabel}
                      {terminal.pty ? ` · ${terminal.pty}` : ''}
                    </span>
                  </div>
                  <div className="sandbox-terminal-actions">
                    {terminalActive ? (
                      <button
                        type="button"
                        className="btn-danger"
                        onClick={handleStopTerminal}
                        disabled={terminal.status === 'stopping'}
                      >
                        {terminal.status === 'stopping'
                          ? t('sandbox.terminal_stopping')
                          : t('sandbox.terminal_stop')}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={handleCloseTerminalView}
                      >
                        {t('sandbox.terminal_close')}
                      </button>
                    )}
                  </div>
                </div>
                <p className="field-hint">{t('sandbox.terminal_desc')}</p>
                <SandboxTerminal
                  io={terminalIoRef.current}
                  disabled={!terminalActive}
                  onInput={(data) => terminalConnectionRef.current?.sendInput(data)}
                  onResize={(cols, rows) => terminalConnectionRef.current?.resize(cols, rows)}
                />
                {terminal.error && <p className="form-error">{terminal.error}</p>}
                {terminal.status === 'done' && !terminal.sawOutput && !terminal.error && (
                  <p className="field-hint sandbox-terminal-note">
                    {t('sandbox.terminal_no_output', { code: terminal.exitCode ?? '—' })}
                  </p>
                )}
              </div>
            )}

            {lastResult && (
              <div className={`sandbox-result ${lastResult.status}`}>
                <strong>{t('sandbox.output_title')}</strong>
                <p className="sandbox-result-meta">
                  {t('sandbox.exit_code')}: {lastResult.exit_code ?? '—'} ·{' '}
                  {t('sandbox.duration')}: {lastResult.duration_ms} ms · {lastResult.status}
                </p>
                {lastResult.stdout && (
                  <>
                    <span className="sandbox-output-label">{t('sandbox.stdout')}</span>
                    <pre className="sandbox-output">{lastResult.stdout}</pre>
                  </>
                )}
                {lastResult.stderr && (
                  <>
                    <span className="sandbox-output-label">{t('sandbox.stderr')}</span>
                    <pre className="sandbox-output error">{lastResult.stderr}</pre>
                  </>
                )}
                {!lastResult.stdout && !lastResult.stderr && (
                  <p className="sandbox-no-output">{t('sandbox.no_output')}</p>
                )}
              </div>
            )}
          </section>

          <section className="settings-section">
            <h3>{t('sandbox.history_title')}</h3>
            {history.length === 0 ? (
              <p className="settings-empty">{t('sandbox.history_empty')}</p>
            ) : (
              <ul className="sandbox-history">
                {history.map((run) => (
                  <li key={`${run.id}-${run.created_at}`} className={`sandbox-history-item ${run.status}`}>
                    <div className="sandbox-history-top">
                      <code>$ {(run.command || []).join(' ')}</code>
                      <span className="sandbox-run-status">
                        {run.status} · {run.exit_code ?? '—'} · {run.duration_ms} ms
                      </span>
                    </div>
                    {(run.stdout || run.stderr) && (
                      <div className="sandbox-history-outputs">
                        {run.stdout && <pre className="sandbox-output">{run.stdout}</pre>}
                        {run.stderr && <pre className="sandbox-output error">{run.stderr}</pre>}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};

export default SandboxPanel;
