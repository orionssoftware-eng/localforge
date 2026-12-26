import React, { useState } from 'react';
import FolderBrowserModal from './FolderBrowserModal';
import { useI18n } from '../i18n';

interface ProjectInitializerProps {
  onCreate: (projectName: string, projectPath: string) => Promise<void>;
}

const ProjectInitializer: React.FC<ProjectInitializerProps> = ({ onCreate }) => {
  const { t } = useI18n();
  const [projectName, setProjectName] = useState('');
  const [projectPath, setProjectPath] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [showBrowser, setShowBrowser] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event?: React.FormEvent) => {
    if (event) event.preventDefault();

    const name = projectName.trim();
    const path = projectPath.trim();

    if (!name) {
      setError(t('init.error_name'));
      return;
    }
    if (!path) {
      setError(t('init.error_path'));
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      await onCreate(name, path);
      setProjectName('');
      setProjectPath('');
    } catch (err) {
      setError(err instanceof Error ? err.message : t('init.error_create'));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <form className="project-form" onSubmit={handleSubmit}>
      <h2 className="form-title">{t('init.title')}</h2>

      <label className="form-field">
        <span>{t('init.name')}</span>
        <input
          type="text"
          value={projectName}
          onChange={(e) => setProjectName(e.target.value)}
          placeholder={t('init.name_placeholder')}
          disabled={isLoading}
        />
      </label>

      <label className="form-field">
        <span>{t('init.path')}</span>
        <div className="path-input-row">
          <input
            type="text"
            value={projectPath}
            onChange={(e) => setProjectPath(e.target.value)}
            placeholder={t('init.path_placeholder')}
            disabled={isLoading}
          />
          <button
            type="button"
            className="btn-secondary path-inspect-btn"
            onClick={() => setShowBrowser(true)}
            disabled={isLoading}
          >
            {t('init.browse_btn')}
          </button>
        </div>
        <small className="field-hint">{t('init.path_hint')}</small>
      </label>

      <button type="submit" className="btn-primary" disabled={isLoading}>
        {isLoading ? t('init.creating') : t('init.create')}
      </button>

      {error && <p className="form-error">{error}</p>}

      {showBrowser && (
        <FolderBrowserModal
          initialPath={projectPath.trim() || undefined}
          onSelect={(selected) => {
            setProjectPath(selected);
            setError(null);
            setShowBrowser(false);
          }}
          onClose={() => setShowBrowser(false)}
        />
      )}
    </form>
  );
};

export default ProjectInitializer;
