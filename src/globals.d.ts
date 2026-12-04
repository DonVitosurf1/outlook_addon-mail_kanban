/** Version aus package.json, beim Build von esbuild eingesetzt (build.mjs). */
declare const __APP_VERSION__: string
/** Markdown-Dateien werden als Text eingebündelt (esbuild-Loader `text`). */
declare module '*.md' {
  const text: string
  export default text
}
