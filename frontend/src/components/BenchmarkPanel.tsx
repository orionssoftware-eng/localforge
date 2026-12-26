import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AgentModelsInfo,
  BenchmarkHardware,
  BenchmarkRun,
  clearBenchmarkRunsApi,
  getBenchmarkHardwareApi,
  listBenchmarkRunsApi,
  runBenchmarkApi,
} from '../api/backend';
import { useI18n } from '../i18n';

interface BenchmarkPanelProps {
  agents: AgentModelsInfo[];
}

const BenchmarkPanel: React.FC<BenchmarkPanelProps> = ({ agents }) => {
  const { t } = useI18n();
  const [hardware, setHardware] = useState<BenchmarkHardware | null>(null);
  const [hardwareLoading, setHardwareLoading] = useState<boolean>(true);
  const [hardwareError, setHardwareError] = useState<string | null>(null);

  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [runsLoading, setRunsLoading] = useState<boolean>(true);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [prompt, setPrompt] = useState<string>('');
  const [maxTokens, setMaxTokens] = useState<number>(128);

  const [running, setRunning] = useState<boolean>(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [clearing, setClearing] = useState<boolean>(false);

  const options = useMemo(
    () =>
      agents.flatMap((agent) =>
        agent.models.map((m) => ({
          value: `${agent.engine}::${m.id}`,
          label: `${agent.name || agent.engine}: ${m.label}`,
        }))
      ),
    [agents]
  );

  useEffect(() => {
    if (!selectedModel && options.length > 0) {
      setSelectedModel(options[0].value);
    }
  }, [options, selectedModel]);

  const loadHardwareAndRuns = useCallback(async () => {
    setHardwareLoading(true);
    setRunsLoading(true);
    setHardwareError(null);
    try {
      const [hw, history] = await Promise.all([
        getBenchmarkHardwareApi(),
        listBenchmarkRunsApi(),
      ]);
      setHardware(hw);
      setRuns(history);
    } catch (err) {
      setHardwareError(err instanceof Error ? err.message : t('benchmark.hardware_error'));
    } finally {
      setHardwareLoading(false);
      setRunsLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadHardwareAndRuns();
  }, [loadHardwareAndRuns]);

  const handleRun = async () => {
    if (running) return;
    if (!selectedModel) {
      setRunError(t('benchmark.model_required'));
      return;
    }
    const separator = selectedModel.indexOf('::');
    const engine = selectedModel.slice(0, separator);
    const model = selectedModel.slice(separator + 2);

    setRunning(true);
    setRunError(null);
    try {
      const result = await runBenchmarkApi({
        engine,
        model,
        prompt: prompt.trim() || undefined,
        max_tokens: maxTokens,
      });
      setRuns((prev) => [result, ...prev.filter((item) => item.id !== result.id)]);
      if (result.error) {
        setRunError(result.error);
      }
    } catch (err) {
      setRunError(err instanceof Error ? err.message : t('benchmark.run_error'));
    } finally {
      setRunning(false);
    }
  };

  const handleClear = async () => {
    if (clearing || running) return;
    setClearing(true);
    try {
      await clearBenchmarkRunsApi();
      setRuns([]);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : t('benchmark.run_error'));
    } finally {
      setClearing(false);
    }
  };

  const renderMetrics = (run: BenchmarkRun) => {
    const metrics = run.metrics;
    if (!metrics) return run.error || '';
    const tps =
      metrics.tokens_per_second !== undefined && metrics.tokens_per_second !== null
        ? String(metrics.tokens_per_second)
        : t('benchmark.tps_na');
    const source = t(
      metrics.tps_source === 'provider'
        ? 'benchmark.source_provider'
        : 'benchmark.source_estimated'
    );
    return t('benchmark.metrics_summary', {
      tps,
      source,
      first: metrics.first_token_ms ?? '—',
      elapsed: metrics.elapsed_ms ?? '—',
    });
  };

  return (
    <section className="settings-section" id="benchmark-section">
      <div className="settings-section-header">
        <div>
          <h3>{t('benchmark.title')}</h3>
          <p className="field-hint">{t('benchmark.desc')}</p>
        </div>
      </div>

      <div className="benchmark-hardware">
        <h4>{t('benchmark.hardware_title')}</h4>
        {hardwareLoading && <p className="field-hint">{t('benchmark.hardware_loading')}</p>}
        {hardwareError && <p className="form-error">{hardwareError}</p>}
        {hardware && !hardwareLoading && (
          <dl className="benchmark-hw-grid">
            <dt>{t('benchmark.cpu')}</dt>
            <dd>{hardware.cpu.model || hardware.platform.machine}</dd>
            <dt>{t('benchmark.cores')}</dt>
            <dd>{hardware.cpu.logical_cores ?? '—'}</dd>
            <dt>{t('benchmark.memory')}</dt>
            <dd>{hardware.memory.total_gb !== null ? `${hardware.memory.total_gb} GB` : '—'}</dd>
            <dt>{t('benchmark.gpu')}</dt>
            <dd>
              {hardware.gpus.length === 0
                ? t('benchmark.gpu_none')
                : hardware.gpus
                    .map(
                      (gpu) =>
                        gpu.name +
                        (gpu.vram_mb ? ` (${t('benchmark.vram')}: ${Math.round(gpu.vram_mb / 1024)} GB)` : '')
                    )
                    .join('; ')}
            </dd>
          </dl>
        )}
      </div>

      <div className="benchmark-form">
        <label className="form-field">
          <span>{t('benchmark.select_model')}</span>
          <select
            value={selectedModel}
            onChange={(event) => setSelectedModel(event.target.value)}
            disabled={running || options.length === 0}
          >
            {options.length === 0 && <option value="">{t('chat.no_models')}</option>}
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="form-field">
          <span>{t('benchmark.prompt_label')}</span>
          <textarea
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            placeholder={t('benchmark.prompt_placeholder')}
            rows={2}
            disabled={running}
          />
        </label>

        <label className="form-field">
          <span>{t('benchmark.max_tokens')}</span>
          <input
            type="number"
            min={16}
            max={512}
            value={maxTokens}
            onChange={(event) => setMaxTokens(Number(event.target.value))}
            disabled={running}
          />
        </label>

        <div className="settings-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              void handleRun();
            }}
            disabled={running || options.length === 0}
          >
            {running ? t('benchmark.running') : t('benchmark.run')}
          </button>
        </div>
        {runError && <p className="form-error">{runError}</p>}
      </div>

      <div className="benchmark-history">
        <div className="settings-section-header">
          <h4>{t('benchmark.history_title')}</h4>
          <button
            type="button"
            className="btn-secondary settings-add-btn"
            onClick={() => {
              void handleClear();
            }}
            disabled={clearing || running || runs.length === 0}
          >
            {clearing ? t('benchmark.clearing') : t('benchmark.clear')}
          </button>
        </div>
        {runsLoading && <p className="field-hint">{t('settings.loading')}</p>}
        {!runsLoading && runs.length === 0 && (
          <p className="settings-empty">{t('benchmark.history_empty')}</p>
        )}
        {runs.length > 0 && (
          <ul className="benchmark-runs">
            {runs.map((run) => (
              <li key={run.id} className={`benchmark-run ${run.status}`}>
                <div className="benchmark-run-top">
                  <strong>
                    {run.engine} / {run.model}
                  </strong>
                  <span className="benchmark-run-time">{run.created_at}</span>
                </div>
                <div className="benchmark-run-metrics">{renderMetrics(run)}</div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
};

export default BenchmarkPanel;
