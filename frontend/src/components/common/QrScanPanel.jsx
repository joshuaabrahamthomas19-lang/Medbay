import React, { useState } from 'react';

const QrScanPanel = ({ moduleLabel, onResolve, scanResult }) => {
  const [scanId, setScanId] = useState('');

  const onSubmit = (event) => {
    event.preventDefault();
    if (!scanId.trim()) {
      return;
    }
    onResolve(scanId.trim());
  };

  return (
    <div className="scan-panel">
      <form className="inline-form" onSubmit={onSubmit}>
        <input
          value={scanId}
          onChange={(event) => setScanId(event.target.value)}
          placeholder={`Paste ${moduleLabel} QR ID (e.g., QR-AB12CD34)`}
        />
        <button type="submit" className="action-btn">Resolve QR</button>
      </form>

      {scanResult?.error ? <p className="inline-error">{scanResult.error}</p> : null}
      {scanResult?.data ? (
        <div className="summary-box">
          <strong>Resolved Destination Data</strong>
          <pre>{JSON.stringify(scanResult.data, null, 2)}</pre>
        </div>
      ) : null}
    </div>
  );
};

export default QrScanPanel;
