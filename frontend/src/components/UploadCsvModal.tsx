import { useEffect, useRef, useState } from 'react';
import { icons } from '../assets/icons';
import { apiClient, getErrorMessage, isAbortError } from '../lib/apiClient';
import type { PdfImportResponse, StatementType } from '../types/api';
import './UploadCsvModal.css';

interface UploadCsvModalProps {
  isOpen: boolean;
  onClose: () => void;
  onImportCompleted: (result: PdfImportResponse) => void;
}

interface StatementTypeOption {
  value: StatementType;
  label: string;
  description: string;
  hint: string;
}

const STATEMENT_TYPE_OPTIONS: StatementTypeOption[] = [
  {
    value: 'ubs_bank_statement',
    label: 'UBS Bank Statement',
    description: 'Account transactions PDF',
    hint: 'Supports digital UBS Switzerland "Account transactions" PDFs (up to 10 MB)',
  },
  {
    value: 'ubs_credit_card_statement',
    label: 'UBS Credit Card Statement',
    description: 'Monthly billing statement PDF',
    hint: 'Supports digital UBS Switzerland credit card "Billing statement" PDFs (up to 10 MB)',
  },
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

export function UploadCsvModal({
  isOpen,
  onClose,
  onImportCompleted,
}: UploadCsvModalProps) {
  const [statementType, setStatementType] =
    useState<StatementType>('ubs_bank_statement');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isUploading) {
        setSelectedFile(null);
        setErrorMessage(null);
        setIsDragOver(false);
        onClose();
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isOpen, isUploading, onClose]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  if (!isOpen) return null;

  const activeOption =
    STATEMENT_TYPE_OPTIONS.find((opt) => opt.value === statementType) ??
    STATEMENT_TYPE_OPTIONS[0];

  const handleClose = () => {
    if (isUploading) return;
    setSelectedFile(null);
    setErrorMessage(null);
    setIsDragOver(false);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
    onClose();
  };

  const selectFile = (file: File | null | undefined) => {
    if (!file) return;
    setErrorMessage(null);
    const isPdf =
      file.type === 'application/pdf' ||
      file.name.toLowerCase().endsWith('.pdf');
    if (!isPdf) {
      setSelectedFile(null);
      setErrorMessage('Please select a .pdf bank statement file.');
      return;
    }
    setSelectedFile(file);
  };

  const handleSubmit = async () => {
    if (!selectedFile || isUploading) return;
    setIsUploading(true);
    setErrorMessage(null);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const result = await apiClient.importPdfStatement(
        selectedFile,
        statementType,
        controller.signal,
      );
      setSelectedFile(null);
      setErrorMessage(null);
      setIsDragOver(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      onImportCompleted(result);
    } catch (error: unknown) {
      if (isAbortError(error)) return;
      setErrorMessage(
        getErrorMessage(
          error,
          'Unable to import this statement PDF. Please check the document type and try again.',
        ),
      );
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      setIsUploading(false);
    }
  };

  return (
    <div
      className="upload-modal-scrim"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) handleClose();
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
              Upload statement PDF
            </h2>
            <p className="upload-modal-subtitle">
              Ledgerly verifies totals, categorizes expenses, and separates
              excluded items automatically.
            </p>
          </div>
          <button
            type="button"
            className="upload-close-btn"
            onClick={handleClose}
            disabled={isUploading}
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
          <div className="upload-type-section">
            <span id="upload-type-label" className="upload-field-label">
              Document type
            </span>
            <div
              className="upload-type-grid"
              role="radiogroup"
              aria-labelledby="upload-type-label"
            >
              {STATEMENT_TYPE_OPTIONS.map((option) => {
                const isSelected = option.value === statementType;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={isSelected}
                    disabled={isUploading}
                    className={`upload-type-option${isSelected ? ' is-selected' : ''}`}
                    onClick={() => {
                      setStatementType(option.value);
                      if (errorMessage) setErrorMessage(null);
                    }}
                  >
                    <span className="upload-type-option-header">
                      <span className="upload-type-radio" aria-hidden="true" />
                      <span className="upload-type-title">{option.label}</span>
                    </span>
                    <span className="upload-type-desc">
                      {option.description}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="sr-only"
            disabled={isUploading}
            onChange={(e) => {
              selectFile(e.target.files?.[0]);
            }}
          />

          <button
            type="button"
            className={`upload-dropzone${isDragOver ? ' is-drag-over' : ''}`}
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              if (!isUploading) setIsDragOver(true);
            }}
            onDragLeave={() => setIsDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragOver(false);
              if (!isUploading) {
                selectFile(e.dataTransfer.files?.[0]);
              }
            }}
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
                ? selectedFile.name
                : 'Choose or drop a PDF statement'}
            </span>
            <span className="upload-dropzone-hint">
              {selectedFile
                ? `${formatFileSize(selectedFile.size)} · Click to choose a different file`
                : activeOption.hint}
            </span>
          </button>

          {errorMessage && (
            <div className="upload-error-banner" role="alert">
              {errorMessage}
            </div>
          )}
        </div>

        <footer className="upload-modal-footer">
          <button
            type="button"
            className="btn-ghost"
            onClick={handleClose}
            disabled={isUploading}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn-primary upload-submit-btn"
            disabled={!selectedFile || isUploading}
            onClick={() => {
              void handleSubmit();
            }}
          >
            {isUploading ? (
              <>
                <span className="upload-spinner" aria-hidden="true" />
                <span>Importing...</span>
              </>
            ) : (
              <>
                <img
                  src={icons.uploadCsv}
                  alt=""
                  width={18}
                  height={18}
                  className="icon-img"
                />
                <span>Import PDF</span>
              </>
            )}
          </button>
        </footer>
      </div>
    </div>
  );
}
