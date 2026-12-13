import { useEffect, useRef, useState } from 'react';
import { icons } from '../assets/icons';
import './UploadCsvModal.css';

interface UploadCsvModalProps {
  isOpen: boolean;
  onClose: () => void;
  onImportSample: (fileName: string) => void;
}

export function UploadCsvModal({
  isOpen,
  onClose,
  onImportSample,
}: UploadCsvModalProps) {
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="upload-modal-scrim"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="upload-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="upload-modal-title"
      >
        <header className="upload-modal-header">
          <div>
            <h2 id="upload-modal-title" className="card-title">
              Upload bank statement CSV
            </h2>
            <p className="upload-modal-subtitle">
              Ledgerly categorizes expenses and flags unusual patterns
              automatically.
            </p>
          </div>
          <button
            type="button"
            className="upload-close-btn"
            onClick={onClose}
            aria-label="Close upload dialog"
          >
            <img
              src={icons.closeIcon}
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
          </button>
        </header>

        <div className="upload-modal-body">
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) setSelectedFile(file.name);
            }}
          />

          <button
            type="button"
            className="upload-dropzone"
            onClick={() => fileInputRef.current?.click()}
          >
            <span className="upload-dropzone-icon">
              <img
                src={icons.navUpload}
                alt=""
                width={20}
                height={20}
                className="icon-img"
              />
            </span>
            <span className="upload-dropzone-title">
              {selectedFile
                ? `Ready to import: ${selectedFile}`
                : 'Choose a CSV statement from your bank'}
            </span>
            <span className="upload-dropzone-hint">
              Supports N26, DKB, Revolut, Sparkasse, and standard ISO-8601 CSV
              exports
            </span>
          </button>
        </div>

        <footer className="upload-modal-footer">
          <button type="button" className="btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              onImportSample(selectedFile ?? 'n26_statement_dec_2026.csv');
              setSelectedFile(null);
              onClose();
            }}
          >
            <img
              src={icons.uploadCsv}
              alt=""
              width={18}
              height={18}
              className="icon-img"
            />
            <span>
              {selectedFile ? 'Import CSV' : 'Import sample statement'}
            </span>
          </button>
        </footer>
      </div>
    </div>
  );
}
