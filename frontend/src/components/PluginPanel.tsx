import React, { useCallback, useEffect, useState } from 'react';
import {
  PluginRecord,
  createPluginApi,
  deletePluginApi,
  listPluginsApi,
  pluginHealthApi,
  togglePluginApi,
  updatePluginApi,
} from '../api/backend';
import { useI18n } from '../i18n';

interface PluginFormState {
  name: string;
  version: string;
  description: string;
  kind: 'openai_compatible' | 'ollama_compatible';
  baseUrl: string;
  model: string;
  apiKey: string;
  tools: boolean;
  stream: boolean;
  timeout: number;
  enabled: boolean;
}

const emptyForm: PluginFormState = {
  name: '',
  version: '1.0.0',
  description: '',
  kind: 'openai_compatible',
  baseUrl: '',
  model: '',
  apiKey: '',
  tools: false,
  stream: true,
  timeout: 60,
  enabled: true,
};

const PluginPanel: React.FC = () => {
  const { t } = useI18n();
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [formOpen, setFormOpen] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<PluginFormState>({ ...emptyForm });
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [health, setHealth] = useState<Record<string, { ok: boolean; message: string }>>({});

  const loadPlugins = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPlugins(await listPluginsApi());
    } catch (err) {
      setError(err instanceof Error ? err.message : t('plugins.error'));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadPlugins();
  }, [loadPlugins]);

  const openAdd = () => {
    setEditingId(null);
    setForm({ ...emptyForm });
    setError(null);
    setFeedback(null);
    setFormOpen(true);
  };

  const openEdit = (plugin: PluginRecord) => {
    setEditingId(plugin.plugin_id);
    setForm({
      name: plugin.name,
      version: plugin.version,
      description: plugin.description,
      kind: plugin.kind,
      baseUrl: plugin.base_url,
      model: plugin.model,
      apiKey: '',
      tools: Boolean(plugin.capabilities?.tools),
      stream: Boolean(plugin.capabilities?.stream),
      timeout: plugin.timeout,
      enabled: plugin.enabled,
    });
    setError(null);
    setFeedback(null);
    setFormOpen(true);
  };

  const closeForm = () => {
    if (busy) return;
    setFormOpen(false);
    setEditingId(null);
    setError(null);
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.name.trim() || !form.baseUrl.trim() || !form.model.trim()) {
      setError(t('plugins.err_required'));
      return;
    }
    setBusy(true);
    setError(null);
    setFeedback(null);
    const capabilities: string[] = [];
    if (form.stream) capabilities.push('stream');
    if (form.tools) capabilities.push('tools');
    const payload = {
      name: form.name.trim(),
      version: form.version.trim() || '1.0.0',
      description: form.description.trim(),
      kind: form.kind,
      base_url: form.baseUrl.trim(),
      model: form.model.trim(),
      capabilities,
      timeout: form.timeout,
      enabled: form.enabled,
      ...(form.apiKey.trim() ? { api_key: form.apiKey.trim() } : {}),
    };
    try {
      if (editingId) {
        await updatePluginApi(editingId, payload);
      } else {
        await createPluginApi(payload);
      }
      await loadPlugins();
      setFeedback(t('plugins.saved'));
      setFormOpen(false);
      setEditingId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : t('plugins.error'));
    } finally {
      setBusy(false);
    }
  };

  const handleToggle = async (plugin: PluginRecord) => {
    setBusy(true);
    setError(null);
    try {
      await togglePluginApi(plugin.plugin_id, !plugin.enabled);
      await loadPlugins();
    } catch (err) {
      setError(err instanceof Error ? err.message : t('plugins.error'));
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (plugin: PluginRecord) => {
    if (!window.confirm(t('plugins.confirm_delete', { name: plugin.name }))) return;
    setBusy(true);
    setError(null);
    try {
      await deletePluginApi(plugin.plugin_id);
      await loadPlugins();
      setFeedback(t('plugins.deleted'));
    } catch (err) {
      setError(err instanceof Error ? err.message : t('plugins.error'));
    } finally {
      setBusy(false);
    }
  };

  const handleHealth = async (plugin: PluginRecord) => {
    setError(null);
    try {
      const result = await pluginHealthApi(plugin.plugin_id);
      setHealth((prev) => ({
        ...prev,
        [plugin.plugin_id]: {
          ok: result.reachable,
          message: result.reachable
            ? t('plugins.health_ok')
            : t('plugins.health_fail', { error: result.error || '—' }),
        },
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : t('plugins.error'));
    }
  };

  return (
    <section className="settings-section">
      <div className="settings-section-header">
        <div>
          <h3>{t('plugins.title')}</h3>
          <p className="field-hint">{t('plugins.desc')}</p>
        </div>
        <button
          type="button"
          className="btn-secondary settings-add-btn"
          onClick={openAdd}
          disabled={busy}
        >
          {t('plugins.add')}
        </button>
      </div>

      {loading && <p className="settings-loading">{t('settings.loading')}</p>}
      {error && <p className="form-error">{error}</p>}
      {feedback && <p className="settings-success">{feedback}</p>}

      {formOpen ? (
        <form className="cloud-ai-form" onSubmit={handleSubmit}>
          <label className="form-field">
            <span>{t('plugins.name')}</span>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.version')}</span>
            <input
              type="text"
              value={form.version}
              onChange={(e) => setForm({ ...form, version: e.target.value })}
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.description')}</span>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.kind')}</span>
            <select
              value={form.kind}
              onChange={(e) =>
                setForm({ ...form, kind: e.target.value as 'openai_compatible' | 'ollama_compatible' })
              }
            >
              <option value="openai_compatible">OpenAI-compatible</option>
              <option value="ollama_compatible">Ollama-compatible</option>
            </select>
          </label>
          <label className="form-field">
            <span>{t('plugins.base_url')}</span>
            <input
              type="text"
              value={form.baseUrl}
              onChange={(e) => setForm({ ...form, baseUrl: e.target.value })}
              placeholder={t('plugins.base_url_hint')}
              required
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.model')}</span>
            <input
              type="text"
              value={form.model}
              onChange={(e) => setForm({ ...form, model: e.target.value })}
              required
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.api_key')}</span>
            <input
              type="password"
              value={form.apiKey}
              onChange={(e) => setForm({ ...form, apiKey: e.target.value })}
              placeholder={editingId ? t('plugins.api_key_keep') : ''}
            />
          </label>
          <label className="form-field">
            <span>{t('plugins.timeout')}</span>
            <input
              type="number"
              min={1}
              max={180}
              value={form.timeout}
              onChange={(e) => setForm({ ...form, timeout: Number(e.target.value) })}
            />
          </label>
          <div className="plugin-capabilities">
            <label>
              <input
                type="checkbox"
                checked={form.stream}
                onChange={(e) => setForm({ ...form, stream: e.target.checked })}
              />
              <span>{t('plugins.cap_stream')}</span>
            </label>
            <label>
              <input
                type="checkbox"
                checked={form.tools}
                onChange={(e) => setForm({ ...form, tools: e.target.checked })}
              />
              <span>{t('plugins.cap_tools')}</span>
            </label>
            <label>
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
              />
              <span>{t('plugins.enabled')}</span>
            </label>
          </div>
          <div className="settings-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={closeForm}
              disabled={busy}
            >
              {t('plugins.cancel')}
            </button>
            <button type="submit" className="btn-primary" disabled={busy}>
              {t('plugins.save')}
            </button>
          </div>
        </form>
      ) : plugins.length === 0 ? (
        <p className="settings-empty">{t('plugins.empty')}</p>
      ) : (
        <ul className="cloud-ai-list">
          {plugins.map((plugin) => (
            <li key={plugin.plugin_id} className="cloud-ai-card">
              <div className="cloud-ai-info">
                <div className="cloud-ai-top">
                  <strong>{plugin.name}</strong>
                  <code>plugin:{plugin.plugin_id}</code>
                  <span className={`cloud-status ${plugin.enabled ? 'enabled' : 'disabled'}`}>
                    {plugin.enabled ? t('plugins.enabled') : t('plugins.disabled')}
                  </span>
                </div>
                <div className="cloud-ai-meta">
                  <span>v{plugin.version} · {plugin.kind}</span>
                  <span>{t('plugins.model')}: <code>{plugin.model}</code></span>
                  <span className="cloud-ai-url" title={plugin.base_url}>{plugin.base_url}</span>
                  {plugin.has_api_key && (
                    <span>{t('plugins.key_saved', { masked: plugin.api_key_masked || '••••' })}</span>
                  )}
                  {health[plugin.plugin_id] && (
                    <span className={health[plugin.plugin_id].ok ? 'settings-success' : 'form-error'}>
                      {health[plugin.plugin_id].message}
                    </span>
                  )}
                </div>
              </div>
              <div className="cloud-ai-actions">
                <button type="button" className="btn-secondary" onClick={() => void handleHealth(plugin)}>
                  {t('plugins.health')}
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void handleToggle(plugin)}
                  disabled={busy}
                >
                  {plugin.enabled ? t('plugins.disabled') : t('plugins.enabled')}
                </button>
                <button type="button" className="btn-secondary" onClick={() => openEdit(plugin)} disabled={busy}>
                  {t('plugins.edit')}
                </button>
                <button type="button" className="btn-danger" onClick={() => void handleDelete(plugin)} disabled={busy}>
                  {t('plugins.delete')}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

export default PluginPanel;
