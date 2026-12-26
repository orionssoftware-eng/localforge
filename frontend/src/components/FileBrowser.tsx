import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  readFileContentApi,
  writeFileContentApi,
  getProjectTreeApi,
  getProjectHistoryApi,
  restoreHistoryEntryApi,
  renameFolderApi,
  deleteFolderApi,
  createFileApi,
  createFolderApi,
  renameFileApi,
  deleteFileApi,
  searchProjectApi,
  TreeEntry,
  FileHistoryEntry,
  SearchResponse,
} from '../api/backend';
import DirectoryTree from './DirectoryTree';
import CodeEditor, { CodeEditorHandle } from './CodeEditor';
import { useI18n } from '../i18n';

interface FileBrowserProps {
  projectId: number;
  attachedFiles: string[];
  onAttachFile: (filename: string) => void;
  onDetachFile: (filename: string) => void;
  refreshKey?: number;
}

const PencilIcon = () => (
  <svg
    viewBox="0 0 24 24"
    width="14"
    height="14"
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
    width="14"
    height="14"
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

const ClipboardIcon = () => (
  <svg
    viewBox="0 0 24 24"
    width="15"
    height="15"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <rect x="8" y="2" width="8" height="4" rx="1" />
    <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
  </svg>
);

const HISTORY_ACTION_KEYS: Record<string, string> = {
  created: 'fb.history_created',
  modified: 'fb.history_modified',
  deleted: 'fb.history_deleted',
  restored: 'fb.history_restored',
  renamed: 'fb.history_renamed',
  folder_created: 'fb.history_folder_created',
  folder_renamed: 'fb.history_folder_renamed',
  folder_deleted: 'fb.history_folder_deleted',
};

const HISTORY_SOURCE_KEYS: Record<string, string> = {
  agent: 'fb.source_agent',
  editor: 'fb.source_editor',
  upload: 'fb.source_upload',
  folder: 'fb.source_folder',
  ui: 'fb.source_ui',
  restore: 'fb.source_restore',
  app: 'fb.source_app',
};

const historyTone = (action: string): string => {
  if (action === 'created' || action === 'folder_created') return 'created';
  if (action === 'deleted' || action === 'folder_deleted') return 'deleted';
  if (action === 'restored') return 'restored';
  if (action === 'renamed' || action === 'folder_renamed') return 'folder';
  return 'modified';
};

const formatHistoryTime = (iso: string, locale: string): string => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
};

const baseNameOf = (path: string): string => {
  const parts = path.split('/').filter(Boolean);
  return parts[parts.length - 1] || path;
};

const FileBrowser: React.FC<FileBrowserProps> = ({
  projectId,
  attachedFiles,
  onAttachFile,
  onDetachFile,
  refreshKey = 0,
}) => {
  const { t, language } = useI18n();
  const locale = language === 'it' ? 'it-IT' : 'en-US';
  const historyActionLabel = (action: string): string => {
    const key = HISTORY_ACTION_KEYS[action];
    return key ? t(key) : action || t('fb.history_change');
  };
  const historySourceLabel = (source: string): string => {
    const key = HISTORY_SOURCE_KEYS[source];
    return key ? t(key) : source || t('fb.source_app');
  };
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>('');
  const [savedContent, setSavedContent] = useState<string>('');
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [revealRequest, setRevealRequest] = useState<{ line: number; token: number } | null>(
    null
  );

  const [history, setHistory] = useState<FileHistoryEntry[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [tree, setTree] = useState<TreeEntry[]>([]);
  const [treeLoading, setTreeLoading] = useState(false);
  const [treeError, setTreeError] = useState<string | null>(null);
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);

  // Ricerca nel progetto
  const [searchInput, setSearchInput] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Modali cartelle
  const [renameTarget, setRenameTarget] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState(false);
  const [folderBusy, setFolderBusy] = useState(false);
  const [folderError, setFolderError] = useState<string | null>(null);

  // Creazione file/cartella
  const [createKind, setCreateKind] = useState<'file' | 'folder' | null>(null);
  const [createParent, setCreateParent] = useState('');
  const [createName, setCreateName] = useState('');
  const [createBusy, setCreateBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Rinomina/eliminazione file
  const [fileRenameTarget, setFileRenameTarget] = useState<string | null>(null);
  const [fileRenameValue, setFileRenameValue] = useState('');
  const [fileDeleteTarget, setFileDeleteTarget] = useState<string | null>(null);
  const [fileDeleteConfirm, setFileDeleteConfirm] = useState(false);
  const [fileBusy, setFileBusy] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  // Ripristino dalla cronologia
  const [restoreTarget, setRestoreTarget] = useState<FileHistoryEntry | null>(null);
  const [restoreBusy, setRestoreBusy] = useState(false);
  const [restoreError, setRestoreError] = useState<string | null>(null);

  const editorRef = useRef<CodeEditorHandle>(null);

  const isDirty = selectedFile !== null && fileContent !== savedContent;

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const entries = await getProjectHistoryApi(projectId);
      setHistory(entries);
    } catch (err) {
      setHistoryError(
        err instanceof Error ? err.message : t('fb.history_error')
      );
    } finally {
      setHistoryLoading(false);
    }
  }, [projectId, t]);

  const loadTree = useCallback(async () => {
    setTreeLoading(true);
    setTreeError(null);
    try {
      const projectTree = await getProjectTreeApi(projectId);
      setTree(projectTree);
    } catch (err) {
      setTreeError(
        err instanceof Error ? err.message : t('fb.tree_error')
      );
    } finally {
      setTreeLoading(false);
    }
  }, [projectId, t]);

  const refreshAll = useCallback(async () => {
    await Promise.all([loadTree(), loadHistory()]);
  }, [loadTree, loadHistory]);

  useEffect(() => {
    void loadTree();
    void loadHistory();
  }, [loadTree, loadHistory, refreshKey]);

  const handleOpenFile = async (filename: string, line?: number) => {
    setError(null);
    setStatusMessage(null);
    try {
      const content = await readFileContentApi(projectId, filename);
      setSelectedFile(filename);
      setFileContent(content);
      setSavedContent(content);
      setSelectedFolder(null);
      setRevealRequest(
        typeof line === 'number' && line > 0 ? { line, token: Date.now() } : null
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : t('fb.read_error'));
    }
  };

  const handleSaveFile = async () => {
    if (selectedFile === null || isSaving) return;

    setIsSaving(true);
    setError(null);
    setStatusMessage(null);
    try {
      const response = await writeFileContentApi(projectId, selectedFile, fileContent);
      setSavedContent(fileContent);
      setStatusMessage(response.message || t('fb.save_ok'));
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : t('fb.save_error'));
    } finally {
      setIsSaving(false);
    }
  };

  const handlePasteClipboard = async () => {
    if (selectedFile === null) return;
    setError(null);
    try {
      const clipboardText = await navigator.clipboard.readText();
      if (!clipboardText) {
        setError(t('fb.clipboard_empty'));
        return;
      }
      editorRef.current?.insertText(clipboardText);
      setStatusMessage(t('fb.clipboard_paste_done', { count: clipboardText.length }));
    } catch (err) {
      setError(
        err instanceof Error
          ? t('fb.clipboard_read_error', { message: err.message })
          : t('fb.clipboard_read_error_generic')
      );
    }
  };

  // --- Ricerca ---

  const runSearch = async (rawQuery?: string) => {
    const query = (rawQuery !== undefined ? rawQuery : searchInput).trim();
    setSearchError(null);
    if (query.length < 2) {
      setSearchResults(null);
      setSearchError(t('fb.search_min'));
      return;
    }
    setSearchLoading(true);
    try {
      const results = await searchProjectApi(projectId, query);
      setSearchResults(results);
    } catch (err) {
      setSearchError(
        err instanceof Error ? err.message : t('fb.search_error')
      );
    } finally {
      setSearchLoading(false);
    }
  };

  const handleSearchSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    await runSearch();
  };

  // --- Creazione file/cartella ---

  const openCreateModal = (kind: 'file' | 'folder') => {
    setCreateKind(kind);
    setCreateParent(selectedFolder || '');
    setCreateName('');
    setCreateError(null);
  };

  const closeCreateModal = () => {
    if (createBusy) return;
    setCreateKind(null);
    setCreateName('');
    setCreateError(null);
  };

  const handleCreateConfirm = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!createKind) return;
    const name = createName.trim();
    if (!name) {
      setCreateError(t('fb.enter_name'));
      return;
    }
    if (/[\\/]/.test(name)) {
      setCreateError(t('fb.name_invalid'));
      return;
    }

    setCreateBusy(true);
    setCreateError(null);
    try {
      if (createKind === 'file') {
        const result = await createFileApi(projectId, createParent, name, '');
        setCreateKind(null);
        setStatusMessage(result.message || t('fb.file_created', { path: result.path }));
        await refreshAll();
        await handleOpenFile(result.path);
      } else {
        const result = await createFolderApi(projectId, createParent, name);
        setCreateKind(null);
        setSelectedFolder(result.path);
        setStatusMessage(result.message || t('fb.folder_created', { path: result.path }));
        await refreshAll();
      }
    } catch (err) {
      setCreateError(
        err instanceof Error
          ? err.message
          : createKind === 'file'
            ? t('fb.error_create_file')
            : t('fb.error_create_folder')
      );
    } finally {
      setCreateBusy(false);
    }
  };

  // --- Cartelle ---

  const openRenameModal = () => {
    if (!selectedFolder) return;
    setRenameTarget(selectedFolder);
    setRenameValue(baseNameOf(selectedFolder));
    setFolderError(null);
  };

  const closeRenameModal = () => {
    if (folderBusy) return;
    setRenameTarget(null);
    setRenameValue('');
    setFolderError(null);
  };

  const handleRenameConfirm = async (event?: React.FormEvent) => {
    if (event) event.preventDefault();
    if (!renameTarget) return;

    const newName = renameValue.trim();
    if (!newName) {
      setFolderError(t('fb.enter_folder_name'));
      return;
    }
    if (/[\\/]/.test(newName)) {
      setFolderError(t('fb.name_invalid'));
      return;
    }

    setFolderBusy(true);
    setFolderError(null);
    try {
      const result = await renameFolderApi(projectId, renameTarget, newName);
      const oldPath = result.old_path;
      const newPath = result.new_path;

      setRenameTarget(null);
      setRenameValue('');

      setSelectedFolder((prev) => {
        if (!prev) return prev;
        if (prev === oldPath) return newPath;
        if (prev.startsWith(`${oldPath}/`)) {
          return `${newPath}${prev.slice(oldPath.length)}`;
        }
        return prev;
      });

      if (
        selectedFile &&
        (selectedFile === oldPath || selectedFile.startsWith(`${oldPath}/`))
      ) {
        const updatedFile = `${newPath}${selectedFile.slice(oldPath.length)}`;
        setSelectedFile(updatedFile);
        try {
          const content = await readFileContentApi(projectId, updatedFile);
          setFileContent(content);
          setSavedContent(content);
        } catch {
          setSelectedFile(null);
          setFileContent('');
          setSavedContent('');
        }
      }

      attachedFiles
        .filter((file) => file === oldPath || file.startsWith(`${oldPath}/`))
        .forEach((file) => onDetachFile(file));

      setStatusMessage(result.message || t('fb.renamed_folder', { path: newPath }));
      await refreshAll();
    } catch (err) {
      setFolderError(
        err instanceof Error ? err.message : t('fb.rename_folder_error')
      );
    } finally {
      setFolderBusy(false);
    }
  };

  const openDeleteModal = () => {
    if (!selectedFolder) return;
    setDeleteTarget(selectedFolder);
    setDeleteConfirm(false);
    setFolderError(null);
  };

  const closeDeleteModal = () => {
    if (folderBusy) return;
    setDeleteTarget(null);
    setDeleteConfirm(false);
    setFolderError(null);
  };

  const handleDeleteConfirm = async () => {
    if (!deleteTarget || !deleteConfirm) return;

    setFolderBusy(true);
    setFolderError(null);
    try {
      const deletedPath = deleteTarget;
      const result = await deleteFolderApi(projectId, deletedPath);

      setDeleteTarget(null);
      setDeleteConfirm(false);

      setSelectedFolder((prev) => {
        if (!prev) return prev;
        if (prev === deletedPath || prev.startsWith(`${deletedPath}/`)) return null;
        return prev;
      });

      if (
        selectedFile &&
        (selectedFile === deletedPath || selectedFile.startsWith(`${deletedPath}/`))
      ) {
        setSelectedFile(null);
        setFileContent('');
        setSavedContent('');
      }

      attachedFiles
        .filter((file) => file === deletedPath || file.startsWith(`${deletedPath}/`))
        .forEach((file) => onDetachFile(file));

      setStatusMessage(result.message || t('fb.deleted_folder', { path: deletedPath }));
      await refreshAll();
    } catch (err) {
      setFolderError(
        err instanceof Error ? err.message : t('fb.delete_folder_error')
      );
    } finally {
      setFolderBusy(false);
    }
  };

  // --- File: rinomina / eliminazione ---

  const openFileRenameModal = () => {
    if (!selectedFile) return;
    setFileRenameTarget(selectedFile);
    setFileRenameValue(baseNameOf(selectedFile));
    setFileError(null);
  };

  const closeFileRenameModal = () => {
    if (fileBusy) return;
    setFileRenameTarget(null);
    setFileRenameValue('');
    setFileError(null);
  };

  const handleFileRenameConfirm = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!fileRenameTarget) return;
    const newName = fileRenameValue.trim();
    if (!newName) {
      setFileError(t('fb.enter_file_name'));
      return;
    }
    if (/[\\/]/.test(newName)) {
      setFileError(t('fb.name_invalid'));
      return;
    }

    setFileBusy(true);
    setFileError(null);
    try {
      const oldPath = fileRenameTarget;
      const wasAttached = attachedFiles.includes(oldPath);
      const result = await renameFileApi(projectId, oldPath, newName);
      setFileRenameTarget(null);
      setFileRenameValue('');
      if (wasAttached) {
        onDetachFile(oldPath);
        onAttachFile(result.new_path);
      }
      if (selectedFile === oldPath) {
        setSelectedFile(result.new_path);
      }
      setStatusMessage(result.message || t('fb.renamed_file', { path: result.new_path }));
      await refreshAll();
    } catch (err) {
      setFileError(
        err instanceof Error ? err.message : t('fb.rename_file_error')
      );
    } finally {
      setFileBusy(false);
    }
  };

  const openFileDeleteModal = () => {
    if (!selectedFile) return;
    setFileDeleteTarget(selectedFile);
    setFileDeleteConfirm(false);
    setFileError(null);
  };

  const closeFileDeleteModal = () => {
    if (fileBusy) return;
    setFileDeleteTarget(null);
    setFileDeleteConfirm(false);
    setFileError(null);
  };

  const handleFileDeleteConfirm = async () => {
    if (!fileDeleteTarget || !fileDeleteConfirm) return;
    setFileBusy(true);
    setFileError(null);
    try {
      const deletedPath = fileDeleteTarget;
      const result = await deleteFileApi(projectId, deletedPath);
      setFileDeleteTarget(null);
      setFileDeleteConfirm(false);
      if (selectedFile === deletedPath) {
        setSelectedFile(null);
        setFileContent('');
        setSavedContent('');
      }
      if (attachedFiles.includes(deletedPath)) {
        onDetachFile(deletedPath);
      }
      setStatusMessage(result.message || t('fb.deleted_file', { path: deletedPath }));
      await refreshAll();
    } catch (err) {
      setFileError(
        err instanceof Error ? err.message : t('fb.delete_file_error')
      );
    } finally {
      setFileBusy(false);
    }
  };

  // --- Ripristino dalla cronologia ---

  const openRestoreModal = (entry: FileHistoryEntry) => {
    setRestoreTarget(entry);
    setRestoreError(null);
  };

  const closeRestoreModal = () => {
    if (restoreBusy) return;
    setRestoreTarget(null);
    setRestoreError(null);
  };

  const handleRestoreConfirm = async () => {
    if (!restoreTarget) return;
    setRestoreBusy(true);
    setRestoreError(null);
    try {
      const entry = restoreTarget;
      const result = await restoreHistoryEntryApi(projectId, entry.id);
      setRestoreTarget(null);
      setStatusMessage(result.message || t('fb.restored_ok'));
      setSelectedFolder(null);
      await refreshAll();

      const affectedPaths = [entry.path, entry.new_path].filter(Boolean) as string[];
      const affectsSelectedFile =
        selectedFile !== null &&
        affectedPaths.some(
          (affected) =>
            selectedFile === affected || selectedFile.startsWith(`${affected}/`)
        );
      if (affectsSelectedFile && selectedFile) {
        try {
          const content = await readFileContentApi(projectId, selectedFile);
          setFileContent(content);
          setSavedContent(content);
        } catch {
          setSelectedFile(null);
          setFileContent('');
          setSavedContent('');
        }
      }
    } catch (err) {
      setRestoreError(
        err instanceof Error ? err.message : t('fb.restore_error')
      );
    } finally {
      setRestoreBusy(false);
    }
  };

  return (
    <>
      <div className="file-browser">
        <h1 className="file-browser-header">{t('fb.title')}</h1>

        <div style={{ marginBottom: '10px' }}>
          <button
            onClick={() => { void refreshAll(); }}
            disabled={treeLoading || historyLoading}
          >
            {treeLoading || historyLoading ? t('fb.loading') : t('fb.refresh')}
          </button>
        </div>

        {error && <p className="file-error">{error}</p>}
        {statusMessage && <p className="file-status">{statusMessage}</p>}

        <div className="search-section">
          <form className="project-search" onSubmit={(event) => { void handleSearchSubmit(event); }}>
            <input
              type="text"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder={t('fb.search_placeholder')}
              aria-label={t('fb.search_aria')}
            />
            <button
              type="submit"
              className="search-submit-btn"
              disabled={searchLoading || searchInput.trim().length < 2}
            >
              {searchLoading ? t('fb.searching') : t('fb.search_btn')}
            </button>
          </form>
          {searchError && <p className="file-error">{searchError}</p>}
          {searchResults && (
            <div className="search-results">
              {searchResults.file_matches.length === 0 &&
                searchResults.content_matches.length === 0 && (
                  <p className="search-empty">
                    {t('fb.search_empty', { query: searchResults.query })}
                  </p>
                )}

              {searchResults.file_matches.length > 0 && (
                <div className="search-group">
                  <h4>{t('fb.file_matches', { count: searchResults.file_matches.length })}</h4>
                  <ul className="search-list">
                    {searchResults.file_matches.map((match) => (
                      <li key={`file:${match.path}`}>
                        <button
                          type="button"
                          className="search-result-btn"
                          onClick={() => { void handleOpenFile(match.path); }}
                          title={match.path}
                        >
                          <span className="search-result-path">{match.path}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {searchResults.content_matches.length > 0 && (
                <div className="search-group">
                  <h4>{t('fb.content_matches', { count: searchResults.content_matches.length })}</h4>
                  <ul className="search-list">
                    {searchResults.content_matches.map((match, index) => (
                      <li key={`content:${match.path}:${match.line}:${index}`}>
                        <button
                          type="button"
                          className="search-result-btn content"
                          onClick={() => { void handleOpenFile(match.path, match.line); }}
                          title={`${match.path}:${match.line}`}
                        >
                          <span className="search-result-location">
                            {match.path}:{match.line}
                          </span>
                          <span className="search-result-snippet">{match.text}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="history-section">
          <h2 className="file-list-header">{t('fb.history_title')}</h2>

          {historyError && <p className="file-error">{historyError}</p>}
          {historyLoading && history.length === 0 ? (
            <p className="history-empty">{t('fb.history_loading')}</p>
          ) : history.length === 0 ? (
            <p className="history-empty">{t('fb.history_empty')}</p>
          ) : (
            <ol className="history-list">
              {history.map((entry) => {
                const tone = historyTone(entry.action);
                const actionLabel = historyActionLabel(entry.action);
                const sourceLabel = historySourceLabel(entry.source);
                return (
                  <li key={entry.id} className={`history-item ${tone}`}>
                    <span className="history-dot" aria-hidden="true" />
                    <div className="history-body">
                      <div className="history-top">
                        <span className="history-action">{actionLabel}</span>
                        <div className="history-top-right">
                          <time
                            className="history-time"
                            dateTime={entry.timestamp}
                            title={entry.timestamp}
                          >
                            {formatHistoryTime(entry.timestamp, locale)}
                          </time>
                          {entry.can_restore && (
                            <button
                              type="button"
                              className="history-restore-btn"
                              onClick={() => openRestoreModal(entry)}
                              title={t('fb.restore_title')}
                            >
                              {t('fb.restore_btn')}
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="history-path">
                        <code>{entry.path}</code>
                        {entry.new_path && entry.new_path !== entry.path && (
                          <>
                            <span className="history-arrow" aria-hidden="true">→</span>
                            <code>{entry.new_path}</code>
                          </>
                        )}
                      </div>
                      <div className="history-meta">
                        <span className="history-source">{sourceLabel}</span>
                        {entry.detail && (
                          <span className="history-detail">{entry.detail}</span>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>

        {selectedFile !== null && (
          <div className="file-editor">
            <div className="file-editor-heading">
              <h3 className="file-title">
                {t('fb.file_label')} <code>{selectedFile}</code>
              </h3>
              {isDirty ? (
                <span className="dirty-badge" title={t('fb.unsaved_title')}>
                  {t('fb.unsaved')}
                </span>
              ) : (
                <span className="saved-badge">{t('fb.saved')}</span>
              )}
            </div>
            <CodeEditor
              key={selectedFile}
              ref={editorRef}
              value={fileContent}
              filename={selectedFile}
              revealRequest={revealRequest}
              onChange={setFileContent}
              onSave={() => { void handleSaveFile(); }}
            />
            <div className="editor-toolbar">
              <button
                type="button"
                className="editor-clipboard-btn"
                onClick={() => { void handlePasteClipboard(); }}
                disabled={isSaving}
              >
                <ClipboardIcon /> {t('fb.paste_clipboard')}
              </button>
              <button
                type="button"
                className="editor-search-btn"
                onClick={() => editorRef.current?.openSearch()}
                disabled={isSaving}
              >
                🔍 {t('fb.search_in_file')}
              </button>
              <button
                type="button"
                className="editor-save-btn"
                onClick={() => { void handleSaveFile(); }}
                disabled={isSaving}
              >
                {isSaving ? t('fb.saving') : t('fb.save')}
              </button>
              <button
                type="button"
                className="editor-secondary-btn"
                onClick={openFileRenameModal}
                disabled={isSaving || fileBusy}
              >
                <PencilIcon /> {t('fb.rename')}
              </button>
              <button
                type="button"
                className="editor-danger-btn"
                onClick={openFileDeleteModal}
                disabled={isSaving || fileBusy}
              >
                <TrashIcon /> {t('fb.delete')}
              </button>
            </div>
            <p className="editor-hint">{t('fb.editor_hint')}</p>
          </div>
        )}

        <div className="tree-section">
          <div className="tree-header-row">
            <h2 className="file-list-header">{t('fb.tree_title')}</h2>
            <div className="tree-create-actions">
              <button
                type="button"
                className="tree-create-btn"
                onClick={() => openCreateModal('file')}
                disabled={folderBusy || fileBusy}
              >
                {t('fb.new_file')}
              </button>
              <button
                type="button"
                className="tree-create-btn"
                onClick={() => openCreateModal('folder')}
                disabled={folderBusy || fileBusy}
              >
                {t('fb.new_folder')}
              </button>
            </div>
          </div>

          {treeError && <p className="file-error">{treeError}</p>}

          {selectedFolder && (
            <div className="folder-selection-bar">
              <div className="folder-selection-info">
                <span className="folder-selection-label">{t('fb.selected_folder')}</span>
                <code className="folder-selection-path" title={selectedFolder}>
                  {selectedFolder}
                </code>
              </div>
              <div className="folder-selection-actions">
                <button
                  type="button"
                  className="folder-action-btn rename"
                  onClick={openRenameModal}
                  disabled={folderBusy}
                >
                  <PencilIcon /> {t('fb.rename')}
                </button>
                <button
                  type="button"
                  className="folder-action-btn delete"
                  onClick={openDeleteModal}
                  disabled={folderBusy}
                >
                  <TrashIcon /> {t('fb.delete')}
                </button>
              </div>
            </div>
          )}

          {treeLoading && tree.length === 0 ? (
            <p className="tree-empty">{t('fb.tree_loading')}</p>
          ) : (
            <DirectoryTree
              tree={tree}
              selectedFolder={selectedFolder}
              selectedFile={selectedFile}
              attachedFiles={attachedFiles}
              onSelectFolder={(path) => setSelectedFolder(path)}
              onSelectFile={(path) => { void handleOpenFile(path); }}
              onAttachFile={onAttachFile}
              onDetachFile={onDetachFile}
            />
          )}
        </div>
      </div>

      {createKind && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-label={createKind === 'file' ? t('fb.new_file') : t('fb.new_folder')}
        >
          <form className="consent-modal" onSubmit={(event) => { void handleCreateConfirm(event); }}>
            <h3>{createKind === 'file' ? t('fb.new_file') : t('fb.new_folder')}</h3>
            <p>{t('fb.create_destination')}</p>
            <code className="consent-path">{createParent || t('fb.project_root')}</code>
            <label className="form-field">
              <span>{t('fb.name')}</span>
              <input
                type="text"
                value={createName}
                onChange={(event) => setCreateName(event.target.value)}
                placeholder={createKind === 'file' ? t('fb.file_placeholder') : t('fb.folder_placeholder')}
                disabled={createBusy}
                autoFocus
              />
            </label>
            <p className="field-hint">
              {createKind === 'file' ? t('fb.new_file_hint') : t('fb.new_folder_hint')}
            </p>
            {createError && <p className="form-error">{createError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeCreateModal}
                disabled={createBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={createBusy || !createName.trim()}
              >
                {createBusy ? t('fb.creating') : t('fb.create')}
              </button>
            </div>
          </form>
        </div>
      )}

      {renameTarget && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={t('fb.rename_folder')}>
          <form className="consent-modal" onSubmit={handleRenameConfirm}>
            <h3>{t('fb.rename_folder')}</h3>
            <p>{t('fb.selected_folder_colon')}</p>
            <code className="consent-path">{renameTarget}</code>
            <label className="form-field">
              <span>{t('fb.new_name')}</span>
              <input
                type="text"
                value={renameValue}
                onChange={(e) => setRenameValue(e.target.value)}
                placeholder={t('fb.new_folder_name_placeholder')}
                disabled={folderBusy}
                autoFocus
              />
            </label>
            <p className="field-hint">{t('fb.rename_folder_hint')}</p>
            {folderError && <p className="form-error">{folderError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeRenameModal}
                disabled={folderBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={folderBusy || !renameValue.trim()}
              >
                {folderBusy ? t('fb.renaming') : t('fb.confirm_rename')}
              </button>
            </div>
          </form>
        </div>
      )}

      {deleteTarget && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={t('fb.delete_folder')}>
          <div className="consent-modal danger-modal">
            <h3>{t('fb.delete_folder')}</h3>
            <p>
              {t('fb.delete_folder_q_before')} <strong>{deleteTarget}</strong>{' '}
              {t('fb.delete_folder_q_after')}
            </p>
            <p className="danger-warning">{t('fb.delete_folder_warning')}</p>
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={deleteConfirm}
                onChange={(e) => setDeleteConfirm(e.target.checked)}
                disabled={folderBusy}
              />
              <span>{t('fb.delete_folder_confirm')}</span>
            </label>
            {folderError && <p className="form-error">{folderError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeDeleteModal}
                disabled={folderBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={() => { void handleDeleteConfirm(); }}
                disabled={folderBusy || !deleteConfirm}
              >
                {folderBusy ? t('fb.deleting') : t('fb.delete_folder_btn')}
              </button>
            </div>
          </div>
        </div>
      )}

      {fileRenameTarget && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={t('fb.rename_file')}>
          <form className="consent-modal" onSubmit={(event) => { void handleFileRenameConfirm(event); }}>
            <h3>{t('fb.rename_file')}</h3>
            <p>{t('fb.selected_file_colon')}</p>
            <code className="consent-path">{fileRenameTarget}</code>
            <label className="form-field">
              <span>{t('fb.new_name')}</span>
              <input
                type="text"
                value={fileRenameValue}
                onChange={(e) => setFileRenameValue(e.target.value)}
                placeholder={t('fb.new_file_name_placeholder')}
                disabled={fileBusy}
                autoFocus
              />
            </label>
            <p className="field-hint">{t('fb.rename_file_hint')}</p>
            {fileError && <p className="form-error">{fileError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeFileRenameModal}
                disabled={fileBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={fileBusy || !fileRenameValue.trim()}
              >
                {fileBusy ? t('fb.renaming') : t('fb.confirm_rename')}
              </button>
            </div>
          </form>
        </div>
      )}

      {fileDeleteTarget && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={t('fb.delete_file')}>
          <div className="consent-modal danger-modal">
            <h3>{t('fb.delete_file')}</h3>
            <p>
              {t('fb.delete_file_q_before')} <strong>{fileDeleteTarget}</strong>?
            </p>
            <p className="danger-warning">{t('fb.delete_file_warning')}</p>
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={fileDeleteConfirm}
                onChange={(e) => setFileDeleteConfirm(e.target.checked)}
                disabled={fileBusy}
              />
              <span>{t('fb.delete_file_confirm')}</span>
            </label>
            {fileError && <p className="form-error">{fileError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeFileDeleteModal}
                disabled={fileBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={() => { void handleFileDeleteConfirm(); }}
                disabled={fileBusy || !fileDeleteConfirm}
              >
                {fileBusy ? t('fb.deleting') : t('fb.delete_file_btn')}
              </button>
            </div>
          </div>
        </div>
      )}

      {restoreTarget && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={t('fb.restore_modal_title')}>
          <div className="consent-modal">
            <h3>{t('fb.restore_modal_title')}</h3>
            <p>{t('fb.restore_selected_event')}</p>
            <code className="consent-path">
              {historyActionLabel(restoreTarget.action)}
              {' · '}
              {restoreTarget.path}
              {restoreTarget.new_path && restoreTarget.new_path !== restoreTarget.path
                ? ` → ${restoreTarget.new_path}`
                : ''}
            </code>
            <p className="field-hint">
              {t('fb.restore_hint', { time: formatHistoryTime(restoreTarget.timestamp, locale) })}
            </p>
            {restoreError && <p className="form-error">{restoreError}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={closeRestoreModal}
                disabled={restoreBusy}
              >
                {t('fb.cancel')}
              </button>
              <button
                type="button"
                className="btn-primary"
                onClick={() => { void handleRestoreConfirm(); }}
                disabled={restoreBusy}
              >
                {restoreBusy ? t('fb.restoring') : t('fb.confirm_restore')}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default FileBrowser;
