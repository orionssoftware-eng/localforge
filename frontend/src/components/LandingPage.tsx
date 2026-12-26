import React, { useState, useEffect } from 'react';
import ProjectInitializer from './ProjectInitializer';
import { Project } from '../api/backend';
import { useI18n } from '../i18n';

interface LandingPageProps {
  version: string;
  projects: Project[];
  loading: boolean;
  error: string | null;
  pendingConsent: Project | null;
  onRefresh: () => void;
  onCreate: (projectName: string, projectPath: string) => Promise<void>;
  onOpenProject: (project: Project) => void;
  onGrantConsent: (project: Project) => Promise<void>;
  onCancelConsent: () => void;
  onDeleteProject: (project: Project, deleteFiles: boolean) => Promise<void>;
  onOpenSettings: () => void;
}

const PencilIcon = () => (
  <svg
    viewBox="0 0 24 24"
    width="18"
    height="18"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M12 20h9" />
    <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4Z" />
  </svg>
);

const TrashIcon = () => (
  <svg
    viewBox="0 0 24 24"
    width="18"
    height="18"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <polyline points="3 6 5 6 21 6" />
    <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
    <path d="M10 11v6" />
    <path d="M14 11v6" />
    <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
  </svg>
);

const LandingPage: React.FC<LandingPageProps> = ({
  version,
  projects,
  loading,
  error,
  pendingConsent,
  onRefresh,
  onCreate,
  onOpenProject,
  onGrantConsent,
  onCancelConsent,
  onDeleteProject,
  onOpenSettings,
}) => {
  const { t } = useI18n();
  const [consentBusy, setConsentBusy] = useState(false);
  const [consentError, setConsentError] = useState<string | null>(null);

  const [projectToDelete, setProjectToDelete] = useState<Project | null>(null);
  const [deleteFilesConsent, setDeleteFilesConsent] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    setConsentBusy(false);
    setConsentError(null);
  }, [pendingConsent]);

  const handleAcceptConsent = async () => {
    if (!pendingConsent) return;
    setConsentBusy(true);
    setConsentError(null);
    try {
      await onGrantConsent(pendingConsent);
    } catch (err) {
      setConsentError(err instanceof Error ? err.message : t('landing.consent_error'));
    } finally {
      setConsentBusy(false);
    }
  };

  const openDeleteModal = (project: Project) => {
    setProjectToDelete(project);
    setDeleteFilesConsent(false);
    setDeleteError(null);
  };

  const closeDeleteModal = () => {
    if (deleteBusy) return;
    setProjectToDelete(null);
    setDeleteFilesConsent(false);
    setDeleteError(null);
  };

  const handleConfirmDelete = async () => {
    if (!projectToDelete) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await onDeleteProject(projectToDelete, deleteFilesConsent);
      setProjectToDelete(null);
      setDeleteFilesConsent(false);
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : t('landing.delete_error'));
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <div className="landing-page">
      <section className="landing-hero">
        <div className="hero-glow" aria-hidden="true" />
        <img className="hero-logo" src="/localforge.png" alt="LocalForge" />

        <div className="hero-title-row">
          <h1 className="hero-title">LocalForge</h1>
          <span className="version-badge" title={t('landing.version_title')}>
            v{version || '...'}
          </span>
        </div>
        <p className="hero-subtitle">{t('landing.subtitle')}</p>

        <ProjectInitializer onCreate={onCreate} />

        {error && <p className="landing-error">{error}</p>}
      </section>

      <aside className="landing-projects">
        <div className="projects-header">
          <h2>{t('landing.projects_title')}</h2>
          <div className="projects-header-actions">
            <button
              type="button"
              className="btn-ghost projects-settings-btn"
              onClick={onOpenSettings}
              title={t('app.settings')}
            >
              ⚙ {t('app.settings')}
            </button>
            <button className="btn-ghost" onClick={onRefresh} disabled={loading}>
              {loading ? t('landing.refreshing') : t('landing.refresh')}
            </button>
          </div>
        </div>

        {projects.length === 0 ? (
          <div className="projects-empty">
            <p>{t('landing.empty_title')}</p>
            <p>{t('landing.empty_hint')}</p>
          </div>
        ) : (
          <ul className="projects-list">
            {projects.map((project) => (
              <li key={project.id} className="project-card">
                <div className="project-info">
                  <div className="project-name">{project.name}</div>
                  <div className="project-path" title={project.project_path}>
                    {project.project_path}
                  </div>
                  <span
                    className={`project-consent ${
                      project.consent_granted ? 'granted' : 'required'
                    }`}
                  >
                    {project.consent_granted
                      ? t('landing.consent_active')
                      : t('landing.consent_required')}
                  </span>
                </div>
                <div className="project-actions">
                  <button
                    type="button"
                    className="icon-btn edit"
                    title={t('landing.open_project_title')}
                    aria-label={t('landing.open_project_aria', { name: project.name })}
                    onClick={() => onOpenProject(project)}
                  >
                    <PencilIcon />
                  </button>
                  <button
                    type="button"
                    className="icon-btn delete"
                    title={t('landing.delete_project_title')}
                    aria-label={t('landing.delete_project_aria', { name: project.name })}
                    onClick={() => openDeleteModal(project)}
                  >
                    <TrashIcon />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </aside>

      {pendingConsent && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <div className="consent-modal">
            <h3>{t('landing.consent_title')}</h3>
            <p>{t('landing.consent_intro', { name: pendingConsent.name })}</p>
            <code className="consent-path">{pendingConsent.project_path}</code>
            <p>{t('landing.consent_text')}</p>

            {consentError && <p className="form-error">{consentError}</p>}

            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={onCancelConsent}
                disabled={consentBusy}
              >
                {t('landing.cancel')}
              </button>
              <button
                type="button"
                className="btn-primary"
                onClick={handleAcceptConsent}
                disabled={consentBusy}
              >
                {consentBusy ? t('landing.wait') : t('landing.accept_consent')}
              </button>
            </div>
          </div>
        </div>
      )}

      {projectToDelete && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <div className="consent-modal danger-modal">
            <h3>{t('landing.delete_title')}</h3>
            <p>{t('landing.delete_question', { name: projectToDelete.name })}</p>
            <code className="consent-path">{projectToDelete.project_path}</code>

            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={deleteFilesConsent}
                onChange={(e) => setDeleteFilesConsent(e.target.checked)}
                disabled={deleteBusy}
              />
              <span>{t('landing.delete_checkbox')}</span>
            </label>

            {deleteFilesConsent ? (
              <p className="danger-warning">{t('landing.delete_warning')}</p>
            ) : (
              <p>{t('landing.delete_no_files')}</p>
            )}

            {deleteError && <p className="form-error">{deleteError}</p>}

            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeDeleteModal}
                disabled={deleteBusy}
              >
                {t('landing.cancel')}
              </button>
              <button
                type="button"
                className={deleteFilesConsent ? 'btn-danger' : 'btn-primary'}
                onClick={handleConfirmDelete}
                disabled={deleteBusy}
              >
                {deleteBusy
                  ? t('landing.deleting')
                  : deleteFilesConsent
                    ? t('landing.delete_project_files')
                    : t('landing.remove_from_list')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default LandingPage;
