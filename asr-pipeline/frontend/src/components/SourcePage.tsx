import { useEffect, useState } from "react";
import { addSource, deleteSource, listSourcesFull, pauseSource, resumeSource } from "../api";
import type { Source, SourceCreate } from "../types";

interface FormState {
  slug: string;
  name: string;
  kind: "radio" | "tv";
  url: string;
  language: string;
}

export function SourcePage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<FormState>({
    slug: "",
    name: "",
    kind: "radio",
    url: "",
    language: "",
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Load sources on mount
  useEffect(() => {
    const ctrl = new AbortController();
    listSourcesFull(ctrl.signal)
      .then((data) => {
        setSources(data);
        setLoading(false);
      })
      .catch((e: Error) => {
        if (e.name !== "AbortError") {
          setError(e.message);
          setLoading(false);
        }
      });
    return () => ctrl.abort();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);

    const body: SourceCreate = {
      slug: form.slug.trim(),
      name: form.name.trim(),
      kind: form.kind,
      url: form.url.trim(),
      language: form.language.trim() || undefined,
    };

    try {
      const newSource = await addSource(body, new AbortController().signal);
      setSources((prev) => [...prev, newSource]);
      setForm({ slug: "", name: "", kind: "radio", url: "", language: "" });
    } catch (e: unknown) {
      const err = e as { status?: number; message?: string };
      if (err.status === 409) {
        setFormError("Une source avec ce slug existe déjà");
      } else if (err.status === 422) {
        setFormError("Données invalides : vérifiez le slug (minuscules et chiffres) et l'URL (http/https)");
      } else {
        setFormError(err.message || "Erreur lors de l'ajout");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handlePause = async (slug: string) => {
    try {
      const updated = await pauseSource(slug, new AbortController().signal);
      setSources((prev) => prev.map((s) => (s.slug === slug ? updated : s)));
    } catch (e: unknown) {
      const err = e as { message?: string };
      alert(err.message || "Erreur lors de la mise en pause");
    }
  };

  const handleResume = async (slug: string) => {
    try {
      const updated = await resumeSource(slug, new AbortController().signal);
      setSources((prev) => prev.map((s) => (s.slug === slug ? updated : s)));
    } catch (e: unknown) {
      const err = e as { message?: string };
      alert(err.message || "Erreur lors de la reprise");
    }
  };

  const handleDelete = async (slug: string) => {
    if (!confirm(`Supprimer la source "${slug}" ? Cette action est irréversible.`)) return;
    try {
      await deleteSource(slug, new AbortController().signal);
      setSources((prev) => prev.filter((s) => s.slug !== slug));
    } catch (e: unknown) {
      const err = e as { status?: number; message?: string };
      if (err.status === 409) {
        alert("Impossible de supprimer : des enregistrements sont rattachés. Utilisez Pause à la place.");
      } else {
        alert(err.message || "Erreur lors de la suppression");
      }
    }
  };

  if (loading) {
    return <p className="note">Chargement des sources…</p>;
  }

  if (error) {
    return (
      <div className="note error" role="alert">
        <p>{error}</p>
      </div>
    );
  }

  return (
    <div className="source-page">
      <h2>Gestion des sources / flux radio</h2>

      {/* Add source form */}
      <section className="source-form-section">
        <h3>Ajouter un flux</h3>
        <form onSubmit={handleSubmit} className="source-form">
          <div className="form-row">
            <label htmlFor="slug">Slug *</label>
            <input
              id="slug"
              type="text"
              value={form.slug}
              onChange={(e) => setForm({ ...form, slug: e.target.value })}
              placeholder="ex: radio-pakistan"
              required
              pattern="[a-z0-9_]+"
              title="Minuscules, chiffres et underscore uniquement"
            />
          </div>
          <div className="form-row">
            <label htmlFor="name">Nom *</label>
            <input
              id="name"
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="ex: Radio Pakistan"
              required
            />
          </div>
          <div className="form-row">
            <label htmlFor="kind">Type *</label>
            <select
              id="kind"
              value={form.kind}
              onChange={(e) => setForm({ ...form, kind: e.target.value as "radio" | "tv" })}
            >
              <option value="radio">Radio</option>
              <option value="tv">TV</option>
            </select>
          </div>
          <div className="form-row">
            <label htmlFor="url">URL du flux *</label>
            <input
              id="url"
              type="url"
              value={form.url}
              onChange={(e) => setForm({ ...form, url: e.target.value })}
              placeholder="https://example.com/stream.mp3"
              required
            />
          </div>
          <div className="form-row">
            <label htmlFor="language">Langue (optionnel)</label>
            <input
              id="language"
              type="text"
              value={form.language}
              onChange={(e) => setForm({ ...form, language: e.target.value })}
              placeholder="ex: ur"
              maxLength={8}
            />
          </div>
          {formError && <p className="form-error">{formError}</p>}
          <button type="submit" disabled={submitting} className="btn-primary">
            {submitting ? "Ajout…" : "Ajouter la source"}
          </button>
        </form>
      </section>

      {/* Sources list */}
      <section className="source-list-section">
        <h3>Sources existantes ({sources.length})</h3>
        {sources.length === 0 ? (
          <p className="note">Aucune source configurée.</p>
        ) : (
          <table className="source-table">
            <thead>
              <tr>
                <th>Slug</th>
                <th>Nom</th>
                <th>Type</th>
                <th>URL</th>
                <th>Langue</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((source) => (
                <tr key={source.id}>
                  <td><code>{source.slug}</code></td>
                  <td>{source.name}</td>
                  <td>
                    <span className={`kind-badge ${source.kind}`}>{source.kind}</span>
                  </td>
                  <td><a href={source.url} target="_blank" rel="noopener noreferrer">{source.url}</a></td>
                  <td>{source.language || "—"}</td>
                  <td>
                    <span className={`status-badge ${source.enabled ? "enabled" : "disabled"}`}>
                      {source.enabled ? "Actif" : "En pause"}
                    </span>
                  </td>
                  <td className="actions">
                    {source.enabled ? (
                      <button
                        type="button"
                        onClick={() => handlePause(source.slug)}
                        className="btn-secondary btn-sm"
                        title="Mettre en pause l'enregistrement"
                      >
                        Pause
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleResume(source.slug)}
                        className="btn-secondary btn-sm"
                        title="Reprendre l'enregistrement"
                      >
                        Reprendre
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDelete(source.slug)}
                      className="btn-danger btn-sm"
                      title="Supprimer la source"
                    >
                      Supprimer
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}