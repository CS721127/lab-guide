import { useEffect, useRef } from 'react';
import { editor, KeyCode, KeyMod, languages } from 'monaco-editor/editor';
import type { Environment } from 'monaco-editor/editor';
import 'monaco-editor/editor/browser/coreCommands';
import 'monaco-editor/languages/definitions/cpp/register';
import 'monaco-editor/features/bracketMatching/register';
import 'monaco-editor/features/clipboard/register';
import 'monaco-editor/features/codicon/register';
import 'monaco-editor/features/comment/register';
import 'monaco-editor/features/find/register';
import 'monaco-editor/features/snippet/register';
import 'monaco-editor/features/suggest/register';
import 'monaco-editor/editor/contrib/suggest/browser/suggestController';
import 'monaco-editor/features/wordOperations/register';
import EditorWorker from 'monaco-editor/editor/editor.worker?worker';

const environment: Environment = { getWorker: () => new EditorWorker() };
Object.assign(globalThis, { MonacoEnvironment: environment });

const functions = [
  'printf', 'fprintf', 'snprintf', 'scanf', 'fopen', 'fclose', 'fgetc',
  'fgets', 'feof', 'ferror', 'perror', 'puts', 'getchar', 'putchar',
  'strlen', 'strcmp', 'strncmp', 'memcpy', 'memset', 'malloc', 'calloc', 'realloc', 'free',
];
const keywords = [
  'int', 'char', 'long', 'short', 'double', 'float', 'unsigned', 'const', 'void',
  'static', 'struct', 'enum', 'typedef', 'return', 'if', 'else', 'switch',
  'while', 'for', 'break', 'continue', 'sizeof',
];
const constants = ['EOF', 'NULL', 'EXIT_SUCCESS', 'EXIT_FAILURE', 'stdin', 'stdout', 'stderr'];
const suggestions = [
  ...functions.map(label => ({ label, kind: languages.CompletionItemKind.Function })),
  ...keywords.map(label => ({ label, kind: languages.CompletionItemKind.Keyword })),
  ...constants.map(label => ({ label, kind: languages.CompletionItemKind.Constant })),
];

type Props = { code: string; readOnly: boolean; readOnlyMessage?: string; onChange: (code: string) => void; onSave: () => void };

export default function CodeEditor(props: Props) {
  const container = useRef<HTMLDivElement>(null);
  const instance = useRef<editor.IStandaloneCodeEditor | null>(null);
  const latest = useRef(props);
  const syncing = useRef(false);
  latest.current = props;

  useEffect(() => {
    const model = editor.createModel(latest.current.code, 'c');
    const completions = languages.registerCompletionItemProvider('c', {
      provideCompletionItems(source, position) {
        if (source !== model) return { suggestions: [] };
        const word = source.getWordUntilPosition(position);
        const range = {
          startLineNumber: position.lineNumber, endLineNumber: position.lineNumber,
          startColumn: word.startColumn, endColumn: word.endColumn,
        };
        return { suggestions: suggestions.map(item => ({ ...item, range, insertText: item.label })) };
      },
    });
    const view = editor.create(container.current!, {
      model, automaticLayout: true, readOnly: latest.current.readOnly,
      readOnlyMessage: { value: latest.current.readOnlyMessage ?? '当前不可编辑。' },
      ariaLabel: 'C 代码编辑器 main.c', fontSize: 14, tabSize: 4,
      minimap: { enabled: false }, padding: { top: 12 }, scrollBeyondLastLine: false,
      // 代码不需要滚动时，让滚轮继续滚动整个页面，避免手机和小窗口里“卡”在编辑器上。
      scrollbar: { alwaysConsumeMouseWheel: false },
      // 窄屏自动换行，不需要左右滑动查看长行。
      wordWrap: window.matchMedia('(max-width: 640px)').matches ? 'on' : 'off',
      wordBasedSuggestions: 'currentDocument', quickSuggestionsDelay: 100,
    });
    instance.current = view;
    const changes = model.onDidChangeContent(() => {
      if (!syncing.current) latest.current.onChange(model.getValue());
    });
    view.addAction({
      id: 'labguide-save', label: '保存代码',
      keybindings: [KeyMod.CtrlCmd | KeyCode.KeyS],
      run: () => latest.current.onSave(),
    });
    return () => {
      instance.current = null;
      changes.dispose();
      completions.dispose();
      view.dispose();
      model.dispose();
    };
  }, []);

  useEffect(() => {
    const view = instance.current;
    const model = view?.getModel();
    if (!view || !model || model.getValue() === props.code) return;
    syncing.current = true;
    try {
      model.pushStackElement();
      model.pushEditOperations(null, [{ range: model.getFullModelRange(), text: props.code }], () => null);
      model.pushStackElement();
    } finally {
      syncing.current = false;
    }
  }, [props.code]);

  useEffect(() => {
    instance.current?.updateOptions({ readOnly: props.readOnly, readOnlyMessage: { value: props.readOnlyMessage ?? '当前不可编辑。' } });
  }, [props.readOnly, props.readOnlyMessage]);
  return <div className="monaco-host" ref={container} />;
}
