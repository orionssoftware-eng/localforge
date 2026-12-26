import React, { useState, useEffect, useCallback } from 'react';
import LandingPage from './components/LandingPage';
import FileBrowser from './components/FileBrowser';
import ChatInterface from './components/ChatInterface';
import SettingsPanel from './components/SettingsPanel';
import ProjectSettingsPanel from './components/ProjectSettingsPanel';
import SandboxPanel from './components/SandboxPanel';
import { I18nProvider, Language, useI18n } from './i18n';
import {
  Project,
  AppSettings,
  getSettingsApi,
  listProjectsApi,
  getVersionApi,
  createProjectApi,
  grantConsentApi,
  deleteProjectApi,
} from './api/backend';

const defaultSettings: AppSettings = {
  language: 'en',
  default_local_ai: '',
  cloud_ais: [],
};

interface AppContentProps {
  settings: AppSettings;
  onSettingsUpdated: (settings: AppSettings) => void;
}

const AppContent: React.FC<AppContentProps> = ({ settings, onSettingsUpdated }) => {
  const { t } = useI18n();

  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [pendingConsent, setPendingConsent] = useState<Project | null>(null);
  const [attachedFiles, setAttachedFiles] = useState<string[]>([]);
  const [fileRefreshKey, setFileRefreshKey] = useState(0);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [projectSettingsOpen, setProjectSettingsOpen] = useState(false);
  const [sandboxOpen, setSandboxOpen] = useState(false);

  const [projects, setProjects] = useState<Project[]>([]);
  const [version, setVersion] = useState<string>('');
  const [landingLoading, setLandingLoading] = useState<boolean>(false);
  const [landingError, setLandingError] = useState<string | null>(null);

  const refreshLandingData = useCallback(async () => {
    setLandingLoading(true);
    setLandingError(null);
    try {
      const [projectList, currentVersion] = await Promise.all([
        listProjectsApi(),
        getVersionApi(),
      ]);
      setProjects(projectList);
      setVersion(currentVersion);
    } catch (err) {
      setLandingError(
        err instanceof Error ? err.message : t('app.landing_load_error')
      );
    } finally {
      setLandingLoading(false);
    }
  }, [t]);

  useEffect(() => {
    if (activeProject === null) {
      refreshLandingData();
    }
  }, [activeProject, refreshLandingData]);

  // Riallinea la versione (es. dopo un git commit eseguito con l'app aperta) quando la finestra torna in focus
  useEffect(() => {
    if (activeProject !== null) return;
    const handleFocus = () => {
      refreshLandingData();
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [activeProject, refreshLandingData]);

  const handleProjectCreated = async (projectName: string, projectPath: string) => {
    const created = await createProjectApi(projectName, projectPath, 'user_id_attuale');
    await refreshLandingData();
    setPendingConsent({
      id: created.id,
      name: created.name,
      project_path: created.project_path,
      consent_granted: Boolean(created.consent_granted),
    });
  };

  const handleOpenProject = (project: Project) => {
    if (project.consent_granted) {
      setAttachedFiles([]);
      setActiveProject(project);
    } else {
      setPendingConsent(project);
    }
  };

  const handleGrantConsent = async (project: Project) => {
    const response = await grantConsentApi(project.id, project.user_id || 'user_id_attuale');
    const updatedProject: Project = { ...project, consent_granted: true };
    setPendingConsent(null);
    await refreshLandingData();
    if (response.version) {
      setVersion(response.version);
    }
    setAttachedFiles([]);
    setActiveProject(updatedProject);
  };

  const handleCancelConsent = () => {
    setPendingConsent(null);
  };

  const handleDeleteProject = async (project: Project, deleteFiles: boolean) => {
    await deleteProjectApi(project.id, deleteFiles);
    if (pendingConsent?.id === project.id) {
      setPendingConsent(null);
    }
    await refreshLandingData();
  };

  const handleAttachFile = (filename: string) => {
    setAttachedFiles((prev) =>
      prev.includes(filename) ? prev : [...prev, filename]
    );
  };

  const handleDetachFile = (filename: string) => {
    setAttachedFiles((prev) => prev.filter((f) => f !== filename));
  };

  const handleCloseProject = () => {
    setActiveProject(null);
    setAttachedFiles([]);
    setProjectSettingsOpen(false);
    setSandboxOpen(false);
  };

  const handleProjectUpdated = (updated: Project, pathChanged: boolean) => {
    setActiveProject(updated);
    if (pathChanged) {
      setAttachedFiles([]);
      setFileRefreshKey((key) => key + 1);
    }
  };

  const settingsModal = settingsOpen && (
    <SettingsPanel
      settings={settings}
      onClose={() => setSettingsOpen(false)}
      onSettingsUpdated={onSettingsUpdated}
    />
  );

  if (activeProject === null) {
    return (
      <>
        <LandingPage
          version={version}
          projects={projects}
          loading={landingLoading}
          error={landingError}
          pendingConsent={pendingConsent}
          onRefresh={refreshLandingData}
          onCreate={handleProjectCreated}
          onOpenProject={handleOpenProject}
          onGrantConsent={handleGrantConsent}
          onCancelConsent={handleCancelConsent}
          onDeleteProject={handleDeleteProject}
          onOpenSettings={() => setSettingsOpen(true)}
        />
        {settingsModal}
      </>
    );
  }

  return (
    <div className="app-container workspace">
      <header className="workspace-header">
        <div className="workspace-header-left">
          <button type="button" className="btn-back" onClick={handleCloseProject}>
            {t('app.back_projects')}
          </button>
          <button
            type="button"
            className="btn-back workspace-settings-btn"
            onClick={() => setProjectSettingsOpen(true)}
            title={t('project_settings.title')}
          >
            ⚙ {t('project_settings.title')}
          </button>
          <button
            type="button"
            className="btn-back workspace-settings-btn"
            onClick={() => setSandboxOpen(true)}
            title={t('sandbox.title')}
          >
            ⚡ {t('sandbox.title')}
          </button>
        </div>
        <div className="workspace-title">
          <span className="workspace-project-name">{activeProject.name}</span>
          <span className="workspace-project-path" title={activeProject.project_path}>
            {activeProject.project_path}
          </span>
        </div>
        <div className="workspace-brand">LocalForge</div>
      </header>
      <main className="app-main">
        <div className="main-content">
          <FileBrowser
            key={`${activeProject.id}:${activeProject.project_path}`}
            projectId={activeProject.id}
            attachedFiles={attachedFiles}
            onAttachFile={handleAttachFile}
            onDetachFile={handleDetachFile}
            refreshKey={fileRefreshKey}
          />
          <ChatInterface
            key={`chat:${activeProject.id}:${activeProject.project_path}`}
            projectId={activeProject.id}
            attachedFiles={attachedFiles}
            defaultLocalAi={settings.default_local_ai || ''}
            onRemoveAttachment={handleDetachFile}
            onFilesChanged={() => setFileRefreshKey((key) => key + 1)}
          />
        </div>
      </main>
      {projectSettingsOpen && (
        <ProjectSettingsPanel
          project={activeProject}
          onClose={() => setProjectSettingsOpen(false)}
          onProjectUpdated={handleProjectUpdated}
        />
      )}
      {sandboxOpen && (
        <SandboxPanel
          projectId={activeProject.id}
          onClose={() => setSandboxOpen(false)}
          onFilesChanged={() => setFileRefreshKey((key) => key + 1)}
        />
      )}
    </div>
  );
};

const App = () => {
  const [settings, setSettings] = useState<AppSettings>(defaultSettings);

  useEffect(() => {
    let cancelled = false;
    getSettingsApi()
      .then((loaded) => {
        if (!cancelled) {
          setSettings(loaded);
        }
      })
      .catch(() => {
        // Le impostazioni predefinite (inglese) restano attive se il backend non risponde.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const language: Language = settings.language === 'it' ? 'it' : 'en';

  return (
    <I18nProvider language={language}>
      <AppContent settings={settings} onSettingsUpdated={setSettings} />
    </I18nProvider>
  );
};

export default App;
