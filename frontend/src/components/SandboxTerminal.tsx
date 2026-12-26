import React, { useEffect, useRef } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';

export interface SandboxTerminalIo {
  writer: ((text: string) => void) | null;
  buffer: string[];
}

interface SandboxTerminalProps {
  io: SandboxTerminalIo;
  disabled: boolean;
  onInput: (data: string) => void;
  onResize: (cols: number, rows: number) => void;
}

const SandboxTerminal: React.FC<SandboxTerminalProps> = ({
  io,
  disabled,
  onInput,
  onResize,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const callbacksRef = useRef({ onInput, onResize, disabled });
  callbacksRef.current = { onInput, onResize, disabled };

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return undefined;

    const term = new Terminal({
      cursorBlink: true,
      convertEol: true,
      fontFamily: "'Consolas', 'SFMono-Regular', 'Menlo', monospace",
      fontSize: 13,
      scrollback: 2000,
      theme: {
        background: '#0b1220',
        foreground: '#e6f0ff',
        cursor: '#7dd3fc',
        selectionBackground: 'rgba(125, 211, 252, 0.3)',
      },
    });
    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);
    term.open(container);

    const safeFit = () => {
      try {
        fitAddon.fit();
      } catch {
        // Container has no layout yet.
      }
    };
    safeFit();

    const writer = (text: string) => {
      term.write(text);
    };
    io.writer = writer;
    if (io.buffer.length > 0) {
      const queued = io.buffer.splice(0, io.buffer.length);
      queued.forEach((chunk) => writer(chunk));
    }

    const dataDisposable = term.onData((data) => {
      if (!callbacksRef.current.disabled) {
        callbacksRef.current.onInput(data);
      }
    });

    const reportResize = () => {
      safeFit();
      callbacksRef.current.onResize(term.cols, term.rows);
    };

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(() => {
        reportResize();
      });
      resizeObserver.observe(container);
    }
    const onWindowResize = () => reportResize();
    window.addEventListener('resize', onWindowResize);
    reportResize();
    try {
      term.focus();
    } catch {
      // Focus is best-effort.
    }

    return () => {
      window.removeEventListener('resize', onWindowResize);
      if (resizeObserver) {
        resizeObserver.disconnect();
      }
      dataDisposable.dispose();
      if (io.writer === writer) {
        io.writer = null;
      }
      term.dispose();
    };
  }, [io]);

  return <div className="sandbox-terminal-host" ref={containerRef} />;
};

export default SandboxTerminal;
