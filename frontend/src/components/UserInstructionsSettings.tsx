import { useEffect, useState } from 'react';
import { authHeaders, getBase } from '../lib/api';

export function UserInstructionsSettings() {
  const [text, setText] = useState('');
  const [saved, setSaved] = useState('');
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState('');
  const endpoint = getBase() + '/v1/user-instructions';

  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { headers: authHeaders(), signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const data = await response.json();
        setText(data.text);
        setSaved(data.text);
        setReady(true);
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('Impossible de charger les consignes.');
      });
    return () => controller.abort();
  }, [endpoint]);

  const save = async () => {
    setBusy(true);
    setStatus('');
    try {
      const response = await fetch(endpoint, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ text }),
      });
      if (!response.ok) throw new Error();
      setSaved(text);
      setStatus('Consignes enregistrées.');
    } catch {
      setStatus('Enregistrement impossible.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-2 py-2">
      <label htmlFor="openjarvis-user-instructions" className="text-sm">
        Ce qu’OpenJarvis doit retenir pour les prochains échanges
      </label>
      <textarea id="openjarvis-user-instructions"
        className="min-h-24 w-full resize-y rounded-lg border border-[var(--color-border)] bg-[var(--color-input-bg)] p-2 text-sm"
        value={text} maxLength={4000} disabled={!ready || busy}
        placeholder="Par exemple : Pour mes scripts Windows, préfère PowerShell et indique où tu as enregistré le fichier."
        onChange={(event) => { setText(event.target.value); setStatus(''); }}
      />
      <div className="flex items-center gap-3">
        <button type="button" disabled={!ready || busy || text === saved} onClick={() => void save()}
          className="rounded-lg bg-[var(--color-accent)] px-3 py-1.5 text-sm text-white disabled:opacity-50">
          Enregistrer les consignes
        </button>
        <span role="status" className="text-sm">{status}</span>
      </div>
    </div>
  );
}
