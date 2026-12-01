import React, { useEffect, useRef, useState } from 'react';
import { IS_DEMO_MODE, ImportRecord, api, formatBytes } from '../api';

interface Props {
  canImport: boolean;
  onImported: () => void;
}

export const ImportView: React.FC<Props> = ({ canImport, onImported }) => {
  const [imports, setImports] = useState<ImportRecord[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const loadHistory = () => {
    api
      .imports()
      .then(setImports)
      .catch((err: Error) => setStatus({ kind: 'err', text: err.message }));
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleFile = async (file: File) => {
    setBusy(true);
    setStatus(null);
    try {
      const rec = await api.uploadImport(file);
      setStatus({
        kind: 'ok',
        text: `Imported ${rec.filename}: ${rec.account_count} accounts, ${rec.transaction_count.toLocaleString()} transactions, ${rec.bill_count} bills.`,
      });
      loadHistory();
      onImported();
    } catch (err) {
      setStatus({
        kind: 'err',
        text: err instanceof Error ? err.message : 'Upload failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleActivate = async (id: number) => {
    setBusy(true);
    setStatus(null);
    try {
      const rec = await api.activateImport(id);
      setStatus({
        kind: 'ok',
        text: `Activated snapshot #${rec.id} (${rec.filename}).`,
      });
      loadHistory();
      onImported();
    } catch (err) {
      setStatus({
        kind: 'err',
        text: err instanceof Error ? err.message : 'Activation failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      {status && (
        <div className={`banner-info ${status.kind === 'ok' ? 'banner-ok' : 'banner-err'}`}>
          {status.text}
        </div>
      )}

      <div className="card" style={{ marginBottom: 18 }}>
        <h3>Import Haste JSON Backup</h3>
        {IS_DEMO_MODE ? (
          <div className="banner-info banner-warn" style={{ marginBottom: 0 }}>
            Importing is turned off in this read-only demo, which shows a fictional household&rsquo;s
            Haste backup. Run Hasty Web yourself to import your own backups.
          </div>
        ) : !canImport ? (
          <div className="banner-info banner-warn" style={{ marginBottom: 0 }}>
            Your account has read-only viewer access. An admin or founder role is required to
            import or switch snapshots.
          </div>
        ) : (
          <>
            <p style={{ color: 'var(--muted)', marginTop: 0 }}>
              Upload a JSON backup exported from Haste. The raw JSON file is archived in
              persistent storage and loaded atomically into the viewer database.
            </p>
            <div
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              onClick={() => !busy && fileRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                const f = e.dataTransfer.files?.[0];
                if (f && !busy) void handleFile(f);
              }}
            >
              <input
                ref={fileRef}
                type="file"
                accept=".json,application/json"
                style={{ display: 'none' }}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void handleFile(f);
                  e.target.value = '';
                }}
              />
              <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 6 }}>
                {busy ? 'Importing backup...' : 'Drop Haste Backup .json Here or Click to Browse'}
              </div>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                Expects Haste JSON export format (accounts, scheduledBills, budgetCategories)
              </div>
            </div>
          </>
        )}
      </div>

      <div className="card">
        <h3>Snapshot History ({imports.length})</h3>
        {imports.length === 0 ? (
          <div style={{ color: 'var(--muted)' }}>No backups have been imported yet.</div>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="ledger">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Filename</th>
                  <th>Imported At (UTC)</th>
                  <th>By</th>
                  <th className="num">Size</th>
                  <th className="num">Accounts</th>
                  <th className="num">Txns</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {imports.map((imp) => (
                  <tr key={imp.id}>
                    <td className="mono">#{imp.id}</td>
                    <td className="payee-main">{imp.filename}</td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {imp.imported_at}
                    </td>
                    <td style={{ fontSize: 12 }}>{imp.imported_by}</td>
                    <td className="num">{formatBytes(imp.size_bytes)}</td>
                    <td className="num">{imp.account_count}</td>
                    <td className="num">{imp.transaction_count.toLocaleString()}</td>
                    <td>
                      {imp.is_active ? (
                        <span className="clr-badge reconciled">Active</span>
                      ) : canImport ? (
                        <button
                          className="btn"
                          disabled={busy}
                          onClick={() => void handleActivate(imp.id)}
                        >
                          Activate
                        </button>
                      ) : (
                        <span style={{ color: 'var(--muted)', fontSize: 12 }}>Archived</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
