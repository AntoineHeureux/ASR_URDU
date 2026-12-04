import { useEffect, useState, type FormEvent } from "react";

interface Props {
  value: string;
  onSearch: (q: string) => void;
}

export function SearchBar({ value, onSearch }: Props) {
  const [draft, setDraft] = useState(value);

  // Keep the field in sync when the URL changes (back/forward buttons)
  useEffect(() => {
    setDraft(value);
  }, [value]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSearch(draft.trim());
  };

  return (
    <form className="searchbar" role="search" onSubmit={submit}>
      <label htmlFor="q" className="sr-only">
        Rechercher dans les transcriptions
      </label>
      <input
        id="q"
        type="search"
        dir="auto"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Tapez un mot ou une phrase en ourdou"
        autoComplete="off"
        spellCheck={false}
        autoFocus
      />
      <button type="submit">Rechercher</button>
    </form>
  );
}
