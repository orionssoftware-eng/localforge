import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  BrowseFoldersResponse,
  createBrowseFolderApi,
  listBrowseFoldersApi,
} from '../api/backend';
import { useI18n } from '../i18n';

interface FolderBrowserModalProps {
  initialPath?: string;
  onSelect: (absolutePath: string) => void;
  onClose: () => void;
}

const FolderBrowserModal: React.FC<FolderBrowserModalProps> = ({
  initialPath,
  onSelect,
  onClose,
}) => {
  const { t } = useI18n();
  const [data, setData] = useState<BrowseFoldersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState('');
  const [creating, setCreating] = useState(false);

  const load = async (path: string) => {
    setLoading(true);
    setError(null);
    try {
      const result = await listBrowseFoldersApi(path);
      setData(result);
      setSelected(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : t('folder_browser.error'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(initialPath || '');
    // Carica solo all'apertura della modale
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!data || creating || !newName.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const result = await createBrowseFolderApi(data.current, newName.trim());
      setData(result);
      setSelected(result.created ?? null);
      setNewName('');
      setShowCreate(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : t('folder_browser.error'));
    } finally {
      setCreating(false);
    }
  };

  const segments = data ? data.current.split('/').filter(Boolean) : [];
  const busy = loading || creating;

  return createPortal(
    <div
      className="modal-overlay settings-overlay folder-browser-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={t('folder_browser.title')}
      onClick={(event) => event.stopPropagation()}
    >
      <div className="settings-modal folder-browser-modal">
        <div className="settings-header">
          <div>
            <h2>{t('folder_browser.title')}</h2>
            <p className="settings-subtitle">{t('folder_browser.subtitle')}</p>
          </div>
          <button
            type="button"
            className="settings-close-btn"
            onClick={onClose}
            disabled={creating}
            aria-label={t('folder_browser.cancel')}
            title={t('folder_browser.cancel')}
          >
            ✕
          </button>
        </div>

        <div className="settings-body">
          <div className="folder-browser-toolbar">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => { void load(data?.parent ?? ''); }}
              disabled={busy || !data || data.parent === null}
            >
              {t('folder_browser.up')}
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setShowCreate((value) => !value);
                setNewName('');
              }}
              disabled={busy || !data}
            >
              {t('folder_browser.new_folder')}
            </button>
          </div>

          {data && (
            <div className="folder-browser-breadcrumb">
              <button
                type="button"
                className="breadcrumb-item"
                onClick={() => { void load(''); }}
                disabled={busy}
              >
                📁 {t('folder_browser.root')}
              </button>
              {segments.map((segment, index) => (
                <React.Fragment key={`${segment}-${index}`}>
                  <span className="breadcrumb-sep">/</span>
                  <button
                    type="button"
                    className="breadcrumb-item"
                    onClick={() => { void load(segments.slice(0, index + 1).join('/')); }}
                    disabled={busy}
                  >
                    {segment}
                  </button>
                </React.Fragment>
              ))}
            </div>
          )}

          {showCreate && (
            <form className="folder-browser-create" onSubmit={(event) => { void handleCreate(event); }}>
              <input
                type="text"
                value={newName}
                onChange={(event) => setNewName(event.target.value)}
                placeholder={t('folder_browser.new_folder_name_ph')}
                disabled={creating}
                autoFocus
              />
              <button type="submit" className="btn-secondary" disabled={creating || !newName.trim()}>
                {creating ? '...' : t('folder_browser.create')}
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setShowCreate(false)}
                disabled={creating}
              >
                {t('folder_browser.cancel')}
              </button>
            </form>
          )}

          {error && <p className="form-error">{error}</p>}

          <div className="folder-browser-list">
            {loading ? (
              <p className="field-hint">...</p>
            ) : data && data.folders.length === 0 ? (
              <p className="field-hint">{t('folder_browser.empty')}</p>
            ) : (
              data?.folders.map((folder) => (
                <div
                  key={folder.path}
                  className={`folder-browser-row${selected === folder.path ? ' selected' : ''}`}
                >
                  <button
                    type="button"
                    className="folder-browser-entry"
                    onClick={() => setSelected(folder.path)}
                    onDoubleClick={() => { void load(folder.path); }}
                    disabled={busy}
                  >
                    <span aria-hidden="true">📁</span>
                    <span>{folder.name}</span>
                  </button>
                  <button
                    type="button"
                    className="btn-secondary folder-browser-open-btn"
                    onClick={() => { void load(folder.path); }}
                    disabled={busy}
                  >
                    {t('folder_browser.open')}
                  </button>
                </div>
              ))
            )}
          </div>

          {data && (
            <div className="folder-browser-current">
              <span>{t('folder_browser.current_hint')}</span>
              <code>{data.current_absolute}</code>
            </div>
          )}
        </div>

        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={creating}>
            {t('folder_browser.cancel')}
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              if (data) onSelect(data.current_absolute);
            }}
            disabled={busy || !data}
          >
            {t('folder_browser.select_current')}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default FolderBrowserModal;
