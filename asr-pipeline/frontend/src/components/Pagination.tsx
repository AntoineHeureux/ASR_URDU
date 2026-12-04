interface Props {
  page: number;
  hasMore: boolean;
  onPage: (page: number) => void;
}

export function Pagination({ page, hasMore, onPage }: Props) {
  if (page === 0 && !hasMore) return null;
  return (
    <nav className="pager" aria-label="Pages">
      <button type="button" disabled={page === 0} onClick={() => onPage(page - 1)}>
        Précédent
      </button>
      <span>Page {page + 1}</span>
      <button type="button" disabled={!hasMore} onClick={() => onPage(page + 1)}>
        Suivant
      </button>
    </nav>
  );
}
