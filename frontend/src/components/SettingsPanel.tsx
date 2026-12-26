import React, { useCallback, useEffect, useState } from 'react';
import {
  AppSettings,
  CloudAI,
  AgentModelsInfo,
  getSettingsApi,
  updateSettingsApi,
  listAgentModelsApi,
  createCloudAiApi,
  updateCloudAiApi,
  deleteCloudAiApi,
} from '../api/backend';
import { Language, useI18n } from '../i18n';
import BenchmarkPanel from './BenchmarkPanel';
import PluginPanel from './PluginPanel';

interface SettingsPanelProps {
  settings: AppSettings;
  onClose: () => void;
  onSettingsUpdated: (settings: AppSettings) => void;
}

interface CloudFormState {
  name: string;
  baseUrl: string;
  model: string;
  apiKey: string;
  enabled: boolean;
}

const emptyCloudForm: CloudFormState = {
  name: '',
  baseUrl: '',
  model: '',
  apiKey: '',
  enabled: true,
};

const SettingsPanel: React.FC<SettingsPanelProps> = ({
  settings,
  onClose,
  onSettingsUpdated,
}) => {
  const { t } = useI18n();

  const [language, setLanguage] = useState<Language>(
    settings.language === 'it' ? 'it' : 'en'
  );
  const [defaultLocalAi, setDefaultLocalAi] = useState<string>(
    settings.default_local_ai || ''
  );
  const [cloudAis, setCloudAis] = useState<CloudAI[]>(settings.cloud_ais || []);
  const [agents, setAgents] = useState<AgentModelsInfo[]>([]);

  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [generalBusy, setGeneralBusy] = useState(false);
  const [generalError, setGeneralError] = useState<string | null>(null);
  const [generalSaved, setGeneralSaved] = useState<string | null>(null);

  const [cloudFormOpen, setCloudFormOpen] = useState(false);
  const [editingCloudId, setEditingCloudId] = useState<number | null>(null);
  const [cloudForm, setCloudForm] = useState<CloudFormState>(emptyCloudForm);
  const [cloudBusy, setCloudBusy] = useState(false);
  const [cloudError, setCloudError] = useState<string | null>(null);
  const [cloudFeedback, setCloudFeedback] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [freshSettings, models] = await Promise.all([
        getSettingsApi(),
        listAgentModelsApi(),
      ]);
      setLanguage(freshSettings.language === 'it' ? 'it' : 'en');
      setDefaultLocalAi(freshSettings.default_local_ai || '');
      setCloudAis(freshSettings.cloud_ais || []);
      setAgents(models.agents || []);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : t('settings.load_error'));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSaveGeneral = async () => {
    setGeneralBusy(true);
    setGeneralError(null);
    setGeneralSaved(null);
    try {
      const updated = await updateSettingsApi({
        language,
        default_local_ai: defaultLocalAi,
      });
      setLanguage(updated.language === 'it' ? 'it' : 'en');
      setDefaultLocalAi(updated.default_local_ai || '');
      setCloudAis(updated.cloud_ais || []);
      onSettingsUpdated(updated);
      setGeneralSaved(t('settings.saved'));
    } catch (err) {
      setGeneralError(err instanceof Error ? err.message : t('settings.save_error'));
    } finally {
      setGeneralBusy(false);
    }
  };

  const localAgents = agents.filter(
    (agent) => agent.engine === 'ollama' || agent.engine === 'magnitude'
  );
  const localOptionValues = localAgents.flatMap((agent) =>
    agent.models.map((model) => `${agent.engine}::${model.id}`)
  );
  const hasMissingDefault =
    Boolean(defaultLocalAi) && !localOptionValues.includes(defaultLocalAi);

  const openAddCloud = () => {
    setEditingCloudId(null);
    setCloudForm({ ...emptyCloudForm });
    setCloudError(null);
    setCloudFeedback(null);
    setCloudFormOpen(true);
  };

  const openEditCloud = (cloud: CloudAI) => {
    setEditingCloudId(cloud.id);
    setCloudForm({
      name: cloud.name,
      baseUrl: cloud.base_url,
      model: cloud.model,
      apiKey: '',
      enabled: cloud.enabled,
    });
    setCloudError(null);
    setCloudFeedback(null);
    setCloudFormOpen(true);
  };

  const closeCloudForm = () => {
    if (cloudBusy) return;
    setCloudFormOpen(false);
    setEditingCloudId(null);
    setCloudForm({ ...emptyCloudForm });
    setCloudError(null);
  };

  const handleCloudSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = cloudForm.name.trim();
    const baseUrl = cloudForm.baseUrl.trim();
    const model = cloudForm.model.trim();
    const apiKey = cloudForm.apiKey.trim();

    if (!name || !baseUrl || !model || (!editingCloudId && !apiKey)) {
      setCloudError(t('settings.cloud_err_required'));
      return;
    }

    setCloudBusy(true);
    setCloudError(null);
    setCloudFeedback(null);
    try {
      const response = editingCloudId
        ? await updateCloudAiApi(editingCloudId, {
            name,
            provider: 'openai_compatible',
            base_url: baseUrl,
            model,
            api_key: apiKey || undefined,
            enabled: cloudForm.enabled,
          })
        : await createCloudAiApi({
            name,
            provider: 'openai_compatible',
            base_url: baseUrl,
            model,
            api_key: apiKey,
            enabled: cloudForm.enabled,
          });
      setCloudAis(response.settings.cloud_ais || []);
      onSettingsUpdated(response.settings);
      setCloudFormOpen(false);
      setEditingCloudId(null);
      setCloudForm({ ...emptyCloudForm });
      setCloudFeedback(t('settings.cloud_saved'));
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : t('settings.cloud_error'));
    } finally {
      setCloudBusy(false);
    }
  };

  const handleDeleteCloud = async (cloud: CloudAI) => {
    if (!window.confirm(t('settings.cloud_confirm_delete', { name: cloud.name }))) return;
    setCloudBusy(true);
    setCloudError(null);
    setCloudFeedback(null);
    try {
      const response = await deleteCloudAiApi(cloud.id);
      setCloudAis(response.settings.cloud_ais || []);
      onSettingsUpdated(response.settings);
      setCloudFeedback(t('settings.cloud_deleted'));
      if (editingCloudId === cloud.id) {
        setCloudFormOpen(false);
        setEditingCloudId(null);
      }
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : t('settings.cloud_error'));
    } finally {
      setCloudBusy(false);
    }
  };

  const modalTitle = cloudFormOpen
    ? editingCloudId
      ? t('settings.cloud_edit_title')
      : t('settings.cloud_add_title')
    : editingCloudId
      ? t('settings.cloud_edit_title')
      : null;

  return (
    <div
      className="modal-overlay settings-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={t('settings.title')}
    >
      <div className="settings-modal">
        <div className="settings-header">
          <h2>{modalTitle || t('settings.title')}</h2>
          <button
            type="button"
            className="settings-close-btn"
            onClick={onClose}
            disabled={generalBusy || cloudBusy}
            aria-label={t('settings.close')}
            title={t('settings.close')}
          >
            ✕
          </button>
        </div>

        <div className="settings-body">
          {loadError && <p className="form-error">{loadError}</p>}
          {loading && <p className="settings-loading">{t('settings.loading')}</p>}

          {!cloudFormOpen && (
            <>
              <section className="settings-section">
                <h3>{t('settings.language_section')}</h3>
                <label className="form-field">
                  <span>{t('settings.language_label')}</span>
                  <select
                    value={language}
                    onChange={(event) => {
                      setLanguage(event.target.value === 'it' ? 'it' : 'en');
                      setGeneralSaved(null);
                    }}
                    disabled={generalBusy}
                  >
                    <option value="en">{t('settings.lang_en')}</option>
                    <option value="it">{t('settings.lang_it')}</option>
                  </select>
                </label>
              </section>

              <section className="settings-section">
                <h3>{t('settings.default_ai_section')}</h3>
                <label className="form-field">
                  <span>{t('settings.default_ai_label')}</span>
                  <select
                    value={defaultLocalAi}
                    onChange={(event) => {
                      setDefaultLocalAi(event.target.value);
                      setGeneralSaved(null);
                    }}
                    disabled={generalBusy || loading}
                  >
                    <option value="">{t('settings.default_ai_auto')}</option>
                    {hasMissingDefault && (
                      <option value={defaultLocalAi}>{defaultLocalAi}</option>
                    )}
                    {localAgents.map(
                      (agent) =>
                        agent.models.length > 0 && (
                          <optgroup
                            key={agent.engine}
                            label={agent.name || agent.engine}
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
                <p className="field-hint">{t('settings.default_ai_hint')}</p>
                {localAgents
                  .filter((agent) => !agent.available && agent.error)
                  .map((agent) => (
                    <p key={agent.engine} className="field-hint settings-warning">
                      {t('settings.models_unavailable', {
                        engine: agent.name || agent.engine,
                        error: agent.error || '',
                      })}
                    </p>
                  ))}
                {generalError && <p className="form-error">{generalError}</p>}
                {generalSaved && <p className="settings-success">{generalSaved}</p>}
                <div className="settings-actions">
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => {
                      void handleSaveGeneral();
                    }}
                    disabled={generalBusy || loading}
                  >
                    {generalBusy ? t('settings.saving') : t('settings.save')}
                  </button>
                </div>
              </section>

              <section className="settings-section">
                <div className="settings-section-header">
                  <div>
                    <h3>{t('settings.cloud_section')}</h3>
                    <p className="field-hint">{t('settings.cloud_desc')}</p>
                  </div>
                  <button
                    type="button"
                    className="btn-secondary settings-add-btn"
                    onClick={openAddCloud}
                    disabled={cloudBusy}
                  >
                    {t('settings.cloud_add')}
                  </button>
                </div>

                {cloudAis.length === 0 ? (
                  <p className="settings-empty">{t('settings.cloud_empty')}</p>
                ) : (
                  <ul className="cloud-ai-list">
                    {cloudAis.map((cloud) => (
                      <li key={cloud.id} className="cloud-ai-card">
                        <div className="cloud-ai-info">
                          <div className="cloud-ai-top">
                            <strong>{cloud.name}</strong>
                            <span
                              className={`cloud-status ${
                                cloud.enabled ? 'enabled' : 'disabled'
                              }`}
                            >
                              {cloud.enabled
                                ? t('settings.cloud_enabled')
                                : t('settings.cloud_disabled')}
                            </span>
                          </div>
                          <div className="cloud-ai-meta">
                            <span>
                              {t('settings.cloud_model')}: <code>{cloud.model}</code>
                            </span>
                            <span className="cloud-ai-url" title={cloud.base_url}>
                              {cloud.base_url}
                            </span>
                            <span>
                              {t('settings.cloud_key_saved', {
                                masked: cloud.api_key_masked || '••••',
                              })}
                            </span>
                          </div>
                        </div>
                        <div className="cloud-ai-actions">
                          <button
                            type="button"
                            className="btn-secondary"
                            onClick={() => openEditCloud(cloud)}
                            disabled={cloudBusy}
                          >
                            {t('settings.cloud_edit')}
                          </button>
                          <button
                            type="button"
                            className="btn-danger"
                            onClick={() => {
                              void handleDeleteCloud(cloud);
                            }}
                            disabled={cloudBusy}
                          >
                            {t('settings.cloud_delete')}
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}

                {cloudError && <p className="form-error">{cloudError}</p>}
                {cloudFeedback && <p className="settings-success">{cloudFeedback}</p>}
              </section>

              <BenchmarkPanel agents={agents} />
              <PluginPanel />
            </>
          )}

          {cloudFormOpen && (
            <section className="settings-section">
              <form className="cloud-ai-form" onSubmit={handleCloudSubmit}>
                <label className="form-field">
                  <span>{t('settings.cloud_name')}</span>
                  <input
                    type="text"
                    value={cloudForm.name}
                    onChange={(event) =>
                      setCloudForm((prev) => ({ ...prev, name: event.target.value }))
                    }
                    placeholder={t('settings.cloud_name_ph')}
                    disabled={cloudBusy}
                    autoFocus
                  />
                </label>

                <label className="form-field">
                  <span>{t('settings.cloud_provider')}</span>
                  <select value="openai_compatible" disabled>
                    <option value="openai_compatible">
                      {t('settings.cloud_provider_openai')}
                    </option>
                  </select>
                </label>

                <label className="form-field">
                  <span>{t('settings.cloud_base_url')}</span>
                  <input
                    type="text"
                    value={cloudForm.baseUrl}
                    onChange={(event) =>
                      setCloudForm((prev) => ({ ...prev, baseUrl: event.target.value }))
                    }
                    placeholder={t('settings.cloud_base_url_ph')}
                    disabled={cloudBusy}
                  />
                  <small className="field-hint">{t('settings.cloud_base_url_hint')}</small>
                </label>

                <label className="form-field">
                  <span>{t('settings.cloud_model')}</span>
                  <input
                    type="text"
                    value={cloudForm.model}
                    onChange={(event) =>
                      setCloudForm((prev) => ({ ...prev, model: event.target.value }))
                    }
                    placeholder={t('settings.cloud_model_ph')}
                    disabled={cloudBusy}
                  />
                </label>

                <label className="form-field">
                  <span>{t('settings.cloud_api_key')}</span>
                  <input
                    type="password"
                    value={cloudForm.apiKey}
                    onChange={(event) =>
                      setCloudForm((prev) => ({ ...prev, apiKey: event.target.value }))
                    }
                    placeholder={
                      editingCloudId
                        ? t('settings.cloud_api_key_keep')
                        : 'sk-...'
                    }
                    disabled={cloudBusy}
                    autoComplete="new-password"
                  />
                  {editingCloudId && (
                    <small className="field-hint">{t('settings.cloud_api_key_keep')}</small>
                  )}
                </label>

                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    checked={cloudForm.enabled}
                    onChange={(event) =>
                      setCloudForm((prev) => ({ ...prev, enabled: event.target.checked }))
                    }
                    disabled={cloudBusy}
                  />
                  <span>{t('settings.cloud_enabled')}</span>
                </label>

                {cloudError && <p className="form-error">{cloudError}</p>}

                <div className="modal-actions">
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={closeCloudForm}
                    disabled={cloudBusy}
                  >
                    {t('settings.cloud_cancel')}
                  </button>
                  <button type="submit" className="btn-primary" disabled={cloudBusy}>
                    {cloudBusy
                      ? t('settings.cloud_saving')
                      : editingCloudId
                        ? t('settings.cloud_update')
                        : t('settings.cloud_save')}
                  </button>
                </div>
              </form>
            </section>
          )}
        </div>
      </div>
    </div>
  );
};

export default SettingsPanel;
