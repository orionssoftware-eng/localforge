import React, { useEffect, useImperativeHandle, useRef, forwardRef } from 'react';
import { basicSetup } from 'codemirror';
import { EditorState, Compartment } from '@codemirror/state';
import { EditorView, keymap } from '@codemirror/view';
import { openSearchPanel } from '@codemirror/search';
import { javascript } from '@codemirror/lang-javascript';
import { python } from '@codemirror/lang-python';
import { html } from '@codemirror/lang-html';
import { css } from '@codemirror/lang-css';
import { json } from '@codemirror/lang-json';
import { markdown } from '@codemirror/lang-markdown';
import { xml } from '@codemirror/lang-xml';
import { sql } from '@codemirror/lang-sql';
import { java } from '@codemirror/lang-java';
import { cpp } from '@codemirror/lang-cpp';

export interface CodeEditorHandle {
  insertText: (text: string) => void;
  goToLine: (line: number) => void;
  openSearch: () => void;
  focus: () => void;
}

interface CodeEditorProps {
  value: string;
  filename: string;
  revealRequest?: { line: number; token: number } | null;
  onChange: (value: string) => void;
  onSave: () => void;
}

const getLanguageExtension = (filename: string) => {
  const lower = (filename || '').toLowerCase();
  const dot = lower.lastIndexOf('.');
  const ext = dot >= 0 ? lower.slice(dot + 1) : lower;

  switch (ext) {
    case 'js':
    case 'mjs':
    case 'cjs':
      return javascript();
    case 'jsx':
      return javascript({ jsx: true });
    case 'ts':
      return javascript({ typescript: true });
    case 'tsx':
      return javascript({ jsx: true, typescript: true });
    case 'py':
    case 'pyw':
      return python();
    case 'html':
    case 'htm':
      return html();
    case 'css':
    case 'scss':
    case 'less':
      return css();
    case 'json':
    case 'jsonc':
      return json();
    case 'md':
    case 'markdown':
      return markdown();
    case 'xml':
    case 'svg':
      return xml();
    case 'sql':
      return sql();
    case 'java':
      return java();
    case 'c':
    case 'h':
    case 'cpp':
    case 'cc':
    case 'cxx':
    case 'hpp':
    case 'hh':
    case 'cs':
      return cpp();
    default:
      return [];
  }
};

const editorTheme = EditorView.theme(
  {
    '&': {
      backgroundColor: '#030c18',
      color: '#e6f0ff',
      fontSize: '0.86rem',
      borderRadius: '12px',
      border: '1px solid rgba(125, 211, 252, 0.22)',
      minHeight: '220px',
      maxHeight: '520px',
      overflow: 'hidden',
    },
    '&.cm-focused': {
      outline: 'none',
      borderColor: '#38bdf8',
      boxShadow: '0 0 0 3px rgba(56, 189, 248, 0.14)',
    },
    '.cm-scroller': {
      fontFamily: "'Consolas', 'SFMono-Regular', monospace",
      lineHeight: '1.5',
      minHeight: '220px',
      maxHeight: '520px',
      overflow: 'auto',
    },
    '.cm-content': {
      caretColor: '#67e8f9',
      padding: '8px 0',
    },
    '.cm-gutters': {
      backgroundColor: 'rgba(6, 18, 34, 0.9)',
      color: '#5b7d9e',
      border: 'none',
      borderRight: '1px solid rgba(96, 165, 250, 0.14)',
    },
    '.cm-activeLine': {
      backgroundColor: 'rgba(56, 189, 248, 0.07)',
    },
    '.cm-activeLineGutter': {
      backgroundColor: 'rgba(56, 189, 248, 0.1)',
      color: '#bae6fd',
    },
    '.cm-selectionBackground, ::selection': {
      backgroundColor: 'rgba(59, 130, 246, 0.35) !important',
    },
    '.cm-searchMatch': {
      backgroundColor: 'rgba(250, 204, 21, 0.28)',
    },
    '.cm-searchMatch.cm-searchMatch-selected': {
      backgroundColor: 'rgba(249, 115, 22, 0.45)',
    },
    '.cm-panels': {
      backgroundColor: '#0b2038',
      color: '#dbeafe',
      borderColor: 'rgba(125, 211, 252, 0.25)',
    },
    '.cm-panels input, .cm-panels button': {
      backgroundColor: 'rgba(15, 37, 65, 0.85)',
      color: '#e0f2fe',
      border: '1px solid rgba(125, 211, 252, 0.3)',
      borderRadius: '6px',
      padding: '2px 6px',
    },
    '.cm-tooltip': {
      backgroundColor: '#0b2038',
      borderColor: 'rgba(125, 211, 252, 0.25)',
      color: '#e0f2fe',
    },
  },
  { dark: true }
);

const CodeEditor = forwardRef<CodeEditorHandle, CodeEditorProps>(
  ({ value, filename, revealRequest, onChange, onSave }, ref) => {
    const containerRef = useRef<HTMLDivElement>(null);
    const viewRef = useRef<EditorView | null>(null);
    const languageCompartment = useRef(new Compartment());
    const onChangeRef = useRef(onChange);
    const onSaveRef = useRef(onSave);
    onChangeRef.current = onChange;
    onSaveRef.current = onSave;

    useEffect(() => {
      if (!containerRef.current) return;

      const state = EditorState.create({
        doc: value,
        extensions: [
          basicSetup,
          languageCompartment.current.of(getLanguageExtension(filename)),
          editorTheme,
          EditorView.lineWrapping,
          keymap.of([
            {
              key: 'Mod-s',
              preventDefault: true,
              run: () => {
                onSaveRef.current();
                return true;
              },
            },
          ]),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              onChangeRef.current(update.state.doc.toString());
            }
          }),
        ],
      });
      const view = new EditorView({ state, parent: containerRef.current });
      viewRef.current = view;
      return () => {
        view.destroy();
        viewRef.current = null;
      };
      // L'editor viene ricreato tramite key quando cambia file.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    useEffect(() => {
      const view = viewRef.current;
      if (!view) return;
      const current = view.state.doc.toString();
      if (value !== current) {
        view.dispatch({
          changes: { from: 0, to: current.length, insert: value },
        });
      }
    }, [value]);

    useEffect(() => {
      const view = viewRef.current;
      if (!view) return;
      view.dispatch({
        effects: languageCompartment.current.reconfigure(getLanguageExtension(filename)),
      });
    }, [filename]);

    useEffect(() => {
      const view = viewRef.current;
      if (!view || !revealRequest) return;
      const doc = view.state.doc;
      const lineNumber = Math.max(1, Math.min(revealRequest.line, doc.lines));
      const line = doc.line(lineNumber);
      view.dispatch({
        selection: { anchor: line.from },
        effects: EditorView.scrollIntoView(line.from, { y: 'center' }),
      });
      view.focus();
    }, [revealRequest]);

    useImperativeHandle(
      ref,
      () => ({
        insertText(text: string) {
          const view = viewRef.current;
          if (!view) return;
          const { from, to } = view.state.selection.main;
          view.dispatch({
            changes: { from, to, insert: text },
            selection: { anchor: from + text.length },
          });
          view.focus();
        },
        goToLine(line: number) {
          const view = viewRef.current;
          if (!view) return;
          const doc = view.state.doc;
          const lineNumber = Math.max(1, Math.min(line, doc.lines));
          const info = doc.line(lineNumber);
          view.dispatch({
            selection: { anchor: info.from },
            effects: EditorView.scrollIntoView(info.from, { y: 'center' }),
          });
          view.focus();
        },
        openSearch() {
          const view = viewRef.current;
          if (!view) return;
          openSearchPanel(view);
          view.focus();
        },
        focus() {
          viewRef.current?.focus();
        },
      }),
      []
    );

    return <div className="code-editor" ref={containerRef} />;
  }
);

CodeEditor.displayName = 'CodeEditor';

export default CodeEditor;
