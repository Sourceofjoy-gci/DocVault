import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { barcodeApi } from '../api/client';
import type { BarcodeInfo, FileRecord } from '../types';

interface BarcodePanelProps {
  file: FileRecord;
}

const FORMATS = ['qr', 'code128', 'code39', 'ean13', 'custom'];

export default function BarcodePanel({ file }: BarcodePanelProps) {
  const [barcode, setBarcode] = useState<BarcodeInfo | null>(null);
  const [value, setValue] = useState(file.barcode_value || '');
  const [format, setFormat] = useState(file.barcode_format || 'qr');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    if (!file.barcode_value) {
      setBarcode(null);
      setValue('');
      setFormat(file.barcode_format || 'qr');
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const response = await barcodeApi.get(file.id);
      const nextBarcode: BarcodeInfo = response.data;
      setBarcode(nextBarcode);
      setValue(nextBarcode.barcode_value);
      setFormat(nextBarcode.barcode_format);
    } catch {
      setBarcode(null);
      setValue(file.barcode_value || '');
      setFormat(file.barcode_format || 'qr');
    } finally {
      setLoading(false);
    }
  }, [file.barcode_format, file.barcode_value, file.id]);

  useEffect(() => {
    load();
  }, [load]);

  const save = async () => {
    const trimmed = value.trim();
    if (!trimmed) {
      toast.error('Barcode value is required');
      return;
    }
    setSaving(true);
    try {
      const response = await barcodeApi.assign(file.id, { value: trimmed, format });
      setBarcode(response.data);
      toast.success('Barcode saved');
    } catch {
      toast.error('Barcode could not be saved');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>Barcode / QR</div>
      {loading ? (
        <p style={{ color: '#94a3b8' }}>Loading barcode...</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <input
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder="Reference or barcode value"
            style={{ padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
          />
          <div style={{ display: 'flex', gap: 6 }}>
            <select
              value={format}
              onChange={(event) => setFormat(event.target.value)}
              style={{ flex: 1, minWidth: 0, padding: '6px 8px', border: '1px solid #d1d5db', borderRadius: 6, fontSize: 12 }}
            >
              {FORMATS.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </select>
            <button onClick={save} disabled={saving} style={{ padding: '6px 10px', border: '1px solid #2563eb', borderRadius: 6, background: '#2563eb', color: '#fff', cursor: 'pointer', fontSize: 12 }}>
              Save
            </button>
          </div>
          {barcode && (
            <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <div
                style={{ width: 88, height: 88, border: '1px solid #e5e7eb', borderRadius: 6, overflow: 'hidden', background: '#fff' }}
                dangerouslySetInnerHTML={{ __html: barcode.qr_svg }}
              />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, wordBreak: 'break-all' }}>{barcode.barcode_value}</div>
                <div style={{ color: '#64748b', fontSize: 11 }}>{barcode.barcode_format}</div>
                {barcode.barcode_detected_at && (
                  <div style={{ color: '#94a3b8', fontSize: 11 }}>Updated {new Date(barcode.barcode_detected_at).toLocaleString()}</div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
