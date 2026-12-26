import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Project,
  ProjectPathInspectResponse,
  inspectProjectPathApi,
  updateProjectSettingsApi,
} from '../api/backend';
import FolderBrowserModal from './FolderBrowserModal';
import { useI18n } from '../i18n';

interface ProjectSettingsPanelProps {
  project: Project;
  onClose: () => void;
  onProjectUpdated: (project: Project, pathChanged: boolean) => void;
}

const ProjectSettingsPanel: React.FC<ProjectSettingsPanelProps> = ({
  project,
  onClose,
  onProjectUpdated,
}) => {
  const { t } = useI18n();

  const [name, setName] = useState(project.name);
  const [projectPath, setProjectPath] = useState(project.project_path);

  const [showBrowser, setShowBrowser] = useState(false);
  const [inspecting, setInspecting] = useState(false);
  const [inspectResult, setInspectResult] = useState<ProjectPathInspectResponse | null>(null);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [inspectedPath, setInspectedPath] = useState('');

  const [confirmExisting, setConfirmExisting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const requestSeq = useRef(0);

  const trimmedName = name.trim();
  const trimmedPath = projectPath.trim();
  const currentPath = project.project_path.trim();
  const nameChanged = trimmedName !== project.name;
  const pathChanged = trimmedPath !== currentPath;
  const inspectFresh =
    inspectResult !== null && inspectedPath === trimmedPath && trimmedPath.length > 0;

  const runInspect = useCallback(
    async (pathValue: string): Promise<ProjectPathInspectResponse | null> => {
      const value = pathValue.trim();
      setSaveError(null);
      if (!value) {
        setInspectError(t('project_settings.path_required'));
        setInspectResult(null);
        setInspectedPath('');
        return null;
      }
      const seq = ++requestSeq.current;
      setInspecting(true);
      setInspectError(null);
      try {
        const result = await inspectProjectPathApi(project.id, value);
        if (seq !== requestSeq.current) return null;
        setInspectResult(result);
        setInspectedPath(value);
        setConfirmExisting(false);
        return result;
      } catch (err) {
        if (seq !== requestSeq.current) return null;
        setInspectResult(null);
        setInspectedPath('');
        setInspectError(
          err instanceof Error ? err.message : t('project_settings.inspect_error')
        );
        return null;
      } finally {
        if (seq === requestSeq.current) {
          setInspecting(false);
        }
      }
    },
    [project.id, t]
  );

  useEffect(() => {
    void runInspect(project.project_path);
    // Esegue solo all'apertura del pannello
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handlePathChange = (value: string) => {
    setProjectPath(value);
    setSaveError(null);
    if (value.trim() !== inspectedPath) {
      setInspectResult(null);
      setConfirmExisting(false);
    }
  };

  const handleSave = async () => {
    if (saving || inspecting) return;

    if (!trimmedName) {
      setSaveError(t('project_settings.name_required'));
      return;
    }
    if (!trimmedPath) {
      setSaveError(t('project_settings.path_required'));
      return;
    }

    if (pathChanged) {
      if (!inspectFresh) {
        const result = await runInspect(projectPath);
        if (result) {
          setSaveError(t('project_settings.review_before_save'));
        }
        return;
      }
      if (
        inspectResult &&
        inspectResult.exists &&
        inspectResult.is_dir &&
        !inspectResult.is_empty &&
        !confirmExisting
      ) {
        setSaveError(t('project_settings.confirm_required'));
        return;
      }
    }

    if (!nameChanged && !pathChanged) {
      onClose();
      return;
    }

    setSaving(true);
    setSaveError(null);
    try {
      const payload: { name?: string; project_path?: string } = {};
      if (nameChanged) payload.name = trimmedName;
      if (pathChanged) payload.project_path = trimmedPath;
      const updated = await updateProjectSettingsApi(project.id, payload);
      const updatedProject: Project = {
        ...project,
        name: updated.name,
        project_path: updated.project_path,
        user_id: updated.user_id ?? project.user_id,
        consent_granted: updated.consent_granted,
      };
      onProjectUpdated(updatedProject, updated.path_changed);
      onClose();
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : t('project_settings.save_error')
      );
    } finally {
      setSaving(false);
    }
  };

  const busy = saving || inspecting;
  const existingFolder =
    inspectFresh &&
    inspectResult !== null &&
    inspectResult.exists &&
    inspectResult.is_dir &&
    !inspectResult.is_empty;

  return (
    <>
    <div
      className="modal-overlay settings-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={t('project_settings.title')}
    >
      <div className="settings-modal project-settings-modal">
        <div className="settings-header">
          <div>
            <h2>{t('project_settings.title')}</h2>
            <p className="settings-subtitle">{t('project_settings.subtitle')}</p>
          </div>
          <button
            type="button"
            className="settings-close-btn"
            onClick={onClose}
            disabled={saving}
            aria-label={t('project_settings.close')}
            title={t('project_settings.close')}
          >
            ✕
          </button>
        </div>

        <div className="settings-body">
          <section className="settings-section">
            <h3>{t('project_settings.name_section')}</h3>
            <label className="form-field">
              <span>{t('project_settings.name_label')}</span>
              <input
                type="text"
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setSaveError(null);
                }}
                disabled={saving}
                autoFocus
              />
            </label>
          </section>

          <section className="settings-section">
            <h3>{t('project_settings.path_section')}</h3>
            <label className="form-field">
              <span>{t('project_settings.path_label')}</span>
              <div className="path-input-row">
                <input
                  type="text"
                  value={projectPath}
                  onChange={(event) => handlePathChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      if (!busy) {
                        void runInspect(projectPath);
                      }
                    }
                  }}
                  disabled={busy}
                />
                <button
                  type="button"
                  className="btn-secondary path-inspect-btn"
                  onClick={() => setShowBrowser(true)}
                  disabled={busy}
                >
                  {t('project_settings.browse_btn')}
                </button>
                <button
                  type="button"
                  className="btn-secondary path-inspect-btn"
                  onClick={() => {
                    void runInspect(projectPath);
                  }}
                  disabled={busy || !trimmedPath}
                >
                  {inspecting
                    ? t('project_settings.inspecting')
                    : t('project_settings.inspect_btn')}
                </button>
              </div>
            </label>
            <p className="field-hint">{t('project_settings.path_hint')}</p>

            {inspectError && <p className="form-error">{inspectError}</p>}

            {inspectFresh && inspectResult && (
              <>
                {inspectResult.error ? (
                  <p className="form-error">{inspectResult.error}</p>
                ) : !inspectResult.exists ? (
                  <div className="path-inspect-box info">
                    <p>{t('project_settings.path_not_exists')}</p>
                    <code>{inspectResult.resolved_path}</code>
                  </div>
                ) : !inspectResult.is_dir ? (
                  <p className="form-error">{t('project_settings.path_not_dir')}</p>
                ) : inspectResult.is_empty ? (
                  <div className="path-inspect-box info">
                    <p>{t('project_settings.path_empty')}</p>
                    <code>{inspectResult.resolved_path}</code>
                  </div>
                ) : (
                  <div className="path-inspect-box warning">
                    <strong>{t('project_settings.path_existing_title')}</strong>
                    <p>
                      {t('project_settings.path_existing_summary', {
                        files: inspectResult.file_count,
                        folders: inspectResult.folder_count,
                      })}
                    </p>
                    <code>
                      {t('project_settings.resolved_path', {
                        path: inspectResult.resolved_path,
                      })}
                    </code>

                    {inspectResult.entries.length > 0 && (
                      <div className="path-inspect-entries">
                        <span className="path-inspect-label">
                          {t('project_settings.entries_title')}
                        </span>
                        <ul>
                          {inspectResult.entries.map((entry) => (
                            <li key={`${entry.type}:${entry.name}`}>
                              <span aria-hidden="true">
                                {entry.type === 'folder' ? '📁' : '📄'}
                              </span>
                              <span>{entry.name}</span>
                            </li>
                          ))}
                        </ul>
                        {inspectResult.entries_truncated && (
                          <span className="field-hint">
                            {t('project_settings.entries_truncated')}
                          </span>
                        )}
                      </div>
                    )}

                    <div className="md-files-section">
                      <h4>{t('project_settings.markdown_title')}</h4>
                      {inspectResult.markdown_files.length === 0 ? (
                        <p className="field-hint">{t('project_settings.markdown_none')}</p>
                      ) : (
                        <>
                          {inspectResult.markdown_files.map((md, index) => (
                            <details
                              key={md.path}
                              className="md-file-card"
                              open={index === 0}
                            >
                              <summary>
                                <code>{md.path}</code>
                                <span className="md-file-size">
                                  {t('project_settings.markdown_chars', {
                                    count: md.size,
                                  })}
                                </span>
                              </summary>
                              <pre className="md-file-content">{md.content}</pre>
                              {md.truncated && (
                                <p className="field-hint">
                                  {t('project_settings.markdown_content_truncated')}
                                </p>
                              )}
                            </details>
                          ))}
                          {inspectResult.markdown_truncated && (
                            <p className="field-hint">
                              {t('project_settings.markdown_truncated')}
                            </p>
                          )}
                        </>
                      )}
                    </div>

                    {existingFolder && (
                      <label className="checkbox-field path-confirm-checkbox">
                        <input
                          type="checkbox"
                          checked={confirmExisting}
                          onChange={(event) => {
                            setConfirmExisting(event.target.checked);
                            setSaveError(null);
                          }}
                          disabled={saving}
                        />
                        <span>{t('project_settings.confirm_existing')}</span>
                      </label>
                    )}
                  </div>
                )}
              </>
            )}
          </section>

          {saveError && <p className="form-error">{saveError}</p>}

          <div className="modal-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={onClose}
              disabled={saving}
            >
              {t('project_settings.cancel')}
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => {
                void handleSave();
              }}
              disabled={busy || (!nameChanged && !pathChanged)}
            >
              {saving ? t('project_settings.saving') : t('project_settings.save')}
            </button>
          </div>
        </div>
      </div>
    </div>

    {showBrowser && (
      <FolderBrowserModal
        initialPath={trimmedPath || currentPath || undefined}
        onSelect={(selected) => {
          handlePathChange(selected);
          setShowBrowser(false);
          void runInspect(selected);
        }}
        onClose={() => setShowBrowser(false)}
      />
    )}
    </>
  );
};

export default ProjectSettingsPanel;
