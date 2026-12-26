import React, { useState } from 'react';
import { TreeEntry } from '../api/backend';
import { useI18n } from '../i18n';

interface DirectoryTreeProps {
  tree: TreeEntry[];
  selectedFolder: string | null;
  selectedFile: string | null;
  attachedFiles: string[];
  onSelectFolder: (path: string) => void;
  onSelectFile: (path: string) => void;
  onAttachFile: (filename: string) => void;
  onDetachFile: (filename: string) => void;
}

const FolderIcon = () => (
  <svg
    className="tree-icon folder"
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
    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
  </svg>
);

const FileIcon = () => (
  <svg
    className="tree-icon file"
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
    <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z" />
    <path d="M14 3v5h5" />
  </svg>
);

interface TreeNodeProps {
  entry: TreeEntry;
  depth: number;
  selectedFolder: string | null;
  selectedFile: string | null;
  attachedFiles: string[];
  onSelectFolder: (path: string) => void;
  onSelectFile: (path: string) => void;
  onAttachFile: (filename: string) => void;
  onDetachFile: (filename: string) => void;
}

const TreeNode: React.FC<TreeNodeProps> = ({
  entry,
  depth,
  selectedFolder,
  selectedFile,
  attachedFiles,
  onSelectFolder,
  onSelectFile,
  onAttachFile,
  onDetachFile,
}) => {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(true);

  if (entry.type === 'folder') {
    const isSelected = selectedFolder === entry.path;
    const children = entry.children ?? [];
    const toggle = () => {
      onSelectFolder(entry.path);
      setExpanded((value) => !value);
    };

    return (
      <li className="tree-node">
        <div
          className={`tree-row folder${isSelected ? ' selected' : ''}`}
          style={{ paddingLeft: `${8 + depth * 16}px` }}
          role="button"
          tabIndex={0}
          title={t('tree.folder_title', { path: entry.path })}
          onClick={toggle}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              toggle();
            }
          }}
        >
          <span className="tree-caret" aria-hidden="true">
            {expanded ? '▾' : '▸'}
          </span>
          <FolderIcon />
          <span className="tree-name">{entry.name}</span>
        </div>
        {expanded && children.length > 0 && (
          <ul className="tree-children">
            {children.map((child) => (
              <TreeNode
                key={child.path}
                entry={child}
                depth={depth + 1}
                selectedFolder={selectedFolder}
                selectedFile={selectedFile}
                attachedFiles={attachedFiles}
                onSelectFolder={onSelectFolder}
                onSelectFile={onSelectFile}
                onAttachFile={onAttachFile}
                onDetachFile={onDetachFile}
              />
            ))}
          </ul>
        )}
      </li>
    );
  }

  const isSelected = selectedFile === entry.path;
  const isAttached = attachedFiles.includes(entry.path);
  return (
    <li className="tree-node">
      <div
        className={`tree-row file${isSelected ? ' selected' : ''}`}
        style={{ paddingLeft: `${8 + depth * 16 + 14}px` }}
        role="button"
        tabIndex={0}
        title={t('tree.file_title', { path: entry.path })}
        onClick={() => onSelectFile(entry.path)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            onSelectFile(entry.path);
          }
        }}
      >
        <FileIcon />
        <span className="tree-name">{entry.name}</span>
        <button
          type="button"
          className={`file-attach-btn tree-attach-btn${isAttached ? ' attached' : ''}`}
          title={
            isAttached
              ? t('tree.detach_title', { path: entry.path })
              : t('tree.attach_title', { path: entry.path })
          }
          onClick={(event) => {
            event.stopPropagation();
            if (isAttached) {
              onDetachFile(entry.path);
            } else {
              onAttachFile(entry.path);
            }
          }}
          onKeyDown={(event) => event.stopPropagation()}
        >
          {isAttached ? t('tree.detach') : t('tree.attach')}
        </button>
      </div>
    </li>
  );
};

const DirectoryTree: React.FC<DirectoryTreeProps> = (props) => {
  const { t } = useI18n();
  if (props.tree.length === 0) {
    return <p className="tree-empty">{t('tree.empty')}</p>;
  }

  return (
    <ul className="tree-root">
      {props.tree.map((entry) => (
        <TreeNode key={entry.path} entry={entry} depth={0} {...props} />
      ))}
    </ul>
  );
};

export default DirectoryTree;
