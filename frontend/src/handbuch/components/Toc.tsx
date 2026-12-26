import type { Chapter } from '../types';

function links(chapters: Chapter[]) {
  return chapters.map((c) => (
    <div key={c.id}>
      <a href={`#${c.id}`} className="block rounded-lg px-2.5 py-1.5 text-slate-800 no-underline hover:bg-[#eaf3f9] focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-amber-700">
        {c.title}
      </a>
      {c.blocks.map((b) =>
        b.kind === 'task' ? (
          <a
            key={b.id}
            href={`#${b.id}`}
            className="block rounded-lg py-1 pl-6 pr-2.5 text-[13px] text-slate-500 no-underline hover:bg-[#eaf3f9] focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-amber-700"
          >
            {b.title}
          </a>
        ) : null,
      )}
    </div>
  ));
}

export default function Toc({ title, chapters, variant }: { title: string; chapters: Chapter[]; variant: 'wide' | 'narrow' }) {
  // wide: unter lg Linkliste in <details>, ab lg Seitenleiste (je eine per CSS ausgeblendet). narrow: immer <details>.
  const wide = variant === 'wide';
  return (
    <>
      <details className={`mb-4 rounded-xl border border-slate-200 bg-white p-3 text-sm ${wide ? 'lg:hidden' : ''}`}>
        <summary className="cursor-pointer font-semibold">Inhalt</summary>
        <nav aria-label="Kapitelverzeichnis" className="mt-2">{links(chapters)}</nav>
      </details>
      {wide && (
        // R3-C-02: höchstens Fensterhöhe (top-5 oben + gleicher Rand unten), sonst klebt eine
        // Leiste, die höher als das Fenster ist, und die unteren Kapitel sind erst am Seitenende
        // erreichbar. Eigenes Scrollen; der Tastaturfokus scrollt die Leiste mit.
        <nav
          aria-label="Kapitelverzeichnis (Seitenleiste)"
          className="sticky top-5 hidden max-h-[calc(100vh-2.5rem)] self-start overflow-y-auto overscroll-contain pr-1 text-sm lg:block"
        >
          <h4 className="m-0 mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500">{title}</h4>
          {links(chapters)}
        </nav>
      )}
    </>
  );
}
