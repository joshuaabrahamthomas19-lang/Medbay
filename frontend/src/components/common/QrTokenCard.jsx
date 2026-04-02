import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

const QrTokenCard = ({ title = 'QR Token', token, payload }) => {
  const [src, setSrc] = useState('');

  useEffect(() => {
    let isMounted = true;

    const generate = async () => {
      if (!token) {
        setSrc('');
        return;
      }

      const encodedPayload = JSON.stringify({ token, payload });
      const imageData = await QRCode.toDataURL(encodedPayload, {
        width: 180,
        margin: 1,
        errorCorrectionLevel: 'M'
      });

      if (isMounted) {
        setSrc(imageData);
      }
    };

    generate();

    return () => {
      isMounted = false;
    };
  }, [payload, token]);

  if (!token) {
    return null;
  }

  return (
    <div className="qr-token-card">
      <strong>{title}</strong>
      {src ? <img src={src} alt={`QR ${token}`} className="qr-image" /> : null}
      <p className="qr-token-id">{token}</p>
      <p className="inline-note">Scan payload routes to module-specific details in Lab, Billing, and Pharmacy from Billing/Patient generated token.</p>
    </div>
  );
};

export default QrTokenCard;
